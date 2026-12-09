> **Experimental documentation notice**
>
> **Status: Experimental development notes only. This is not the official academic paper draft.**
>
> The material below this notice is retained as a development note from the experimental repository. It describes the Mealy machine and, in some sections, the experimental adapter contracts and integration coordinator. It is **not** the official academic paper draft and must not be treated as evidence that the submitted proposal included or approved those integration components.
>
> The formal machine remains unchanged. The adapter contracts, coordinator, and integration tests are optional experimental work maintained separately from the official Part 1 academic implementation. For the official paper, use the Part 1 documentation and the instructor-approved proposal as the scope references. Do not copy experimental integration material into the submission unless the instructor explicitly approves it.


# Related Literature and Methodology — Working Draft

**Purpose:** Working text for revising Sections II and V of the Group 5 project paper. It is based on the submitted proposal, the formal specification, and the implementation currently stored in this repository.

**Review status:** Draft for group and instructor review. Confirm the final required section names and formatting before copying it into the submission paper.

**Important formatting note:** This draft does not add a separate “Simulation” section. The CLI is treated as an implementation and testing interface; the validation evidence is described under the methodology.

---

# II. RELATED LITERATURE AND EXISTING WORKS

Finite-state modeling has been applied to authentication protocols to make their event-driven behavior explicit. Vollbrecht et al. (2005), in RFC 4137, describe state machines for the Extensible Authentication Protocol (EAP) peer and authenticator. The RFC presents illustrative state-machine models for EAP entities and shows how authentication behavior can be described through states, events, and actions. This provides a relevant example of representing authentication-protocol behavior as a state machine rather than only as procedural instructions.

Hegde, Jnanamurthy, and Singh (2012) model the Extensible Authentication Protocol as a finite-state machine involving an authenticator, EAP server, user, and user database. Their work represents exchanged messages as transitions, expresses the model in PROMELA, and uses the SPIN model checker to examine conformance with the protocol specification. Their study demonstrates the use of finite-state modeling and formal verification techniques in authentication-protocol analysis. The present project uses the same general modeling approach but focuses on OTP attempt management, replacement, expiration, and account lockout rather than the EAP protocol itself.

MITRE's Common Weakness Enumeration entry CWE-307 identifies improper restriction of excessive authentication attempts as a software weakness. When an authentication mechanism does not adequately restrict repeated failures, it may be exposed to automated guessing or brute-force attempts. This security concern supports the need to define explicit rules for how failed OTP submissions affect subsequent authentication attempts.

NIST Special Publication 800-63B-4 (Temoshok et al., 2025) provides a directly relevant requirement for out-of-band authentication: generating a new authentication secret must not reset the failed-authentication count. This requirement appears in Section 3.1.3.2, “Out-of-Band Verifiers.” It supports the central rule of the proposed Mealy machine: requesting or resending a replacement OTP must not erase the failed-attempt history represented by the current state. NIST also specifies a maximum completion period for out-of-band authentication and defines rate-limiting requirements. The three-attempt threshold and three-minute validity interval in this project are parameters selected by the proposal; they are not represented as exact values mandated by NIST.

The choice of SMS as an illustrative delivery channel must be distinguished from the attempt-management logic. NIST classifies PSTN-based out-of-band authentication as restricted in Sections 3.1.3.3 and 3.2.9. OWASP's Multifactor Authentication Cheat Sheet also cautions against using SMS or phone calls for applications involving financial risk. Accordingly, the present project retains the original proposal's `SEND_SMS` output label but does not recommend SMS/PSTN as the authenticator channel for a production financial application.

Taken together, these works provide the protocol-modeling and security context for the project. RFC 4137 and Hegde et al. demonstrate state-based representations of authentication protocols; CWE-307 identifies the risk of excessive authentication attempts; and NIST SP 800-63B-4 provides the requirement that replacement authentication secrets must not reset the failed-authentication count. The project applies these ideas to a finite-state model in which both failed-attempt level and remaining OTP validity are encoded in explicit states. Its particular focus is preserving the failed-attempt level across resend and expiration events.

## References

Hegde, M. S., Jnanamurthy, H. K., & Singh, S. (2012). Modelling and verification of extensible authentication protocol using SPIN model checker. *International Journal of Network Security & Its Applications, 4*(6), 81–98. https://doi.org/10.5121/ijnsa.2012.4606

