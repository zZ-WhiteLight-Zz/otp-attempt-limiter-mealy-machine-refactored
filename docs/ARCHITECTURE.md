# Experimental Implementation Architecture

**Repository:** Experimental extension of the Group 5 OTP attempt-limiting Mealy machine  
**Formal-model source of record:** Part 1 academic repository  
**Status:** The formal machine is retained; synchronous adapter contracts, the coordinator, and a local-only FastAPI demonstrator with a vanilla-JavaScript frontend surround it as experimental code.

> **Scope boundary:** The full-stack demonstrator is experimental. It does not alter the formal machine or the official Part 1 academic implementation.

## 1. Architectural goal

The purpose of this repository is to demonstrate a local software boundary around the existing Mealy machine. The automaton remains the sole authority for formal transitions, outputs, failed-attempt progression, expiration states, verification success, and lockout. External services translate actions to existing input symbols and interpret machine results.

The machine core must not depend on the CLI, adapter interfaces, integration coordinator, SMS gateway, OTP provider, timer service, database, or network connection.

## 2. Component overview

```mermaid
flowchart TD
    A[User or simulated external event source]
    B[Experimental InputAdapter contract]
    C[Experimental IntegrationCoordinator]
    D[Unchanged Mealy Machine Core]
    E[MachineResult]
    F[Experimental OutputAdapter contract]
    G[Simulated or future external action]

    A --> B
    B --> C
    C --> D
    D --> E
    E --> F
    F --> G
```

The diagram represents an experimental local deployment, not a production authentication service. The web API, in-memory OTP comparator, asynchronous timer, adapters, and coordinator are implemented. No real SMS gateway, phone, database, or account system is connected.

## 3. Formal Mealy machine core

**Location:** `src/machine/`

| File | Responsibility |
|---|---|
| `states.py` | Defines the 15 formal states. |
| `alphabets.py` | Defines the 5 input symbols and 6 output symbols. |
| `transitions.py` | Encodes the transition function, `δ`, with 75 state/input entries. |
| `outputs.py` | Encodes the output function, `λ`, with 75 state/input entries. |
| `mealy_machine.py` | Maintains the current formal state and combines `δ` and `λ` for each input. |

The formal six-tuple remains `M = (Q, Σ, Δ, δ, λ, q0)`. The state set, alphabets, transition table, and output table are the same as those in Part 1. This experimental layer does not add formal states, input symbols, output symbols, or transitions.

### Processing order

For current state `q` and input `a`, the controller:

1. Retains the pre-transition state `q`.
2. Calculates `output = λ(q, a)`.
3. Calculates `next_state = δ(q, a)`.
4. Updates the current state to `next_state`.
5. Returns a `MachineResult` containing the previous state, input, output, and next state.

Both mathematical functions use the same pre-transition state and input. The state is updated only after both results have been determined.

## 4. CLI simulator

**Location:** `src/simulator/cli.py`  
**Entry point:** `main.py`

The CLI:

- Displays the five valid machine input symbols.
- Accepts a symbol and normalizes its letter case.
- Rejects invalid text without processing a transition.
- Calls the same `MealyMachine` core used by the tests.
- Displays the pre-transition state, input, output, output meaning, and next state.
- Stops when the user enters `EXIT` or `QUIT`; these are CLI commands, not machine input symbols.

The CLI calls the core directly. It does not use the experimental integration coordinator.

## 5. Experimental adapter contracts

**Location:** `src/interfaces/`

These Python Protocol definitions specify a possible interface. They do not implement real external services.

### InputAdapter

The Protocol specifies:

```python
next_input() -> InputSymbol | None
```

An implementation returns one valid machine input or `None` when no event is available. `None` is not part of the machine's input alphabet and must not be passed to the machine.

A future source could be a user interface, an existing OTP comparator, or an external timer. The adapter's role is to translate an external event into one of the five formal input symbols. It must not change the machine state or maintain a separate failed-attempt count.

### OutputAdapter

The Protocol specifies:

```python
handle_output(result: MachineResult) -> None
```

