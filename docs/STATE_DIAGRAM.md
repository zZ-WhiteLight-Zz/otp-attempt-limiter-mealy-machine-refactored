# Mealy Machine State Diagram

This diagram represents the complete 15-state Mealy machine. Every transition label uses the format:

**input symbol / output symbol**

For example, `OTP_BAD / DENY` means the machine receives `OTP_BAD`, produces `DENY`, and follows the arrow to the next state.

~~~mermaid
stateDiagram-v2
    [*] --> idle

    %% Initial state
    idle --> W0_T3: REQ_OTP / SEND_SMS
    idle --> idle: OTP_OK / NA
    idle --> idle: OTP_BAD / NA
    idle --> idle: RESEND / NA
    idle --> idle: TICK / NA

    %% Active states: zero failed attempts
    W0_T3 --> W0_T3: REQ_OTP / NA
    W0_T3 --> verified: OTP_OK / GRANT_ACC
    W0_T3 --> W1_T3: OTP_BAD / DENY
    W0_T3 --> W0_T3: RESEND / SEND_SMS
    W0_T3 --> W0_T2: TICK / NA

    W0_T2 --> W0_T2: REQ_OTP / NA
    W0_T2 --> verified: OTP_OK / GRANT_ACC
    W0_T2 --> W1_T2: OTP_BAD / DENY
    W0_T2 --> W0_T3: RESEND / SEND_SMS
    W0_T2 --> W0_T1: TICK / NA

    W0_T1 --> W0_T1: REQ_OTP / NA
    W0_T1 --> verified: OTP_OK / GRANT_ACC
    W0_T1 --> W1_T1: OTP_BAD / DENY
    W0_T1 --> W0_T3: RESEND / SEND_SMS
    W0_T1 --> expired_W0: TICK / NA

    %% Active states: one failed attempt
    W1_T3 --> W1_T3: REQ_OTP / NA
    W1_T3 --> verified: OTP_OK / GRANT_ACC
    W1_T3 --> W2_T3: OTP_BAD / LOCK_WARN
    W1_T3 --> W1_T3: RESEND / SEND_SMS
    W1_T3 --> W1_T2: TICK / NA

    W1_T2 --> W1_T2: REQ_OTP / NA
    W1_T2 --> verified: OTP_OK / GRANT_ACC
    W1_T2 --> W2_T2: OTP_BAD / LOCK_WARN
    W1_T2 --> W1_T3: RESEND / SEND_SMS
    W1_T2 --> W1_T1: TICK / NA

    W1_T1 --> W1_T1: REQ_OTP / NA
    W1_T1 --> verified: OTP_OK / GRANT_ACC
    W1_T1 --> W2_T1: OTP_BAD / LOCK_WARN
    W1_T1 --> W1_T3: RESEND / SEND_SMS
    W1_T1 --> expired_W1: TICK / NA

    %% Active states: two failed attempts
    W2_T3 --> W2_T3: REQ_OTP / NA
    W2_T3 --> verified: OTP_OK / GRANT_ACC
    W2_T3 --> locked: OTP_BAD / LOCK_ACC
    W2_T3 --> W2_T3: RESEND / SEND_SMS
    W2_T3 --> W2_T2: TICK / NA

    W2_T2 --> W2_T2: REQ_OTP / NA
    W2_T2 --> verified: OTP_OK / GRANT_ACC
    W2_T2 --> locked: OTP_BAD / LOCK_ACC
    W2_T2 --> W2_T3: RESEND / SEND_SMS
    W2_T2 --> W2_T1: TICK / NA

    W2_T1 --> W2_T1: REQ_OTP / NA
    W2_T1 --> verified: OTP_OK / GRANT_ACC
    W2_T1 --> locked: OTP_BAD / LOCK_ACC
    W2_T1 --> W2_T3: RESEND / SEND_SMS
    W2_T1 --> expired_W2: TICK / NA

    %% Expiration states: failed-attempt history is preserved
    expired_W0 --> W0_T3: REQ_OTP / SEND_SMS
    expired_W0 --> expired_W0: OTP_OK / NA
    expired_W0 --> expired_W0: OTP_BAD / NA
    expired_W0 --> W0_T3: RESEND / SEND_SMS
    expired_W0 --> expired_W0: TICK / NA

    expired_W1 --> W1_T3: REQ_OTP / SEND_SMS
    expired_W1 --> expired_W1: OTP_OK / NA
    expired_W1 --> expired_W1: OTP_BAD / NA
    expired_W1 --> W1_T3: RESEND / SEND_SMS
    expired_W1 --> expired_W1: TICK / NA

    expired_W2 --> W2_T3: REQ_OTP / SEND_SMS
    expired_W2 --> expired_W2: OTP_OK / NA
    expired_W2 --> expired_W2: OTP_BAD / NA
    expired_W2 --> W2_T3: RESEND / SEND_SMS
    expired_W2 --> expired_W2: TICK / NA

    %% Absorbing state: permanent lockout
    locked --> locked: REQ_OTP / NA
    locked --> locked: OTP_OK / NA
    locked --> locked: OTP_BAD / NA
    locked --> locked: RESEND / NA
    locked --> locked: TICK / NA

    %% Absorbing state: successful authentication
    verified --> verified: REQ_OTP / NA
    verified --> verified: OTP_OK / NA
    verified --> verified: OTP_BAD / NA
    verified --> verified: RESEND / NA
    verified --> verified: TICK / NA
~~~

## Reading the diagram

- `idle` is the initial state.
- The W0, W1, and W2 groups represent zero, one, and two failed attempts.
- T3, T2, and T1 represent three, two, and one minute remaining.
- A `TICK / NA` edge advances the validity interval. A TICK from T1 enters the corresponding expiration state.
- A `RESEND / SEND_SMS` edge refreshes the validity interval to T3 without changing the W level.
- An `OTP_BAD` edge advances W0 to W1, W1 to W2, and W2 to `locked`.
- An `OTP_OK / GRANT_ACC` edge from any active state enters `verified`.
- Each expiration state preserves W. A new request or resend returns to that same W level at T3.
- `verified` and `locked` are absorbing states: every input returns to the same state with output `NA`.

## Diagram scope

All 15 states and all 75 state/input mappings are shown, including self-loops. The diagram is the visual representation of the same transition and output tables in [FORMAL_SPECIFICATION.md](FORMAL_SPECIFICATION.md); it does not introduce additional states, inputs, outputs, or rules.

The timer is external. The diagram shows the discrete `TICK` input but does not imply that the machine has an internal clock or countdown.