MITRE. (n.d.). *CWE-307: Improper restriction of excessive authentication attempts*. Common Weakness Enumeration. https://cwe.mitre.org/data/definitions/307.html

OWASP Foundation. (n.d.). *Multifactor Authentication Cheat Sheet*. OWASP Cheat Sheet Series. https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html

Temoshok, D., Fenton, J. L., Choong, Y.-Y., Lefkovitz, N., Regenscheid, A., Galluzzo, R., & Richer, J. P. (2025). *Digital identity guidelines: Authentication and authenticator management (NIST Special Publication 800-63B-4)*. National Institute of Standards and Technology. https://doi.org/10.6028/NIST.SP.800-63B-4

Vollbrecht, J., Eronen, P., Petroni, N., & Ohba, Y. (2005). *State machines for Extensible Authentication Protocol (EAP) peer and authenticator (RFC 4137)*. Internet Engineering Task Force. https://doi.org/10.17487/RFC4137

---

# V. METHODOLOGY

## A. Project Design and Architecture

The project follows a model-based design approach in which an OTP attempt-management and account-lockout controller is represented as a Mealy finite-state transducer. The proposed machine is responsible for processing discrete authentication events, tracking failed-attempt history through its states, representing the remaining OTP validity interval, and producing the corresponding outputs.

The design separates the mathematical machine from the surrounding components. The architecture consists of the following parts:

1. **Mealy Machine Core** — maintains the current formal state and implements the transition function and output function. It receives one symbol from the defined input alphabet and determines the corresponding output and next state.
2. **Input Adapter Interface** — defines how an external source, such as a user interface, OTP comparator, or timer service, can translate an event into one of the five input symbols.
3. **Output Adapter Interface** — defines how a future external component can interpret the machine's output and perform the corresponding action.
4. **Integration Coordinator** — coordinates one input event at a time by obtaining an input from the input adapter, passing it to the Mealy machine, and forwarding the resulting machine output to the output adapter.
5. **CLI and Automated Tests** — provide a manual way to enter discrete input symbols and a repeatable way to check the machine's state and output behavior.

The OTP issuance and comparison mechanisms, external timer, notification delivery, and access-control actions are treated as existing or future external components. The current implementation defines adapter contracts and tests them using simulated adapters; it does not implement production SMS, OTP, timer, database, or network services.

The machine remains independent of these components. External events are translated into input symbols, while the machine's output symbols are interpreted by an output handler. This separation allows the core automaton to be reused without changing its formal transition or output tables.

## B. Finite Automaton Design

The proposed controller is formally represented by the Mealy six-tuple:

`M = (Q, Σ, Δ, δ, λ, q0)`

where:

- `Q` is the finite set of states.
- `Σ` is the input alphabet.
- `Δ` is the output alphabet.
- `δ: Q × Σ → Q` is the transition function.
- `λ: Q × Σ → Δ` is the output function.
- `q0 = idle` is the initial state.

The machine contains fifteen states. Nine active authentication states represent the combinations of three failed-attempt levels and three OTP validity intervals. Three additional expiration states preserve the corresponding failed-attempt level after an OTP expires. The remaining states are `idle`, `verified`, and `locked`.

The failed-attempt levels are represented as follows:

- `W0`: zero failed OTP submissions.
- `W1`: one failed OTP submission.
- `W2`: two failed OTP submissions.

The active OTP validity intervals are represented as follows:

- `T3`: three minutes remaining.
- `T2`: two minutes remaining.
- `T1`: one minute remaining.

The input alphabet contains five discrete events:

- `REQ_OTP`: request an initial OTP or request a replacement after expiration.
- `OTP_OK`: the external comparator confirms that the submitted OTP matches the currently issued OTP.
- `OTP_BAD`: the external comparator determines that the submitted OTP does not match.
- `RESEND`: request a replacement OTP while the current OTP is active.
- `TICK`: the external timing component signals the passage of a 60-second interval.

The output alphabet contains six symbols:

- `SEND_SMS`: instruct the existing OTP issuance component to issue or deliver an OTP.
- `GRANT_ACC`: grant access after successful verification.
- `DENY`: deny the current authentication attempt.
- `LOCK_WARN`: deny the current attempt and send a warning notification that one attempt remains.
- `LOCK_ACC`: deny the current attempt, send a notification, and lock the account.
- `NA`: perform no additional action.

