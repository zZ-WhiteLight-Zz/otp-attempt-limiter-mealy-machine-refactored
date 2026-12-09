
from src.machine.states import State
from src.machine.alphabets import InputSymbol, OutputSymbol


# Complete output table: λ(q, input) -> output
OUTPUTS: dict[State, dict[InputSymbol, OutputSymbol]] = {

    # Initial state
    State.IDLE: {
        InputSymbol.REQ_OTP: OutputSymbol.SEND_SMS,
        InputSymbol.OTP_OK: OutputSymbol.NA,
        InputSymbol.OTP_BAD: OutputSymbol.NA,
        InputSymbol.RESEND: OutputSymbol.NA,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    # Active states: zero failed attempts
    State.W0_T3: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.GRANT_ACC,
        InputSymbol.OTP_BAD: OutputSymbol.DENY,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    State.W0_T2: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.GRANT_ACC,
        InputSymbol.OTP_BAD: OutputSymbol.DENY,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    State.W0_T1: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.GRANT_ACC,
        InputSymbol.OTP_BAD: OutputSymbol.DENY,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    # Active states: one failed attempt
    State.W1_T3: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.GRANT_ACC,
        InputSymbol.OTP_BAD: OutputSymbol.LOCK_WARN,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    State.W1_T2: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.GRANT_ACC,
        InputSymbol.OTP_BAD: OutputSymbol.LOCK_WARN,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    State.W1_T1: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.GRANT_ACC,
        InputSymbol.OTP_BAD: OutputSymbol.LOCK_WARN,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    # Active states: two failed attempts
    State.W2_T3: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.GRANT_ACC,
        InputSymbol.OTP_BAD: OutputSymbol.LOCK_ACC,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    State.W2_T2: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.GRANT_ACC,
        InputSymbol.OTP_BAD: OutputSymbol.LOCK_ACC,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    State.W2_T1: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.GRANT_ACC,
        InputSymbol.OTP_BAD: OutputSymbol.LOCK_ACC,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    # Permanent lockout: absorbing state
    State.LOCKED: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.NA,
        InputSymbol.OTP_BAD: OutputSymbol.NA,
        InputSymbol.RESEND: OutputSymbol.NA,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    # Expiration states
    State.EXPIRED_W0: {
        InputSymbol.REQ_OTP: OutputSymbol.SEND_SMS,
        InputSymbol.OTP_OK: OutputSymbol.NA,
        InputSymbol.OTP_BAD: OutputSymbol.NA,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    State.EXPIRED_W1: {
        InputSymbol.REQ_OTP: OutputSymbol.SEND_SMS,
        InputSymbol.OTP_OK: OutputSymbol.NA,
        InputSymbol.OTP_BAD: OutputSymbol.NA,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    State.EXPIRED_W2: {
        InputSymbol.REQ_OTP: OutputSymbol.SEND_SMS,
        InputSymbol.OTP_OK: OutputSymbol.NA,
        InputSymbol.OTP_BAD: OutputSymbol.NA,
        InputSymbol.RESEND: OutputSymbol.SEND_SMS,
        InputSymbol.TICK: OutputSymbol.NA,
    },

    # Successful authentication: absorbing state
    State.VERIFIED: {
        InputSymbol.REQ_OTP: OutputSymbol.NA,
        InputSymbol.OTP_OK: OutputSymbol.NA,
        InputSymbol.OTP_BAD: OutputSymbol.NA,
        InputSymbol.RESEND: OutputSymbol.NA,
        InputSymbol.TICK: OutputSymbol.NA,
    },
}


def get_output(
    current_state: State,
    input_symbol: InputSymbol,
) -> OutputSymbol:
    """Return the output according to the output function λ."""

    return OUTPUTS[current_state][input_symbol]
