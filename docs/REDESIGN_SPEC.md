# OTP Mealy Machine Simulator — Redesign Specification

**Status:** Approved — implementation baseline
**Scope:** Frontend navigation, presentation, mode behavior, and the additive Python-owned Manual Input session/API around the existing Python machine and services. This specification does not change the formal machine or claim that proposed frontend or API behavior is already implemented.

## 1. Purpose and local-demo notice

Redesign the experimental simulator as a clean, educational local demonstration with two distinct experiences:

1. **Real-Life Mode** demonstrates an OTP authentication flow using the existing Python demo services and stateful user APIs.
2. **Manual Input Mode** lets a learner submit formal machine symbols directly and inspect the resulting transitions.

Clearly identify the entire application as a **local demonstration, not a production e-wallet authentication service**. Do not imply that it sends real SMS messages, authenticates real accounts, or is production-secure.

## 2. Visual design

- Use glacier blue, deep navy, and lemon yellow as the main colors.
- Use glacier blue for active states and interactive elements.
- Use lemon yellow for warnings and highlights.
- Use subtle, full panel borders consistently; avoid excessive accent borders.
- Keep the interface clean, minimal, and consistent across both modes and the transition table.

## 3. Navigation and page structure

Provide exactly two main navigation destinations:

- **Simulator**
- **Transition Table**

Remove the separate Scenarios, Execution History, About, and State Diagram destinations. The State Diagram belongs inside the Simulator and is visible in both modes. The transition table remains a separate destination.

Inside Simulator, provide two mutually exclusive views, **Real-Life Mode** and **Manual Input Mode**. Switching views must not reset or overwrite the other mode's session.

## 4. Real-Life Mode

### Purpose and layout

Demonstrate a local OTP authentication experience using the existing Python backend. Use two vertically stacked panels:

1. **User Authentication** — user-facing controls and feedback.
2. **Machine Diagnostics** — developer-facing transition and machine details.

### User Authentication panel

Include:

- OTP input field.
- Request OTP, Verify OTP, and Resend OTP actions.
- Time elapsed and time remaining.
- Authentication feedback and warnings.
- Clear expiration and lockout messages.

Never display the generated OTP in this panel or return it through a user-facing response. Verification must submit the entered code to the Python backend, which uses the existing OTP comparator to decide whether to process `OTP_OK` or `OTP_BAD`. Do not use frontend buttons that simply assert a valid or invalid result.

### Machine Diagnostics panel

Include:

- Transition trace and the current state, previous state, last input, and last output.
- Failed-attempt level derived from the formal machine state.
- Tick count and timer status or the latest timer event.
- Generated OTP, prominently labeled **LOCAL DEMO ONLY**.
- The complete live State Diagram.

The diagnostics panel may display the generated code from the developer monitor endpoint. Keep it separate from the user-facing panel.

Keep timer information organized to avoid duplication: the user panel displays elapsed and remaining time; diagnostics display tick count and timer status or the latest timer event, not another copy of the elapsed/remaining values.

Display timer values as follows:

- Before OTP issuance: elapsed and remaining validity are `--:--`.
- During an active OTP: show actual elapsed and remaining validity.
- After successful verification or account lockout: retain the frozen elapsed value, show timer status as **Stopped**, and mark remaining validity as not applicable.
- After expiration: show elapsed validity as `03:00` and remaining validity as `00:00`.

### Backend and timer behavior

Use the existing `SessionManager`, `DemoSession`, `OtpService`, `TimerService`, `IntegrationCoordinator`, and user/developer APIs. The real-life timer retains its existing 60-second `TICK` interval and three-minute validity period; it is not configurable through the manual-mode duration control.

The existing user endpoints are:

- `POST /api/user/request-otp`
- `POST /api/user/resend`
- `POST /api/user/verify`
- `GET /api/user/status`

The existing developer endpoints are:

- `GET /api/developer/monitor`
- `POST /api/developer/reset`

Use the user APIs for authentication actions and user-safe status. Use the developer monitor for machine diagnostics and the local-demo OTP. The existing timer service emits/catches up real-life ticks and the existing coordinator routes inputs through the machine.

#### Required additive API enhancement — not an existing capability

The current user status response exposes `tick_count`, `time_remaining_seconds`, and `time_until_next_tick_seconds`; it does not expose elapsed time. Add `time_elapsed_seconds` to both the user status response and developer monitor response. This is a required backend enhancement, not a field currently provided by the API.

While a timer is active, calculate elapsed validity from the existing `TimerService` monotonic clock and OTP issuance timestamp, not from `tick_count` alone, and cap it at 180 seconds. This requires a small `TimerService` enhancement: when `stop()` is called because of successful verification or account lockout, capture and preserve elapsed validity at that exact stop event (for example, in a stored frozen elapsed value). Subsequent status and monitor requests must return that frozen value rather than recomputing from the advancing clock. When expiration is reached, freeze elapsed validity at the real-life maximum of 180 seconds.

