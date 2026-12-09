
from enum import StrEnum, unique


@unique
class State(StrEnum):
    """The complete set of states in the OTP Mealy machine."""

    # Initial state
    IDLE = "idle"

    # Active authentication states: zero failed attempts
    W0_T3 = "W0_T3"
    W0_T2 = "W0_T2"
    W0_T1 = "W0_T1"

    # Active authentication states: one failed attempt
    W1_T3 = "W1_T3"
    W1_T2 = "W1_T2"
    W1_T1 = "W1_T1"

    # Active authentication states: two failed attempts
    W2_T3 = "W2_T3"
    W2_T2 = "W2_T2"
    W2_T1 = "W2_T1"

    # Expiration states
    EXPIRED_W0 = "expired_W0"
    EXPIRED_W1 = "expired_W1"
    EXPIRED_W2 = "expired_W2"

    # Terminal states
    VERIFIED = "verified"
    LOCKED = "locked"
