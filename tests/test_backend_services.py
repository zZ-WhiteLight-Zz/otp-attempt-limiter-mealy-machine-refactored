import asyncio
import unittest
from unittest.mock import patch
from src.application.session_manager import SessionConflict, SessionManager
from src.machine.alphabets import InputSymbol, OutputSymbol
from src.machine.states import State
from src.services.otp_service import OtpService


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


class TestOtpService(unittest.TestCase):
    def test_issue_generates_six_digit_code_and_matches_it(self):
        service = OtpService()
        code = service.issue()

        self.assertRegex(code, r"^\d{6}$")
        self.assertTrue(service.matches(code))
        self.assertFalse(service.matches("000000" if code != "000000" else "000001"))

    def test_replacement_invalidates_previous_code_and_is_distinct(self):
        service = OtpService()
        previous = service.issue()
        replacement = service.issue()

        self.assertNotEqual(previous, replacement)
        self.assertFalse(service.matches(previous))
        self.assertTrue(service.matches(replacement))

    def test_issue_uses_secure_six_digit_format_including_leading_zeroes(self):
        service = OtpService()
        with patch(
            "src.services.otp_service.secrets.randbelow",
            side_effect=[42, 43],
        ):
            self.assertEqual(service.issue(), "000042")
            self.assertEqual(service.issue(), "000043")

    def test_successful_code_can_be_consumed_once(self):
        service = OtpService()
        code = service.issue()

        self.assertTrue(service.matches(code))
        service.invalidate()
        self.assertFalse(service.matches(code))

    def test_non_ascii_or_malformed_input_is_rejected(self):
        service = OtpService()
        service.issue()

        self.assertFalse(service.matches("１２３４５６"))
        self.assertFalse(service.matches("12345"))


