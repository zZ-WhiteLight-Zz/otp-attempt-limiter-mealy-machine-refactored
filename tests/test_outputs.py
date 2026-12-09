
import unittest

from src.machine.states import State
from src.machine.alphabets import InputSymbol, OutputSymbol
from src.machine.outputs import OUTPUTS, get_output


class TestOutputFunction(unittest.TestCase):

    def test_initial_state_outputs(self):
        """IDLE sends an OTP only when REQ_OTP is received."""

        self.assertEqual(
            get_output(State.IDLE, InputSymbol.REQ_OTP),
            OutputSymbol.SEND_SMS
        )

        for symbol in [
            InputSymbol.OTP_OK,
            InputSymbol.OTP_BAD,
            InputSymbol.RESEND,
            InputSymbol.TICK,
        ]:
            with self.subTest(input=symbol):
                self.assertEqual(
                    get_output(State.IDLE, symbol),
                    OutputSymbol.NA
                )

    def test_w0_outputs(self):
        """W0 states deny incorrect attempts without a lock warning."""

        states = [State.W0_T3, State.W0_T2, State.W0_T1]

        for state in states:
            with self.subTest(state=state):
                self.assertEqual(
                    get_output(state, InputSymbol.REQ_OTP),
                    OutputSymbol.NA
                )
                self.assertEqual(
                    get_output(state, InputSymbol.OTP_OK),
                    OutputSymbol.GRANT_ACC
                )
                self.assertEqual(
                    get_output(state, InputSymbol.OTP_BAD),
                    OutputSymbol.DENY
                )
                self.assertEqual(
                    get_output(state, InputSymbol.RESEND),
                    OutputSymbol.SEND_SMS
                )
                self.assertEqual(
                    get_output(state, InputSymbol.TICK),
                    OutputSymbol.NA
                )

    def test_w1_outputs(self):
        """W1 states issue a warning after an incorrect OTP."""

        states = [State.W1_T3, State.W1_T2, State.W1_T1]

        for state in states:
            with self.subTest(state=state):
                self.assertEqual(
                    get_output(state, InputSymbol.REQ_OTP),
                    OutputSymbol.NA
                )
                self.assertEqual(
                    get_output(state, InputSymbol.OTP_OK),
                    OutputSymbol.GRANT_ACC
                )
                self.assertEqual(
                    get_output(state, InputSymbol.OTP_BAD),
                    OutputSymbol.LOCK_WARN
                )
                self.assertEqual(
                    get_output(state, InputSymbol.RESEND),
                    OutputSymbol.SEND_SMS
                )
                self.assertEqual(
                    get_output(state, InputSymbol.TICK),
                    OutputSymbol.NA
                )

    def test_w2_outputs(self):
        """W2 states lock the account after another incorrect OTP."""

        states = [State.W2_T3, State.W2_T2, State.W2_T1]

        for state in states:
            with self.subTest(state=state):
                self.assertEqual(
                    get_output(state, InputSymbol.REQ_OTP),
                    OutputSymbol.NA
                )
                self.assertEqual(
                    get_output(state, InputSymbol.OTP_OK),
                    OutputSymbol.GRANT_ACC
                )
                self.assertEqual(
                    get_output(state, InputSymbol.OTP_BAD),
                    OutputSymbol.LOCK_ACC
                )
                self.assertEqual(
                    get_output(state, InputSymbol.RESEND),
                    OutputSymbol.SEND_SMS
                )
                self.assertEqual(
                    get_output(state, InputSymbol.TICK),
                    OutputSymbol.NA
                )

    def test_expired_state_outputs(self):
        """Expired states issue a replacement OTP on request or resend."""

        expired_states = [
            State.EXPIRED_W0,
            State.EXPIRED_W1,
            State.EXPIRED_W2,
        ]

        for state in expired_states:
            with self.subTest(state=state):
                self.assertEqual(
                    get_output(state, InputSymbol.REQ_OTP),
                    OutputSymbol.SEND_SMS
                )
                self.assertEqual(
                    get_output(state, InputSymbol.RESEND),
                    OutputSymbol.SEND_SMS
                )

                for symbol in [
                    InputSymbol.OTP_OK,
                    InputSymbol.OTP_BAD,
                    InputSymbol.TICK,
                ]:
                    self.assertEqual(
                        get_output(state, symbol),
                        OutputSymbol.NA
                    )

    def test_locked_outputs(self):
        """Every input in LOCKED produces NA."""

        for symbol in InputSymbol:
            with self.subTest(input=symbol):
                self.assertEqual(
                    get_output(State.LOCKED, symbol),
                    OutputSymbol.NA
                )

    def test_verified_outputs(self):
        """Every input in VERIFIED produces NA."""

        for symbol in InputSymbol:
            with self.subTest(input=symbol):
                self.assertEqual(
                    get_output(State.VERIFIED, symbol),
                    OutputSymbol.NA
                )

    def test_output_table_completeness(self):
        """Every state must have one valid output for every input."""

        self.assertEqual(set(OUTPUTS), set(State))

        for state in State:
            with self.subTest(state=state):
                self.assertEqual(
                    set(OUTPUTS[state]),
                    set(InputSymbol)
                )

                for symbol in InputSymbol:
                    self.assertIsInstance(
                        get_output(state, symbol),
                        OutputSymbol
                    )


if __name__ == "__main__":
    unittest.main()
