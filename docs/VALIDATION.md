# Validation and Test Results — Experimental Repository

**Latest observed run:** December 7, 2026 (Asia/Manila)
**Python version:** Python 3.13.0  
**Observed result:** 65 tests passed.

> **Scope note:** The 37 core tests validate the unchanged Mealy machine and CLI. The 3 original integration tests validate the coordinator with simulated adapters. The 25 demonstrator tests exercise the local OTP, timer, session, API, and static-asset layers. These are implementation-level tests, not formal model checking, production security certification, or validation of real external services.

## 1. Test command

From the repository root, using the experimental repository's Python virtual environment:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```

Observed terminal summary:

```text
Ran 65 tests

OK
```

## 2. Test breakdown

| Test file / area | Passed | Classification | Purpose |
|---|---:|---|---|
| `test_transitions.py` | 11 | Core | Transition rules, table coverage, resend, expiration, lockout, absorbing states. |
| `test_outputs.py` | 8 | Core | Output mappings for initial, active, expired, verified, and locked states. |
| `test_mealy_machine.py` | 4 | Core | Initial state, single input, consecutive inputs, and invalid input rejection. |
| `test_cli.py` | 3 | Core | Consecutive CLI inputs, invalid input handling, and lowercase normalization. |
| `test_scenarios.py` | 11 | Core validation scenarios | Derived scenarios A–K, comparing complete state and output traces. |
| `test_integration.py` | 3 | Experimental | No-event behavior, forwarding one result, and preserving state through simulated adapters. |
| `test_backend_services.py` | 19 | Experimental backend | OTP format/comparison/replacement, output flows, expiration, fake-clock timer catch-up, stale callbacks, reset, and concurrency. |
| `test_web_api.py` | 6 | Experimental web | API privacy, one-time verification, reset, exact expiry, all 75 mappings, and frontend asset serving. |
| **Total** | **65** | **37 core + 3 coordinator + 25 demonstrator** | |

## 3. Validation scenarios A–K

These eleven scenarios are test cases derived from the formal Mealy machine. They exercise representative paths through the approved transition and output tables; they should not be described as eleven separately enumerated requirements from the proposal.

| Scenario | Input sequence | Expected output sequence | Final state |
|---|---|---|---|
| A — Successful verification | `REQ_OTP, OTP_OK` | `SEND_SMS, GRANT_ACC` | `VERIFIED` |
| B — One failure then success | `REQ_OTP, OTP_BAD, OTP_OK` | `SEND_SMS, DENY, GRANT_ACC` | `VERIFIED` |
| C — Two failed attempts | `REQ_OTP, OTP_BAD, OTP_BAD` | `SEND_SMS, DENY, LOCK_WARN` | `W2_T3` |
| D — Third failure locks account | `REQ_OTP, OTP_BAD, OTP_BAD, OTP_BAD` | `SEND_SMS, DENY, LOCK_WARN, LOCK_ACC` | `LOCKED` |
| E — Resend after one failure | `REQ_OTP, OTP_BAD, RESEND` | `SEND_SMS, DENY, SEND_SMS` | `W1_T3` |
| F — Resend after two failures | `REQ_OTP, OTP_BAD, OTP_BAD, RESEND` | `SEND_SMS, DENY, LOCK_WARN, SEND_SMS` | `W2_T3` |
| G — Expiration with zero failures | `REQ_OTP, TICK, TICK, TICK` | `SEND_SMS, NA, NA, NA` | `EXPIRED_W0` |
| H — Expiration after one failure | `REQ_OTP, OTP_BAD, TICK, TICK, TICK` | `SEND_SMS, DENY, NA, NA, NA` | `EXPIRED_W1` |
| I — Request replacement after expiration | `REQ_OTP, OTP_BAD, TICK, TICK, TICK, REQ_OTP` | `SEND_SMS, DENY, NA, NA, NA, SEND_SMS` | `W1_T3` |
| J — Expiration, resend, then lockout | `REQ_OTP, OTP_BAD, OTP_BAD, TICK, TICK, TICK, RESEND, OTP_BAD` | `SEND_SMS, DENY, LOCK_WARN, NA, NA, NA, SEND_SMS, LOCK_ACC` | `LOCKED` |
| K — Absorbing states | Reach `VERIFIED` and `LOCKED`; apply each of the five inputs in both states | `NA` for every input in both terminal states | `VERIFIED` / `LOCKED` |

