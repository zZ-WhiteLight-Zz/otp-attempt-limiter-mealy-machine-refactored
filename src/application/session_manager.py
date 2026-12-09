import asyncio
from uuid import UUID, uuid4

from src.application.demo_session import DemoSession, EXPIRED_STATES
from src.machine.alphabets import InputSymbol
from src.machine.mealy_machine import MachineResult
from src.machine.states import State
from src.services.timer_service import Clock, Sleep, TimerService


class SessionConflict(Exception):
    """Raised when an operation cannot be performed in the current demo."""


class SessionManager:
    """Serialize all access to the replaceable in-memory demonstration session."""

    def __init__(
        self,
        *,
        clock: Clock | None = None,
        sleep: Sleep | None = None,
    ) -> None:
        self.lock = asyncio.Lock()
        self._closed = False
        self.timer_service = TimerService(
            self._timer_wakeup,
            clock=clock,
            sleep=sleep,
        )
        self.current_session = self._new_session()

    def _new_session(self) -> DemoSession:
        return DemoSession(uuid4(), self.timer_service)

    async def request_otp(self) -> tuple[dict[str, object], MachineResult]:
        async with self.lock:
            self._ensure_open()
            self._catch_up_locked()
            result = self.current_session.process(InputSymbol.REQ_OTP)
            return self.current_session.status(self.timer_service), result

    async def resend(self) -> tuple[dict[str, object], MachineResult]:
        async with self.lock:
            self._ensure_open()
            self._catch_up_locked()
            result = self.current_session.process(InputSymbol.RESEND)
            return self.current_session.status(self.timer_service), result

    async def verify(
        self,
        submitted_code: str,
    ) -> tuple[dict[str, object], MachineResult]:
        async with self.lock:
            self._ensure_open()
            self._catch_up_locked()
            session = self.current_session

            if session.machine.current_state in {
                State.VERIFIED,
                State.LOCKED,
            }:
                raise SessionConflict("The demonstration session is terminal.")
            if session.otp_service.current_code is None:
                raise SessionConflict("No OTP has been issued for this session.")

            matches = session.otp_service.matches(submitted_code)
            self._catch_up_locked()
            symbol = InputSymbol.OTP_OK if matches else InputSymbol.OTP_BAD
            result = session.process(symbol)
            return session.status(self.timer_service), result

    async def user_status(self) -> dict[str, object]:
        async with self.lock:
            self._ensure_open()
            self._catch_up_locked()
            return self.current_session.status(self.timer_service)

    async def developer_monitor(self) -> dict[str, object]:
        async with self.lock:
            self._ensure_open()
            self._catch_up_locked()
            return self.current_session.monitor(self.timer_service)

    async def reset(self) -> dict[str, object]:
        async with self.lock:
            self._ensure_open()
            old_session = self.current_session
            old_session.otp_service.invalidate()
            self.timer_service.reset()
            self.current_session = self._new_session()
            return self.current_session.monitor(self.timer_service)

    async def catch_up(self) -> list[MachineResult]:
        async with self.lock:
            self._ensure_open()
            return self._catch_up_locked()

    async def _timer_wakeup(
        self,
        session_identity: UUID,
        generation: int,
    ) -> None:
        async with self.lock:
            if self._closed or self.current_session.identity != session_identity:
                return
            self._catch_up_locked(
                expected_session=session_identity,
                expected_generation=generation,
            )

    def _catch_up_locked(
        self,
        *,
        expected_session: UUID | None = None,
        expected_generation: int | None = None,
    ) -> list[MachineResult]:
        session = self.current_session
        if expected_session is not None and session.identity != expected_session:
            return []

        generation = self.timer_service.generation
        if (
            expected_generation is not None
            and generation != expected_generation
        ):
            return []

        due_ticks = self.timer_service.overdue_ticks(
            session.identity,
            generation,
        )
        results: list[MachineResult] = []
        for tick_number in due_ticks:
            if not self.timer_service.is_current(
                session.identity,
                generation,
            ):
                break

            result = session.process(InputSymbol.TICK)
            self.timer_service.mark_tick_processed(generation, tick_number)
            results.append(result)
            if result.next_state in EXPIRED_STATES:
                self.timer_service.stop()
                break
        return results

    def _ensure_open(self) -> None:
        if self._closed:
            raise SessionConflict("The demonstration server is shutting down.")

    async def shutdown(self) -> None:
        async with self.lock:
            self._closed = True
            self.current_session.otp_service.invalidate()
            self.timer_service.stop()
        await self.timer_service.shutdown()
