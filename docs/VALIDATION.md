# Validation and Test Results

**Python version:** Python 3.13  
**Node.js version:** Node 22  
**Latest verified result:** **131 Python tests passed** + **3 JavaScript tests passed** (**134 total**).

> **Scope note:** The 37 core tests validate the unchanged formal Mealy machine and CLI. The remaining automated tests cover the shared `TickScheduler`, `OtpService`, `RealLifeSession`, `ManualSession`, FastAPI routes (including `/api/simulator/model`), OTP privacy, and frontend draft-protection logic. These are implementation-level behavioral tests, not a formal model-checker proof or production security certification.

---

## 1. Test Commands

From the repository root:

```powershell
# Full Python suite (131 tests)
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v

# JavaScript regression tests (3 tests)
node --test tests/test_manual_duration_draft.js
```

---

## 2. Automated Test Breakdown

| Test file | Count | Area | What it verifies |
|---|---:|---|---|
| `tests/test_transitions.py` | 11 | Formal Core | All 75 transition entries, failure progression, resend preservation, expiration, lockout, absorbing states. |
| `tests/test_outputs.py` | 8 | Formal Core | All 75 output entries across initial, active, expired, verified, and locked states. |
| `tests/test_mealy_machine.py` | 4 | Formal Core | Initial state, single input, consecutive transitions, invalid symbol rejection. |
| `tests/test_cli.py` | 3 | Formal Core | CLI sequential inputs, invalid input handling, lowercase normalization. |
| `tests/test_scenarios.py` | 11 | Formal Core | Validation scenarios A–K comparing full state and output traces. |
| `tests/test_tick_scheduler.py` | 4 | Shared Service | Monotonic deadlines, rescheduling, pause/resume delay preservation, generation cancellation, shutdown. |
| `tests/test_backend_services.py` | 24 | Real-Life Backend | OTP generation/comparison/replacement, elapsed-time freezing, overdue-tick catch-up, stale timer suppression, reset, concurrency. |
| `tests/test_manual_session.py` | 41 | Manual Backend | Duration config (`1`–`3600`) and freezing, direct symbol processing, Start/Pause/Resume, manual/auto TICK race coalescing, overdue catch-up, independent resets. |
| `tests/test_web_api.py` | 25 | FastAPI Web Layer | `/api/simulator/model` completeness, live-only `/api/developer/monitor`, OTP privacy, one-time verification, manual endpoints, session isolation, lifespan shutdown, ES module asset serving. |
| `tests/test_manual_duration_draft.js` | 3 | Frontend JS | Unsaved manual duration draft preservation and clearing on freeze (direct ESM import from `js/manual.js`). |
| **Total** | **134** | **37 core + 94 backend/API + 3 JS** | |

---

## 3. Derived Validation Scenarios (A–K)

These eleven scenarios exercise representative paths through the formal transition and output tables:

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
| I — Replacement after expiration | `REQ_OTP, OTP_BAD, TICK, TICK, TICK, REQ_OTP` | `SEND_SMS, DENY, NA, NA, NA, SEND_SMS` | `W1_T3` |
| J — Expiration, resend, lockout | `REQ_OTP, OTP_BAD, OTP_BAD, TICK, TICK, TICK, RESEND, OTP_BAD` | `SEND_SMS, DENY, LOCK_WARN, NA, NA, NA, SEND_SMS, LOCK_ACC` | `LOCKED` |
| K — Absorbing states | Reach `VERIFIED` and `LOCKED`; apply all 5 inputs in both | `NA` for every input in both states | `VERIFIED` / `LOCKED` |

---

## 4. Structural Invariants Verified

- `src/machine/` and `src/simulator/` have zero behavioral or structural modifications relative to the baseline formal implementation.
- 15 defined states, 5 input symbols, 6 output symbols, 75 transition entries (`δ`), and 75 output entries (`λ`).
- `RESEND` and post-expiration `REQ_OTP` restore `T3` while preserving failed-attempt level `W`.
- `VERIFIED` and `LOCKED` self-loop with `NA` on every input.
- User API endpoints never expose the generated OTP; Real-Life and Manual sessions never mutate each other.