`LOCK_WARN` and `LOCK_ACC` are composite output symbols with the meanings defined above. They are not accompanied by a separate `DENY` output at the same transition.

## C. Transition and Output Function Design

The transition and output functions are represented as separate mappings. For every state and input pair, the transition function determines exactly one next state, while the output function determines exactly one output symbol.

The transition rules include the following behaviors:

1. An initial `REQ_OTP` moves the machine from `idle` to `W0_T3`.
2. An incorrect OTP in a W0 state advances the machine to the corresponding W1 state.
3. An incorrect OTP in a W1 state advances the machine to the corresponding W2 state.
4. An incorrect OTP in any W2 state moves the machine to `locked`.
5. A correct OTP in any active state moves the machine to `verified`.
6. Each `TICK` advances the validity interval from T3 to T2, T2 to T1, and T1 to the corresponding expiration state.
7. A `RESEND` in an active state refreshes the validity interval to T3 while preserving the W level.
8. A `REQ_OTP` or `RESEND` in an expiration state returns the machine to the corresponding active T3 state while preserving W.
9. `REQ_OTP` in an active state is ignored and produces `NA`; an active replacement request is represented by `RESEND`.
10. The `verified` and `locked` states are absorbing. Every defined input in either state produces a self-loop and `NA`.

The transition table contains 75 mappings because the machine has 15 states and five inputs. The output table also contains 75 mappings because an output is defined for every state/input pair. The two functions are evaluated using the same pre-transition state and input before the machine updates its current state.

## D. Implementation Procedure

The formal model was implemented in Python 3.13 using the Python standard library. The source code is organized so that each formal component has a distinct responsibility:

- `states.py` defines the state set.
- `alphabets.py` defines the input and output symbols.
- `transitions.py` contains the transition mapping and transition lookup function.
- `outputs.py` contains the output mapping and output lookup function.
- `mealy_machine.py` combines the two functions and maintains the current formal state.
- `cli.py` provides a manual command-line interface for entering input symbols.
- `input_adapter.py` and `output_adapter.py` define the external adapter contracts.
- `coordinator.py` coordinates the transfer of one event through the machine and output handler.

For each input, the controller first stores the current state, obtains the output using the output function, obtains the next state using the transition function, and only then updates its current state. This order ensures that both mathematical functions use the same state and input pair.

The CLI accepts the five input symbols and displays the current state, received input, generated output, and next state. The commands `EXIT` and `QUIT` terminate the CLI and are not part of the machine's input alphabet. The CLI does not generate or compare actual OTP strings and does not send SMS messages.

## E. Validation Procedure and Recorded Outcome

The implementation was checked using Python's built-in `unittest` framework. Validation was divided into tests for the transition function, output function, machine controller, CLI behavior, the eleven official project scenarios, and the integration coordinator.

The eleven official scenarios compare complete state traces and output traces against the expected behavior defined in the proposal. These cases include successful authentication, failed-attempt progression, account lockout, resend after one or two failures, expiration at different failed-attempt levels, replacement after expiration, and the absorbing behavior of `verified` and `locked`.

The full automated test command is:

~~~powershell
python -m unittest discover -s tests -p "test_*.py" -v
~~~

The latest recorded run produced the following result:

| Test group | Passed |
|---|---:|
| Transition function | 11 |
| Output function | 8 |
| Machine controller | 4 |
| CLI behavior | 3 |
| Official scenarios A–K | 11 |
| Integration coordinator | 3 |
| **Total** | **40 / 40** |

The tests verify that the implementation follows the specified transition and output tables and that the attempt history is preserved through resend and expiration. They are implementation-level behavioral tests, not a separate formal model-checker proof or production security assessment.

The current implementation does not test actual OTP generation or comparison, SMS delivery, real timer scheduling, database persistence, network communication, or real access-control actions. The external components are represented by interfaces and simulated test adapters.

---

## Items the group must complete manually

- Confirm that the final paper's section numbering and heading style match the instructor's required format.
- Check whether the instructor wants all 40 test results summarized in the paper or only the 11 official scenarios.
- Insert the final state diagram and architecture diagram in the designated Methodology figures, with readable captions.
- Complete the Gantt chart using the group's actual planned and completed dates.
- Complete the contribution matrix using the group's actual contributions and agreed ratings. Do not copy placeholder ratings without group confirmation.
- Confirm that every in-text citation appears in the References section and that the required citation style is consistent.