The full `MachineResult` is supplied so a handler can inspect the previous state, input symbol, output symbol, and next state.

| Output | Intended interpretation in the model |
|---|---|
| `SEND_SMS` | Ask the assumed OTP issuance component to issue/deliver an OTP; the external timing component is assumed to manage the validity interval. |
| `GRANT_ACC` | Grant access after successful verification. |
| `DENY` | Deny the current authentication attempt. |
| `LOCK_WARN` | Deny the attempt and issue a warning. |
| `LOCK_ACC` | Deny the attempt, issue a notification, and lock the account. |
| `NA` | Take no additional action. |

The Protocol remains synchronous. The concrete demo output adapter performs immediate in-memory actions and starts or cancels timer tasks without awaiting. It does not modify the machine.

## 6. Experimental integration coordinator

**Location:** `src/integration/coordinator.py`

The `IntegrationCoordinator` receives three dependencies:

- A `MealyMachine` instance.
- An `InputAdapter` implementation.
- An `OutputAdapter` implementation.

Its `process_next_event()` method performs one event cycle:

1. Calls the input adapter's `next_input()`.
2. Returns `None` without changing the machine if no event is available.
3. Passes a valid event to `MealyMachine.process()`.
4. Passes the resulting `MachineResult` to the output adapter.
5. Returns the `MachineResult` to the caller.

It does not contain a background loop, timer, retry counter, OTP parser, or separate authentication decision logic. The caller controls when another event is requested.

The demo input adapter holds at most one pending symbol. The session service sets it and calls `process_next_event()` while holding the session-level `asyncio.Lock`; all API actions and timer callbacks use this same lock. The integration coordinator and its Protocol contracts remain unchanged.

## 7. External timing boundary

The mathematical machine does not count time. `T3`, `T2`, and `T1` are represented by states. The assumed external timing component supplies a `TICK` input after each 60-second interval while an OTP is active.

The timer service uses absolute monotonic deadlines at issuance +60, +120, and +180 seconds. Both its background task and API operations call the same catch-up routine. That routine serializes with the session lock, processes every overdue `TICK` through the input adapter and coordinator, and stops on expiration. Timer generations and session identities prevent callbacks from a previous OTP or reset session from changing the current machine. Tests use an injected fake clock and do not wait real minutes.

### 7.1 Manual-session timer

`ManualSession` has a separate, configurable timer and a separate `MealyMachine`. A formal `SEND_SMS` initializes a validity period of three selected intervals but does not start automatic scheduling. The external Start control begins one Python-owned timer task; Pause cancels scheduling while preserving the delay to the next `TICK`, and Resume continues from that delay.

Automatic and user-submitted inputs are serialized by the ManualSession lock. If the manual request gets the lock first, it processes one formal TICK, invalidates the old timer generation, and schedules the next automatic TICK one full interval after the request; stale callbacks cannot process another TICK. If the scheduler gets the lock first, it matches a waiting manual request to the latest scheduled deadline at or before that request's time, processes that formal TICK, and returns its `MachineResult` and matching snapshot to the waiting request instead of processing a duplicate. The next automatic deadline is rebased to one full interval after the manual request, and subsequent overdue deadlines are still caught up. Manual TICKs between deadlines remain distinct inputs.

The timer processes overdue automatic deadlines in sequence while holding the lock. A delay until 180 seconds on a 60-second interval therefore submits TICKs at the 60-, 120-, and 180-second deadlines, taking the machine to its corresponding expired state. Reaching zero wall-clock remaining time does not replace these formal transitions or stop catch-up before three validity TICKs. Manual ticks before Start advance initialized timing metadata without starting scheduling; ticks while paused leave the timer paused and preserve its next-tick delay. Manual time values use the injected monotonic clock while running and remain frozen while paused or stopped.

Reset cancels the active timer task, awaits its completion, creates a fresh machine, and clears timing/history while preserving the selected interval. Application lifespan shutdown calls `ManualSession.shutdown()` and awaits all remaining manual timer tasks. This lifecycle is independent from `SessionManager` and the real-life `TimerService`.

