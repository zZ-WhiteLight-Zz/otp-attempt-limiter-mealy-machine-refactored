# Design Decisions and Clarifications

This file records clarifications made while translating the original proposal into an implementation-ready project. It distinguishes documentation corrections from changes to the mathematical model.

## D-001 — Preserve the original formal transition and output tables

**Decision:** Keep the 15-state transition table and 15-state output table exactly as supplied in the original proposal.

**Reason:** The tables define the approved mathematical model. Implementation must follow them rather than silently redesigning the automaton.

**Status:** Accepted.

## D-002 — Interpret LOCK_WARN as a composite output

**Decision:** `LOCK_WARN` means deny the current authentication attempt and send a warning notification that one attempt remains.

**Reason:** The output table contains `LOCK_WARN` as one output symbol. It is not necessary to emit a separate `DENY` output at the same transition.

**Status:** Clarified by project owner.

## D-003 — Interpret LOCK_ACC as a composite output

**Decision:** `LOCK_ACC` means deny the current authentication attempt, send a notification, and lock the account.

**Reason:** The output table contains `LOCK_ACC` as one output symbol. The external output handler interprets its composite meaning.

**Status:** Clarified by project owner.

## D-004 — Distinguish REQ_OTP and RESEND

**Decision:** In active states, `REQ_OTP` is ignored (self-loop, `NA`), while `RESEND` issues a replacement OTP and refreshes T3 while preserving W. In expired states, either `REQ_OTP` or `RESEND` returns to the corresponding active T3 state and outputs `SEND_SMS`.

**Reason:** This is the behavior defined by the original transition and output tables.

**Status:** Accepted.

## D-005 — Keep timing external

**Decision:** The machine receives discrete `TICK` inputs and does not maintain an internal clock or countdown. The external timing component starts/restarts its schedule when the output handler receives `SEND_SMS`.

**Reason:** The proposal explicitly excludes an internal clock and assumes an external timing component.

**Status:** Accepted.

## D-006 — Build a standalone automaton before external integration

**Decision:** Implement the mathematical Mealy machine as an independent Python component first. A CLI simulator and automated tests will use the same core. Input/output adapters will be designed so external components can be connected later without rewriting the automaton.

**Reason:** The project is an Automata Theory exercise, not a full e-wallet application. The core machine is the primary academic contribution.

**Status:** Accepted.

## D-007 — Use Δ consistently for the output alphabet

**Observation:** The original proposal labels the output alphabet subsection as `(Γ)` but then defines the set using `Δ`, and the six-tuple also uses `Δ`.

**Documentation correction:** Use `Σ` for the input alphabet and `Δ` for the output alphabet throughout. This corrects notation only; it does not change the model.

**Status:** Accepted.

## D-008 — Include idle explicitly in the state categories

**Observation:** The original proposal lists active, expiration, successful-authentication, and permanent-lockout categories, but does not explicitly include `idle` in that category list.

**Documentation correction:** Describe `idle` separately as the initial state. No state is added or removed.

**Status:** Accepted.

## D-009 — Align architecture action labels with the output alphabet

**Observation:** The architecture narrative uses labels such as `GRANT_ACCESS` and `LOCK_ACCOUNT`, while the formal output alphabet uses `GRANT_ACC` and `LOCK_ACC`.

**Documentation correction:** Use the formal output symbols in implementation and explain their external effects in prose. No alphabet changes are made.

**Status:** Accepted.

## D-010 — Keep verified and locked absorbing in this version

**Decision:** Do not add an unlock, reset, or new-session input. `verified` and `locked` remain absorbing states for all five defined inputs.

**Reason:** That is what the original proposal's transition and output tables specify. A future extension would require an explicit revision to the formal model.

**Status:** Accepted.


## D-011 — Treat SEND_SMS as the proposal's abstract output label, not an authenticator recommendation

**Decision:** Preserve `SEND_SMS` as the formal output symbol because it appears in the approved proposal. Clarify that the symbol describes the assumed external issuance action in this model and does not endorse SMS/PSTN as an appropriate authenticator for a real financial application.

**Reason:** NIST SP 800-63B-4 Section 3.1.3.2 says generating a new authentication secret must not reset the failed-authentication count and requires out-of-band authentication to complete within 10 minutes. Sections 3.1.3.3 and 3.2.9 describe restrictions on PSTN-based out-of-band authentication. Section 3.2.2 sets a general upper limit of 100 failed attempts for relevant authenticator types and allows lower limits. OWASP's Multifactor Authentication Cheat Sheet cautions against SMS/phone authentication for applications with financial risk. The proposal's three-failure threshold and three-minute validity period are project parameters, and the project does not implement NIST's full disablement/rebinding and recovery requirements.

**Effect on the model:** Documentation clarification only. No state, input, output, transition, or output-table entry is changed.

**Status:** Documented scope clarification; mathematical model unchanged.

## D-012 — Keep experimental integration separate from approved academic scope

**Decision:** The `InputAdapter` and `OutputAdapter` Protocol contracts, `IntegrationCoordinator`, and their three integration tests are maintained only in the separate experimental repository. The official Part 1 repository remains the academic implementation and contains the formal machine, CLI simulator, and 37 core tests.

**Reason:** The submitted proposal defines the Mealy machine and its interaction with assumed external OTP and timing components. The experimental adapters and coordinator explore a possible software boundary around that machine; they do not amend the proposal or establish new academic deliverables.

**Effect on the formal model:** None. The 15 states, 5 input symbols, 6 output symbols, 75 transition entries, and 75 output entries remain unchanged.

**Status:** Documented repository boundary.

## D-013 — Describe A–K as derived validation scenarios

**Decision:** Documentation in this repository refers to scenarios A–K as validation scenarios derived from the formal model, rather than implying that all eleven were individually specified as requirements in the submitted proposal.

**Reason:** The scenarios exercise representative paths through the defined transition and output tables. This wording describes their role in the implementation tests without changing the formal model or overstating the proposal's contents.

**Effect on the formal model:** None. Test inputs, expected state traces, expected outputs, and transition/output tables remain unchanged.

**Status:** Documentation clarification.
