# Presentation-Friendly Mealy State Diagram

This diagram is a simplified visual companion to the [complete state diagram](STATE_DIAGRAM.md). It keeps all fifteen formal states and displays the main state progressions. Repeated self-loops and transitions shared by every active state are summarized below the diagram to keep the figure readable.

**Edge-label format:** `INPUT / OUTPUT`

~~~mermaid
flowchart TB
    idle([idle]) -->|REQ_OTP / SEND_SMS| W0_T3

    subgraph W0["W0 — Zero failed attempts"]
        direction LR
        W0_T3["W0_T3"] -->|TICK / NA| W0_T2["W0_T2"]
        W0_T2 -->|TICK / NA| W0_T1["W0_T1"]
        W0_T1 -->|TICK / NA| expired_W0["expired_W0"]
    end

    subgraph W1["W1 — One failed attempt"]
        direction LR
        W1_T3["W1_T3"] -->|TICK / NA| W1_T2["W1_T2"]
        W1_T2 -->|TICK / NA| W1_T1["W1_T1"]
        W1_T1 -->|TICK / NA| expired_W1["expired_W1"]
    end

    subgraph W2["W2 — Two failed attempts"]
        direction LR
        W2_T3["W2_T3"] -->|TICK / NA| W2_T2["W2_T2"]
        W2_T2 -->|TICK / NA| W2_T1["W2_T1"]
        W2_T1 -->|TICK / NA| expired_W2["expired_W2"]
    end

    W0_T3 -->|OTP_BAD / DENY| W1_T3
    W0_T2 -->|OTP_BAD / DENY| W1_T2
    W0_T1 -->|OTP_BAD / DENY| W1_T1

    W1_T3 -->|OTP_BAD / LOCK_WARN| W2_T3
    W1_T2 -->|OTP_BAD / LOCK_WARN| W2_T2
    W1_T1 -->|OTP_BAD / LOCK_WARN| W2_T1

    W2_T3 -->|OTP_BAD / LOCK_ACC| locked(((locked)))
    W2_T2 -->|OTP_BAD / LOCK_ACC| locked
    W2_T1 -->|OTP_BAD / LOCK_ACC| locked

    expired_W0 -->|REQ_OTP or RESEND / SEND_SMS| W0_T3
    expired_W1 -->|REQ_OTP or RESEND / SEND_SMS| W1_T3
    expired_W2 -->|REQ_OTP or RESEND / SEND_SMS| W2_T3

    verified(((verified)))
    W0_T3 -.->|OTP_OK / GRANT_ACC| verified
    W0_T2 -.->|OTP_OK / GRANT_ACC| verified
    W0_T1 -.->|OTP_OK / GRANT_ACC| verified
    W1_T3 -.->|OTP_OK / GRANT_ACC| verified
    W1_T2 -.->|OTP_OK / GRANT_ACC| verified
    W1_T1 -.->|OTP_OK / GRANT_ACC| verified
    W2_T3 -.->|OTP_OK / GRANT_ACC| verified
    W2_T2 -.->|OTP_OK / GRANT_ACC| verified
    W2_T1 -.->|OTP_OK / GRANT_ACC| verified

    classDef terminal fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20
    class verified,locked terminal
~~~

## Rules summarized outside the main paths

The following transitions are part of the formal machine but are omitted as repeated self-loops or grouped rules to keep the presentation figure readable. They are not removed from the implementation or the complete diagram.

### Initial-state self-loops

In `idle`, `OTP_OK`, `OTP_BAD`, `RESEND`, and `TICK` each produce `NA` and leave the machine in `idle`. Only `REQ_OTP` starts the active authentication flow.

The following transitions are part of the formal machine but are omitted as repeated self-loops or grouped rules to keep the presentation figure readable. They are not removed from the implementation or the complete diagram.

### Active-state resend

For every active state `Wn_Tx`:

- Input: `RESEND`
- Output: `SEND_SMS`
- Destination: the same failed-attempt level at T3 (`Wn_T3`).

The W level is preserved. If the current state is already `Wn_T3`, this is a self-loop that still outputs `SEND_SMS`.

### Active-state OTP request

For every active state, `REQ_OTP` produces `NA` and leaves the state unchanged. A replacement while an OTP is active is represented by `RESEND`.

### Expiration-state self-loops

In each `expired_Wn` state, `OTP_OK`, `OTP_BAD`, and `TICK` produce `NA` and leave the state unchanged.

### Absorbing states

Both `verified` and `locked` self-loop for all five input symbols, always producing `NA`.

## How to explain the figure

1. The user requests an OTP. The machine moves from `idle` to `W0_T3` and outputs `SEND_SMS`.
2. Each incorrect OTP advances the failed-attempt level: W0 to W1, W1 to W2, then W2 to permanent `locked`.
3. Each `TICK` advances the validity interval from T3 to T2 to T1, then to the corresponding expired state.
4. Resending or requesting a replacement after expiration restores T3 while preserving W. The failed-attempt history is never reset by replacement or expiration.
5. A correct OTP from any active state moves to `verified` and outputs `GRANT_ACC`.
6. `verified` and `locked` are absorbing in this model.

## Scope

This is a presentation view of the same formal six-tuple and tables. It introduces no new states, input symbols, output symbols, or transitions. See [FORMAL_SPECIFICATION.md](FORMAL_SPECIFICATION.md) and [STATE_DIAGRAM.md](STATE_DIAGRAM.md) for the authoritative tables and exhaustive diagram.

The timer remains external. `TICK` is a discrete input; the Mealy machine has no internal clock or countdown.
