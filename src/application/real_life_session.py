import asyncio
from collections import deque
from datetime import datetime, timezone
from math import ceil
from uuid import UUID, uuid4

from src.machine.alphabets import InputSymbol, OutputSymbol
from src.machine.mealy_machine import MachineResult, MealyMachine
from src.machine.states import State
from src.services.otp_service import OtpService
from src.services.tick_scheduler import Clock, Sleep, TickScheduler


EXPIRED_STATES = {
    State.EXPIRED_W0,
    State.EXPIRED_W1,
    State.EXPIRED_W2,
}
TERMINAL_STATES = {State.VERIFIED, State.LOCKED}


class SessionConflict(Exception):
    """Raised when an operation cannot be performed in the current session."""


class RealLifeSession:
    """Coordinate the Real-Life OTP demo directly around MealyMachine."""

    INTERVAL_SECONDS = 60.0
    TICK_COUNT = 3
    MAX_VALIDITY_SECONDS = INTERVAL_SECONDS * TICK_COUNT

    def __init__(
        self,
        *,
        clock: Clock | None = None,
        sleep: Sleep | None = None,
    ) -> None:
        self.lock = asyncio.Lock()
        self._closed = False
        self._scheduler = TickScheduler(clock=clock, sleep=sleep)
        self._init_session_state()

    def _init_session_state(self) -> None:
        self.session_id: UUID = uuid4()
        self.machine = MealyMachine()
        self.otp_service = OtpService()
        self.authenticated = False
        self.locked = False
        self.last_result: MachineResult | None = None
        self.event_log: deque[dict[str, object]] = deque(maxlen=200)
        self.output_actions: deque[dict[str, str]] = deque(maxlen=100)
        self._issued_at: float | None = None
        self._frozen_elapsed_seconds: float | None = None
        self._tick_count = 0
        self._timer_active = False

    async def request_otp(self) -> tuple[dict[str, object], MachineResult]:
        async with self.lock:
            self._ensure_open()
            self._catch_up_locked()
            result = self._process_locked(InputSymbol.REQ_OTP)
            return self._status_locked(), result

    async def resend(self) -> tuple[dict[str, object], MachineResult]:
        async with self.lock:
            self._ensure_open()
            self._catch_up_locked()
            result = self._process_locked(InputSymbol.RESEND)
            return self._status_locked(), result

    async def verify(
        self,
        submitted_code: str,
    ) -> tuple[dict[str, object], MachineResult]:
        async with self.lock:
            self._ensure_open()
            self._catch_up_locked()

            if self.machine.current_state in TERMINAL_STATES:
                raise SessionConflict("The demonstration session is terminal.")
            if self.otp_service.current_code is None:
                raise SessionConflict("No OTP has been issued for this session.")

            matches = self.otp_service.matches(submitted_code)
            # Re-check deadlines in case expiration occurred during comparison.
            self._catch_up_locked()
            symbol = InputSymbol.OTP_OK if matches else InputSymbol.OTP_BAD
            result = self._process_locked(symbol)
            return self._status_locked(), result

    async def user_status(self) -> dict[str, object]:
        async with self.lock:
            self._ensure_open()
            self._catch_up_locked()
            return self._status_locked()

    async def developer_monitor(self) -> dict[str, object]:
        async with self.lock:
            self._ensure_open()
            self._catch_up_locked()
            return self._monitor_locked()

    async def reset(self) -> dict[str, object]:
        async with self.lock:
            self._ensure_open()
            self.otp_service.invalidate()
            self._stop_timer_locked()
            self._init_session_state()
            return self._monitor_locked()

    async def catch_up(self) -> list[MachineResult]:
        async with self.lock:
            self._ensure_open()
            return self._catch_up_locked()

    async def shutdown(self) -> None:
        async with self.lock:
            self._closed = True
            self.otp_service.invalidate()
            self._stop_timer_locked()
        await self._scheduler.shutdown()

    def _process_locked(self, symbol: InputSymbol) -> MachineResult:
        result = self.machine.process(symbol)
        action = self._handle_output_locked(result)
        self.last_result = result
        self.event_log.append(
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "previous_state": result.current_state.value,
                "input": result.input_symbol.value,
                "output": result.output.value,
                "next_state": result.next_state.value,
                "action": action,
            }
        )
        return result

    def _handle_output_locked(self, result: MachineResult) -> str | None:
        if result.output == OutputSymbol.SEND_SMS:
            self.otp_service.issue()
            self._start_timer_locked()
            return self._record_action("Simulated OTP delivery")
        if result.output == OutputSymbol.GRANT_ACC:
            self.authenticated = True
            self.otp_service.invalidate()
            self._stop_timer_locked()
            return self._record_action("Demo access granted")
        if result.output == OutputSymbol.DENY:
            return self._record_action("Incorrect OTP denied")
        if result.output == OutputSymbol.LOCK_WARN:
            return self._record_action("Warning: one incorrect attempt remains")
        if result.output == OutputSymbol.LOCK_ACC:
            self.locked = True
            self.otp_service.invalidate()
            self._stop_timer_locked()
            return self._record_action(
                "Demo account locked; notification simulated"
            )
        return None

    def _record_action(self, action: str) -> str:
        self.output_actions.append(
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "action": action,
            }
        )
        return action

    def _start_timer_locked(self) -> None:
        self._issued_at = self._scheduler.now()
        self._frozen_elapsed_seconds = None
        self._tick_count = 0
        self._timer_active = True
        session_id = self.session_id

        async def on_due(generation: int) -> bool:
            return await self._timer_wakeup(session_id, generation)

        self._scheduler.start(self.INTERVAL_SECONDS, on_due)

    def _stop_timer_locked(self) -> None:
        if self._timer_active and self._issued_at is not None:
            self._frozen_elapsed_seconds = self._elapsed_at(
                self._scheduler.now()
            )
        self._timer_active = False
        self._scheduler.cancel()

    async def _timer_wakeup(
        self,
        session_identity: UUID,
        generation: int,
    ) -> bool:
        async with self.lock:
            if self._closed or self.session_id != session_identity:
                return False
            self._catch_up_locked(
                expected_session=session_identity,
                expected_generation=generation,
            )
            return self._timer_active and self._scheduler.is_current(generation)

    def _catch_up_locked(
        self,
        *,
        expected_session: UUID | None = None,
        expected_generation: int | None = None,
    ) -> list[MachineResult]:
        if expected_session is not None and self.session_id != expected_session:
            return []

        generation = self._scheduler.generation
        if (
            expected_generation is not None
            and generation != expected_generation
        ):
            return []

        if not self._timer_active or self._issued_at is None:
            return []

        now = self._scheduler.now()
        due_ticks = [
            tick_number
            for tick_number in range(self._tick_count + 1, self.TICK_COUNT + 1)
            if now >= self._issued_at + self.INTERVAL_SECONDS * tick_number
        ]
        results: list[MachineResult] = []
        for tick_number in due_ticks:
            if not self._timer_active or not self._scheduler.is_current(
                generation
            ):
                break
            result = self._process_locked(InputSymbol.TICK)
            self._tick_count = tick_number
            results.append(result)
            if result.next_state in EXPIRED_STATES:
                self._stop_timer_locked()
                break

        if (
            self._timer_active
            and self._issued_at is not None
            and self._tick_count < self.TICK_COUNT
        ):
            self._scheduler.set_next_deadline(
                self._issued_at + self.INTERVAL_SECONDS * (self._tick_count + 1)
            )
        return results

    def _status_locked(self) -> dict[str, object]:
        state = self.machine.current_state
        if state in EXPIRED_STATES:
            otp_status = "expired"
        elif state in TERMINAL_STATES:
            otp_status = "inactive"
        elif self.otp_service.current_code is not None:
            otp_status = "active"
        else:
            otp_status = "none"

        now = self._scheduler.now()
        elapsed_raw: float | None = None
        next_tick_raw: float | None = None
        remaining_raw: float | None = None
        if self._issued_at is not None:
            elapsed_raw = (
                self._elapsed_at(now)
                if self._timer_active
                else self._frozen_elapsed_seconds
            )
            if self._timer_active and self._tick_count < self.TICK_COUNT:
                next_deadline = self._issued_at + self.INTERVAL_SECONDS * (
                    self._tick_count + 1
                )
                next_tick_raw = max(0.0, next_deadline - now)
            expiration_deadline = (
                self._issued_at + self.INTERVAL_SECONDS * self.TICK_COUNT
            )
            remaining_raw = max(0.0, expiration_deadline - now)

        if state in EXPIRED_STATES:
            time_remaining = 0
        elif self._timer_active and remaining_raw is not None:
            time_remaining = ceil(remaining_raw)
        else:
            time_remaining = None

        return {
            "current_state": state.value,
            "authenticated": self.authenticated,
            "locked": self.locked,
            "otp_status": otp_status,
            "timer_phase": self._timer_phase(state),
            "tick_count": self._tick_count,
            "time_remaining_seconds": time_remaining,
            "time_until_next_tick_seconds": (
                ceil(next_tick_raw) if next_tick_raw is not None else None
            ),
            "time_elapsed_seconds": self._whole_elapsed_seconds(elapsed_raw),
        }

    def _monitor_locked(self) -> dict[str, object]:
        state = self.machine.current_state
        status = self._status_locked()
        result = self.last_result
        return {
            **status,
            "session_id": str(self.session_id),
            "failed_attempt_level": self._failed_attempt_level(state),
            "demo_mode_label": "LOCAL DEMO ONLY",
            "generated_otp": self.otp_service.current_code,
            "last_result": (
                {
                    "previous_state": result.current_state.value,
                    "input": result.input_symbol.value,
                    "output": result.output.value,
                    "next_state": result.next_state.value,
                }
                if result is not None
                else None
            ),
            "output_actions": list(self.output_actions),
            "event_log": list(self.event_log),
        }

    def _elapsed_at(self, now: float) -> float:
        if self._issued_at is None:
            return 0.0
        return min(self.MAX_VALIDITY_SECONDS, max(0.0, now - self._issued_at))

    def _ensure_open(self) -> None:
        if self._closed:
            raise SessionConflict("The demonstration server is shutting down.")

    @classmethod
    def _whole_elapsed_seconds(cls, value: float | None) -> int | None:
        if value is None:
            return None
        return min(int(cls.MAX_VALIDITY_SECONDS), max(0, int(value)))

    @staticmethod
    def _timer_phase(state: State) -> str:
        if state in EXPIRED_STATES:
            return "EXPIRED"
        if state in TERMINAL_STATES:
            return "STOPPED"
        if state == State.IDLE:
            return "IDLE"
        return state.value.rsplit("_", 1)[-1]

    @staticmethod
    def _failed_attempt_level(state: State) -> str:
        if state in {
            State.IDLE,
            State.W0_T3,
            State.W0_T2,
            State.W0_T1,
            State.EXPIRED_W0,
        }:
            return "W0 · 0 failed"
        if state in {
            State.W1_T3,
            State.W1_T2,
            State.W1_T1,
            State.EXPIRED_W1,
        }:
            return "W1 · 1 failed"
        if state in {
            State.W2_T3,
            State.W2_T2,
            State.W2_T1,
            State.EXPIRED_W2,
        }:
            return "W2 · 2 failed"
        return "Not represented by terminal state"
