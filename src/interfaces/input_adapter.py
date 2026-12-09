
from typing import Protocol

from src.machine.alphabets import InputSymbol


class InputAdapter(Protocol):
    """
    Contract for components that translate external events
    into valid input symbols for the Mealy machine.
    """

    def next_input(self) -> InputSymbol | None:
        """
        Return one translated input event.

        Returns:
            InputSymbol: One valid event for the Mealy machine.
            None: No external event is currently available.

        The adapter must not:
        - Modify the machine's current state.
        - Maintain a failed-attempt counter.
        - Perform OTP verification itself.
        - Calculate the OTP expiration interval.
        """
        ...
