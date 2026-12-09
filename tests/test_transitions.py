
import unittest

from src.machine.states import State
from src.machine.alphabets import InputSymbol
from src.machine.transitions import TRANSITIONS, get_next_state


class TestTransitionFunction(unittest.TestCase):

    def test_initial_otp_request(self):
        """An initial OTP request must activate W0_T3."""

        result = get_next_state(
            State.IDLE,
            InputSymbol.REQ_OTP
        )

        self.assertEqual(result, State.W0_T3)

    def test_other_inputs_in_idle(self):
        """Inputs other than REQ_OTP must leave IDLE unchanged."""

        inputs = [
            InputSymbol.OTP_OK,
            InputSymbol.OTP_BAD,
            InputSymbol.RESEND,
            InputSymbol.TICK,
        ]

        for symbol in inputs:
            with self.subTest(input=symbol):
                self.assertEqual(
                    get_next_state(State.IDLE, symbol),
                    State.IDLE
                )

    def test_failed_attempt_progression(self):
        """Incorrect OTPs must advance W0 to W1 and W1 to W2."""

        cases = {
            State.W0_T3: State.W1_T3,
            State.W0_T2: State.W1_T2,
            State.W0_T1: State.W1_T1,

            State.W1_T3: State.W2_T3,
            State.W1_T2: State.W2_T2,
            State.W1_T1: State.W2_T1,
        }

        for current_state, expected_state in cases.items():
            with self.subTest(state=current_state):
                self.assertEqual(
                    get_next_state(current_state, InputSymbol.OTP_BAD),
                    expected_state
                )

    def test_third_failed_attempt_locks_account(self):
        """An incorrect OTP from any W2 state must enter LOCKED."""

        w2_states = [
            State.W2_T3,
            State.W2_T2,
            State.W2_T1,
        ]

        for current_state in w2_states:
            with self.subTest(state=current_state):
                self.assertEqual(
                    get_next_state(current_state, InputSymbol.OTP_BAD),
                    State.LOCKED
                )

    def test_otp_ok_verifies_from_every_active_state(self):
        """A correct OTP must verify from every active state."""

        active_states = [
            State.W0_T3, State.W0_T2, State.W0_T1,
            State.W1_T3, State.W1_T2, State.W1_T1,
            State.W2_T3, State.W2_T2, State.W2_T1,
        ]

        for current_state in active_states:
            with self.subTest(state=current_state):
                self.assertEqual(
                    get_next_state(current_state, InputSymbol.OTP_OK),
                    State.VERIFIED
                )

    def test_resend_preserves_failed_attempt_level(self):
        """Resending resets T to T3 without changing W."""

        cases = {
            State.W0_T3: State.W0_T3,
            State.W0_T2: State.W0_T3,
            State.W0_T1: State.W0_T3,

            State.W1_T3: State.W1_T3,
            State.W1_T2: State.W1_T3,
            State.W1_T1: State.W1_T3,

            State.W2_T3: State.W2_T3,
            State.W2_T2: State.W2_T3,
            State.W2_T1: State.W2_T3,
        }

        for current_state, expected_state in cases.items():
            with self.subTest(state=current_state):
                self.assertEqual(
                    get_next_state(current_state, InputSymbol.RESEND),
                    expected_state
                )

    def test_timer_progression(self):
        """TICK must advance T3 to T2, T2 to T1, and T1 to expiration."""

        cases = {
            State.W0_T3: State.W0_T2,
            State.W0_T2: State.W0_T1,
            State.W0_T1: State.EXPIRED_W0,

            State.W1_T3: State.W1_T2,
            State.W1_T2: State.W1_T1,
            State.W1_T1: State.EXPIRED_W1,

            State.W2_T3: State.W2_T2,
            State.W2_T2: State.W2_T1,
            State.W2_T1: State.EXPIRED_W2,
        }

        for current_state, expected_state in cases.items():
            with self.subTest(state=current_state):
                self.assertEqual(
                    get_next_state(current_state, InputSymbol.TICK),
                    expected_state
                )

    def test_expired_states_preserve_failed_attempt_level(self):
        """Requesting or resending an OTP must preserve W after expiration."""

        cases = {
            State.EXPIRED_W0: State.W0_T3,
            State.EXPIRED_W1: State.W1_T3,
            State.EXPIRED_W2: State.W2_T3,
        }

        for expired_state, expected_state in cases.items():
            with self.subTest(state=expired_state):

                self.assertEqual(
                    get_next_state(expired_state, InputSymbol.REQ_OTP),
                    expected_state
                )

                self.assertEqual(
                    get_next_state(expired_state, InputSymbol.RESEND),
                    expected_state
                )

                # Expired OTPs cannot be verified or counted as new failures.
                for symbol in [
                    InputSymbol.OTP_OK,
                    InputSymbol.OTP_BAD,
                    InputSymbol.TICK,
                ]:
                    self.assertEqual(
                        get_next_state(expired_state, symbol),
                        expired_state
                    )

    def test_req_otp_is_ignored_in_active_states(self):
        """REQ_OTP must not replace an OTP that is still active."""

        active_states = [
            State.W0_T3, State.W0_T2, State.W0_T1,
            State.W1_T3, State.W1_T2, State.W1_T1,
            State.W2_T3, State.W2_T2, State.W2_T1,
        ]

        for current_state in active_states:
            with self.subTest(state=current_state):
                self.assertEqual(
                    get_next_state(current_state, InputSymbol.REQ_OTP),
                    current_state
                )

    def test_verified_and_locked_are_absorbing(self):
        """VERIFIED and LOCKED must self-loop for every input."""

        absorbing_states = [
            State.VERIFIED,
            State.LOCKED,
        ]

        for current_state in absorbing_states:
            for symbol in InputSymbol:
                with self.subTest(state=current_state, input=symbol):
                    self.assertEqual(
                        get_next_state(current_state, symbol),
                        current_state
                    )

    def test_transition_table_completeness(self):
        """Every state must have exactly one transition per input."""

        self.assertEqual(set(TRANSITIONS), set(State))

        for current_state in State:
            with self.subTest(state=current_state):
                self.assertEqual(
                    set(TRANSITIONS[current_state]),
                    set(InputSymbol)
                )


if __name__ == "__main__":
    unittest.main()
