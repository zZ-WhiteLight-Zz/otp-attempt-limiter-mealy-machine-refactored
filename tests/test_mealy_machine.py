
import unittest

from src.machine.mealy_machine import MealyMachine
from src.machine.states import State
from src.machine.alphabets import InputSymbol, OutputSymbol


class TestMealyMachine(unittest.TestCase):

    def test_machine_starts_in_idle(self):
        """A new machine must begin in the initial state."""

        machine = MealyMachine()

        self.assertEqual(machine.current_state, State.IDLE)

    def test_single_input_returns_complete_result(self):
        """Processing REQ_OTP must return the correct Mealy result."""

        machine = MealyMachine()

        result = machine.process(InputSymbol.REQ_OTP)

        self.assertEqual(result.current_state, State.IDLE)
        self.assertEqual(result.input_symbol, InputSymbol.REQ_OTP)
        self.assertEqual(result.output, OutputSymbol.SEND_SMS)
        self.assertEqual(result.next_state, State.W0_T3)

        self.assertEqual(machine.current_state, State.W0_T3)

    def test_consecutive_inputs_preserve_machine_state(self):
        """One machine instance must retain state across multiple inputs."""

        machine = MealyMachine()

        inputs = [
            InputSymbol.REQ_OTP,
            InputSymbol.OTP_BAD,
            InputSymbol.RESEND,
        ]

        results = [machine.process(symbol) for symbol in inputs]

        expected_previous_states = [
            State.IDLE,
            State.W0_T3,
            State.W1_T3,
        ]

        expected_outputs = [
            OutputSymbol.SEND_SMS,
            OutputSymbol.DENY,
            OutputSymbol.SEND_SMS,
        ]

        expected_next_states = [
            State.W0_T3,
            State.W1_T3,
            State.W1_T3,
        ]

        self.assertEqual(
            [result.current_state for result in results],
            expected_previous_states
        )

        self.assertEqual(
            [result.output for result in results],
            expected_outputs
        )

        self.assertEqual(
            [result.next_state for result in results],
            expected_next_states
        )

        self.assertEqual(machine.current_state, State.W1_T3)

    def test_invalid_input_is_rejected(self):
        """The machine must reject values outside the input alphabet."""

        machine = MealyMachine()

        with self.assertRaises(TypeError):
            machine.process("OTP_BAD")


if __name__ == "__main__":
    unittest.main()
