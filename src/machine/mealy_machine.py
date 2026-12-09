
from dataclasses import dataclass

from src.machine.states import State
from src.machine.alphabets import InputSymbol, OutputSymbol
from src.machine.transitions import get_next_state
from src.machine.outputs import get_output


@dataclass(frozen=True)
class MachineResult:
    """The result of processing one input symbol."""

    current_state: State
    input_symbol: InputSymbol
    output: OutputSymbol
    next_state: State


class MealyMachine:
    """Standalone Mealy machine for OTP attempt management."""

    def __init__(self) -> None:
        # q0: The initial state of the machine
        self._current_state: State = State.IDLE

    @property
    def current_state(self) -> State:
        """Return the machine's current state."""

        return self._current_state

    def process(self, input_symbol: InputSymbol) -> MachineResult:
        """
        Process one input using the output and transition functions.

        Both functions use the same current state and input.
        The machine updates its state only after both results are calculated.
        """

        if not isinstance(input_symbol, InputSymbol):
            raise TypeError(
                "input_symbol must be a valid InputSymbol."
            )

        # Preserve the state before processing the input.
        previous_state = self._current_state

        # Calculate both results using the same previous state.
        output = get_output(previous_state, input_symbol)
        next_state = get_next_state(previous_state, input_symbol)

        # Update the machine only after both calculations.
        self._current_state = next_state

        # Return the complete result of this operation.
        return MachineResult(
            current_state=previous_state,
            input_symbol=input_symbol,
            output=output,
            next_state=next_state,
        )