When a replacement OTP is successfully issued, reset elapsed validity to zero and start a new interval. When the demonstration session is reset, clear the OTP issuance timestamp and frozen elapsed value. Return `null` for `time_elapsed_seconds` when no OTP has ever been issued in the current session. The developer monitor must expose the same elapsed-time value through its response. This enhancement changes timer reporting only and must not change the formal machine.

## 5. Manual Input Mode

### Purpose and configuration

Manual Input Mode teaches the formal Mealy machine directly; it does not create, compare, or verify an OTP code.

Before a manual simulation starts, allow selection of a positive whole-number duration represented by one `TICK`. Default to **60 seconds**. Total validity is three times the selected duration. The selected duration is frozen after the first manual machine input is processed; changing it requires **Reset Simulation**, after which a new duration may be selected.

### Inputs

Display these five input controls together in one Inputs section:

- `REQ_OTP`
- `OTP_OK`
- `OTP_BAD`
- `RESEND`
- `TICK`

Do not introduce a second collapsible input toolbar. Each input must be submitted individually to the Python-owned manual session using `POST /api/manual/input`. The frontend must not implement a separate hardcoded JavaScript transition or output function.

The Manual Input Mode API is additive and implemented:

| Endpoint | Request | Behavior and response |
|---|---|---|
| `GET /api/manual/status` | None | Returns the current ManualSession snapshot. |
| `POST /api/manual/configure` | `{ "tick_duration_seconds": 30 }` | Configures the selected positive whole-number TICK duration before the first successfully processed input; returns the updated snapshot. |
| `POST /api/manual/input` | `{ "input": "OTP_BAD" }` | Processes exactly one formal input through the session's Python MealyMachine. Returns the actual transition result and the updated ManualSession snapshot. |
| `POST /api/manual/reset` | None | Resets only the ManualSession and returns its fresh snapshot. This is an out-of-band operation, not a formal machine input. |
| `POST /api/manual/timer/start` | None | Starts automatic TICK scheduling after `SEND_SMS` initializes a validity period. Returns the updated snapshot. |
| `POST /api/manual/timer/pause` | None | Pauses automatic TICK scheduling and preserves the time remaining until the next scheduled TICK. Returns the updated snapshot. |
| `POST /api/manual/timer/resume` | None | Resumes automatic TICK scheduling from the preserved interval remainder. Returns the updated snapshot. |

The input response contains the Python result (`previous_state`, `input`, `output`, and `next_state`) and the updated session snapshot, including the latest transition and ordered history with step numbers. The snapshot exposes current state, selected and frozen TICK durations, total validity when available, elapsed and remaining seconds, timer active state, timing status, timer status, time until the next TICK when applicable, active tick count, step count, latest transition, and transition history. Timer status is `not-issued`, `not-started`, `running`, `paused`, or `stopped`. The frontend submits configuration, inputs, timer controls, and reset requests, then presents the returned data; it does not supply or recreate the machine's current state.

The read-only `GET /api/simulator/model` endpoint is planned for the State Diagram and Transition Table to obtain the formal states and mappings from Python. It does not process inputs or mutate either session.

### Manual timer behavior

