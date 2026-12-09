
from src.machine.states import State
from src.machine.alphabets import InputSymbol


# Complete transition table: δ(q, input) -> next_state
TRANSITIONS: dict[State, dict[InputSymbol, State]] = {

    # Initial state
    State.IDLE: {
        InputSymbol.REQ_OTP: State.W0_T3,
        InputSymbol.OTP_OK: State.IDLE,
        InputSymbol.OTP_BAD: State.IDLE,
        InputSymbol.RESEND: State.IDLE,
        InputSymbol.TICK: State.IDLE,
    },

    # Active states: zero failed attempts
    State.W0_T3: {
        InputSymbol.REQ_OTP: State.W0_T3,
        InputSymbol.OTP_OK: State.VERIFIED,
        InputSymbol.OTP_BAD: State.W1_T3,
        InputSymbol.RESEND: State.W0_T3,
        InputSymbol.TICK: State.W0_T2,
    },

    State.W0_T2: {
        InputSymbol.REQ_OTP: State.W0_T2,
        InputSymbol.OTP_OK: State.VERIFIED,
        InputSymbol.OTP_BAD: State.W1_T2,
        InputSymbol.RESEND: State.W0_T3,
        InputSymbol.TICK: State.W0_T1,
    },

    State.W0_T1: {
        InputSymbol.REQ_OTP: State.W0_T1,
        InputSymbol.OTP_OK: State.VERIFIED,
        InputSymbol.OTP_BAD: State.W1_T1,
        InputSymbol.RESEND: State.W0_T3,
        InputSymbol.TICK: State.EXPIRED_W0,
    },

    # Active states: one failed attempt
    State.W1_T3: {
        InputSymbol.REQ_OTP: State.W1_T3,
        InputSymbol.OTP_OK: State.VERIFIED,
        InputSymbol.OTP_BAD: State.W2_T3,
        InputSymbol.RESEND: State.W1_T3,
        InputSymbol.TICK: State.W1_T2,
    },

    State.W1_T2: {
        InputSymbol.REQ_OTP: State.W1_T2,
        InputSymbol.OTP_OK: State.VERIFIED,
        InputSymbol.OTP_BAD: State.W2_T2,
        InputSymbol.RESEND: State.W1_T3,
        InputSymbol.TICK: State.W1_T1,
    },

    State.W1_T1: {
        InputSymbol.REQ_OTP: State.W1_T1,
        InputSymbol.OTP_OK: State.VERIFIED,
        InputSymbol.OTP_BAD: State.W2_T1,
        InputSymbol.RESEND: State.W1_T3,
        InputSymbol.TICK: State.EXPIRED_W1,
    },

    # Active states: two failed attempts
    State.W2_T3: {
        InputSymbol.REQ_OTP: State.W2_T3,
        InputSymbol.OTP_OK: State.VERIFIED,
        InputSymbol.OTP_BAD: State.LOCKED,
        InputSymbol.RESEND: State.W2_T3,
        InputSymbol.TICK: State.W2_T2,
    },

    State.W2_T2: {
        InputSymbol.REQ_OTP: State.W2_T2,
        InputSymbol.OTP_OK: State.VERIFIED,
        InputSymbol.OTP_BAD: State.LOCKED,
        InputSymbol.RESEND: State.W2_T3,
        InputSymbol.TICK: State.W2_T1,
    },

    State.W2_T1: {
        InputSymbol.REQ_OTP: State.W2_T1,
        InputSymbol.OTP_OK: State.VERIFIED,
        InputSymbol.OTP_BAD: State.LOCKED,
        InputSymbol.RESEND: State.W2_T3,
        InputSymbol.TICK: State.EXPIRED_W2,
    },

    # Permanent lockout: absorbing state
    State.LOCKED: {
        InputSymbol.REQ_OTP: State.LOCKED,
        InputSymbol.OTP_OK: State.LOCKED,
        InputSymbol.OTP_BAD: State.LOCKED,
        InputSymbol.RESEND: State.LOCKED,
        InputSymbol.TICK: State.LOCKED,
    },

    # Expiration states: failed-attempt history is preserved
    State.EXPIRED_W0: {
        InputSymbol.REQ_OTP: State.W0_T3,
        InputSymbol.OTP_OK: State.EXPIRED_W0,
        InputSymbol.OTP_BAD: State.EXPIRED_W0,
        InputSymbol.RESEND: State.W0_T3,
        InputSymbol.TICK: State.EXPIRED_W0,
    },

    State.EXPIRED_W1: {
        InputSymbol.REQ_OTP: State.W1_T3,
        InputSymbol.OTP_OK: State.EXPIRED_W1,
        InputSymbol.OTP_BAD: State.EXPIRED_W1,
        InputSymbol.RESEND: State.W1_T3,
        InputSymbol.TICK: State.EXPIRED_W1,
    },

    State.EXPIRED_W2: {
        InputSymbol.REQ_OTP: State.W2_T3,
        InputSymbol.OTP_OK: State.EXPIRED_W2,
        InputSymbol.OTP_BAD: State.EXPIRED_W2,
        InputSymbol.RESEND: State.W2_T3,
        InputSymbol.TICK: State.EXPIRED_W2,
    },

    # Successful authentication: absorbing state
    State.VERIFIED: {
        InputSymbol.REQ_OTP: State.VERIFIED,
        InputSymbol.OTP_OK: State.VERIFIED,
        InputSymbol.OTP_BAD: State.VERIFIED,
        InputSymbol.RESEND: State.VERIFIED,
        InputSymbol.TICK: State.VERIFIED,
    },
}


def get_next_state(
    current_state: State,
    input_symbol: InputSymbol,
) -> State:
    """Return the next state according to the transition function δ."""

    return TRANSITIONS[current_state][input_symbol]
