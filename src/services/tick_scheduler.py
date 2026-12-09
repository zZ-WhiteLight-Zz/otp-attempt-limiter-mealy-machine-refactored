import asyncio
import time
from collections.abc import Awaitable, Callable


Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]
DueCallback = Callable[[int], Awaitable[bool]]


class TickScheduler:
    """Manage monotonic-clock deadlines, pause/resume, and async task lifecycle."""

    def __init__(
        self,
        *,
        clock: Clock | None = None,
        sleep: Sleep | None = None,
    ) -> None:
        self._clock = clock or time.monotonic
        self._sleep = sleep or asyncio.sleep
        self._generation = 0
        self._running = False
        self._closed = False
        self._next_deadline: float | None = None
        self._paused_remaining: float | None = None
        self._task: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def generation(self) -> int:
        return self._generation

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def next_deadline(self) -> float | None:
        return self._next_deadline

    @property
    def paused_remaining(self) -> float | None:
        return self._paused_remaining

    def now(self) -> float:
        return self._clock()

    def is_current(self, generation: int) -> bool:
        return (
            not self._closed
            and self._running
            and generation == self._generation
        )

    def start(self, delay_seconds: float, on_due: DueCallback) -> int:
        if self._closed:
            raise RuntimeError("The tick scheduler is closed.")
        self._cancel_active_task()
        self._generation += 1
        self._running = True
        self._paused_remaining = None
        self._next_deadline = self._clock() + max(0.0, delay_seconds)
        self._spawn(self._generation, on_due)
        return self._generation

    def pause(self) -> float:
        if not self._running or self._next_deadline is None:
            raise RuntimeError("The tick scheduler is not running.")
        remaining = max(0.0, self._next_deadline - self._clock())
        self._paused_remaining = remaining
        self._next_deadline = None
        self._running = False
        self._generation += 1
        self._cancel_active_task()
        return remaining

    def resume(self, on_due: DueCallback) -> int:
        if self._closed:
            raise RuntimeError("The tick scheduler is closed.")
        if self._paused_remaining is None:
            raise RuntimeError("The tick scheduler has no paused delay.")
        remaining = self._paused_remaining
        return self.start(remaining, on_due)

    def set_next_deadline(self, deadline: float) -> None:
        self._next_deadline = deadline

    def time_until_next(self) -> float | None:
        if self._running and self._next_deadline is not None:
            return max(0.0, self._next_deadline - self._clock())
        if self._paused_remaining is not None:
            return max(0.0, self._paused_remaining)
        return None

    def cancel(self) -> list[asyncio.Task[None]]:
        self._generation += 1
        self._running = False
        self._next_deadline = None
        self._paused_remaining = None
        self._cancel_active_task()
        return list(self._tasks)

    async def shutdown(self) -> None:
        self._closed = True
        tasks = self.cancel()
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def _spawn(self, generation: int, on_due: DueCallback) -> None:
        task = asyncio.create_task(self._run(generation, on_due))
        self._task = task
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _cancel_active_task(self) -> None:
        task = self._task
        self._task = None
        if (
            task is not None
            and task is not asyncio.current_task()
            and not task.done()
        ):
            task.cancel()

    async def _run(self, generation: int, on_due: DueCallback) -> None:
        try:
            while True:
                if not self.is_current(generation) or self._next_deadline is None:
                    return
                delay = max(0.0, self._next_deadline - self._clock())
                await self._sleep(delay)
                if not self.is_current(generation):
                    return
                keep_running = await on_due(generation)
                if not keep_running:
                    return
        finally:
            if self._task is asyncio.current_task():
                self._task = None
