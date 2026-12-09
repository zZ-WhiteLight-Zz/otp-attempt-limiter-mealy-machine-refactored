
from typing import Protocol

from src.machine.mealy_machine import MachineResult


class OutputAdapter(Protocol):
    """
    Contract for components that interpret Mealy machine results
    and execute the corresponding external actions.
    """

    def handle_output(self, result: MachineResult) -> None:
        """
        Interpret the output produced by the Mealy machine.

        The result contains:
        - The state before processing.
        - The received input symbol.
        - The generated output symbol.
        - The resulting next state.

        The adapter must not:
        - Modify the mathematical transition table.
        - Modify the mathematical output table.
        - Maintain a separate failed-attempt counter.
        - Change the machine's current state directly.
        """
        ...