## 4. Representative state traces

### Scenario E — Resend preserves one failure

```text
IDLE
  -- REQ_OTP / SEND_SMS --> W0_T3
  -- OTP_BAD / DENY -----> W1_T3
  -- RESEND / SEND_SMS --> W1_T3
```

The replacement OTP refreshes the validity interval, but the failed-attempt level remains `W1`.

### Scenario I — Expiration preserves one failure

```text
IDLE
  -- REQ_OTP / SEND_SMS --> W0_T3
  -- OTP_BAD / DENY -----> W1_T3
  -- TICK / NA ----------> W1_T2
  -- TICK / NA ----------> W1_T1
  -- TICK / NA ----------> EXPIRED_W1
  -- REQ_OTP / SEND_SMS -> W1_T3
```

The expired state preserves `W1`. Requesting a replacement does not return the machine to `W0`.

### Scenario J — Expiration and resend do not avoid lockout

```text
IDLE
  -- REQ_OTP / SEND_SMS --> W0_T3
  -- OTP_BAD / DENY -----> W1_T3
  -- OTP_BAD / LOCK_WARN -> W2_T3
  -- TICK / NA ----------> W2_T2
  -- TICK / NA ----------> W2_T1
  -- TICK / NA ----------> EXPIRED_W2
  -- RESEND / SEND_SMS --> W2_T3
  -- OTP_BAD / LOCK_ACC -> LOCKED
```

The `W2` failed-attempt level survives expiration and resend, so the next incorrect OTP locks the account.

## 5. Structural facts checked

- 15 defined states.
- 5 defined input symbols.
- 6 defined output symbols.
- 75 transition-table entries.
- 75 output-table entries.
- Every state has one transition and one output for each input symbol.
- Transition destinations belong to the defined state set.
- Every output-table value belongs to the output alphabet.

These facts are checked through the Python implementation and unit tests. This is not a separate formal model-checker proof.

## 6. Backend-test boundary

The three original integration tests exercise the coordinator with simulated adapters:

- No available event returns no result and does not change machine state.
- One available event is processed and the resulting `MachineResult` is forwarded to the output adapter.
- Consecutive events preserve the machine's existing failed-attempt history.

The backend tests use fake monotonic time and verify OTP comparison and replacement, single-use behavior, overdue-tick catch-up, exact-time expiration, stale timer suppression after resend/reset, and serialization of simultaneous timer and verification events. API tests verify that only the developer monitor returns the generated code and that diagram data comes from the machine's full state/input tables.

No test waits for three real minutes. No test establishes production security, real SMS delivery, external account control, persistence, or multi-worker deployment behavior.

## 7. Browser/manual verification

The local application was opened at `http://127.0.0.1:8000/` using the single-worker Uvicorn command.

Verified in the browser:

- The application loaded and the backend connection indicator became connected.
- The initial user panel showed Request OTP while the OTP-entry form remained hidden.
- The diagram rendered 15 state nodes, and the explorer contained 75 transition rows.
- Request and resend worked; the user panel did not display the developer monitor's code.
- Incorrect submissions advanced the formal state, showed the one-attempt warning, and reached lockout on the third incorrect submission.
- A correct code authenticated the session.
- Developer reset returned the same page to `idle` without a page reload.
- At 1440px viewport width the panels were side-by-side; at 390px they stacked vertically.

Expiration and exact-boundary behavior were verified through the fake-clock automated tests; the browser was not left open for three real minutes. No claim is made that every visual state was manually inspected across browsers.
