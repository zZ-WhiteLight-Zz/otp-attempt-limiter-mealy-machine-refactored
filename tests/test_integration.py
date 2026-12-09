
import unittest

from src.integration.coordinator import IntegrationCoordinator
from src.machine.mealy_machine import MealyMachine, MachineResult
from src.machine.states import State
from src.machine.alphabets import InputSymbol, OutputSymbol


class SimulatedInputAdapter:
    """Provides predetermined input events for testing."""

    def __init__(self, events: list[InputSymbol]) -> None:
        self.events = events.copy()

    def next_input(self) -> InputSymbol | None:
        if not self.events:
            return None

        return self.events.pop(0)


class SimulatedOutputAdapter:
    """Records machine results instead of performing real actions."""

    def __init__(self) -> None:
        self.results: list[MachineResult] = []

    def handle_output(self, result: MachineResult) -> None:
        self.results.append(result)


class TestIntegrationCoordinator(unittest.TestCase):

    def test_no_event_does_not_change_machine_state(self):
        """No available event must not trigger a machine transition."""

        machine = MealyMachine()
        input_adapter = SimulatedInputAdapter([])
        output_adapter = SimulatedOutputAdapter()

        coordinator = IntegrationCoordinator(
            machine,
            input_adapter,
            output_adapter,
        )

        result = coordinator.process_next_event()

        self.assertIsNone(result)
        self.assertEqual(machine.current_state, State.IDLE)
        self.assertEqual(output_adapter.results, [])

    def test_processes_one_event_and_forwards_result(self):
        """One event must produce one result for the output adapter."""

        machine = MealyMachine()

        input_adapter = SimulatedInputAdapter([
            InputSymbol.REQ_OTP,
        ])

        output_adapter = SimulatedOutputAdapter()

        coordinator = IntegrationCoordinator(
            machine,
            input_adapter,
            output_adapter,
        )

        result = coordinator.process_next_event()

        self.assertIsNotNone(result)
        self.assertEqual(result.output, OutputSymbol.SEND_SMS)
        self.assertEqual(result.next_state, State.W0_T3)

        self.assertEqual(machine.current_state, State.W0_T3)
        self.assertEqual(output_adapter.results, [result])

    def test_consecutive_events_preserve_attempt_history(self):
        """Adapters must not reset the machine's failed-attempt history."""

        machine = MealyMachine()

        input_adapter = SimulatedInputAdapter([
            InputSymbol.REQ_OTP,
            InputSymbol.OTP_BAD,
            InputSymbol.RESEND,
        ])

        output_adapter = SimulatedOutputAdapter()

        coordinator = IntegrationCoordinator(
            machine,
            input_adapter,
            output_adapter,
        )

        results = []

        # Each call processes exactly one input event.
        for _ in range(3):
            result = coordinator.process_next_event()
            results.append(result)

        self.assertEqual(
            [result.output for result in results],
            [
                OutputSymbol.SEND_SMS,
                OutputSymbol.DENY,
                OutputSymbol.SEND_SMS,
            ]
        )

        self.assertEqual(
            [result.next_state for result in results],
            [
                State.W0_T3,
                State.W1_T3,
                State.W1_T3,
            ]
        )

        self.assertEqual(machine.current_state, State.W1_T3)

        self.assertEqual(
            output_adapter.results,
            results
        )

        # No more events should be available.
        self.assertIsNone(coordinator.process_next_event())


if __name__ == "__main__":
    unittest.main()