class TestSessionFlows(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = FakeClock()
        self.manager = SessionManager(clock=self.clock, sleep=self.clock.sleep)

    async def asyncTearDown(self):
        await self.manager.shutdown()

    async def _issue(self) -> str:
        await self.manager.request_otp()
        return self.manager.current_session.otp_service.current_code

    async def test_elapsed_time_is_none_before_otp_issuance(self):
        status = await self.manager.user_status()

        self.assertIsNone(status["time_elapsed_seconds"])

    async def test_elapsed_time_starts_at_zero_and_tracks_active_timer(self):
        await self._issue()
        self.assertEqual(
            (await self.manager.user_status())["time_elapsed_seconds"],
            0,
        )

        self.clock.advance(37.8)

        self.assertEqual(
            (await self.manager.user_status())["time_elapsed_seconds"],
            37,
        )

    async def test_elapsed_time_freezes_after_successful_verification(self):
        code = await self._issue()
        self.clock.advance(42.8)

        status, result = await self.manager.verify(code)

        self.assertEqual(result.output, OutputSymbol.GRANT_ACC)
        self.assertEqual(status["time_elapsed_seconds"], 42)
        self.clock.advance(60)
        self.manager.timer_service.stop()
        self.assertEqual(
            (await self.manager.user_status())["time_elapsed_seconds"],
            42,
        )

    async def test_elapsed_time_freezes_after_lockout(self):
        code = await self._issue()
        incorrect = "000000" if code != "000000" else "000001"
        await self.manager.verify(incorrect)
        await self.manager.verify(incorrect)
        self.clock.advance(31.8)

        status, result = await self.manager.verify(incorrect)

        self.assertEqual(result.output, OutputSymbol.LOCK_ACC)
        self.assertEqual(status["time_elapsed_seconds"], 31)
        self.clock.advance(60)
        self.manager.timer_service.stop()
        self.assertEqual(
            (await self.manager.user_status())["time_elapsed_seconds"],
            31,
        )

    async def test_successful_verification_invalidates_code_and_is_one_time(self):
        code = await self._issue()

        status, result = await self.manager.verify(code)

        self.assertEqual(result.output, OutputSymbol.GRANT_ACC)
        self.assertEqual(status["current_state"], State.VERIFIED.value)
        self.assertTrue(status["authenticated"])
        self.assertIsNone(self.manager.current_session.otp_service.current_code)
        self.assertFalse(self.manager.timer_service.snapshot().active)
        with self.assertRaises(SessionConflict):
            await self.manager.verify(code)

    async def test_incorrect_second_attempt_warns_and_third_locks(self):
        await self._issue()
        code = self.manager.current_session.otp_service.current_code
        incorrect = "000000" if code != "000000" else "000001"

        _, first = await self.manager.verify(incorrect)
        _, second = await self.manager.verify(incorrect)
        status, third = await self.manager.verify(incorrect)

        self.assertEqual(first.output, OutputSymbol.DENY)
        self.assertEqual(second.output, OutputSymbol.LOCK_WARN)
        self.assertEqual(third.output, OutputSymbol.LOCK_ACC)
        self.assertEqual(status["current_state"], State.LOCKED.value)
        self.assertTrue(status["locked"])
        self.assertIsNone(self.manager.current_session.otp_service.current_code)
        self.assertFalse(self.manager.timer_service.snapshot().active)
        actions = [
            entry["action"]
            for entry in self.manager.current_session.output_actions
        ]
        self.assertIn("Warning: one incorrect attempt remains", actions)
        self.assertIn("Demo account locked; notification simulated", actions)

    async def test_resend_preserves_w1_and_w2_and_invalidates_old_code(self):
        original_code = await self._issue()
        incorrect = "000000" if original_code != "000000" else "000001"
        await self.manager.verify(incorrect)
        _, resend_w1 = await self.manager.resend()
        new_w1_code = self.manager.current_session.otp_service.current_code

        self.assertEqual(resend_w1.next_state, State.W1_T3)
        self.assertNotEqual(original_code, new_w1_code)
        self.assertFalse(
            self.manager.current_session.otp_service.matches(original_code)
        )

        await self.manager.reset()
        code = await self._issue()
        incorrect = "000000" if code != "000000" else "000001"
        await self.manager.verify(incorrect)
        await self.manager.verify(incorrect)
        _, resend_w2 = await self.manager.resend()
        self.assertEqual(resend_w2.next_state, State.W2_T3)

    async def test_old_otp_after_resend_is_counted_as_incorrect(self):
        old_code = await self._issue()
        await self.manager.resend()

        status, result = await self.manager.verify(old_code)

        self.assertEqual(result.output, OutputSymbol.DENY)
        self.assertEqual(status["current_state"], State.W1_T3.value)
        self.assertEqual(status["otp_status"], "active")
        self.assertNotEqual(
            old_code,
            self.manager.current_session.otp_service.current_code,
        )

    async def test_expired_states_ignore_matching_and_nonmatching_codes(self):
        for failures, expired_state in (
            (0, State.EXPIRED_W0),
            (1, State.EXPIRED_W1),
            (2, State.EXPIRED_W2),
        ):
            with self.subTest(failures=failures):
                manager = SessionManager(
                    clock=self.clock,
                    sleep=self.clock.sleep,
                )
                try:
                    await manager.request_otp()
                    code = manager.current_session.otp_service.current_code
                    incorrect = "000000" if code != "000000" else "000001"
                    for _ in range(failures):
                        await manager.verify(incorrect)

                    self.clock.advance(180)
                    await manager.catch_up()
                    self.assertEqual(
                        manager.current_session.machine.current_state,
                        expired_state,
                    )

                    _, matching = await manager.verify(code)
                    _, nonmatching = await manager.verify(incorrect)
                    self.assertEqual(matching.input_symbol, InputSymbol.OTP_OK)
                    self.assertEqual(matching.output, OutputSymbol.NA)
                    self.assertEqual(nonmatching.input_symbol, InputSymbol.OTP_BAD)
                    self.assertEqual(nonmatching.output, OutputSymbol.NA)
                    self.assertEqual(
                        nonmatching.next_state,
                        expired_state,
                    )
                finally:
                    await manager.shutdown()

    async def test_resend_after_expiration_replaces_code_and_preserves_w1(self):
        await self._issue()
        code = self.manager.current_session.otp_service.current_code
        incorrect = "000000" if code != "000000" else "000001"
        await self.manager.verify(incorrect)
        self.clock.advance(180)
        await self.manager.catch_up()
        expired_status = await self.manager.user_status()
        self.assertEqual(expired_status["time_elapsed_seconds"], 180)
        self.assertEqual(expired_status["time_remaining_seconds"], 0)

        old_code = self.manager.current_session.otp_service.current_code
        _, result = await self.manager.resend()
        new_code = self.manager.current_session.otp_service.current_code

        self.assertEqual(result.next_state, State.W1_T3)
        self.assertEqual(
            (await self.manager.user_status())["time_elapsed_seconds"],
            0,
        )
        self.assertNotEqual(old_code, new_code)
        self.assertFalse(self.manager.current_session.otp_service.matches(old_code))
        self.assertTrue(self.manager.timer_service.snapshot().active)

    async def test_request_after_expiration_restarts_elapsed_time(self):
        await self._issue()
        self.clock.advance(180)
        await self.manager.catch_up()

        status, result = await self.manager.request_otp()

        self.assertEqual(result.output, OutputSymbol.SEND_SMS)
        self.assertEqual(status["time_elapsed_seconds"], 0)


class TestTimerCatchUp(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = FakeClock()
        self.manager = SessionManager(clock=self.clock, sleep=self.clock.sleep)
        await self.manager.request_otp()

    async def asyncTearDown(self):
        await self.manager.shutdown()

    async def test_timer_advances_at_absolute_deadlines(self):
        self.clock.advance(60)
        await self.manager.catch_up()
        self.assertEqual(
            self.manager.current_session.machine.current_state,
            State.W0_T2,
        )
        self.assertEqual(self.manager.timer_service.snapshot().tick_count, 1)

        self.clock.advance(60)
        await self.manager.catch_up()
        self.assertEqual(
            self.manager.current_session.machine.current_state,
            State.W0_T1,
        )

        self.clock.advance(60)
        await self.manager.catch_up()
        self.assertEqual(
            self.manager.current_session.machine.current_state,
            State.EXPIRED_W0,
        )

    async def test_delayed_callback_catches_up_all_three_ticks(self):
        session_id = self.manager.current_session.identity
        generation = self.manager.timer_service.generation
        await asyncio.sleep(0)
        self.clock.advance(185)

        for _ in range(5):
            await asyncio.sleep(0)

        self.assertEqual(session_id, self.manager.current_session.identity)
        self.assertEqual(
            self.manager.current_session.machine.current_state,
            State.EXPIRED_W0,
        )
        self.assertEqual(self.manager.timer_service.snapshot().tick_count, 3)
        self.assertFalse(self.manager.timer_service.snapshot().active)
        self.assertEqual(
            (await self.manager.user_status())["time_elapsed_seconds"],
            180,
        )
        self.assertEqual(
            (await self.manager.user_status())["time_remaining_seconds"],
            0,
        )

    async def test_resend_invalidates_stale_timer_generation(self):
        session_id = self.manager.current_session.identity
        old_generation = self.manager.timer_service.generation
        self.clock.advance(30)
        await self.manager.resend()
        new_generation = self.manager.timer_service.generation

        await self.manager._timer_wakeup(session_id, old_generation)

        self.assertNotEqual(old_generation, new_generation)
        self.assertEqual(
            self.manager.current_session.machine.current_state,
            State.W0_T3,
        )
        self.assertEqual(self.manager.timer_service.snapshot().tick_count, 0)
        self.clock.advance(60)
        await self.manager.catch_up()
        self.assertEqual(
            self.manager.current_session.machine.current_state,
            State.W0_T2,
        )

    async def test_request_after_deadline_catches_up_before_request_event(self):
        self.clock.advance(60)

        status, result = await self.manager.request_otp()

        self.assertEqual(result.input_symbol, InputSymbol.REQ_OTP)
        self.assertEqual(result.output, OutputSymbol.NA)
        self.assertEqual(status["current_state"], State.W0_T2.value)
        self.assertEqual(status["tick_count"], 1)

    async def test_reset_invalidates_pending_timer_and_replaces_session(self):
        old_session = self.manager.current_session
        old_generation = self.manager.timer_service.generation
        self.clock.advance(60)

        monitor = await self.manager.reset()
        await self.manager._timer_wakeup(old_session.identity, old_generation)

        self.assertNotEqual(self.manager.current_session.identity, old_session.identity)
        self.assertEqual(monitor["current_state"], State.IDLE.value)
        self.assertEqual(
            self.manager.current_session.machine.current_state,
            State.IDLE,
        )
        self.assertEqual(self.manager.timer_service.snapshot().tick_count, 0)
        self.assertFalse(self.manager.timer_service.snapshot().active)
        self.assertIsNone(monitor["time_elapsed_seconds"])
        self.assertIsNone(self.manager.timer_service.snapshot().elapsed_seconds)

    async def test_exact_expiration_precedes_matching_verification(self):
        code = self.manager.current_session.otp_service.current_code
        self.clock.advance(180)

        status, result = await self.manager.verify(code)

        self.assertEqual(result.input_symbol, InputSymbol.OTP_OK)
        self.assertEqual(result.output, OutputSymbol.NA)
        self.assertEqual(status["current_state"], State.EXPIRED_W0.value)
        self.assertFalse(status["authenticated"])

    async def test_expiration_crossed_during_comparison_is_caught_up(self):
        code = self.manager.current_session.otp_service.current_code
        otp_service = self.manager.current_session.otp_service
        original_matches = otp_service.matches

        def matches_then_advance(submitted_code: str) -> bool:
            result = original_matches(submitted_code)
            self.clock.advance(180)
            return result

        with patch.object(otp_service, "matches", matches_then_advance):
            status, result = await self.manager.verify(code)

        self.assertEqual(result.input_symbol, InputSymbol.OTP_OK)
        self.assertEqual(result.output, OutputSymbol.NA)
        self.assertEqual(status["current_state"], State.EXPIRED_W0.value)

    async def test_simultaneous_verification_and_tick_are_serialized(self):
        session_id = self.manager.current_session.identity
        generation = self.manager.timer_service.generation
        code = self.manager.current_session.otp_service.current_code
        self.clock.advance(60)

        await asyncio.gather(
            self.manager.verify(code),
            self.manager._timer_wakeup(session_id, generation),
        )

        self.assertEqual(
            self.manager.current_session.machine.current_state,
            State.VERIFIED,
        )
        inputs = [
            entry["input"]
            for entry in self.manager.current_session.event_log
        ]
        self.assertEqual(inputs.count(InputSymbol.TICK.value), 1)
        self.assertEqual(inputs.count(InputSymbol.OTP_OK.value), 1)


if __name__ == "__main__":
    unittest.main()
