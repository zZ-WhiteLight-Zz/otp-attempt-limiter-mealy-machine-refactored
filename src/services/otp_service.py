import hmac
import secrets


class OtpService:
    """Generate and compare ephemeral six-digit demonstration OTPs."""

    def __init__(self) -> None:
        self._current_code: str | None = None
        self._last_issued_code: str | None = None

    @property
    def current_code(self) -> str | None:
        return self._current_code

    def issue(self) -> str:
        code = self._generate_code()
        while code == self._last_issued_code:
            code = self._generate_code()
        self._current_code = code
        self._last_issued_code = code
        return code

    def matches(self, submitted_code: str) -> bool:
        current_code = self._current_code
        if current_code is None or not isinstance(submitted_code, str):
            return False
        if (
            len(submitted_code) != 6
            or not submitted_code.isascii()
            or not submitted_code.isdigit()
        ):
            return False
        return hmac.compare_digest(current_code, submitted_code)

    def invalidate(self) -> None:
        self._current_code = None

    @staticmethod
    def _generate_code() -> str:
        return f"{secrets.randbelow(1_000_000):06d}"