- Each manual `TICK` action corresponds to exactly one formal `TICK` transition; one action must not batch multiple transitions. At a race with the automatic scheduler, the action may reuse the matching automatic transition rather than process a duplicate.
- Each processed `TICK` advances the formal state according to the machine's existing transition function.
- Python's `ManualSession` owns the machine, timing metadata, timer task, latest transition, and transition history for Manual Input Mode. It processes inputs serially and returns the actual Python transition and updated snapshot.
- A successfully processed `SEND_SMS` initializes or restarts the manual validity period but leaves its timer `not-started`. Automatic scheduling begins only after the external **Start Timer** control.
- Start, Pause, and Resume are simulator controls, not formal machine inputs. Starting schedules one Python-owned `TICK` per frozen interval. Pausing cancels the scheduled task and preserves the remaining interval; resuming continues from that remainder.
- While the timer is running, elapsed validity advances from the injected monotonic clock and remaining validity counts down. Every overdue automatic deadline is processed in order through the Python MealyMachine and recorded in the ordered transition history. If execution is delayed until 180 seconds on a 60-second interval, the scheduler submits the 60-, 120-, and 180-second TICKs and reaches the corresponding expired state. Wall-clock remaining time reaching zero does not replace any formal TICK or stop catch-up before three validity TICKs.
- Before Start, a manual `TICK` advances initialized timing metadata by one logical interval without starting automatic scheduling. While paused, it advances simulation metadata but keeps the timer paused and leaves the preserved next-tick delay unchanged. After the timer stops, further TICK inputs still reach the formal machine, while timer metadata remains within its validity bounds and no longer advances.
- Manual and automatic inputs share one asyncio lock. If the manual request gets the lock first, its TICK is processed and the timer task is invalidated; the next automatic deadline is one full interval after the request. If the automatic scheduler gets the lock first, it claims a waiting manual request for the latest scheduled deadline at or before that request's time, then associates the resulting `MachineResult` and matching snapshot with the request. When the request obtains the lock, it receives that result instead of processing another TICK. The next automatic deadline is rebased to one full interval after the request; any subsequent overdue deadlines are still caught up. For a 60-second interval, requests at 65 and 90 seconds match the 60-second deadline; a request at 120 seconds matches the 120-second deadline. A stale timer callback cannot add another TICK for the claimed deadline.
- Once three `TICK` transitions expire the OTP, elapsed validity remains capped at the selected total duration and remaining validity remains exactly zero.
- The third `TICK` from an active T3 state follows the existing formal transition to the corresponding `expired_W0`, `expired_W1`, or `expired_W2` state.
- Further `TICK` inputs may still be processed by the formal machine to demonstrate its defined behavior, but they do not increase elapsed validity or produce negative remaining time.
- A `SEND_SMS` output caused by a formal resend initializes a fresh validity interval using the same frozen duration; automatic timing again waits for Start Timer.
- Display elapsed validity capped at the selected total duration, and remaining validity as `max(0, total validity - elapsed validity)`.

These are external simulation-time rules. They do not alter or replace the Python machine's transition semantics.

### Manual display

Show:

- Selected/frozen TICK duration.
- The single Inputs section.
- Transition Monitor.
- Failed-attempt level derived from the formal state, not from an independent counter.
- Elapsed validity and remaining validity.
- The complete live State Diagram.

Show these timer values once in Manual Input Mode; do not repeat identical elapsed or remaining values in separate cards.

## 6. Shared State Diagram

Render the same reusable State Diagram component within both Simulator modes. It must:

- Show all 15 formal states and the complete transition structure, not only visited transitions.
- Obtain formal state and transition/output mappings from the Python-backed model/API, not from an independently maintained frontend machine.
- Highlight the current state, previous state, and latest transition.
- Group transitions with the same source and destination where appropriate to reduce visual clutter, while preserving the grouped input/output labels.
- Update immediately after each processed input.

The diagram is a view of the formal model and current session result; it is not an alternate transition engine.

## 7. Transition Monitor

Use one shared Transition Monitor component in both modes. Its content is limited to:

- Transition trace.
- Current state.
- Previous state.
- Last input.
- Last output.

Do not repeat these fields in separate diagnostic cards or panels. Other mode-specific information (such as OTP feedback, timer values, failed-attempt level, tick count, or the developer-only generated code) may appear in its designated panel, but must not create redundant copies of the monitor fields. Keep elapsed and remaining timer values in their designated mode panels only; do not repeat identical timer values in separate cards.

## 8. Proposed frontend component structure

The following is a proposed organization of responsibilities, not a claim that these component names or boundaries already exist:

```text
ApplicationShell
├── LocalDemoNotice
├── MainNavigation
│   ├── Simulator
│   └── TransitionTable
└── SimulatorPage
    ├── ModeSelector
    ├── RealLifeMode
    │   ├── UserAuthenticationPanel
    │   └── MachineDiagnosticsPanel
    │       ├── TransitionMonitor (shared component)
    │       └── StateDiagram (shared component)
    └── ManualInputMode
        ├── ManualTimingConfiguration
        ├── InputsPanel
        ├── TransitionMonitor (shared component)
        └── StateDiagram (shared component)
```

`TransitionMonitor` and `StateDiagram` are reusable components composed into both modes, not children exclusive to Manual Input Mode. They receive the selected mode's session data. `RealLifeMode` and `ManualInputMode` use separate API adapters and presentation state; Python owns each mode's machine session. Switching views preserves both backend sessions and must not issue a reset. The Transition Table reads the formal mappings from the planned backend model endpoint rather than becoming another source of machine behavior.

## 9. Mode APIs and session separation

