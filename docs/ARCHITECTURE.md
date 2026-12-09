# Implementation Architecture

This document explains how the local demonstrator wraps the formal OTP attempt-limiting Mealy machine without changing its mathematical definition.

> **Core invariant:** The Mealy machine in `src/machine/` is the sole authority for state transitions, outputs, failed-attempt progression, expiration states, verification, and account lockout. It has no internal clock, no auxiliary failure counter, and no web or UI dependencies.

---

## 1. System Overview

```mermaid
flowchart LR
    UI["Browser UI (Real-Life · Manual · Diagram · Table)"]
    WEB["FastAPI Web Layer (src/web/app.py)"]
    RL["Real-Life Session (SessionManager + DemoSession)"]
    MAN["Manual Session (ManualSession)"]
    MM["Formal Mealy Machine (src/machine/mealy_machine.py)"]
    CLI["CLI Simulator (main.py -> src/simulator/cli.py)"]

    CLI --> MM
    UI --> WEB
    WEB --> RL
    WEB --> MAN
    RL --> MM
    MAN --> MM
```

Both simulator modes own **completely independent `MealyMachine` instances**, timers, histories, and reset controls. Switching tabs or resetting one mode never affects the other.

---

## 2. The Formal Mealy Machine (`src/machine/`)

| File | Responsibility |
|---|---|
| `states.py` | 15 formal states (`State` enum). |
| `alphabets.py` | 5 input symbols (`InputSymbol`) and 6 output symbols (`OutputSymbol`). |
| `transitions.py` | 75-entry transition table `δ(q, σ)` and `get_next_state()`. |
| `outputs.py` | 75-entry output table `λ(q, σ)` and `get_output()`. |
| `mealy_machine.py` | Holds `_current_state` (initialized to `idle`) and executes `process(input_symbol) -> MachineResult`. |

### Single-transition execution rule (`MealyMachine.process`)

1. Preserve `previous_state = self._current_state`.
2. Evaluate `output = get_output(previous_state, input_symbol)`.
3. Evaluate `next_state = get_next_state(previous_state, input_symbol)`.
4. Update `self._current_state = next_state`.
5. Return `MachineResult(previous_state, input_symbol, output, next_state)`.

---

## 3. Walkthrough of Key Flows

### Real-Life Mode (`SessionManager` + `DemoSession` + `OtpService` + `TimerService`)
- **Request / Resend:** FastAPI calls `SessionManager.request_otp()` or `resend()` → catches up any overdue ticks under `asyncio.Lock` → feeds `REQ_OTP` or `RESEND` into `MealyMachine.process()` → on `SEND_SMS`, `OtpService` generates a new 6-digit code and `TimerService` starts a 3 × 60s monotonic schedule.
- **Verify:** FastAPI sends the user's 6-digit code to `SessionManager.verify(code)` → catches up overdue ticks → compares code via constant-time `OtpService.matches()` → catches up again in case expiration was crossed during comparison → feeds `OTP_OK` or `OTP_BAD` into `MealyMachine.process()`. On `GRANT_ACC` or `LOCK_ACC`, the OTP is invalidated and the timer stops (freezing elapsed time).
- **Privacy rule:** User endpoints (`/api/user/*`) never return the generated OTP. Only `GET /api/developer/monitor` exposes it, labeled `LOCAL DEMO ONLY`.

### Manual Input Mode (`ManualSession`)
- **Configuration:** Accepts a positive integer `TICK` duration (default `60` seconds; total validity is `3 × duration`). Freezes on the first processed input and unlocks only on `POST /api/manual/reset`.
- **Direct symbol submission:** `POST /api/manual/input` feeds one formal `InputSymbol` directly into `ManualSession`'s private `MealyMachine.process()`.
- **Optional automatic timer:** A `SEND_SMS` output initializes the validity period in status `not-started` without starting a background task. External controls (`Start`, `Pause`, `Resume`) manage the Python-owned async task without injecting non-formal inputs into the machine.
- **Manual/automatic `TICK` race handling:** Manual requests and the automatic scheduler share one `asyncio.Lock`. If a manual `TICK` coincides with an already-due scheduled deadline, the deadline is processed once and both callers receive the consistent result rather than double-counting a single deadline.

---

## 4. External Timing & Reset Boundaries

- **External clock only:** `T3`, `T2`, `T1`, and `expired_Wn` are finite states inside the Mealy machine. External timers supply discrete `TICK` symbols when intervals elapse.
- **Out-of-band resets:** `VERIFIED` and `LOCKED` are absorbing states in the formal tables. Developer Reset (`POST /api/developer/reset`) and Manual Reset (`POST /api/manual/reset`) replace or reinitialize the surrounding session without adding a formal `RESET` or `UNLOCK` input symbol.
- **Single-worker deployment:** Session state is held in process memory; run Uvicorn with `--workers 1`.

---

## 5. Related Documentation

- [Formal specification](FORMAL_SPECIFICATION.md)
- [Complete state diagram](STATE_DIAGRAM.md)
- [Presentation state diagram](PRESENTATION_STATE_DIAGRAM.md)
- [Validation and test results](VALIDATION.md)
- [Design decisions](DECISIONS.md)
- Historical planning documents and logs are preserved in `docs/archive/`.
