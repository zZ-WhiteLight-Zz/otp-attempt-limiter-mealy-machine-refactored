import asyncio
import math
from typing import Literal

from src.machine.alphabets import InputSymbol, OutputSymbol
from src.machine.mealy_machine import MachineResult, MealyMachine
from src.services.tick_scheduler import Clock, Sleep, TickScheduler


TimingStatus = Literal["not-issued", "known"]
TimerStatus = Literal["not-issued", "not-started", "running", "paused", "stopped"]
TransitionRecord = dict[str, str | int]
MAX_TICK_DURATION_SECONDS = 3600
TICKS_PER_OTP = 3


class ManualSessionConflict(ValueError):
    """Raised when a manual session operation conflicts with current state."""


class ManualSession:
    """Coordinate Manual Input Mode directly around an independent MealyMachine."""

    def __init__(
        self,
        *,
        clock: Clock | None = None,
        sleep: Sleep | None = None,
    ) -> None:
        self._lock = asyncio.Lock()
        self._machine = MealyMachine()
        self._scheduler = TickScheduler(clock=clock, sleep=sleep)
        self._selected_tick_duration_seconds = 60
        self._frozen_tick_duration_seconds: int | None = None
        self._elapsed_base_seconds = 0.0
        self._elapsed_anchor_at: float | None = None
        self._timing_status: TimingStatus = "not-issued"
        self._timer_status: TimerStatus = "not-issued"
        self._active_tick_count = 0
        self._step_count = 0
        self._latest_transition: TransitionRecord | None = None
        self._transition_history: list[TransitionRecord] = []
        self._manual_tick_sequence = 0
        self._pending_manual_ticks: dict[int, tuple[float, float]] = {}
        self._coalesced_manual_ticks: dict[
            int,
            tuple[MachineResult, dict[str, object]],
        ] = {}
        self._closed = False

    async def configure_tick_duration(self, duration_seconds: int) -> None:
        """Set the selected duration before the first successful input."""
        self._validate_tick_duration(duration_seconds)
        async with self._lock:
            self._configure_tick_duration_locked(duration_seconds)

    async def configure_tick_duration_with_snapshot(
        self,
        duration_seconds: int,
    ) -> dict[str, object]:
        """Configure the duration and return its matching session snapshot."""
        self._validate_tick_duration(duration_seconds)
        async with self._lock:
            self._configure_tick_duration_locked(duration_seconds)
            return self._snapshot_locked()

    async def process(self, input_symbol: InputSymbol) -> MachineResult:
        """Process one formal input and update this session atomically."""
        ticket = self._register_manual_tick(input_symbol)
        try:
            async with self._lock:
                coalesced = self._take_coalesced_tick(ticket)
                if coalesced is not None:
                    return coalesced[0]
                return self._process_input_locked(input_symbol)
        finally:
            self._discard_manual_tick(ticket)

    async def process_with_snapshot(
        self,
        input_symbol: InputSymbol,
    ) -> tuple[MachineResult, dict[str, object]]:
        """Process one input and capture its corresponding snapshot atomically."""
        ticket = self._register_manual_tick(input_symbol)
        try:
            async with self._lock:
                coalesced = self._take_coalesced_tick(ticket)
                if coalesced is not None:
                    return coalesced
                result = self._process_input_locked(input_symbol)
                return result, self._snapshot_locked()
        finally:
            self._discard_manual_tick(ticket)

    async def start_timer(self) -> dict[str, object]:
        """Start automatic TICK scheduling without changing the machine."""
        async with self._lock:
            if self._timer_status == "running":
                return self._snapshot_locked()
            if self._timer_status != "not-started":
                raise ManualSessionConflict("The timer is not ready to start.")
            if self._closed:
                raise ManualSessionConflict("The ManualSession is shutting down.")

            duration = self._require_frozen_duration()
            self._timer_status = "running"
            self._elapsed_anchor_at = self._scheduler.now()
            self._scheduler.start(float(duration), self._on_timer_due)
            return self._snapshot_locked()

    async def pause_timer(self) -> dict[str, object]:
        """Pause automatic TICK scheduling and preserve its remaining delay."""
        async with self._lock:
            if self._timer_status == "paused":
                return self._snapshot_locked()
            if self._timer_status != "running":
                raise ManualSessionConflict("The timer is not running.")

            now = self._scheduler.now()
            self._commit_running_elapsed(now)
            self._scheduler.pause()
            self._timer_status = "paused"
            return self._snapshot_locked()

    async def resume_timer(self) -> dict[str, object]:
        """Resume automatic TICK scheduling from the preserved delay."""
        async with self._lock:
            if self._timer_status == "running":
                return self._snapshot_locked()
            if self._timer_status != "paused":
                raise ManualSessionConflict("The timer is not paused.")
            if self._closed:
                raise ManualSessionConflict("The ManualSession is shutting down.")

            self._timer_status = "running"
            self._elapsed_anchor_at = self._scheduler.now()
            self._scheduler.resume(self._on_timer_due)
            return self._snapshot_locked()

    async def reset(self) -> dict[str, object]:
        """Reset only this manual session while preserving selected duration."""
        async with self._lock:
            cancelled_tasks = self._scheduler.cancel()
            self._machine = MealyMachine()
            self._frozen_tick_duration_seconds = None
            self._elapsed_base_seconds = 0.0
            self._elapsed_anchor_at = None
            self._timing_status = "not-issued"
            self._timer_status = "not-issued"
            self._active_tick_count = 0
            self._step_count = 0
            self._latest_transition = None
            self._transition_history.clear()
            snapshot = self._snapshot_locked()

        if cancelled_tasks:
            await asyncio.gather(*cancelled_tasks, return_exceptions=True)
        return snapshot

    async def shutdown(self) -> None:
        """Stop and await all timer tasks owned by this session."""
        async with self._lock:
            self._closed = True
            if self._timer_status == "running":
                self._commit_running_elapsed(self._scheduler.now())
            if self._timer_status not in {"not-issued", "stopped"}:
                self._timer_status = "stopped"
            self._elapsed_anchor_at = None
            self._scheduler.cancel()
        await self._scheduler.shutdown()

    async def snapshot(self) -> dict[str, object]:
        """Return a JSON-friendly snapshot of machine, timing, and history."""
        async with self._lock:
            return self._snapshot_locked()

    def _configure_tick_duration_locked(self, duration_seconds: int) -> None:
        if self._frozen_tick_duration_seconds is not None:
            raise ManualSessionConflict(
                "The TICK duration is frozen until reset."
            )
        self._selected_tick_duration_seconds = duration_seconds

    def _register_manual_tick(self, input_symbol: InputSymbol) -> int | None:
        if (
            input_symbol != InputSymbol.TICK
            or self._timer_status != "running"
        ):
            return None
        deadline = self._scheduler.next_deadline
        if deadline is None:
            return None
        self._manual_tick_sequence += 1
        ticket = self._manual_tick_sequence
        self._pending_manual_ticks[ticket] = (self._scheduler.now(), deadline)
        return ticket

    def _take_coalesced_tick(
        self,
        ticket: int | None,
    ) -> tuple[MachineResult, dict[str, object]] | None:
        if ticket is None:
            return None
        self._pending_manual_ticks.pop(ticket, None)
        return self._coalesced_manual_ticks.pop(ticket, None)

    def _discard_manual_tick(self, ticket: int | None) -> None:
        if ticket is not None:
            self._pending_manual_ticks.pop(ticket, None)
            self._coalesced_manual_ticks.pop(ticket, None)

    def _process_input_locked(self, input_symbol: InputSymbol) -> MachineResult:
        reschedule_timer = (
            input_symbol == InputSymbol.TICK
            and self._timer_status == "running"
        )
        if reschedule_timer:
            self._scheduler.cancel()

        result = self._process_locked(input_symbol)
        if reschedule_timer and self._timer_status == "running":
            duration = self._require_frozen_duration()
            self._elapsed_anchor_at = self._scheduler.now()
            self._scheduler.start(float(duration), self._on_timer_due)
        return result

    def _process_locked(
        self,
        input_symbol: InputSymbol,
        *,
        automatic_tick: bool = False,
    ) -> MachineResult:
        result = self._machine.process(input_symbol)

        if self._frozen_tick_duration_seconds is None:
            self._frozen_tick_duration_seconds = (
                self._selected_tick_duration_seconds
            )

        self._step_count += 1
        record: TransitionRecord = {
            "previous_state": result.current_state.value,
            "input": result.input_symbol.value,
            "output": result.output.value,
            "next_state": result.next_state.value,
            "step": self._step_count,
        }
        self._latest_transition = record
        self._transition_history.append(record)

        if result.output == OutputSymbol.SEND_SMS:
            self._initialize_timer_locked()
        elif result.input_symbol == InputSymbol.TICK:
            self._advance_timer_locked(automatic_tick=automatic_tick)

        if result.output in {OutputSymbol.GRANT_ACC, OutputSymbol.LOCK_ACC}:
            self._stop_timer_locked()

        return result

    def _initialize_timer_locked(self) -> None:
        self._scheduler.cancel()
        self._timing_status = "known"
        self._timer_status = "not-started"
        self._elapsed_base_seconds = 0.0
        self._elapsed_anchor_at = None
        self._active_tick_count = 0

    def _advance_timer_locked(self, *, automatic_tick: bool) -> None:
        if self._timing_status != "known":
            return
        if self._timer_status not in {"not-started", "running", "paused"}:
            return

        now = self._scheduler.now()
        if self._timer_status == "running":
            self._commit_running_elapsed(now)

        frozen_duration = self._require_frozen_duration()
        total_validity = frozen_duration * TICKS_PER_OTP
        self._active_tick_count = min(
            self._active_tick_count + 1,
            TICKS_PER_OTP,
        )
        if not automatic_tick:
            if self._timer_status == "running":
                next_tick_boundary = self._active_tick_count * frozen_duration
                self._elapsed_base_seconds = min(
                    float(total_validity),
                    max(self._elapsed_base_seconds, next_tick_boundary),
                )
            else:
                self._elapsed_base_seconds = min(
                    float(total_validity),
                    self._elapsed_base_seconds + frozen_duration,
                )

        if self._active_tick_count == TICKS_PER_OTP:
            self._stop_timer_locked()

    def _commit_running_elapsed(self, now: float) -> None:
        anchor = self._elapsed_anchor_at
        if anchor is not None:
            self._elapsed_base_seconds += max(0.0, now - anchor)
        self._elapsed_anchor_at = now

    def _stop_timer_locked(self) -> None:
        if self._timer_status == "running":
            self._commit_running_elapsed(self._scheduler.now())
        if self._timer_status != "not-issued":
            self._timer_status = "stopped"
        self._elapsed_anchor_at = None
        self._scheduler.cancel()

    async def _on_timer_due(self, generation: int) -> bool:
        async with self._lock:
            if (
                not self._scheduler.is_current(generation)
                or self._timer_status != "running"
            ):
                return False
            deadline = self._scheduler.next_deadline
            if deadline is None:
                return False
            now = self._scheduler.now()
            if now < deadline:
                return True

            duration = self._require_frozen_duration()
            while (
                self._timer_status == "running"
                and self._scheduler.is_current(generation)
                and deadline <= now
            ):
                coalesced_ticket = self._claim_due_manual_tick_locked(
                    deadline,
                    duration,
                )
                result = self._process_locked(
                    InputSymbol.TICK,
                    automatic_tick=True,
                )
                if self._timer_status == "running":
                    deadline = (
                        coalesced_ticket[1] + duration
                        if coalesced_ticket is not None
                        else deadline + duration
                    )
                    self._scheduler.set_next_deadline(deadline)
                if coalesced_ticket is not None:
                    self._coalesced_manual_ticks[coalesced_ticket[0]] = (
                        result,
                        self._snapshot_locked(),
                    )
                if self._timer_status != "running":
                    return False
            return True

    def _claim_due_manual_tick_locked(
        self,
        deadline: float,
        duration: int,
    ) -> tuple[int, float] | None:
        for ticket, (requested_at, first_deadline) in (
            self._pending_manual_ticks.items()
        ):
            if requested_at < first_deadline:
                continue
            due_intervals = math.floor(
                (requested_at - first_deadline) / duration
            )
            matching_deadline = first_deadline + due_intervals * duration
            if math.isclose(
                matching_deadline,
                deadline,
                rel_tol=1e-12,
                abs_tol=1e-6,
            ):
                self._pending_manual_ticks.pop(ticket, None)
                return ticket, requested_at
        return None

    def _snapshot_locked(self) -> dict[str, object]:
        frozen_duration = self._frozen_tick_duration_seconds
        total_validity = (
            frozen_duration * TICKS_PER_OTP
            if frozen_duration is not None and self._timing_status == "known"
            else None
        )
        elapsed_seconds = self._elapsed_seconds_locked()
        remaining_seconds = (
            max(0, total_validity - elapsed_seconds)
            if total_validity is not None
            else None
        )
        next_tick_raw = self._scheduler.time_until_next()
        next_tick_seconds = (
            math.ceil(next_tick_raw)
            if next_tick_raw is not None
            and self._timer_status in {"running", "paused"}
            else None
        )
        return {
            "current_state": self._machine.current_state.value,
            "selected_tick_duration_seconds": (
                self._selected_tick_duration_seconds
            ),
            "frozen_tick_duration_seconds": frozen_duration,
            "total_validity_seconds": total_validity,
            "elapsed_seconds": elapsed_seconds,
            "remaining_seconds": remaining_seconds,
            "timer_active": self._timer_status == "running",
            "timing_status": self._timing_status,
            "timer_status": self._timer_status,
            "time_until_next_tick_seconds": next_tick_seconds,
            "active_tick_count": self._active_tick_count,
            "step_count": self._step_count,
            "latest_transition": (
                dict(self._latest_transition)
                if self._latest_transition is not None
                else None
            ),
            "transition_history": [
                dict(record) for record in self._transition_history
            ],
        }

    def _elapsed_seconds_locked(self) -> int:
        elapsed = self._elapsed_base_seconds
        if (
            self._timer_status == "running"
            and self._elapsed_anchor_at is not None
        ):
            elapsed += max(0.0, self._scheduler.now() - self._elapsed_anchor_at)
        frozen_duration = self._frozen_tick_duration_seconds
        if frozen_duration is None or self._timing_status != "known":
            return 0
        total_validity = frozen_duration * TICKS_PER_OTP
        return min(total_validity, math.floor(elapsed))

    def _require_frozen_duration(self) -> int:
        frozen_duration = self._frozen_tick_duration_seconds
        if frozen_duration is None:
            raise RuntimeError("The TICK duration was not frozen.")
        return frozen_duration

    @staticmethod
    def _validate_tick_duration(duration_seconds: int) -> None:
        if (
            type(duration_seconds) is not int
            or duration_seconds <= 0
            or duration_seconds > MAX_TICK_DURATION_SECONDS
        ):
            raise ValueError(
                "TICK duration must be a positive whole number between "
                f"1 and {MAX_TICK_DURATION_SECONDS} seconds."
            )
