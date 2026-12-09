from collections import deque
from datetime import datetime, timezone
from math import ceil
from uuid import UUID

from src.adapters.demo_input_adapter import DemoInputAdapter
from src.adapters.demo_output_adapter import DemoOutputAdapter
from src.integration.coordinator import IntegrationCoordinator
from src.machine.alphabets import InputSymbol
from src.machine.mealy_machine import MachineResult, MealyMachine
from src.machine.outputs import OUTPUTS
from src.machine.states import State
from src.machine.transitions import TRANSITIONS
from src.services.otp_service import OtpService
from src.services.timer_service import TimerService


EXPIRED_STATES = {
    State.EXPIRED_W0,
    State.EXPIRED_W1,
    State.EXPIRED_W2,
}
TERMINAL_STATES = {State.VERIFIED, State.LOCKED}


class DemoSession:
    """One in-memory demo session using the existing Mealy coordinator."""

    def __init__(
        self,
        identity: UUID,
        timer_service: TimerService,
    ) -> None:
        self.identity = identity
        self.machine = MealyMachine()
        self.input_adapter = DemoInputAdapter()
        self.otp_service = OtpService()
        self.authenticated = False
        self.locked = False
        self.last_result: MachineResult | None = None
        self.event_log: deque[dict[str, object]] = deque(maxlen=200)
        self.output_actions: deque[dict[str, str]] = deque(maxlen=100)
        self.output_adapter = DemoOutputAdapter(
            self,
            self.otp_service,
            timer_service,
        )
        self.coordinator = IntegrationCoordinator(
            self.machine,
            self.input_adapter,
            self.output_adapter,
        )

    def process(self, symbol: InputSymbol) -> MachineResult:
        self.input_adapter.submit(symbol)
        result = self.coordinator.process_next_event()
        if result is None:
            raise RuntimeError("The submitted machine input was not processed.")

        self.last_result = result
        self.event_log.append(
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "previous_state": result.current_state.value,
                "input": result.input_symbol.value,
                "output": result.output.value,
                "next_state": result.next_state.value,
                "action": self.output_adapter.last_action,
            }
        )
        return result

    def status(self, timer_service: TimerService) -> dict[str, object]:
        state = self.machine.current_state
        timer = timer_service.snapshot()
        if state in EXPIRED_STATES:
            otp_status = "expired"
        elif state in TERMINAL_STATES:
            otp_status = "inactive"
        elif self.otp_service.current_code is not None:
            otp_status = "active"
        else:
            otp_status = "none"

        phase = self._timer_phase(state)
        if state in EXPIRED_STATES:
            time_remaining = 0
        elif timer.active:
            time_remaining = self._whole_seconds(
                timer.seconds_until_expiration
            )
        else:
            time_remaining = None
        return {
            "current_state": state.value,
            "authenticated": self.authenticated,
            "locked": self.locked,
            "otp_status": otp_status,
            "timer_phase": phase,
            "tick_count": timer.tick_count,
            "time_remaining_seconds": time_remaining,
            "time_until_next_tick_seconds": self._whole_seconds(
                timer.seconds_until_next_tick
            ),
            "time_elapsed_seconds": self._whole_elapsed_seconds(
                timer.elapsed_seconds
            ),
        }

    def monitor(self, timer_service: TimerService) -> dict[str, object]:
        state = self.machine.current_state
        status = self.status(timer_service)
        result = self.last_result
        return {
            **status,
            "session_id": str(self.identity),
            "failed_attempt_level": self._failed_attempt_level(state),
            "demo_mode_label": "LOCAL DEMO ONLY",
            "generated_otp": self.otp_service.current_code,
            "last_result": (
                {
                    "previous_state": result.current_state.value,
                    "input": result.input_symbol.value,
                    "output": result.output.value,
                    "next_state": result.next_state.value,
                }
                if result is not None
                else None
            ),
            "output_actions": list(self.output_actions),
            "event_log": list(self.event_log),
            "states": [state.value for state in State],
            "mappings": [
                {
                    "state": state.value,
                    "input": symbol.value,
                    "output": OUTPUTS[state][symbol].value,
                    "next_state": TRANSITIONS[state][symbol].value,
                }
                for state in State
                for symbol in InputSymbol
            ],
        }

    @staticmethod
    def _whole_seconds(value: float | None) -> int | None:
        return ceil(value) if value is not None else None

    @staticmethod
    def _whole_elapsed_seconds(value: float | None) -> int | None:
        if value is None:
            return None
        return min(
            int(TimerService.MAX_VALIDITY_SECONDS),
            max(0, int(value)),
        )

    @staticmethod
    def _timer_phase(state: State) -> str:
        if state in EXPIRED_STATES:
            return "EXPIRED"
        if state in TERMINAL_STATES:
            return "STOPPED"
        if state == State.IDLE:
            return "IDLE"
        return state.value.rsplit("_", 1)[-1]

    @staticmethod
    def _failed_attempt_level(state: State) -> str:
        if state in {
            State.IDLE,
            State.W0_T3,
            State.W0_T2,
            State.W0_T1,
            State.EXPIRED_W0,
        }:
            return "W0 · 0 failed"
        if state in {
            State.W1_T3,
            State.W1_T2,
            State.W1_T1,
            State.EXPIRED_W1,
        }:
            return "W1 · 1 failed"
        if state in {
            State.W2_T3,
            State.W2_T2,
            State.W2_T1,
            State.EXPIRED_W2,
        }:
            return "W2 · 2 failed"
        return "Not represented by terminal state"
