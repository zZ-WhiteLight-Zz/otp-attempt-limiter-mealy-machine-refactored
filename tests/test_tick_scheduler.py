import asyncio
import unittest

from src.services.tick_scheduler import TickScheduler


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self._waiters: list[tuple[float, asyncio.Future[None]]] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, delay: float) -> None:
        future = asyncio.get_running_loop().create_future()
        self._waiters.append((self.now + delay, future))
        await future

    def advance(self, seconds: float) -> None:
        self.now += seconds
        for deadline, future in self._waiters:
            if deadline <= self.now and not future.done():
                future.set_result(None)
        self._waiters = [
            (deadline, future)
            for deadline, future in self._waiters
            if not future.done()
        ]


class TestTickScheduler(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.clock = FakeClock()
        self.scheduler = TickScheduler(clock=self.clock, sleep=self.clock.sleep)

    async def asyncTearDown(self) -> None:
        await self.scheduler.shutdown()

    async def _flush(self) -> None:
        for _ in range(5):
            await asyncio.sleep(0)

    async def test_start_fires_callback_at_deadline_and_reschedules(self) -> None:
        fired: list[float] = []

        async def on_due(_generation: int) -> bool:
            fired.append(self.clock.now)
            if len(fired) >= 2:
                self.scheduler.cancel()
                return False
            self.scheduler.set_next_deadline(self.clock.now + 10.0)
            return True

        self.scheduler.start(10.0, on_due)
        await self._flush()

        self.clock.advance(9.0)
        await self._flush()
        self.assertEqual(fired, [])

        self.clock.advance(1.0)
        await self._flush()
        self.assertEqual(fired, [10.0])

        self.clock.advance(10.0)
        await self._flush()
        self.assertEqual(fired, [10.0, 20.0])
        self.assertFalse(self.scheduler.is_running)

    async def test_pause_and_resume_preserve_remaining_delay(self) -> None:
        fired: list[float] = []

        async def on_due(_generation: int) -> bool:
            fired.append(self.clock.now)
            self.scheduler.cancel()
            return False

        self.scheduler.start(10.0, on_due)
        await self._flush()

        self.clock.advance(4.0)
        remaining = self.scheduler.pause()
        self.assertAlmostEqual(remaining, 6.0)
        self.assertFalse(self.scheduler.is_running)
        self.assertAlmostEqual(self.scheduler.time_until_next() or 0.0, 6.0)

        self.clock.advance(100.0)
        await self._flush()
        self.assertEqual(fired, [])

        self.scheduler.resume(on_due)
        await self._flush()
        self.clock.advance(5.0)
        await self._flush()
        self.assertEqual(fired, [])

        self.clock.advance(1.0)
        await self._flush()
        self.assertEqual(fired, [110.0])

    async def test_cancel_invalidates_generation_and_stops_callback(self) -> None:
        fired: list[int] = []

        async def on_due(generation: int) -> bool:
            fired.append(generation)
            return False

        generation = self.scheduler.start(5.0, on_due)
        await self._flush()
        self.scheduler.cancel()

        self.assertFalse(self.scheduler.is_current(generation))
        self.clock.advance(10.0)
        await self._flush()
        self.assertEqual(fired, [])

    async def test_shutdown_cancels_active_task_and_blocks_restart(self) -> None:
        async def on_due(_generation: int) -> bool:
            return False

        self.scheduler.start(30.0, on_due)
        await self._flush()
        await self.scheduler.shutdown()

        self.assertFalse(self.scheduler.is_running)
        with self.assertRaises(RuntimeError):
            self.scheduler.start(5.0, on_due)


if __name__ == "__main__":
    unittest.main()
