# Formal Specification

**Status:** Initial audited specification  
**Authority:** Original Group 5 proposal supplied in the project conversation, with explicitly recorded clarifications.  
**Change policy:** Do not modify the mathematical tables without discussing the proposed change first.

## 1. Mealy machine definition

The proposed OTP attempt-management controller is represented by the six-tuple:

`M = (Q, Σ, Δ, δ, λ, q0)`

- `Q`: finite set of states.
- `Σ`: input alphabet.
- `Δ`: output alphabet.
- `δ: Q × Σ → Q`: transition function.
- `λ: Q × Σ → Δ`: output function.
- `q0 = idle`: initial state.

The machine is deterministic: for every current state and input symbol, exactly one next state and exactly one output are defined.

## 2. State set (Q)

There are fifteen (15) states:

`Q = {idle, W0_T3, W0_T2, W0_T1, W1_T3, W1_T2, W1_T1, W2_T3, W2_T2, W2_T1, expired_W0, expired_W1, expired_W2, verified, locked}`

### State meaning

- `idle`: initial condition before an OTP has been requested.
- `W0`: zero failed verification attempts.
- `W1`: one failed verification attempt.
- `W2`: two failed verification attempts.
- `T3`: three minutes remaining.
- `T2`: two minutes remaining.
- `T1`: one minute remaining.
- `expired_W0`, `expired_W1`, `expired_W2`: expired OTP states that retain the corresponding failed-attempt level.
- `verified`: successful authentication state.
- `locked`: permanent account-lockout state.

The nine active states combine the three failed-attempt levels and three OTP validity intervals. The machine has three expiration states, plus `idle`, `verified`, and `locked`.

## 3. Input alphabet (Σ)

`Σ = {REQ_OTP, OTP_OK, OTP_BAD, RESEND, TICK}`

| Input | Meaning / source |
|---|---|
| `REQ_OTP` | User requests an OTP, or requests a replacement after expiration. |
| `OTP_OK` | Existing OTP comparator confirms the submitted code matches the currently issued code. |
| `OTP_BAD` | Existing OTP comparator determines the submitted code does not match the currently issued code. |
| `RESEND` | User requests a replacement OTP while the current OTP is active. |
| `TICK` | External timing component emits a discrete signal after the predefined 60-second interval. |

The machine does not read or compare OTP strings. The comparator is external.

## 4. Output alphabet (Δ)

`Δ = {SEND_SMS, GRANT_ACC, DENY, LOCK_WARN, LOCK_ACC, NA}`

| Output | Meaning |
|---|---|
| `SEND_SMS` | Instruct the existing OTP issuance component to issue/deliver an OTP. |
| `GRANT_ACC` | Grant access after successful OTP verification. |
| `DENY` | Deny the current authentication attempt. |
| `LOCK_WARN` | Deny the current attempt and send a warning notification that one attempt remains. |
| `LOCK_ACC` | Deny the current attempt, send a notification, and lock the account. |
| `NA` | No additional action. |

The meanings of `LOCK_WARN` and `LOCK_ACC` above include the denial behavior; they are composite output symbols, not additional output sequences.

## 5. State transition table

`δ(q, σ) → Q_next`

| State | REQ_OTP | OTP_OK | OTP_BAD | RESEND | TICK |
|---|---|---|---|---|---|
| idle | W0_T3 | idle | idle | idle | idle |
| W0_T3 | W0_T3 | verified | W1_T3 | W0_T3 | W0_T2 |
| W0_T2 | W0_T2 | verified | W1_T2 | W0_T3 | W0_T1 |
| W0_T1 | W0_T1 | verified | W1_T1 | W0_T3 | expired_W0 |
| W1_T3 | W1_T3 | verified | W2_T3 | W1_T3 | W1_T2 |
| W1_T2 | W1_T2 | verified | W2_T2 | W1_T3 | W1_T1 |
| W1_T1 | W1_T1 | verified | W2_T1 | W1_T3 | expired_W1 |
| W2_T3 | W2_T3 | verified | locked | W2_T3 | W2_T2 |
| W2_T2 | W2_T2 | verified | locked | W2_T3 | W2_T1 |
| W2_T1 | W2_T1 | verified | locked | W2_T3 | expired_W2 |
| locked | locked | locked | locked | locked | locked |
| expired_W0 | W0_T3 | expired_W0 | expired_W0 | W0_T3 | expired_W0 |
| expired_W1 | W1_T3 | expired_W1 | expired_W1 | W1_T3 | expired_W1 |
| expired_W2 | W2_T3 | expired_W2 | expired_W2 | W2_T3 | expired_W2 |
| verified | verified | verified | verified | verified | verified |

## 6. Output table

`λ(q, σ) → Δ`