## 8. Local API and session

FastAPI exposes separate user and developer endpoints:

- `POST /api/user/request-otp`
- `POST /api/user/resend`
- `POST /api/user/verify`
- `GET /api/user/status`
- `GET /api/developer/monitor`
- `POST /api/developer/reset`

It also exposes the independent Manual Input session:

- `GET /api/manual/status`
- `POST /api/manual/configure`
- `POST /api/manual/input`
- `POST /api/manual/reset`
- `POST /api/manual/timer/start`
- `POST /api/manual/timer/pause`
- `POST /api/manual/timer/resume`

The same FastAPI application serves the interface at `/` and its HTML, CSS, and vanilla JavaScript assets from `/static/`. The Real-Life user panel consumes user endpoints; its diagnostics panel consumes the monitor endpoint. Both read the same Real-Life session. Manual Input Mode uses its separate ManualSession endpoints and does not poll the Real-Life timer. The SVG and transition explorer use state and mapping data returned by the backend rather than a JavaScript transition table.

The application lifespan creates one `ManualSession` independently from `SessionManager`. Each `create_app()` lifespan receives its own ManualSession instance; shutdown stops and awaits both services independently.

The user endpoints do not return the generated OTP. Only the local developer monitor may display it, labeled `LOCAL DEMO ONLY`. Codes and submitted values are not written to event logs or persistent storage. The monitor obtains its 15 states and 75 state/input mappings directly from the Python machine definitions.

The manager owns a stable lock and replaces the session on developer reset. Reset invalidates and cancels the existing timer before constructing a new machine; callbacks must match both the current session identity and timer generation. Shutdown cancels timer tasks under the lock and awaits their completion after releasing it. Run the server with one Uvicorn worker because session state is in memory.

## 9. Current limitations and non-goals

The demonstrator does not include:

- Real SMS delivery, phone numbers, notifications, or account access control.
- Database persistence or production multi-worker session storage.
- An unlock transition or a formal reset input.

`VERIFIED` and `LOCKED` remain absorbing because that is what the formal tables define. Adding session reset or unlock behavior would require an explicit change to the formal input alphabet and transition/output tables and must not be introduced into the academic model without instructor approval.

The OTP is intentionally visible in the local developer monitor for demonstration only. This prototype is not production-secure and does not claim NIST compliance.

## 10. Source layout

```text
src/
├── adapters/
│   ├── demo_input_adapter.py
│   └── demo_output_adapter.py
├── application/
│   ├── manual_session.py
│   ├── demo_session.py
│   └── session_manager.py
├── services/
│   ├── otp_service.py
│   └── timer_service.py
├── web/
│   ├── app.py
│   ├── schemas.py
│   └── static/
│       ├── index.html
│       ├── app.js
│       └── styles.css
├── machine/
│   ├── states.py
│   ├── alphabets.py
│   ├── transitions.py
│   ├── outputs.py
│   └── mealy_machine.py
├── simulator/
│   └── cli.py
├── interfaces/
│   ├── input_adapter.py
│   └── output_adapter.py
└── integration/
    └── coordinator.py

tests/
├── test_manual_session.py
├── test_backend_services.py
├── test_web_api.py
├── test_transitions.py
├── test_outputs.py
├── test_mealy_machine.py
├── test_cli.py
├── test_scenarios.py
└── test_integration.py
```

## 11. Related formal documentation

- [Formal specification](FORMAL_SPECIFICATION.md) — the formal six-tuple, states, alphabets, transition/output tables, and limitations.
- [Complete state diagram](STATE_DIAGRAM.md) — the 15 states and 75 mappings.
- [Presentation-friendly state diagram](PRESENTATION_STATE_DIAGRAM.md) — the same formal model in a less crowded view.
- [Validation results](VALIDATION.md) — core validation and experimental integration-test results.
- [ManualSession timer architecture](MANUAL_SESSION_ARCHITECTURE.md) — independent ManualSession ownership, automatic timer lifecycle, controls, and concurrency rules.
