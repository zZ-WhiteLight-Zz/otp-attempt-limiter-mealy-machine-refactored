import asyncio
import time
from dataclasses import dataclass
from typing import Awaitable, Callable
from uuid import UUID


TimerCallback = Callable[[UUID, int], Awaitable[None]]
Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class TimerSnapshot:
    active: bool
    tick_count: int
    seconds_until_next_tick: float | None
    seconds_until_expiration: float | None
    elapsed_seconds: float | None


class TimerService:
    """Issue three absolute-deadline timer events for one active OTP."""

    INTERVAL_SECONDS = 60.0
    TICK_COUNT = 3
    MAX_VALIDITY_SECONDS = INTERVAL_SECONDS * TICK_COUNT

    def __init__(
        self,
        callback: TimerCallback,
        *,
        clock: Clock | None = None,
        sleep: Sleep | None = None,
    ) -> None:
        self._callback = callback
        self._clock = clock or time.monotonic
        self._sleep = sleep or asyncio.sleep
        self._session_identity: UUID | None = None
        self._generation = 0
        self._issued_at: float | None = None
        self._frozen_elapsed_seconds: float | None = None
        self._tick_count = 0
        self._active = False
        self._task: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._closed = False

    @property
    def generation(self) -> int:
        return self._generation

    def start(self, session_identity: UUID) -> int:
        if self._closed:
            raise RuntimeError("The timer service is closed.")
        self._cancel_current_task()
        self._generation += 1
        self._session_identity = session_identity
        self._issued_at = self._clock()
        self._frozen_elapsed_seconds = None
        self._tick_count = 0
        self._active = True
        task = asyncio.create_task(
            self._run(session_identity, self._generation)
        )
        self._task = task
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return self._generation

    def stop(self) -> None:
        if self._active and self._issued_at is not None:
            self._frozen_elapsed_seconds = self._elapsed_at(self._clock())
        self._generation += 1
        self._active = False
        self._cancel_current_task()

    def reset(self) -> None:
        self.stop()
        self._session_identity = None
        self._issued_at = None
        self._frozen_elapsed_seconds = None
        self._tick_count = 0

    def is_current(self, session_identity: UUID, generation: int) -> bool:
        return (
            not self._closed
            and self._active
            and self._session_identity == session_identity
            and self._generation == generation
        )

    def overdue_ticks(
        self,
        session_identity: UUID,
        generation: int,
    ) -> list[int]:
        if not self.is_current(session_identity, generation):
            return []
        if self._issued_at is None:
            return []

        now = self._clock()
        return [
            tick_number
            for tick_number in range(self._tick_count + 1, self.TICK_COUNT + 1)
            if now
            >= self._issued_at + self.INTERVAL_SECONDS * tick_number
        ]

    def mark_tick_processed(self, generation: int, tick_number: int) -> None:
        if generation != self._generation or not self._active:
            return
        if tick_number != self._tick_count + 1:
            raise RuntimeError("Timer ticks must be processed in order.")
        self._tick_count = tick_number

    def snapshot(self) -> TimerSnapshot:
        if self._issued_at is None:
            return TimerSnapshot(False, 0, None, None, None)

        now = self._clock()
        elapsed_seconds = (
            self._elapsed_at(now)
            if self._active
            else self._frozen_elapsed_seconds
        )
        seconds_until_next_tick = None
        if self._active and self._tick_count < self.TICK_COUNT:
            next_deadline = (
                self._issued_at
                + self.INTERVAL_SECONDS * (self._tick_count + 1)
            )
            seconds_until_next_tick = max(0.0, next_deadline - now)
        expiration_deadline = (
            self._issued_at + self.INTERVAL_SECONDS * self.TICK_COUNT
        )
        seconds_until_expiration = max(0.0, expiration_deadline - now)
        return TimerSnapshot(
            self._active,
            self._tick_count,
            seconds_until_next_tick,
            seconds_until_expiration,
            elapsed_seconds,
        )

    def _elapsed_at(self, now: float) -> float:
        if self._issued_at is None:
            return 0.0
        return min(
            self.MAX_VALIDITY_SECONDS,
            max(0.0, now - self._issued_at),
        )

    async def shutdown(self) -> None:
        self._closed = True
        self.stop()
        tasks = list(self._tasks)
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _run(
        self,
        session_identity: UUID,
        generation: int,
    ) -> None:
        while self.is_current(session_identity, generation):
            if self._issued_at is None or self._tick_count >= self.TICK_COUNT:
                return
            deadline = (
                self._issued_at
                + self.INTERVAL_SECONDS * (self._tick_count + 1)
            )
            delay = max(0.0, deadline - self._clock())
            await self._sleep(delay)
            if not self.is_current(session_identity, generation):
                return
            await self._callback(session_identity, generation)

    def _cancel_current_task(self) -> None:
        task = self._task
        self._task = None
        if (
            task is not None
            and task is not asyncio.current_task()
            and not task.done()
        ):
            task.cancel()
