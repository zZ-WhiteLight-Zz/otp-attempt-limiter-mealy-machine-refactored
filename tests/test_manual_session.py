import asyncio
import math
import unittest

from src.application.manual_session import (
    MAX_TICK_DURATION_SECONDS,
    ManualSession,
)
from src.machine.alphabets import InputSymbol, OutputSymbol
from src.machine.mealy_machine import MachineResult, MealyMachine
from src.machine.states import State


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

    @property
    def pending_sleepers(self) -> int:
        return sum(not future.done() for _, future in self._waiters)


class TestManualSession(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.clock = FakeClock()
        self.session = ManualSession(clock=self.clock, sleep=self.clock.sleep)

    async def asyncTearDown(self) -> None:
        await self.session.shutdown()

    async def _flush_tasks(self) -> None:
        for _ in range(5):
            await asyncio.sleep(0)

    async def _wait_for_timer_sleep(self) -> None:
        for _ in range(20):
            if self.clock.pending_sleepers:
                return
            await asyncio.sleep(0)
        self.fail("The automatic timer did not schedule its next interval.")

    async def test_fresh_session_starts_idle_with_default_timing(self) -> None:
        snapshot = await self.session.snapshot()

        self.assertEqual(snapshot["current_state"], State.IDLE.value)
        self.assertEqual(snapshot["selected_tick_duration_seconds"], 60)
        self.assertIsNone(snapshot["frozen_tick_duration_seconds"])
        self.assertIsNone(snapshot["total_validity_seconds"])
        self.assertEqual(snapshot["elapsed_seconds"], 0)
        self.assertIsNone(snapshot["remaining_seconds"])
        self.assertFalse(snapshot["timer_active"])
        self.assertEqual(snapshot["timing_status"], "not-issued")
        self.assertEqual(snapshot["active_tick_count"], 0)
        self.assertEqual(snapshot["step_count"], 0)
        self.assertIsNone(snapshot["latest_transition"])
        self.assertEqual(snapshot["transition_history"], [])

    async def test_valid_positive_integer_duration_is_configurable(self) -> None:
        for duration in (1, 30, 60, MAX_TICK_DURATION_SECONDS):
            with self.subTest(duration=duration):
                session = ManualSession()
                await session.configure_tick_duration(duration)
                snapshot = await session.snapshot()
                self.assertEqual(
                    snapshot["selected_tick_duration_seconds"],
                    duration,
                )

    async def test_invalid_durations_are_rejected_without_changing_selection(
        self,
    ) -> None:
        invalid_durations = (
            0,
            -1,
            1.5,
            True,
            False,
            "30",
            math.nan,
            math.inf,
            MAX_TICK_DURATION_SECONDS + 1,
        )
        for duration in invalid_durations:
            with self.subTest(duration=duration):
                with self.assertRaises(ValueError):
                    await self.session.configure_tick_duration(duration)
        snapshot = await self.session.snapshot()
        self.assertEqual(snapshot["selected_tick_duration_seconds"], 60)

    async def test_configure_with_snapshot_returns_updated_selection(self) -> None:
        snapshot = await self.session.configure_tick_duration_with_snapshot(30)

        self.assertEqual(snapshot["selected_tick_duration_seconds"], 30)
        self.assertIsNone(snapshot["frozen_tick_duration_seconds"])
        self.assertEqual(snapshot["current_state"], State.IDLE.value)

    async def test_failed_configuration_does_not_change_session(self) -> None:
        before = await self.session.snapshot()

        with self.assertRaises(ValueError):
            await self.session.configure_tick_duration_with_snapshot(0)
        after_invalid = await self.session.snapshot()
        self.assertEqual(after_invalid, before)

        await self.session.process(InputSymbol.REQ_OTP)
        before_frozen = await self.session.snapshot()
        with self.assertRaises(ValueError):
            await self.session.configure_tick_duration_with_snapshot(30)
        after_frozen = await self.session.snapshot()
        self.assertEqual(after_frozen, before_frozen)

    async def test_duration_freezes_after_first_successful_input(self) -> None:
        await self.session.configure_tick_duration(30)
        await self.session.process(InputSymbol.REQ_OTP)

        with self.assertRaises(ValueError):
            await self.session.configure_tick_duration(45)
        snapshot = await self.session.snapshot()
        self.assertEqual(snapshot["frozen_tick_duration_seconds"], 30)

    async def test_first_na_input_freezes_duration(self) -> None:
        await self.session.configure_tick_duration(45)
        result = await self.session.process(InputSymbol.OTP_BAD)

        self.assertEqual(result.output, OutputSymbol.NA)
        snapshot = await self.session.snapshot()
        self.assertEqual(snapshot["frozen_tick_duration_seconds"], 45)
        self.assertEqual(snapshot["timing_status"], "not-issued")
        self.assertIsNone(snapshot["remaining_seconds"])

    async def test_invalid_input_does_not_freeze_or_change_machine(self) -> None:
        await self.session.configure_tick_duration(25)

        with self.assertRaises(TypeError):
            await self.session.process("REQ_OTP")  # type: ignore[arg-type]

        snapshot = await self.session.snapshot()
        self.assertEqual(snapshot["current_state"], State.IDLE.value)
        self.assertIsNone(snapshot["frozen_tick_duration_seconds"])
        self.assertEqual(snapshot["step_count"], 0)
        self.assertEqual(snapshot["transition_history"], [])

    async def test_request_returns_actual_python_send_sms_transition(self) -> None:
        expected = MealyMachine().process(InputSymbol.REQ_OTP)

        result = await self.session.process(InputSymbol.REQ_OTP)

        self.assertIsInstance(result, MachineResult)
        self.assertEqual(result, expected)
        self.assertEqual(result.current_state, State.IDLE)
        self.assertEqual(result.input_symbol, InputSymbol.REQ_OTP)
        self.assertEqual(result.output, OutputSymbol.SEND_SMS)
        self.assertEqual(result.next_state, State.W0_T3)

    async def test_process_with_snapshot_returns_matching_transition_and_state(
        self,
    ) -> None:
        result, snapshot = await self.session.process_with_snapshot(
            InputSymbol.REQ_OTP
        )

        self.assertEqual(result, MealyMachine().process(InputSymbol.REQ_OTP))
        self.assertEqual(snapshot["current_state"], result.next_state.value)
        self.assertEqual(snapshot["step_count"], 1)
        self.assertEqual(
            snapshot["latest_transition"],
            {
                "previous_state": result.current_state.value,
                "input": result.input_symbol.value,
                "output": result.output.value,
                "next_state": result.next_state.value,
                "step": 1,
            },
        )
        self.assertEqual(
            snapshot["transition_history"],
            [snapshot["latest_transition"]],
        )
        self.assertEqual(snapshot["timing_status"], "known")
        self.assertEqual(snapshot["timer_status"], "not-started")
        self.assertFalse(snapshot["timer_active"])

    async def test_concurrent_process_with_snapshot_pairs_are_consistent(
        self,
    ) -> None:
        operations = await asyncio.gather(
            self.session.process_with_snapshot(InputSymbol.REQ_OTP),
            self.session.process_with_snapshot(InputSymbol.OTP_BAD),
            self.session.process_with_snapshot(InputSymbol.RESEND),
        )

        self.assertEqual(len(operations), 3)
        for result, snapshot in operations:
            latest = snapshot["latest_transition"]
            self.assertEqual(snapshot["current_state"], result.next_state.value)
            self.assertEqual(snapshot["step_count"], latest["step"])
            self.assertEqual(
                latest["previous_state"],
                result.current_state.value,
            )
            self.assertEqual(latest["input"], result.input_symbol.value)
            self.assertEqual(latest["output"], result.output.value)
            self.assertEqual(latest["next_state"], result.next_state.value)
            self.assertEqual(
                snapshot["transition_history"][-1],
                latest,
            )

    async def test_send_sms_initializes_timer_without_starting_it(self) -> None:
        await self.session.configure_tick_duration(30)
        result = await self.session.process(InputSymbol.REQ_OTP)
        snapshot = await self.session.snapshot()

        self.assertEqual(result.output, OutputSymbol.SEND_SMS)
        self.assertEqual(snapshot["timing_status"], "known")
        self.assertEqual(snapshot["frozen_tick_duration_seconds"], 30)
        self.assertEqual(snapshot["total_validity_seconds"], 90)
        self.assertEqual(snapshot["elapsed_seconds"], 0)
        self.assertEqual(snapshot["remaining_seconds"], 90)
        self.assertFalse(snapshot["timer_active"])
        self.assertEqual(snapshot["timer_status"], "not-started")
        self.assertIsNone(snapshot["time_until_next_tick_seconds"])
        self.assertEqual(snapshot["active_tick_count"], 0)

    async def test_active_tick_advances_one_selected_duration(self) -> None:
        await self.session.configure_tick_duration(30)
        await self.session.process(InputSymbol.REQ_OTP)

        result = await self.session.process(InputSymbol.TICK)
        snapshot = await self.session.snapshot()

        self.assertEqual(result.next_state, State.W0_T2)
        self.assertEqual(snapshot["elapsed_seconds"], 30)
        self.assertEqual(snapshot["remaining_seconds"], 60)
        self.assertFalse(snapshot["timer_active"])
        self.assertEqual(snapshot["timer_status"], "not-started")
        self.assertEqual(snapshot["active_tick_count"], 1)

    async def test_three_active_ticks_expire_at_exact_total_validity(self) -> None:
        await self.session.configure_tick_duration(30)
        await self.session.process(InputSymbol.REQ_OTP)

        results = [
            await self.session.process(InputSymbol.TICK)
            for _ in range(3)
        ]
        snapshot = await self.session.snapshot()

        self.assertEqual(results[-1].next_state, State.EXPIRED_W0)
        self.assertEqual(snapshot["elapsed_seconds"], 90)
        self.assertEqual(snapshot["remaining_seconds"], 0)
        self.assertFalse(snapshot["timer_active"])
        self.assertEqual(snapshot["timer_status"], "stopped")
        self.assertEqual(snapshot["active_tick_count"], 3)

    async def test_ticks_after_expiration_do_not_overrun_timer(self) -> None:
        await self.session.configure_tick_duration(20)
        await self.session.process(InputSymbol.REQ_OTP)
        for _ in range(3):
            await self.session.process(InputSymbol.TICK)

        results = [
            await self.session.process(InputSymbol.TICK)
            for _ in range(2)
        ]
        snapshot = await self.session.snapshot()

        self.assertTrue(
            all(result.next_state == State.EXPIRED_W0 for result in results)
        )
        self.assertEqual(snapshot["elapsed_seconds"], 60)
        self.assertEqual(snapshot["remaining_seconds"], 0)
        self.assertFalse(snapshot["timer_active"])
        self.assertEqual(snapshot["timer_status"], "stopped")
        self.assertEqual(snapshot["active_tick_count"], 3)

    async def test_inactive_tick_is_processed_without_changing_timer_values(
        self,
    ) -> None:
        await self.session.configure_tick_duration(30)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.process(InputSymbol.TICK)
        await self.session.process(InputSymbol.TICK)
        await self.session.process(InputSymbol.TICK)
        before = await self.session.snapshot()

        expected_machine = MealyMachine()
        for input_symbol in (
            InputSymbol.REQ_OTP,
            InputSymbol.TICK,
            InputSymbol.TICK,
            InputSymbol.TICK,
        ):
            expected_machine.process(input_symbol)
        expected_result = expected_machine.process(InputSymbol.TICK)

        result = await self.session.process(InputSymbol.TICK)
        after = await self.session.snapshot()

        self.assertEqual(result, expected_result)
        self.assertEqual(result.next_state, State.EXPIRED_W0)
        self.assertEqual(after["elapsed_seconds"], before["elapsed_seconds"])
        self.assertEqual(after["remaining_seconds"], before["remaining_seconds"])
        self.assertEqual(
            after["active_tick_count"],
            before["active_tick_count"],
        )

    async def test_inactive_tick_before_issuance_still_reaches_machine(self) -> None:
        result = await self.session.process(InputSymbol.TICK)
        snapshot = await self.session.snapshot()

        self.assertEqual(result.next_state, State.IDLE)
        self.assertEqual(snapshot["frozen_tick_duration_seconds"], 60)
        self.assertEqual(snapshot["timing_status"], "not-issued")
        self.assertEqual(snapshot["elapsed_seconds"], 0)
        self.assertIsNone(snapshot["remaining_seconds"])
        self.assertFalse(snapshot["timer_active"])

    async def test_resend_send_sms_restarts_timer_with_frozen_duration(self) -> None:
        await self.session.configure_tick_duration(25)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.process(InputSymbol.TICK)
        result = await self.session.process(InputSymbol.RESEND)
        snapshot = await self.session.snapshot()

        self.assertEqual(result.output, OutputSymbol.SEND_SMS)
        self.assertEqual(snapshot["selected_tick_duration_seconds"], 25)
        self.assertEqual(snapshot["frozen_tick_duration_seconds"], 25)
        self.assertEqual(snapshot["elapsed_seconds"], 0)
        self.assertEqual(snapshot["remaining_seconds"], 75)
        self.assertFalse(snapshot["timer_active"])
        self.assertEqual(snapshot["timer_status"], "not-started")
        self.assertEqual(snapshot["active_tick_count"], 0)

    async def test_successful_verification_stops_timer_and_preserves_values(
        self,
    ) -> None:
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.process(InputSymbol.TICK)
        before = await self.session.snapshot()

        result = await self.session.process(InputSymbol.OTP_OK)
        after = await self.session.snapshot()

        self.assertEqual(result.output, OutputSymbol.GRANT_ACC)
        self.assertFalse(after["timer_active"])
        self.assertEqual(after["elapsed_seconds"], before["elapsed_seconds"])
        self.assertEqual(after["remaining_seconds"], before["remaining_seconds"])

    async def test_lockout_stops_timer_and_preserves_values(self) -> None:
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.process(InputSymbol.TICK)
        await self.session.process(InputSymbol.OTP_BAD)
        await self.session.process(InputSymbol.OTP_BAD)
        before = await self.session.snapshot()

        result = await self.session.process(InputSymbol.OTP_BAD)
        after = await self.session.snapshot()

        self.assertEqual(result.output, OutputSymbol.LOCK_ACC)
        self.assertEqual(result.next_state, State.LOCKED)
        self.assertFalse(after["timer_active"])
        self.assertEqual(after["elapsed_seconds"], before["elapsed_seconds"])
        self.assertEqual(after["remaining_seconds"], before["remaining_seconds"])

    async def test_lock_warning_does_not_stop_timer(self) -> None:
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.process(InputSymbol.OTP_BAD)
        result = await self.session.process(InputSymbol.OTP_BAD)
        snapshot = await self.session.snapshot()

        self.assertEqual(result.output, OutputSymbol.LOCK_WARN)
        self.assertFalse(snapshot["timer_active"])
        self.assertEqual(snapshot["timer_status"], "not-started")

    async def test_start_timer_runs_and_submits_tick_after_configured_interval(
        self,
    ) -> None:
        await self.session.configure_tick_duration(5)
        await self.session.process(InputSymbol.REQ_OTP)

        started = await self.session.start_timer()
        self.assertEqual(started["timer_status"], "running")
        self.assertTrue(started["timer_active"])
        self.assertEqual(started["time_until_next_tick_seconds"], 5)
        await self._wait_for_timer_sleep()

        self.clock.advance(4)
        await self._flush_tasks()
        before_tick = await self.session.snapshot()
        self.assertEqual(before_tick["step_count"], 1)
        self.assertEqual(before_tick["elapsed_seconds"], 4)
        self.assertEqual(before_tick["remaining_seconds"], 11)

        self.clock.advance(1)
        await self._flush_tasks()
        after_tick = await self.session.snapshot()
        self.assertEqual(after_tick["current_state"], State.W0_T2.value)
        self.assertEqual(after_tick["step_count"], 2)
        self.assertEqual(after_tick["active_tick_count"], 1)
        self.assertEqual(after_tick["elapsed_seconds"], 5)
        self.assertEqual(after_tick["remaining_seconds"], 10)

    async def test_pause_prevents_ticks_and_resume_preserves_remaining_interval(
        self,
    ) -> None:
        await self.session.configure_tick_duration(10)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()

        self.clock.advance(4)
        paused = await self.session.pause_timer()
        self.assertEqual(paused["timer_status"], "paused")
        self.assertEqual(paused["time_until_next_tick_seconds"], 6)
        self.assertEqual(paused["elapsed_seconds"], 4)

        self.clock.advance(100)
        while_paused = await self.session.snapshot()
        self.assertEqual(while_paused["step_count"], 1)
        self.assertEqual(while_paused["elapsed_seconds"], 4)
        self.assertEqual(while_paused["remaining_seconds"], 26)

        resumed = await self.session.resume_timer()
        self.assertEqual(resumed["timer_status"], "running")
        self.assertEqual(resumed["time_until_next_tick_seconds"], 6)
        await self._wait_for_timer_sleep()
        self.clock.advance(5)
        await self._flush_tasks()
        self.assertEqual((await self.session.snapshot())["step_count"], 1)

        self.clock.advance(1)
        await self._flush_tasks()
        after_tick = await self.session.snapshot()
        self.assertEqual(after_tick["step_count"], 2)
        self.assertEqual(after_tick["active_tick_count"], 1)
        self.assertEqual(after_tick["elapsed_seconds"], 10)

    async def test_manual_tick_while_running_advances_to_next_boundary(self) -> None:
        await self.session.configure_tick_duration(60)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()
        self.clock.advance(20)

        await self.session.process(InputSymbol.TICK)
        after_manual_tick = await self.session.snapshot()
        self.assertEqual(after_manual_tick["step_count"], 2)
        self.assertEqual(after_manual_tick["active_tick_count"], 1)
        self.assertEqual(after_manual_tick["elapsed_seconds"], 60)
        self.assertEqual(after_manual_tick["time_until_next_tick_seconds"], 60)
        await self._wait_for_timer_sleep()

        self.clock.advance(59)
        await self._flush_tasks()
        self.assertEqual((await self.session.snapshot())["step_count"], 2)
        self.clock.advance(1)
        await self._flush_tasks()
        after_automatic_tick = await self.session.snapshot()
        self.assertEqual(after_automatic_tick["step_count"], 3)
        self.assertEqual(after_automatic_tick["active_tick_count"], 2)
        self.assertEqual(after_automatic_tick["elapsed_seconds"], 120)

    async def test_manual_tick_after_interval_does_not_reduce_elapsed_time(self) -> None:
        await self.session.configure_tick_duration(60)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()

        await self.session._lock.acquire()
        manual_tick = asyncio.create_task(self.session.process(InputSymbol.TICK))
        await self._flush_tasks()
        self.clock.advance(70)
        await self._flush_tasks()
        self.session._lock.release()

        await manual_tick
        snapshot = await self.session.snapshot()
        self.assertEqual(snapshot["active_tick_count"], 1)
        self.assertEqual(snapshot["elapsed_seconds"], 70)
        self.assertEqual(snapshot["time_until_next_tick_seconds"], 60)
        await self._wait_for_timer_sleep()

    async def test_manual_tick_while_paused_keeps_timer_paused(self) -> None:
        await self.session.configure_tick_duration(60)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()
        self.clock.advance(20)
        await self.session.pause_timer()

        await self.session.process(InputSymbol.TICK)
        paused = await self.session.snapshot()
        self.assertEqual(paused["timer_status"], "paused")
        self.assertEqual(paused["active_tick_count"], 1)
        self.assertEqual(paused["elapsed_seconds"], 80)
        self.assertEqual(paused["time_until_next_tick_seconds"], 40)

    async def test_manual_tick_before_start_does_not_start_automatic_timer(self) -> None:
        await self.session.configure_tick_duration(5)
        await self.session.process(InputSymbol.REQ_OTP)

        result = await self.session.process(InputSymbol.TICK)
        before_start = await self.session.snapshot()
        self.assertEqual(result.next_state, State.W0_T2)
        self.assertEqual(before_start["timer_status"], "not-started")
        self.assertFalse(before_start["timer_active"])
        self.assertEqual(before_start["active_tick_count"], 1)
        self.assertEqual(before_start["elapsed_seconds"], 5)

        await self.session.start_timer()
        await self._wait_for_timer_sleep()
        self.clock.advance(5)
        await self._flush_tasks()
        after_automatic_tick = await self.session.snapshot()
        self.assertEqual(after_automatic_tick["active_tick_count"], 2)
        self.assertEqual(after_automatic_tick["step_count"], 3)

    async def test_manual_tick_racing_due_automatic_tick_is_not_duplicated(
        self,
    ) -> None:
        await self.session.configure_tick_duration(5)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()

        await self.session._lock.acquire()
        manual_tick = asyncio.create_task(self.session.process(InputSymbol.TICK))
        await self._flush_tasks()
        self.clock.advance(5)
        await self._flush_tasks()
        self.session._lock.release()

        await manual_tick
        await self._flush_tasks()
        snapshot = await self.session.snapshot()
        self.assertEqual(snapshot["step_count"], 2)
        self.assertEqual(snapshot["active_tick_count"], 1)
        self.assertEqual(snapshot["latest_transition"]["input"], "TICK")

    async def test_automatic_timer_stops_after_three_validity_intervals(self) -> None:
        await self.session.configure_tick_duration(5)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()

        for index in range(3):
            self.clock.advance(5)
            await self._flush_tasks()
            if index < 2:
                await self._wait_for_timer_sleep()

        snapshot = await self.session.snapshot()
        self.assertEqual(snapshot["current_state"], State.EXPIRED_W0.value)
        self.assertEqual(snapshot["timer_status"], "stopped")
        self.assertFalse(snapshot["timer_active"])
        self.assertEqual(snapshot["active_tick_count"], 3)
        self.assertEqual(snapshot["elapsed_seconds"], 15)
        self.assertEqual(snapshot["remaining_seconds"], 0)
        self.assertEqual(snapshot["step_count"], 4)

    async def test_delayed_timer_catches_up_two_elapsed_intervals(self) -> None:
        await self.session.configure_tick_duration(60)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()

        self.clock.advance(120)
        await self._flush_tasks()
        snapshot = await self.session.snapshot()

        self.assertEqual(snapshot["current_state"], State.W0_T1.value)
        self.assertEqual(snapshot["active_tick_count"], 2)
        self.assertEqual(snapshot["elapsed_seconds"], 120)
        self.assertEqual(snapshot["remaining_seconds"], 60)
        self.assertEqual(
            [entry["input"] for entry in snapshot["transition_history"]],
            ["REQ_OTP", "TICK", "TICK"],
        )

    async def test_delayed_timer_catches_up_entire_validity_period(self) -> None:
        await self.session.configure_tick_duration(60)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()

        self.clock.advance(180)
        await self._flush_tasks()
        snapshot = await self.session.snapshot()

        self.assertEqual(snapshot["current_state"], State.EXPIRED_W0.value)
        self.assertEqual(snapshot["timer_status"], "stopped")
        self.assertEqual(snapshot["active_tick_count"], 3)
        self.assertEqual(snapshot["elapsed_seconds"], 180)
        self.assertEqual(snapshot["remaining_seconds"], 0)
        self.assertEqual(
            [entry["input"] for entry in snapshot["transition_history"]],
            ["REQ_OTP", "TICK", "TICK", "TICK"],
        )

    async def test_manual_tick_racing_with_overdue_automatic_tick_is_single(
        self,
    ) -> None:
        await self.session.configure_tick_duration(60)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()

        await self.session._lock.acquire()
        manual_tick = asyncio.create_task(self.session.process(InputSymbol.TICK))
        await self._flush_tasks()
        self.clock.advance(65)
        await self._flush_tasks()
        self.session._lock.release()

        await manual_tick
        snapshot = await self.session.snapshot()
        self.assertEqual(snapshot["active_tick_count"], 1)
        self.assertEqual(snapshot["elapsed_seconds"], 65)
        self.assertEqual(snapshot["time_until_next_tick_seconds"], 60)
        self.assertEqual(
            [entry["input"] for entry in snapshot["transition_history"]],
            ["REQ_OTP", "TICK"],
        )

    async def test_automatic_tick_queued_first_coalesces_manual_tick(self) -> None:
        await self.session.configure_tick_duration(60)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()

        await self.session._lock.acquire()
        self.clock.advance(60)
        await self._flush_tasks()
        manual_tick = asyncio.create_task(
            self.session.process_with_snapshot(InputSymbol.TICK)
        )
        await self._flush_tasks()
        self.session._lock.release()

        result, paired_snapshot = await manual_tick
        await self._flush_tasks()
        final_snapshot = await self.session.snapshot()

        self.assertEqual(result.input_symbol, InputSymbol.TICK)
        self.assertEqual(paired_snapshot["step_count"], 2)
        self.assertEqual(
            paired_snapshot["latest_transition"]["input"],
            InputSymbol.TICK.value,
        )
        self.assertEqual(final_snapshot["step_count"], 2)
        self.assertEqual(final_snapshot["active_tick_count"], 1)
        self.assertEqual(
            [entry["input"] for entry in final_snapshot["transition_history"]],
            ["REQ_OTP", "TICK"],
        )

    async def test_manual_tick_coalesces_with_matching_overdue_deadline(self) -> None:
        await self.session.configure_tick_duration(60)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()

        await self.session._lock.acquire()
        self.clock.advance(120)
        await self._flush_tasks()
        manual_tick = asyncio.create_task(
            self.session.process_with_snapshot(InputSymbol.TICK)
        )
        await self._flush_tasks()
        self.session._lock.release()

        result, paired_snapshot = await manual_tick
        await self._flush_tasks()
        final_snapshot = await self.session.snapshot()

        self.assertEqual(result.input_symbol, InputSymbol.TICK)
        self.assertEqual(paired_snapshot["step_count"], 3)
        self.assertEqual(
            paired_snapshot["latest_transition"]["input"],
            InputSymbol.TICK.value,
        )
        self.assertEqual(final_snapshot["step_count"], 3)
        self.assertEqual(final_snapshot["active_tick_count"], 2)
        self.assertEqual(final_snapshot["current_state"], State.W0_T1.value)
        self.assertEqual(
            [entry["input"] for entry in final_snapshot["transition_history"]],
            ["REQ_OTP", "TICK", "TICK"],
        )

    async def test_reset_cancels_timer_and_preserves_selected_duration(self) -> None:
        await self.session.configure_tick_duration(7)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.start_timer()
        await self._wait_for_timer_sleep()

        reset = await self.session.reset()
        self.assertEqual(reset["current_state"], State.IDLE.value)
        self.assertEqual(reset["selected_tick_duration_seconds"], 7)
        self.assertEqual(reset["timer_status"], "not-issued")
        self.assertIsNone(reset["frozen_tick_duration_seconds"])
        self.assertEqual(reset["transition_history"], [])

        self.clock.advance(100)
        await self._flush_tasks()
        after_time_passes = await self.session.snapshot()
        self.assertEqual(after_time_passes["step_count"], 0)
        self.assertEqual(after_time_passes["current_state"], State.IDLE.value)

    async def test_reset_preserves_selection_and_clears_session_timing(self) -> None:
        await self.session.configure_tick_duration(30)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.process(InputSymbol.TICK)

        snapshot = await self.session.reset()

        self.assertEqual(snapshot["current_state"], State.IDLE.value)
        self.assertEqual(snapshot["selected_tick_duration_seconds"], 30)
        self.assertIsNone(snapshot["frozen_tick_duration_seconds"])
        self.assertIsNone(snapshot["total_validity_seconds"])
        self.assertEqual(snapshot["elapsed_seconds"], 0)
        self.assertIsNone(snapshot["remaining_seconds"])
        self.assertFalse(snapshot["timer_active"])
        self.assertEqual(snapshot["timing_status"], "not-issued")
        self.assertEqual(snapshot["active_tick_count"], 0)
        self.assertEqual(snapshot["step_count"], 0)
        self.assertIsNone(snapshot["latest_transition"])
        self.assertEqual(snapshot["transition_history"], [])
        await self.session.configure_tick_duration(45)
        self.assertEqual(
            (await self.session.snapshot())["selected_tick_duration_seconds"],
            45,
        )

    async def test_two_manual_sessions_are_independent(self) -> None:
        other = ManualSession()
        await self.session.configure_tick_duration(30)
        await self.session.process(InputSymbol.REQ_OTP)
        await self.session.process(InputSymbol.TICK)

        first_snapshot, second_snapshot = await asyncio.gather(
            self.session.snapshot(),
            other.snapshot(),
        )

        self.assertEqual(first_snapshot["current_state"], State.W0_T2.value)
        self.assertEqual(first_snapshot["elapsed_seconds"], 30)
        self.assertEqual(first_snapshot["step_count"], 2)
        self.assertEqual(second_snapshot["current_state"], State.IDLE.value)
        self.assertEqual(second_snapshot["selected_tick_duration_seconds"], 60)
        self.assertEqual(second_snapshot["elapsed_seconds"], 0)
        self.assertEqual(second_snapshot["step_count"], 0)
        self.assertEqual(second_snapshot["transition_history"], [])

    async def test_snapshot_history_mutations_do_not_change_internal_history(
        self,
    ) -> None:
        await self.session.process(InputSymbol.REQ_OTP)
        returned = await self.session.snapshot()
        expected = await self.session.snapshot()

        returned["latest_transition"]["input"] = "OTP_BAD"
        returned["transition_history"][0]["output"] = "DENY"
        returned["transition_history"].append({"step": 99})

        self.assertEqual(await self.session.snapshot(), expected)

    async def test_machine_is_not_exposed_as_public_attribute(self) -> None:
        self.assertFalse(hasattr(self.session, "machine"))
        snapshot = await self.session.snapshot()
        self.assertEqual(snapshot["current_state"], State.IDLE.value)

    async def test_history_records_actual_results_in_transition_order(self) -> None:
        inputs = (
            InputSymbol.REQ_OTP,
            InputSymbol.OTP_BAD,
            InputSymbol.RESEND,
        )
        expected_machine = MealyMachine()
        expected_results = [
            expected_machine.process(input_symbol)
            for input_symbol in inputs
        ]
        actual_results = [
            await self.session.process(input_symbol)
            for input_symbol in inputs
        ]
        snapshot = await self.session.snapshot()

        self.assertEqual(actual_results, expected_results)
        self.assertEqual(
            snapshot["transition_history"],
            [
                {
                    "previous_state": result.current_state.value,
                    "input": result.input_symbol.value,
                    "output": result.output.value,
                    "next_state": result.next_state.value,
                    "step": step,
                }
                for step, result in enumerate(expected_results, start=1)
            ],
        )
        self.assertEqual(
            snapshot["latest_transition"],
            snapshot["transition_history"][-1],
        )

    async def test_concurrent_inputs_are_serialized_in_history(self) -> None:
        results = await asyncio.gather(
            self.session.process(InputSymbol.REQ_OTP),
            self.session.process(InputSymbol.OTP_BAD),
        )
        snapshot = await self.session.snapshot()
        history = snapshot["transition_history"]

        self.assertEqual(len(results), 2)
        self.assertEqual(snapshot["step_count"], 2)
        self.assertEqual([row["step"] for row in history], [1, 2])
        self.assertEqual(history[0]["previous_state"], State.IDLE.value)
        self.assertEqual(
            history[1]["previous_state"],
            history[0]["next_state"],
        )
        replay = MealyMachine()
        for row in history:
            result = replay.process(InputSymbol(row["input"]))
            self.assertEqual(row["previous_state"], result.current_state.value)
            self.assertEqual(row["output"], result.output.value)
            self.assertEqual(row["next_state"], result.next_state.value)


if __name__ == "__main__":
    unittest.main()
