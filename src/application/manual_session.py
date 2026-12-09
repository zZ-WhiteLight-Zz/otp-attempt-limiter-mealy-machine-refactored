import asyncio
import math
import time
from collections.abc import Awaitable, Callable
from typing import Literal

from src.machine.alphabets import InputSymbol, OutputSymbol
from src.machine.mealy_machine import MachineResult, MealyMachine


TimingStatus = Literal["not-issued", "known"]
TimerStatus = Literal["not-issued", "not-started", "running", "paused", "stopped"]
TransitionRecord = dict[str, str | int]
Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]
MAX_TICK_DURATION_SECONDS = 3600
TICKS_PER_OTP = 3


class ManualSessionConflict(ValueError):
    """Raised when a manual session operation conflicts with current state."""


class ManualSession:
    """Own an independent Mealy-machine session and its optional timer task."""

    def __init__(
        self,
        *,
        clock: Clock | None = None,
        sleep: Sleep | None = None,
    ) -> None:
        self._lock = asyncio.Lock()
        self._machine = MealyMachine()
        self._clock = clock or time.monotonic
        self._sleep = sleep or asyncio.sleep
        self._selected_tick_duration_seconds = 60
        self._frozen_tick_duration_seconds: int | None = None
        self._elapsed_base_seconds = 0.0
        self._remaining_seconds: int | None = None
        self._timer_active = False
        self._timing_status: TimingStatus = "not-issued"
        self._timer_status: TimerStatus = "not-issued"
        self._active_tick_count = 0
        self._step_count = 0
        self._latest_transition: TransitionRecord | None = None
        self._transition_history: list[TransitionRecord] = []
        self._elapsed_anchor_at: float | None = None
        self._next_tick_deadline: float | None = None
        self._remaining_to_next_tick: float | None = None
        self._timer_generation = 0
        self._timer_task: asyncio.Task[None] | None = None
        self._timer_tasks: set[asyncio.Task[None]] = set()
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
        """Start the initialized validity timer without changing the machine."""
        async with self._lock:
            if self._timer_status == "running":
                return self._snapshot_locked()
            if self._timer_status != "not-started":
                raise ManualSessionConflict("The timer is not ready to start.")
            if self._closed:
                raise ManualSessionConflict("The ManualSession is shutting down.")

            duration = self._require_frozen_duration()
            now = self._clock()
            self._timer_status = "running"
            self._timer_active = True
            self._elapsed_anchor_at = now
            self._remaining_to_next_tick = float(duration)
            self._next_tick_deadline = now + duration
            self._schedule_timer_locked()
            return self._snapshot_locked()

    async def pause_timer(self) -> dict[str, object]:
        """Pause automatic TICK scheduling and preserve its remaining delay."""
        async with self._lock:
            if self._timer_status == "paused":
                return self._snapshot_locked()
            if self._timer_status != "running":
                raise ManualSessionConflict("The timer is not running.")

            now = self._clock()
            deadline = self._next_tick_deadline
            if deadline is None:
                raise RuntimeError("The running timer has no scheduled deadline.")
            self._remaining_to_next_tick = max(0.0, deadline - now)
            self._commit_running_elapsed(now)
            self._timer_status = "paused"
            self._timer_active = False
            self._next_tick_deadline = None
            self._cancel_timer_task_locked()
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

            remaining = self._remaining_to_next_tick
            if remaining is None:
                raise RuntimeError("The paused timer has no remaining delay.")
            now = self._clock()
            self._timer_status = "running"
            self._timer_active = True
            self._elapsed_anchor_at = now
            self._next_tick_deadline = now + remaining
            self._schedule_timer_locked()
            return self._snapshot_locked()

    async def reset(self) -> dict[str, object]:
        """Reset the manual simulation and await cancellation of its timer."""
        async with self._lock:
            self._cancel_timer_task_locked()
            cancelled_tasks = list(self._timer_tasks)
            self._machine = MealyMachine()
            self._frozen_tick_duration_seconds = None
            self._elapsed_base_seconds = 0.0
            self._remaining_seconds = None
            self._timer_active = False
            self._timing_status = "not-issued"
            self._timer_status = "not-issued"
            self._active_tick_count = 0
            self._step_count = 0
            self._latest_transition = None
            self._transition_history.clear()
            self._elapsed_anchor_at = None
            self._next_tick_deadline = None
            self._remaining_to_next_tick = None
            snapshot = self._snapshot_locked()

        if cancelled_tasks:
            await asyncio.gather(*cancelled_tasks, return_exceptions=True)
        return snapshot

    async def shutdown(self) -> None:
        """Stop and await all timer tasks owned by this session."""
        async with self._lock:
            self._closed = True
            if self._timer_status == "running":
                self._commit_running_elapsed(self._clock())
            if self._timer_status not in {"not-issued", "stopped"}:
                self._timer_status = "stopped"
            self._timer_active = False
            self._next_tick_deadline = None
            self._remaining_to_next_tick = None
            self._cancel_timer_task_locked()
            tasks = list(self._timer_tasks)

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def snapshot(self) -> dict[str, object]:
        """Return a JSON-friendly snapshot of machine, timing, and history."""
        async with self._lock:
            return self._snapshot_locked()

    def _configure_tick_duration_locked(self, duration_seconds: int) -> None:
        if self._frozen_tick_duration_seconds is not None:
            raise ManualSessionConflict("The TICK duration is frozen until reset.")
        self._selected_tick_duration_seconds = duration_seconds

    def _register_manual_tick(self, input_symbol: InputSymbol) -> int | None:
        if (
            input_symbol != InputSymbol.TICK
            or self._timer_status != "running"
        ):
            return None
        deadline = self._next_tick_deadline
        if deadline is None:
            return None
        self._manual_tick_sequence += 1
        ticket = self._manual_tick_sequence
        self._pending_manual_ticks[ticket] = (self._clock(), deadline)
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
            self._cancel_timer_task_locked()

        result = self._process_locked(input_symbol)
        if reschedule_timer and self._timer_status == "running":
            duration = self._require_frozen_duration()
            now = self._clock()
            self._elapsed_anchor_at = now
            self._next_tick_deadline = now + duration
            self._remaining_to_next_tick = float(duration)
            self._schedule_timer_locked()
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
        frozen_duration = self._require_frozen_duration()
        self._cancel_timer_task_locked()
        self._timing_status = "known"
        self._timer_status = "not-started"
        self._timer_active = False
        self._elapsed_base_seconds = 0.0
        self._elapsed_anchor_at = None
        self._remaining_seconds = frozen_duration * TICKS_PER_OTP
        self._remaining_to_next_tick = None
        self._next_tick_deadline = None
        self._active_tick_count = 0

    def _advance_timer_locked(self, *, automatic_tick: bool) -> None:
        if self._timing_status != "known":
            return
        if self._timer_status not in {"not-started", "running", "paused"}:
            return

        now = self._clock()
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
                next_tick_boundary = (
                    self._active_tick_count * frozen_duration
                )
                self._elapsed_base_seconds = min(
                    float(total_validity),
                    max(self._elapsed_base_seconds, next_tick_boundary),
                )
            else:
                self._elapsed_base_seconds = min(
                    float(total_validity),
                    self._elapsed_base_seconds + frozen_duration,
                )

        elapsed = min(total_validity, math.floor(self._elapsed_base_seconds))
        self._remaining_seconds = max(0, total_validity - elapsed)
        if self._active_tick_count == TICKS_PER_OTP:
            self._stop_timer_locked()

    def _commit_running_elapsed(self, now: float) -> None:
        anchor = self._elapsed_anchor_at
        if anchor is not None:
            self._elapsed_base_seconds += max(0.0, now - anchor)
        self._elapsed_anchor_at = now

    def _stop_timer_locked(self) -> None:
        if self._timer_status == "running":
            self._commit_running_elapsed(self._clock())
        if self._timer_status != "not-issued":
            self._timer_status = "stopped"
        self._timer_active = False
        self._elapsed_anchor_at = None
        self._next_tick_deadline = None
        self._remaining_to_next_tick = None
        self._cancel_timer_task_locked()

    def _schedule_timer_locked(self) -> None:
        if self._closed:
            raise ValueError("The ManualSession is shutting down.")
        self._timer_generation += 1
        task = asyncio.create_task(self._run_timer(self._timer_generation))
        self._timer_task = task
        self._timer_tasks.add(task)
        task.add_done_callback(self._timer_tasks.discard)

    def _cancel_timer_task_locked(self) -> asyncio.Task[None] | None:
        self._timer_generation += 1
        task = self._timer_task
        self._timer_task = None
        if (
            task is not None
            and task is not asyncio.current_task()
            and not task.done()
        ):
            task.cancel()
            return task
        return None

    async def _run_timer(self, generation: int) -> None:
        try:
            while True:
                async with self._lock:
                    if (
                        generation != self._timer_generation
                        or self._timer_status != "running"
                    ):
                        return
                    deadline = self._next_tick_deadline
                    if deadline is None:
                        return
                    delay = max(0.0, deadline - self._clock())

                await self._sleep(delay)

                async with self._lock:
                    if (
                        generation != self._timer_generation
                        or self._timer_status != "running"
                    ):
                        return
                    deadline = self._next_tick_deadline
                    if deadline is None:
                        return
                    now = self._clock()
                    if now < deadline:
                        continue

                    duration = self._require_frozen_duration()
                    while (
                        self._timer_status == "running"
                        and generation == self._timer_generation
                        and deadline <= now
                    ):
                        coalesced_ticket = (
                            self._claim_due_manual_tick_locked(
                                deadline,
                                duration,
                            )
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
                            self._next_tick_deadline = deadline
                            self._remaining_to_next_tick = max(
                                0.0,
                                deadline - now,
                            )
                        if coalesced_ticket is not None:
                            self._coalesced_manual_ticks[
                                coalesced_ticket[0]
                            ] = (result, self._snapshot_locked())
                        if self._timer_status != "running":
                            return
        finally:
            if self._timer_task is asyncio.current_task():
                self._timer_task = None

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
        next_tick_seconds = self._time_until_next_tick_locked()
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
            elapsed += max(0.0, self._clock() - self._elapsed_anchor_at)
        frozen_duration = self._frozen_tick_duration_seconds
        if frozen_duration is None or self._timing_status != "known":
            return 0
        total_validity = frozen_duration * TICKS_PER_OTP
        return min(total_validity, math.floor(elapsed))

    def _time_until_next_tick_locked(self) -> int | None:
        if self._timer_status == "running" and self._next_tick_deadline is not None:
            remaining = max(0.0, self._next_tick_deadline - self._clock())
            return math.ceil(remaining)
        if self._timer_status == "paused" and self._remaining_to_next_tick is not None:
            return math.ceil(self._remaining_to_next_tick)
        return None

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
