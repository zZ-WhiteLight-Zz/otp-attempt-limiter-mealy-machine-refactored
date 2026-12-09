# OTP Attempt Limiter — Mealy Machine Demonstrator

A local, educational demonstrator built around the **Group 5 OTP attempt-limiting Mealy machine**. The formal mathematical machine in `src/machine/` is unchanged from the Part 1 academic implementation; this repository wraps it in a standalone CLI simulator and a local FastAPI + native-ES-module web application with two modes:

1. **Real-Life Mode** — Simulates an OTP sign-in flow (request, verify, resend, expiration, lockout) paired with a live developer diagnostics monitor.
2. **Manual Input Mode** — Lets a learner or presenter feed the five formal input symbols directly into an independent Mealy machine, configure `TICK` duration (`1`–`3600` seconds), and optionally Start/Pause/Resume automatic ticks.

> **Local demonstration notice:** This application is a local educational prototype, **not** a production e-wallet authentication service. It does not send real SMS messages, connect to a database, authenticate real accounts, or claim NIST compliance.

**Course:** COSC 302 – Automata and Language Theory  
**Institution:** Polytechnic University of the Philippines – Sta. Mesa  
**Academic Year:** 2025–2026  
**Group:** 5  
**Python:** 3.13 (tested)

---

## 1. The Formal Mealy Machine (Center of the Project)

The core controller is defined in `src/machine/` as the deterministic Mealy finite-state transducer:

**M = (Q, Σ, Δ, δ, λ, q0)**

- **15 states** (`Q`) in `src/machine/states.py` (`idle`, 9 active `Wn_Tx` states, 3 `expired_Wn` states, `verified`, `locked`)
- **5 input symbols** (`Σ`) in `src/machine/alphabets.py` (`REQ_OTP`, `OTP_OK`, `OTP_BAD`, `RESEND`, `TICK`)
- **6 output symbols** (`Δ`) in `src/machine/alphabets.py` (`SEND_SMS`, `GRANT_ACC`, `DENY`, `LOCK_WARN`, `LOCK_ACC`, `NA`)
- **75 transition entries** (`δ`) in `src/machine/transitions.py`
- **75 output entries** (`λ`) in `src/machine/outputs.py`
- **Stateful controller** in `src/machine/mealy_machine.py` (`MealyMachine.process(input_symbol)`)

For every input, the machine evaluates **Current State + Input → Output + Next State** using the same pre-transition state before updating `_current_state`. Failed-attempt history is encoded directly in the state (`W0`, `W1`, `W2`), never in an auxiliary integer counter, and is preserved across resends and expirations.

Authoritative references:
- [docs/FORMAL_SPECIFICATION.md](docs/FORMAL_SPECIFICATION.md)
- [docs/STATE_DIAGRAM.md](docs/STATE_DIAGRAM.md) (all 75 transitions)
- [docs/PRESENTATION_STATE_DIAGRAM.md](docs/PRESENTATION_STATE_DIAGRAM.md) (slide-friendly view)
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (how the web demonstrator wraps the machine)
- [docs/VALIDATION.md](docs/VALIDATION.md) (automated test breakdown and scenarios A–K)

---

## 2. Quick Start

### Setup (Windows PowerShell)

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-test.txt
```

### Run the standalone CLI simulator (stdlib only)

```powershell
python main.py
```

Enter any of `REQ_OTP`, `OTP_OK`, `OTP_BAD`, `RESEND`, or `TICK` (case-insensitive). Enter `EXIT` or `QUIT` to stop.

### Run the local web demonstrator

Start Uvicorn with **one worker** (sessions are held in memory):

```powershell
python -m uvicorn src.web.app:app --host 127.0.0.1 --port 8000 --workers 1
```

Open `http://127.0.0.1:8000` (interactive OpenAPI docs at `http://127.0.0.1:8000/docs`).

### Run automated tests

