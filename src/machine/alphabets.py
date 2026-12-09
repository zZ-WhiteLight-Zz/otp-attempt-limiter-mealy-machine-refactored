
from enum import StrEnum, unique


@unique
class InputSymbol(StrEnum):
    """The complete input alphabet (Σ) of the OTP Mealy machine."""

    REQ_OTP = "REQ_OTP"
    OTP_OK = "OTP_OK"
    OTP_BAD = "OTP_BAD"
    RESEND = "RESEND"
    TICK = "TICK"


@unique
class OutputSymbol(StrEnum):
    """The complete output alphabet (Δ) of the OTP Mealy machine."""

    SEND_SMS = "SEND_SMS"
    GRANT_ACC = "GRANT_ACC"
    DENY = "DENY"
    LOCK_WARN = "LOCK_WARN"
    LOCK_ACC = "LOCK_ACC"
    NA = "NA"
