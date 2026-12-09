# Implementation Architecture

This document explains how the local demonstrator wraps the formal OTP attempt-limiting Mealy machine without altering its mathematical definition.

> **Core invariant:** `src/machine/mealy_machine.py` is the sole authority for state transitions, outputs, failed-attempt progression, expiration states, verification, and account lockout. It has no internal clock, no auxiliary failure counter, and no web or UI dependencies.

---

## 1. System Overview

```mermaid
flowchart LR
    subgraph UI["Frontend (Native ES Modules)"]
        RLUI["real-life.js"]
        MUI["manual.js"]
        VIZ["diagram.js + transition-table.js"]
    end

    WEB["FastAPI Web Layer (src/web/app.py)"]
    RLS["RealLifeSession (src/application/real_life_session.py)"]
    MS["ManualSession (src/application/manual_session.py)"]
    MM["Formal Mealy Machine (src/machine/mealy_machine.py)"]
    OTP["OtpService (src/services/otp_service.py)"]
    SCHED["TickScheduler (src/services/tick_scheduler.py)"]
    CLI["CLI Simulator (main.py -> src/simulator/cli.py)"]

    CLI --> MM
    RLUI --> WEB
    MUI --> WEB
    VIZ --> WEB
    WEB -. "GET /api/simulator/model (read-only)" .-> MM
    WEB --> RLS
    WEB --> MS
    RLS --> MM
    RLS --> OTP
    RLS --> SCHED
    MS --> MM
    MS --> SCHED
```

Both simulator modes own **completely independent `MealyMachine` instances**, `TickScheduler` instances, histories, and reset controls. Switching tabs or resetting one mode never affects the other.

---

## 2. The Formal Mealy Machine (`src/machine/`)

| File | Responsibility |
|---|---|
| `states.py` | 15 formal states (`State` enum). |
| `alphabets.py` | 5 input symbols (`InputSymbol`) and 6 output symbols (`OutputSymbol`). |
| `transitions.py` | 75-entry transition table `δ(q, σ)` and `get_next_state()`. |
| `outputs.py` | 75-entry output table `λ(q, σ)` and `get_output()`. |
| `mealy_machine.py` | Holds `_current_state` (starting at `idle`) and executes `process(input_symbol) -> MachineResult`. |

### Single-transition execution rule (`MealyMachine.process`)

1. Preserve `previous_state = self._current_state`.
2. Evaluate `output = get_output(previous_state, input_symbol)`.
3. Evaluate `next_state = get_next_state(previous_state, input_symbol)`.
4. Update `self._current_state = next_state`.
5. Return `MachineResult(previous_state, input_symbol, output, next_state)`.

---

## 3. Walkthrough of Key Flows

### Real-Life Mode (`src/application/real_life_session.py`)
- **Direct machine orchestration:** `RealLifeSession._process_locked(symbol)` calls `self.machine.process(symbol)` directly and immediately dispatches on `result.output` in `_handle_output_locked(result)`:
  - `SEND_SMS` → `otp_service.issue()` + start fixed 60-second schedule via `TickScheduler`.
  - `GRANT_ACC` / `LOCK_ACC` → mark session verified/locked, invalidate OTP, stop timer (freezing elapsed time).
  - `DENY` / `LOCK_WARN` → record simulated action; keep active OTP and timer running.
- **Verification:** `verify(code)` catches up overdue ticks, compares the submitted 6-digit string with `OtpService.matches()`, re-checks deadlines in case expiration occurred during comparison, then submits `OTP_OK` or `OTP_BAD` into `MealyMachine.process()`.
- **Privacy boundary:** User endpoints (`/api/user/*`) never return the generated OTP. Only `GET /api/developer/monitor` exposes it, labeled `LOCAL DEMO ONLY`.

### Manual Input Mode (`src/application/manual_session.py`)
- **Configuration:** Accepts a positive whole-number `TICK` duration between `1` and `MAX_TICK_DURATION_SECONDS` (`3600`, default `60`). Freezes on the first processed input and unlocks only on `POST /api/manual/reset`.
- **Direct symbol submission:** `POST /api/manual/input` calls `self._machine.process(input_symbol)` directly and records the resulting transition in ordered history.
- **Optional automatic timer:** A `SEND_SMS` output initializes a `3 × duration` validity period in status `not-started`. External controls (`Start`, `Pause`, `Resume`) delegate async deadline scheduling to `TickScheduler` without introducing non-formal machine inputs.
- **Manual/automatic `TICK` race handling:** Manual requests and automatic timer callbacks serialize on one `asyncio.Lock`. If a manual `TICK` coincides with an already-due automatic deadline, that deadline is processed once and both callers receive the matching transition/snapshot rather than double-counting a single deadline.

### Shared Low-Level Scheduler (`src/services/tick_scheduler.py`)
- Owns monotonic clock reading, async sleep loop, generation-based invalidation of stale callbacks, pause/resume delay preservation, and clean task shutdown.
- Contains **zero** knowledge of Mealy states, inputs, outputs, or OTP rules; each session supplies its own policy callback.

### Frontend (`src/web/static/js/`)
Native ES modules with zero build tools or npm dependencies:
- `main.js` — loads `GET /api/simulator/model` once on startup and coordinates navigation tabs and mode switching.
- `api.js` — `fetch` helper, endpoint constants, and formatting utilities.
- `real-life.js` — User Authentication panel, Backend Monitor panel, live countdown, and 1-second session refresh.
- `manual.js` — duration configuration with unsaved-draft protection, formal symbol buttons, timer controls, and manual session polling.
- `diagram.js` — interactive SVG rendering of all 15 states and grouped edges, zoom/pan, and active-session highlighting.
- `transition-table.js` — searchable, state-filterable view of all 75 formal mappings.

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
