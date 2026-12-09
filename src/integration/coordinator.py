
from src.machine.mealy_machine import MealyMachine, MachineResult
from src.interfaces.input_adapter import InputAdapter
from src.interfaces.output_adapter import OutputAdapter


class IntegrationCoordinator:
    """
    Coordinates communication between external adapters
    and the standalone Mealy machine.
    """

    def __init__(
        self,
        machine: MealyMachine,
        input_adapter: InputAdapter,
        output_adapter: OutputAdapter,
    ) -> None:
        self._machine = machine
        self._input_adapter = input_adapter
        self._output_adapter = output_adapter

    def process_next_event(self) -> MachineResult | None:
        """
        Process at most one event from the input adapter.

        Returns:
            MachineResult: The result of processing an event.
            None: No event is currently available.
        """

        # 1. Obtain an event from the input adapter.
        input_symbol = self._input_adapter.next_input()

        # No event is not a machine input.
        if input_symbol is None:
            return None

        # 2. Process the event using the Mealy machine.
        result = self._machine.process(input_symbol)

        # 3. Pass the complete result to the output adapter.
        self._output_adapter.handle_output(result)

        # 4. Return the result to the caller.
        return result
