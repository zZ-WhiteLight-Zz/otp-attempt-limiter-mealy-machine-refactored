from src.machine.alphabets import InputSymbol


class DemoInputAdapter:
    """Provide one pending event to the synchronous integration coordinator."""

    def __init__(self) -> None:
        self._pending: InputSymbol | None = None

    def submit(self, symbol: InputSymbol) -> None:
        if not isinstance(symbol, InputSymbol):
            raise TypeError("symbol must be a valid InputSymbol.")
        if self._pending is not None:
            raise RuntimeError("An input symbol is already pending.")
        self._pending = symbol

    def next_input(self) -> InputSymbol | None:
        symbol = self._pending
        self._pending = None
        return symbol