```powershell
# Python suite (131 tests)
python -m unittest discover -s tests -p "test_*.py" -v

# JavaScript regression tests (3 tests)
node --test tests/test_manual_duration_draft.js
```

---

## 3. Local Web API

### Formal model endpoint

| Endpoint | Purpose |
|---|---|
| `GET /api/simulator/model` | One-time read-only export of the 15 states, 5 inputs, 6 outputs, and 75 transitions/outputs from `src/machine/`. |

### Real-Life Mode endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/user/request-otp` | Request an initial (or post-expiration replacement) simulated OTP. |
| `POST /api/user/resend` | Request a replacement OTP while active (preserves failed-attempt level). |
| `POST /api/user/verify` | Submit `{"code": "123456"}` for backend OTP comparison (`OTP_OK` vs `OTP_BAD`). |
| `GET /api/user/status` | Read user-visible state and timer fields (never returns the OTP). |
| `GET /api/developer/monitor` | Read live diagnostics, `LOCAL DEMO ONLY` OTP, event log, and output actions. |
| `POST /api/developer/reset` | Replace the in-memory Real-Life session (out-of-band; not a machine input). |

### Manual Input Mode endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/manual/status` | Read the independent ManualSession snapshot and transition history. |
| `POST /api/manual/configure` | Set `{"tick_duration_seconds": 30}` (`1`–`3600`) before the first processed input. |
| `POST /api/manual/input` | Process one formal input (`{"input": "TICK"}`) through the manual Mealy machine. |
| `POST /api/manual/reset` | Reset only the ManualSession to `idle` while preserving selected duration. |
| `POST /api/manual/timer/start` | Start automatic `TICK` scheduling after `SEND_SMS` initializes validity. |
| `POST /api/manual/timer/pause` | Pause automatic scheduling while preserving remaining delay. |
| `POST /api/manual/timer/resume` | Resume automatic scheduling from the preserved delay. |

---

## 4. Repository Structure

```text
├── main.py                                # CLI entry point
├── src/
│   ├── machine/                           # Unchanged formal 6-tuple core
│   │   ├── states.py
│   │   ├── alphabets.py
│   │   ├── transitions.py
│   │   ├── outputs.py
│   │   └── mealy_machine.py
│   ├── simulator/
│   │   └── cli.py                         # Standalone terminal simulator
│   ├── services/
│   │   ├── otp_service.py                 # 6-digit OTP generator & constant-time comparator
│   │   └── tick_scheduler.py              # Shared monotonic deadline/pause/cancel scheduler
│   ├── application/
│   │   ├── real_life_session.py           # Real-Life OTP flow around MealyMachine
│   │   └── manual_session.py              # Manual Input Mode flow around MealyMachine
│   └── web/
│       ├── app.py                         # FastAPI routes & lifespan
│       ├── schemas.py                     # Pydantic request/response models
│       └── static/
│           ├── index.html
│           ├── styles.css
│           └── js/                        # Native ES modules (zero build step)
│               ├── main.js
│               ├── api.js
│               ├── real-life.js
│               ├── manual.js
│               ├── diagram.js
│               └── transition-table.js
├── docs/                                  # Formal spec, diagrams, architecture, validation (+ archive/)
└── tests/                                 # 131 Python tests + 3 JS tests
```

---

## 5. Output Meanings

| Output | Meaning in the formal model |
|---|---|
| `SEND_SMS` | Instructs the external OTP issuance component to issue or deliver an OTP. |
| `GRANT_ACC` | Grants access after successful OTP verification. |
| `DENY` | Denies the current authentication attempt. |
| `LOCK_WARN` | Denies the current attempt and warns that one attempt remains. |
| `LOCK_ACC` | Denies the current attempt, issues a notification, and locks the account. |
| `NA` | No additional action. |

`LOCK_WARN` and `LOCK_ACC` are composite single-symbol outputs. The `SEND_SMS` label is retained from the approved formal alphabet and is not an endorsement of SMS/PSTN for production financial systems.