| State | REQ_OTP | OTP_OK | OTP_BAD | RESEND | TICK |
|---|---|---|---|---|---|
| idle | SEND_SMS | NA | NA | NA | NA |
| W0_T3 | NA | GRANT_ACC | DENY | SEND_SMS | NA |
| W0_T2 | NA | GRANT_ACC | DENY | SEND_SMS | NA |
| W0_T1 | NA | GRANT_ACC | DENY | SEND_SMS | NA |
| W1_T3 | NA | GRANT_ACC | LOCK_WARN | SEND_SMS | NA |
| W1_T2 | NA | GRANT_ACC | LOCK_WARN | SEND_SMS | NA |
| W1_T1 | NA | GRANT_ACC | LOCK_WARN | SEND_SMS | NA |
| W2_T3 | NA | GRANT_ACC | LOCK_ACC | SEND_SMS | NA |
| W2_T2 | NA | GRANT_ACC | LOCK_ACC | SEND_SMS | NA |
| W2_T1 | NA | GRANT_ACC | LOCK_ACC | SEND_SMS | NA |
| locked | NA | NA | NA | NA | NA |
| expired_W0 | SEND_SMS | NA | NA | SEND_SMS | NA |
| expired_W1 | SEND_SMS | NA | NA | SEND_SMS | NA |
| expired_W2 | SEND_SMS | NA | NA | SEND_SMS | NA |
| verified | NA | NA | NA | NA | NA |

## 7. Transition rules and invariants

1. `idle + REQ_OTP` transitions to `W0_T3` and outputs `SEND_SMS`.
2. In an active W0 state, `OTP_BAD` advances to the corresponding W1 state and outputs `DENY`.
3. In an active W1 state, `OTP_BAD` advances to the corresponding W2 state and outputs `LOCK_WARN`.
4. In any active W2 state, `OTP_BAD` transitions to `locked` and outputs `LOCK_ACC`.
5. `OTP_OK` in any active authentication state transitions to `verified` and outputs `GRANT_ACC`.
6. `TICK` advances the validity state from T3 to T2, T2 to T1, and T1 to the corresponding expiration state.
7. `RESEND` in an active state resets the validity component to T3 while preserving W, and outputs `SEND_SMS`.
8. `REQ_OTP` or `RESEND` in an expiration state returns to the corresponding active T3 state, preserving W, and outputs `SEND_SMS`.
9. In an active state, `REQ_OTP` is ignored (self-loop, `NA`). An active-code replacement is represented by `RESEND`.
10. In expiration states, `OTP_OK`, `OTP_BAD`, and `TICK` self-loop with `NA`.
11. `verified` and `locked` are absorbing: every input self-loops and produces `NA`.

### External timer coordination

The automaton has no internal clock and performs no countdown. An external timing component is assumed to begin or restart its three-minute schedule when the output handler receives `SEND_SMS`. It supplies discrete `TICK` events at the defined 60-second intervals while the OTP is active. When a replacement OTP is issued, the external timing component must replace/cancel the previous schedule so the new OTP's validity interval is represented. The timer mechanism itself is outside the machine.

## 8. Structural audit record

The formal tables were checked for structural completeness and consistency with the rules above:

- 15 states.
- 5 input symbols.
- 6 output symbols.
- 15 × 5 = 75 transition entries.
- 15 × 5 = 75 output entries.
- Every transition destination is a member of Q.
- Every state/input pair has one defined transition and one defined output.
- The active resend transitions preserve W.
- The expiration/re-request transitions preserve W.
- `verified` and `locked` are absorbing with `NA` outputs.

This is a structural and rule-consistency audit, not a claim of production security verification or formal model-checker proof.

## 9. Scope and limitations

This is a theoretical and mathematical Automata Theory exercise. The initial implementation is a standalone simulator of the automaton. It does not implement actual OTP generation or comparison, SMS delivery, databases, network sockets, or production e-wallet infrastructure. The machine has no internal clock, arrays, string parsers, or auxiliary memory variables. It receives only the defined discrete input symbols.

The model does not define an unlock/reset/new-session transition from `verified` or `locked`; both states remain absorbing in this project version.


### SMS/PSTN authenticator caveat

The formal output symbol `SEND_SMS` is retained because it is part of the original proposal's output alphabet. Its presence is not a recommendation that SMS is suitable for every e-wallet or financial application, nor does this project claim NIST conformance.

NIST SP 800-63B-4, Section 3.1.3.2 (Out-of-Band Verifiers), states that generating a new authentication secret must not reset the failed-authentication count. Sections 3.1.3.3 (Authentication Using the Public Switched Telephone Network) and 3.2.9 (Restricted Authenticators) describe the restricted status and additional conditions for PSTN-based out-of-band authentication, including SMS/voice delivery. OWASP's Multifactor Authentication Cheat Sheet also cautions against using SMS messages or phone calls to protect applications with financial risk.

The proposal's threshold of three failed submissions, three-minute validity period, and 60-second TICK interval are parameters of this academic model. NIST SP 800-63B-4 Section 3.1.3.2 states that out-of-band authentication must be completed within 10 minutes; the model's three-minute interval is shorter than that upper bound, but it is a project design choice rather than a NIST-prescribed duration. NIST Section 3.2.2 sets a general upper limit of 100 consecutive failed attempts for relevant authenticator types and permits lower limits; the model's three-failure lock threshold is likewise a project design choice. The model's permanent account-lock state is a simplified academic abstraction and does not implement NIST's full authenticator disabling, rebinding, or recovery requirements. The project does not claim full compliance with NIST SP 800-63B-4.

Accordingly, this project isolates and models the attempt-management rule. It does not evaluate the security suitability of SMS/PSTN as the delivery channel, implement the delivery channel, or assess production e-wallet compliance. A real deployment would need a separate authenticator-selection and risk assessment.