| Mode/view | Backend calls | Session/state responsibility |
|---|---|---|
| Real-Life user experience | Existing user request, resend, verify, and status endpoints | `SessionManager` owns the current `DemoSession`, which owns its own `MealyMachine`. The backend owns OTP generation/comparison and the automatic real-life timer. The user panel displays elapsed and remaining time. |
| Real-Life diagnostics | `GET /api/developer/monitor` | Reads the same Real-Life session; it is diagnostic-only and may expose the generated code labeled `LOCAL DEMO ONLY`. Displays tick count and timer status/latest timer event, without duplicating user-panel elapsed/remaining values. The response requires the additive `time_elapsed_seconds` enhancement described above. |
| Real-Life reset | `POST /api/developer/reset` | Replaces only the Real-Life demo session and resets its timer using `SessionManager.reset()`. |
| Manual Input Mode | `GET /api/manual/status`, `POST /api/manual/configure`, `POST /api/manual/input`, `POST /api/manual/reset`, and the Start/Pause/Resume timer controls | A Python `ManualSession` owns its independent `MealyMachine`, selected/frozen TICK duration, timer scheduling, elapsed/remaining timing metadata, and transition history. Automatic TICKs are processed and recorded by Python. |
| Transition Table | Planned `GET /api/simulator/model` | Displays formal mappings; it does not process inputs or mutate either mode's session. |

Real-Life Mode and Manual Input Mode must never share machine instances, history, timer metadata, or reset operations. Manual inputs must not call or reset the Real-Life `SessionManager`; Real-Life actions must not change the ManualSession's machine state, trace, selected duration, or timer display. Both sessions use the same formal machine implementation, but each owns a separate instance. The Python backend is authoritative for every transition; vanilla JavaScript submits configuration/input/reset requests and presents returned data without implementing machine behavior.

Both sessions are in memory and shared by clients using the same application process; they are not per-browser or per-user sessions. This is acceptable for a local, single-presenter academic demonstration, but the redesign must not claim multi-user isolation. Keep the existing single-worker deployment requirement.

## 10. Reset behavior

Both modes provide a clearly labeled **Reset Simulation** action, scoped to the currently active mode:

- **Real-Life Mode:** call `POST /api/developer/reset`. The existing manager invalidates the current OTP, resets its timer, and replaces the `DemoSession` with a fresh machine at `idle`. This is session replacement, not a formal machine input.
- **Manual Input Mode:** call `POST /api/manual/reset` to reset only the Python ManualSession to `idle`; clear its trace and latest transition, elapsed/remaining timer metadata, frozen duration, and active tick count. Preserve the selected TICK duration while making it configurable again, so the user may retain or choose a new duration. Do not call the Real-Life reset endpoint.

Neither reset adds an input symbol or changes the formal machine. Do not use reset to mutate the formal transition/output tables.

## 11. Formal machine invariants

**ABSOLUTELY PRESERVE THE EXISTING FORMAL SPECIFICATION.** The six-tuple remains:

`M = (Q, Σ, Δ, δ, λ, q0)`

The formal initial state `q0` remains `IDLE`. Each new `ManualSession` owns a new `MealyMachine` that starts at `IDLE`; subsequent inputs continue that Python-owned instance. The frontend does not send machine state or define a new initial state.

Preserve exactly:

- 15 states.
- 5 input symbols.
- 6 output symbols.
- 75 transition mappings.
- 75 output mappings.
- All existing transition and output behavior.

Start, Pause, Resume, and Reset are external simulator controls, not formal machine inputs. Manual TICK-duration configuration changes only external simulation timing. It does not change the formal machine's three TICK transitions, add a machine clock, or alter Python's transition/output functions. Python's `δ` and `λ` implementations remain the source of truth.

## 12. Implementation constraints and acceptance checks

- Keep the machine independent of frontend implementation details.
- Do not add a separate hardcoded JavaScript Mealy machine.
- Do not let a frontend failed-attempt counter control inputs or machine behavior. Any displayed level must be derived from the current formal state/result.
- Reuse existing backend services, APIs, and shared frontend components wherever possible.
- Do not describe a proposed behavior as an existing backend capability. In particular, adding `time_elapsed_seconds` to user status and developer monitor and the read-only simulator model endpoint remain required/planned enhancements. The ManualSession API and Python-owned timer controls are implemented. The existing Real-Life timer remains fixed at 60 seconds.
- Keep Manual Input Mode's machine, selected/frozen duration, timing metadata, and history in its independent Python `ManualSession`; do not make the frontend the source of truth for these values.
- Keep the generated OTP out of the user-facing panel and user API responses.
- Ensure that each mode's reset and actions leave the other mode unchanged.
- Ensure each manual input, including `TICK`, is processed by Python and that the UI reflects the returned result.
- Freeze the selected positive whole-number TICK duration after the first manual input; only reset allows a new selection. Only a successfully processed `SEND_SMS` starts or restarts its timer.
- Keep elapsed/remaining timer values in their designated display locations and avoid duplicate copies.
- Ensure the diagram always includes the full machine while updating its highlights on each result.
- Label the application as a local demonstration, not a production e-wallet authentication service.
