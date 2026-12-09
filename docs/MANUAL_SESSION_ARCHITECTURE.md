# ManualSession Timer Architecture

## Ownership and boundary

`ManualSession` owns one private `MealyMachine`, the selected and frozen TICK duration, timing metadata, transition history, and at most one automatic timer task. It is created independently from `SessionManager` in each FastAPI application lifespan. It does not share state, timer services, or reset operations with Real-Life Mode.

The timer is external simulator behavior. Start, Pause, Resume, and Reset do not become machine inputs. Every automatic or user-submitted machine symbol is processed by the same Python `MealyMachine` instance and recorded in the same ordered history.

## Timer lifecycle

The selected interval defaults to 60 seconds. Its value freezes on the first successfully processed machine input; the total validity is three times the frozen interval.

When a machine input produces `SEND_SMS`, the session initializes or restarts elapsed time, remaining validity, tick count, and the next interval metadata. Its status becomes `not-started`; this output does not start a task.

| Timer status | Behavior |
|---|---|
| `not-issued` | No `SEND_SMS` has initialized a validity period in this session. |
| `not-started` | A validity period exists, but automatic TICK scheduling has not started. |
| `running` | A single asyncio task submits one formal `TICK` per configured interval. Elapsed and remaining seconds are calculated from the injected monotonic clock. |
| `paused` | No automatic task is running. The delay remaining until the next TICK is preserved, and elapsed/remaining validity does not advance. |
| `stopped` | Validity expired or a terminal machine output stopped the timer. Further manual inputs still reach the formal machine, but do not change completed timer metadata. |

Start is valid after timer initialization. Pause saves the remaining delay and cancels the scheduled task. Resume schedules the next TICK after that saved delay. Repeated Start while running, Pause while paused, and Resume while running are idempotent; controls that are not valid for the current lifecycle return HTTP 409.

## Manual and automatic TICKs

A manual TICK action corresponds to exactly one formal TICK transition. It is processed directly through `MealyMachine.process()` unless it coincides with a scheduled automatic deadline, in which case the request reuses the result of that existing transition.

- **Before Start:** A manual TICK advances initialized timing metadata by one configured interval but does not start automatic scheduling.
- **While running:** If processed as an independent manual input, it advances the simulation and reschedules the next automatic deadline one full interval after the request. If it coincides with an already-due automatic deadline, the scheduler's matching TICK is reused instead, and that deadline is not processed twice.
- **While paused:** A manual TICK advances simulation timing metadata, leaves the timer paused, and does not change the preserved next-tick delay.
- **After stopping:** Further TICK inputs may still be processed by the formal machine, but timer metadata no longer advances and remains within the validity bounds.

Elapsed validity never exceeds total validity and remaining validity never falls below zero. The timer stops after the third validity TICK or a terminal machine condition, not merely because wall-clock remaining time reached zero. A formal `SEND_SMS` from a resend reinitializes the validity period but waits for Start again.

## Concurrency and task lifecycle

The session's `asyncio.Lock` serializes machine processing, snapshots, timing updates, history writes, and timer controls. The timer task sleeps asynchronously using an injectable `Sleep` function and reads time through an injectable monotonic `Clock`.

The manual/automatic race has two lock orderings:

1. **Manual request first:** The request is registered with its request time and scheduled deadline. It processes one TICK through the machine, cancels or invalidates the previous timer task, and schedules the next automatic TICK one full interval after the request. A stale callback cannot process another TICK.
2. **Automatic scheduler first:** The scheduler checks pending manual requests against their recorded request time and scheduled deadline. It matches a request to the latest scheduled deadline at or before that time, processes the corresponding formal TICK, and associates the `MachineResult` and snapshot from that transition with the request. When the request obtains the lock, it receives the associated result and does not process a second TICK. The next automatic deadline is rebased to one full interval after the manual request; any later overdue deadlines are still caught up.

Matching uses the latest scheduled deadline at or before the manual request time. With a 60-second interval, a request at 65 or 90 seconds matches the 60-second deadline; a request at 120 seconds matches the 120-second deadline. Manual requests between deadlines that do not match an already-due deadline remain independent inputs.

The scheduler catches up every overdue deadline in sequence while holding the lock. If a 60-second timer task is delayed until 180 seconds, it submits formal TICKs for the 60-, 120-, and 180-second deadlines, taking the machine to its corresponding expired state, then stops after the third validity TICK. Wall-clock expiration alone does not replace these machine transitions.

Timer generations invalidate stale callbacks. Reset cancels the current task under the lock, resets the machine and history, preserves the selected duration, then awaits task cancellation outside the lock. `shutdown()` prevents new scheduling, cancels and awaits all tracked timer tasks, and is called by the FastAPI lifespan.

Tests use a controllable fake clock/sleeper to exercise interval boundaries, pause/resume, reset, and races without waiting real time.

## API

| Method and path | Behavior |
|---|---|
| `GET /api/manual/status` | Read the current machine, timing, timer status, and history snapshot. |
| `POST /api/manual/configure` | Select a positive integer TICK duration before it freezes. |
| `POST /api/manual/input` | Process exactly one formal machine input and return its matching transition and snapshot. |
| `POST /api/manual/reset` | Reset only the manual session and preserve the selected duration. |
| `POST /api/manual/timer/start` | Start automatic scheduling for an initialized validity period. |
| `POST /api/manual/timer/pause` | Pause scheduling and preserve the remaining interval. |
| `POST /api/manual/timer/resume` | Resume scheduling from the preserved interval. |

Snapshots retain `timing_status` and `timer_active` and add `timer_status` plus `time_until_next_tick_seconds`. `timer_active` is true only while automatic scheduling is running. These controls do not alter Real-Life endpoints or contracts.

## Formal machine invariants

The formal six-tuple and its 15 states, 5 inputs, 6 outputs, 75 transition mappings, and 75 output mappings remain unchanged. Start, Pause, Resume, and Reset are external simulator controls, not formal machine inputs. The configured interval affects only external timing metadata and scheduling. Automatic timer events submit the existing `TICK` symbol through the existing Python machine interface; JavaScript does not implement transitions or outputs.
