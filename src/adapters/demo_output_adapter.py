from datetime import datetime, timezone
from typing import TYPE_CHECKING

from src.machine.alphabets import OutputSymbol
from src.machine.mealy_machine import MachineResult
from src.services.otp_service import OtpService
from src.services.timer_service import TimerService

if TYPE_CHECKING:
    from src.application.demo_session import DemoSession


class DemoOutputAdapter:
    """Interpret formal outputs as local, in-memory demonstration actions."""

    def __init__(
        self,
        session: "DemoSession",
        otp_service: OtpService,
        timer_service: TimerService,
    ) -> None:
        self._session = session
        self._otp_service = otp_service
        self._timer_service = timer_service
        self.last_action: str | None = None

    def handle_output(self, result: MachineResult) -> None:
        self.last_action = None

        if result.output == OutputSymbol.SEND_SMS:
            self._otp_service.issue()
            self._timer_service.start(self._session.identity)
            self._record_action("Simulated OTP delivery")
        elif result.output == OutputSymbol.GRANT_ACC:
            self._session.authenticated = True
            self._otp_service.invalidate()
            self._timer_service.stop()
            self._record_action("Demo access granted")
        elif result.output == OutputSymbol.DENY:
            self._record_action("Incorrect OTP denied")
        elif result.output == OutputSymbol.LOCK_WARN:
            self._record_action("Warning: one incorrect attempt remains")
        elif result.output == OutputSymbol.LOCK_ACC:
            self._session.locked = True
            self._otp_service.invalidate()
            self._timer_service.stop()
            self._record_action("Demo account locked; notification simulated")

    def _record_action(self, action: str) -> None:
        self.last_action = action
        self._session.output_actions.append(
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "action": action,
            }
        )
