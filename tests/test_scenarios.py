
import unittest

from src.machine.mealy_machine import MealyMachine
from src.machine.states import State
from src.machine.alphabets import InputSymbol, OutputSymbol


class TestValidationScenarios(unittest.TestCase):
    """Validate the eleven scenarios from the original proposal."""

    def assert_scenario(
        self,
        inputs,
        expected_state_trace,
        expected_outputs,
    ):
        """
        Run an input sequence and compare its complete state and output traces.

        expected_state_trace includes the initial state followed by
        every resulting state.
        """

        machine = MealyMachine()
        results = []

        for symbol in inputs:
            results.append(machine.process(symbol))

        actual_state_trace = (
            [results[0].current_state]
            + [result.next_state for result in results]
        )

        actual_outputs = [
            result.output for result in results
        ]

        self.assertEqual(
            actual_state_trace,
            expected_state_trace,
            "The resulting state sequence does not match."
        )

        self.assertEqual(
            actual_outputs,
            expected_outputs,
            "The output sequence does not match."
        )

        self.assertEqual(
            machine.current_state,
            expected_state_trace[-1]
        )

    def test_A_successful_otp_verification(self):
        """A: Request OTP, then verify successfully."""

        self.assert_scenario(
            inputs=[
                InputSymbol.REQ_OTP,
                InputSymbol.OTP_OK,
            ],
            expected_state_trace=[
                State.IDLE,
                State.W0_T3,
                State.VERIFIED,
            ],
            expected_outputs=[
                OutputSymbol.SEND_SMS,
                OutputSymbol.GRANT_ACC,
            ],
        )

    def test_B_one_failure_then_success(self):
        """B: One incorrect OTP followed by a correct OTP."""

        self.assert_scenario(
            inputs=[
                InputSymbol.REQ_OTP,
                InputSymbol.OTP_BAD,
                InputSymbol.OTP_OK,
            ],
            expected_state_trace=[
                State.IDLE,
                State.W0_T3,
                State.W1_T3,
                State.VERIFIED,
            ],
            expected_outputs=[
                OutputSymbol.SEND_SMS,
                OutputSymbol.DENY,
                OutputSymbol.GRANT_ACC,
            ],
        )

    def test_C_two_failed_attempts(self):
        """C: Two incorrect OTP submissions reach W2."""

        self.assert_scenario(
            inputs=[
                InputSymbol.REQ_OTP,
                InputSymbol.OTP_BAD,
                InputSymbol.OTP_BAD,
            ],
            expected_state_trace=[
                State.IDLE,
                State.W0_T3,
                State.W1_T3,
                State.W2_T3,
            ],
            expected_outputs=[
                OutputSymbol.SEND_SMS,
                OutputSymbol.DENY,
                OutputSymbol.LOCK_WARN,
            ],
        )

    def test_D_three_failures_lock_account(self):
        """D: A third incorrect OTP locks the account."""

        self.assert_scenario(
            inputs=[
                InputSymbol.REQ_OTP,
                InputSymbol.OTP_BAD,
                InputSymbol.OTP_BAD,
                InputSymbol.OTP_BAD,
            ],
            expected_state_trace=[
                State.IDLE,
                State.W0_T3,
                State.W1_T3,
                State.W2_T3,
                State.LOCKED,
            ],
            expected_outputs=[
                OutputSymbol.SEND_SMS,
                OutputSymbol.DENY,
                OutputSymbol.LOCK_WARN,
                OutputSymbol.LOCK_ACC,
            ],
        )

    def test_E_resend_preserves_one_failure(self):
        """E: Resending after one failure preserves W1."""

        self.assert_scenario(
            inputs=[
                InputSymbol.REQ_OTP,
                InputSymbol.OTP_BAD,
                InputSymbol.RESEND,
            ],
            expected_state_trace=[
                State.IDLE,
                State.W0_T3,
                State.W1_T3,
                State.W1_T3,
            ],
            expected_outputs=[
                OutputSymbol.SEND_SMS,
                OutputSymbol.DENY,
                OutputSymbol.SEND_SMS,
            ],
        )

    def test_F_resend_preserves_two_failures(self):
        """F: Resending after two failures preserves W2."""

        self.assert_scenario(
            inputs=[
                InputSymbol.REQ_OTP,
                InputSymbol.OTP_BAD,
                InputSymbol.OTP_BAD,
                InputSymbol.RESEND,
            ],
            expected_state_trace=[
                State.IDLE,
                State.W0_T3,
                State.W1_T3,
                State.W2_T3,
                State.W2_T3,
            ],
            expected_outputs=[
                OutputSymbol.SEND_SMS,
                OutputSymbol.DENY,
                OutputSymbol.LOCK_WARN,
                OutputSymbol.SEND_SMS,
            ],
        )

    def test_G_expiration_with_zero_failures(self):
        """G: Three timer ticks expire an OTP at W0."""

        self.assert_scenario(
            inputs=[
                InputSymbol.REQ_OTP,
                InputSymbol.TICK,
                InputSymbol.TICK,
                InputSymbol.TICK,
            ],
            expected_state_trace=[
                State.IDLE,
                State.W0_T3,
                State.W0_T2,
                State.W0_T1,
                State.EXPIRED_W0,
            ],
            expected_outputs=[
                OutputSymbol.SEND_SMS,
                OutputSymbol.NA,
                OutputSymbol.NA,
                OutputSymbol.NA,
            ],
        )

    def test_H_expiration_after_one_failure(self):
        """H: Three timer ticks expire an OTP at W1."""

        self.assert_scenario(
            inputs=[
                InputSymbol.REQ_OTP,
                InputSymbol.OTP_BAD,
                InputSymbol.TICK,
                InputSymbol.TICK,
                InputSymbol.TICK,
            ],
            expected_state_trace=[
                State.IDLE,
                State.W0_T3,
                State.W1_T3,
                State.W1_T2,
                State.W1_T1,
                State.EXPIRED_W1,
            ],
            expected_outputs=[
                OutputSymbol.SEND_SMS,
                OutputSymbol.DENY,
                OutputSymbol.NA,
                OutputSymbol.NA,
                OutputSymbol.NA,
            ],
        )

    def test_I_new_otp_after_expiration_preserves_history(self):
        """I: Requesting another OTP after expiration preserves W1."""

        self.assert_scenario(
            inputs=[
                InputSymbol.REQ_OTP,
                InputSymbol.OTP_BAD,
                InputSymbol.TICK,
                InputSymbol.TICK,
                InputSymbol.TICK,
                InputSymbol.REQ_OTP,
            ],
            expected_state_trace=[
                State.IDLE,
                State.W0_T3,
                State.W1_T3,
                State.W1_T2,
                State.W1_T1,
                State.EXPIRED_W1,
                State.W1_T3,
            ],
            expected_outputs=[
                OutputSymbol.SEND_SMS,
                OutputSymbol.DENY,
                OutputSymbol.NA,
                OutputSymbol.NA,
                OutputSymbol.NA,
                OutputSymbol.SEND_SMS,
            ],
        )

    def test_J_expiration_resend_then_lockout(self):
        """J: W2 survives expiration and resend, then locks on another failure."""

        self.assert_scenario(
            inputs=[
                InputSymbol.REQ_OTP,
                InputSymbol.OTP_BAD,
                InputSymbol.OTP_BAD,
                InputSymbol.TICK,
                InputSymbol.TICK,
                InputSymbol.TICK,
                InputSymbol.RESEND,
                InputSymbol.OTP_BAD,
            ],
            expected_state_trace=[
                State.IDLE,
                State.W0_T3,
                State.W1_T3,
                State.W2_T3,
                State.W2_T2,
                State.W2_T1,
                State.EXPIRED_W2,
                State.W2_T3,
                State.LOCKED,
            ],
            expected_outputs=[
                OutputSymbol.SEND_SMS,
                OutputSymbol.DENY,
                OutputSymbol.LOCK_WARN,
                OutputSymbol.NA,
                OutputSymbol.NA,
                OutputSymbol.NA,
                OutputSymbol.SEND_SMS,
                OutputSymbol.LOCK_ACC,
            ],
        )

    def test_K_verified_and_locked_are_absorbing(self):
        """K: All five inputs self-loop with NA in both absorbing states."""

        terminal_sequences = [
            (
                [
                    InputSymbol.REQ_OTP,
                    InputSymbol.OTP_OK,
                ],
                State.VERIFIED,
            ),
            (
                [
                    InputSymbol.REQ_OTP,
                    InputSymbol.OTP_BAD,
                    InputSymbol.OTP_BAD,
                    InputSymbol.OTP_BAD,
                ],
                State.LOCKED,
            ),
        ]

        for setup_inputs, terminal_state in terminal_sequences:
            with self.subTest(state=terminal_state):
                machine = MealyMachine()

                # Reach the terminal state through valid machine inputs.
                for symbol in setup_inputs:
                    machine.process(symbol)

                self.assertEqual(
                    machine.current_state,
                    terminal_state
                )

                # Test every input while in the terminal state.
                for symbol in InputSymbol:
                    with self.subTest(input=symbol):
                        result = machine.process(symbol)

                        self.assertEqual(
                            result.current_state,
                            terminal_state
                        )

                        self.assertEqual(
                            result.output,
                            OutputSymbol.NA
                        )

                        self.assertEqual(
                            result.next_state,
                            terminal_state
                        )


if __name__ == "__main__":
    unittest.main()
