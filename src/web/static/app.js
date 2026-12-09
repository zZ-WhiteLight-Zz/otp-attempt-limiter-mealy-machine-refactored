const MAX_TICK_DURATION_SECONDS = 3600;

const API = {
  model: "/api/simulator/model",
  requestOtp: "/api/user/request-otp",
  resend: "/api/user/resend",
  verify: "/api/user/verify",
  userStatus: "/api/user/status",
  monitor: "/api/developer/monitor",
  reset: "/api/developer/reset",
  manualStatus: "/api/manual/status",
  manualConfigure: "/api/manual/configure",
  manualInput: "/api/manual/input",
  manualReset: "/api/manual/reset",
  manualTimerStart: "/api/manual/timer/start",
  manualTimerPause: "/api/manual/timer/pause",
  manualTimerResume: "/api/manual/timer/resume",
};

const OUTPUT_MEANINGS = {
  SEND_SMS: "Simulated OTP issuance. The code is generated and held by the backend.",
  GRANT_ACC: "Demonstration access granted; the OTP and timer are invalidated.",
  DENY: "The submitted code was incorrect. The active OTP remains available.",
  LOCK_WARN: "Attempt denied; a warning indicates one incorrect attempt remains.",
  LOCK_ACC: "Demonstration account locked; the OTP and timer are stopped.",
  NA: "No additional external action was performed.",
};

const state = {
  actionInFlight: false,
  polling: false,
  activeSimulatorMode: "real-life",
  model: null,
  userStatus: null,
  monitor: null,
  sessionId: null,
  expectedResetSessionId: null,
  notice: "Request an OTP to begin the demonstration.",
  noticeKind: "info",
  countdownBase: null,
  countdownAt: 0,
  nextTickBase: null,
  nextTickAt: 0,
  diagramSignature: "",
  selectedMapping: null,
  selectedEdge: null,
  zoom: 1,
  panX: 0,
  panY: 0,
  dragging: null,
};

const manualState = {
  manualSession: null,
  manualActionInFlight: false,
  tickDurationDraftDirty: false,
  statusRequestInFlight: false,
  snapshotRevision: 0,
  viewGeneration: 0,
  pollingTimer: null,
};

const elements = {
  simulatorNavButton: document.querySelector("#simulatorNavButton"),
  transitionTableNavButton: document.querySelector("#transitionTableNavButton"),
  simulatorView: document.querySelector("#simulatorView"),
  transitionTableView: document.querySelector("#transitionTableView"),
  realLifeModeButton: document.querySelector("#realLifeModeButton"),
  manualModeButton: document.querySelector("#manualModeButton"),
  realLifeMode: document.querySelector("#realLifeMode"),
  manualMode: document.querySelector("#manualMode"),
  monitorBottomGrid: document.querySelector(".monitor-bottom-grid"),
  manualDiagramMount: document.querySelector("#manualDiagramMount"),
  diagramSection: document.querySelector("#diagramSection"),
  manualNotice: document.querySelector("#manualNotice"),
  manualConfigurationForm: document.querySelector("#manualConfigurationForm"),
  manualTickDuration: document.querySelector("#manualTickDuration"),
  manualConfigureBtn: document.querySelector("#manualConfigureBtn"),
  manualDurationStatus: document.querySelector("#manualDurationStatus"),
  manualInputButtons: document.querySelectorAll("[data-manual-input]"),
  manualResetBtn: document.querySelector("#manualResetBtn"),
  manualStartTimerBtn: document.querySelector("#manualStartTimerBtn"),
  manualPauseTimerBtn: document.querySelector("#manualPauseTimerBtn"),
  manualResumeTimerBtn: document.querySelector("#manualResumeTimerBtn"),
  manualCurrentState: document.querySelector("#manualCurrentState"),
  manualSelectedDuration: document.querySelector("#manualSelectedDuration"),
  manualFrozenDuration: document.querySelector("#manualFrozenDuration"),
  manualElapsedTime: document.querySelector("#manualElapsedTime"),
  manualRemainingTime: document.querySelector("#manualRemainingTime"),
  manualTotalValidity: document.querySelector("#manualTotalValidity"),
  manualTimerStatus: document.querySelector("#manualTimerStatus"),
  manualTimeUntilNextTick: document.querySelector("#manualTimeUntilNextTick"),
  manualActiveTickCount: document.querySelector("#manualActiveTickCount"),
  manualStepCount: document.querySelector("#manualStepCount"),
  manualTransitionEmpty: document.querySelector("#manualTransitionEmpty"),
  manualLatestTransition: document.querySelector("#manualLatestTransition"),
  manualPreviousState: document.querySelector("#manualPreviousState"),
  manualLastInput: document.querySelector("#manualLastInput"),
  manualLastOutput: document.querySelector("#manualLastOutput"),
  manualNextState: document.querySelector("#manualNextState"),
  manualTransitionStep: document.querySelector("#manualTransitionStep"),
  manualOutputMeaning: document.querySelector("#manualOutputMeaning"),
  connectionPill: document.querySelector("#connectionPill"),
  userState: document.querySelector("#userState"),
  authStatus: document.querySelector("#authStatus"),
  userNotice: document.querySelector("#userNotice"),
  userTimerCard: document.querySelector("#userTimerCard"),
  userPhase: document.querySelector("#userPhase"),
  userTicks: document.querySelector("#userTicks"),
  userCountdown: document.querySelector("#userCountdown"),
  timerProgress: document.querySelector("#timerProgress"),
  requestOtpBtn: document.querySelector("#requestOtpBtn"),
  otpForm: document.querySelector("#otpForm"),
  otpInput: document.querySelector("#otpInput"),
  verifyBtn: document.querySelector("#verifyBtn"),
  resendBtn: document.querySelector("#resendBtn"),
  replacementBtn: document.querySelector("#replacementBtn"),
  resetBtn: document.querySelector("#resetBtn"),
  monitorOtp: document.querySelector("#monitorOtp"),
  monitorOtpStatus: document.querySelector("#monitorOtpStatus"),
  machineState: document.querySelector("#machineState"),
  attemptLevel: document.querySelector("#attemptLevel"),
  monitorPhase: document.querySelector("#monitorPhase"),
  monitorTicks: document.querySelector("#monitorTicks"),
  monitorRemaining: document.querySelector("#monitorRemaining"),
  monitorNextTick: document.querySelector("#monitorNextTick"),
  monitorAuth: document.querySelector("#monitorAuth"),
  previousState: document.querySelector("#previousState"),
  lastInput: document.querySelector("#lastInput"),
  lastOutput: document.querySelector("#lastOutput"),
  nextState: document.querySelector("#nextState"),
  lastOutputPill: document.querySelector("#lastOutputPill"),
  outputMeaning: document.querySelector("#outputMeaning"),
  stateDiagram: document.querySelector("#stateDiagram"),
  diagramLayer: document.querySelector("#diagramLayer"),
  diagramScroller: document.querySelector("#diagramScroller"),
  zoomInBtn: document.querySelector("#zoomInBtn"),
  zoomOutBtn: document.querySelector("#zoomOutBtn"),
  zoomResetBtn: document.querySelector("#zoomResetBtn"),
  selectedTransition: document.querySelector("#selectedTransition"),
  stateFilter: document.querySelector("#stateFilter"),
  mappingSearch: document.querySelector("#mappingSearch"),
  mappingRows: document.querySelector("#mappingRows"),
  mappingCount: document.querySelector("#mappingCount"),
  eventLog: document.querySelector("#eventLog"),
  outputActions: document.querySelector("#outputActions"),
  monitorError: document.querySelector("#monitorError"),
};

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    cache: "no-store",
    ...options,
    headers: {
      Accept: "application/json",
      ...(options.headers || {}),
    },
  });

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const detail = payload && typeof payload.detail === "string"
      ? payload.detail
      : `Request failed with status ${response.status}.`;
    const error = new Error(detail);
    error.status = response.status;
    throw error;
  }
  return payload;
}

function setConnection(online, message) {
  elements.connectionPill.classList.toggle("is-offline", !online);
  elements.connectionPill.lastChild.textContent = ` ${message}`;
}

function setNotice(message, kind = "info") {
  state.notice = message;
  state.noticeKind = kind;
  elements.userNotice.textContent = message;
  elements.userNotice.className = `notice notice-${kind}`;
}

function setMonitorError(message) {
  elements.monitorError.hidden = !message;
  elements.monitorError.textContent = message || "";
}

function showMainView(view) {
  const simulatorVisible = view === "simulator";
  elements.simulatorView.hidden = !simulatorVisible;
  elements.transitionTableView.hidden = simulatorVisible;
  elements.simulatorNavButton.classList.toggle("is-active", simulatorVisible);
  elements.transitionTableNavButton.classList.toggle("is-active", !simulatorVisible);
  if (simulatorVisible) {
    elements.simulatorNavButton.setAttribute("aria-current", "page");
    elements.transitionTableNavButton.removeAttribute("aria-current");
  } else {
    elements.transitionTableNavButton.setAttribute("aria-current", "page");
    elements.simulatorNavButton.removeAttribute("aria-current");
  }
  updateManualPolling();
}

function showSimulatorMode(mode) {
  const manualVisible = mode === "manual";
  state.activeSimulatorMode = manualVisible ? "manual" : "real-life";
  elements.realLifeMode.hidden = manualVisible;
  elements.manualMode.hidden = !manualVisible;
  elements.realLifeModeButton.classList.toggle("is-active", !manualVisible);
  elements.manualModeButton.classList.toggle("is-active", manualVisible);
  elements.realLifeModeButton.setAttribute("aria-selected", String(!manualVisible));
  elements.manualModeButton.setAttribute("aria-selected", String(manualVisible));

  if (manualVisible) {
    elements.manualDiagramMount.append(elements.diagramSection);
  } else if (
    elements.diagramSection.parentElement !==
    elements.monitorBottomGrid.parentElement
  ) {
    elements.monitorBottomGrid.before(elements.diagramSection);
  }

  updateActiveDiagramHighlights();
  updateManualPolling();
}

function setManualNotice(message, kind = "info") {
  elements.manualNotice.textContent = message;
  elements.manualNotice.className = `manual-notice notice notice-${kind}`;
}

function updateManualControls() {
  const busy = manualState.manualActionInFlight;
  const frozen = manualState.manualSession?.frozen_tick_duration_seconds !== null
    && manualState.manualSession?.frozen_tick_duration_seconds !== undefined;
  elements.manualTickDuration.disabled = busy || frozen;
  elements.manualConfigureBtn.disabled = busy || frozen;
  elements.manualResetBtn.disabled = busy;
  const timerStatus = manualState.manualSession?.timer_status;
  elements.manualStartTimerBtn.hidden = timerStatus !== "not-started";
  elements.manualPauseTimerBtn.hidden = timerStatus !== "running";
  elements.manualResumeTimerBtn.hidden = timerStatus !== "paused";
  elements.manualStartTimerBtn.disabled = busy;
  elements.manualPauseTimerBtn.disabled = busy;
  elements.manualResumeTimerBtn.disabled = busy;
  for (const button of elements.manualInputButtons) {
    button.disabled = busy;
  }
}

function isManualViewActive() {
  return !elements.simulatorView.hidden && state.activeSimulatorMode === "manual";
}

function updateManualPolling() {
  if (isManualViewActive()) {
    if (manualState.pollingTimer === null) {
      manualState.viewGeneration += 1;
      void pollManualSession();
      manualState.pollingTimer = window.setInterval(() => {
        void pollManualSession();
      }, 1000);
    }
    return;
  }

  if (manualState.pollingTimer !== null) {
    manualState.viewGeneration += 1;
    window.clearInterval(manualState.pollingTimer);
    manualState.pollingTimer = null;
  }
}

async function pollManualSession() {
  if (
    !isManualViewActive()
    || manualState.statusRequestInFlight
    || manualState.manualActionInFlight
  ) {
    return;
  }

  manualState.statusRequestInFlight = true;
  const startingRevision = manualState.snapshotRevision;
  const startingViewGeneration = manualState.viewGeneration;
  try {
    const snapshot = await requestJson(API.manualStatus);
    if (
      isManualViewActive()
      && !manualState.manualActionInFlight
      && manualState.viewGeneration === startingViewGeneration
      && manualState.snapshotRevision === startingRevision
    ) {
      const isInitialSnapshot = manualState.manualSession === null;
      renderManualSession(snapshot);
      if (isInitialSnapshot) {
        setManualNotice("Manual Input session loaded from the Python backend.", "info");
      }
    }
  } catch (error) {
    if (
      isManualViewActive()
      && manualState.viewGeneration === startingViewGeneration
      && !manualState.manualActionInFlight
    ) {
      setManualNotice(
        error.message || "Unable to refresh the Manual Input session.",
        "error",
      );
    }
  } finally {
    manualState.statusRequestInFlight = false;
    if (
      isManualViewActive()
      && manualState.viewGeneration !== startingViewGeneration
      && !manualState.manualActionInFlight
    ) {
      window.setTimeout(() => {
        void pollManualSession();
      }, 0);
    }
  }
}

function renderManualSession(snapshot) {
  manualState.manualSession = snapshot;
  manualState.snapshotRevision += 1;
  elements.manualCurrentState.textContent = snapshot.current_state;
  elements.manualSelectedDuration.textContent =
    `${snapshot.selected_tick_duration_seconds} seconds`;
  const frozen = snapshot.frozen_tick_duration_seconds;
  if (frozen !== null) {
    manualState.tickDurationDraftDirty = false;
  }
  if (!manualState.tickDurationDraftDirty) {
    elements.manualTickDuration.value = String(
      snapshot.selected_tick_duration_seconds,
    );
  }
  elements.manualFrozenDuration.textContent = frozen === null
    ? "Not frozen"
    : `${frozen} seconds`;
  elements.manualElapsedTime.textContent = snapshot.timing_status === "not-issued"
    ? "Not issued"
    : formatManualSeconds(snapshot.elapsed_seconds);
  elements.manualRemainingTime.textContent = snapshot.remaining_seconds === null
    ? "Not issued"
    : formatManualSeconds(snapshot.remaining_seconds);
  elements.manualTotalValidity.textContent = snapshot.total_validity_seconds === null
    ? "Not issued"
    : formatManualSeconds(snapshot.total_validity_seconds);
  const timerStatusLabels = {
    "not-issued": "Not issued",
    "not-started": "Not started",
    running: "Running",
    paused: "Paused",
    stopped: "Stopped",
  };
  elements.manualTimerStatus.textContent =
    timerStatusLabels[snapshot.timer_status] || "Unknown";
  elements.manualTimeUntilNextTick.textContent =
    snapshot.time_until_next_tick_seconds === null
      ? "—"
      : formatManualSeconds(snapshot.time_until_next_tick_seconds);
  elements.manualActiveTickCount.textContent = String(snapshot.active_tick_count);
  elements.manualStepCount.textContent = String(snapshot.step_count);
  elements.manualDurationStatus.textContent = frozen === null
    ? `Selected duration: ${snapshot.selected_tick_duration_seconds} seconds. It freezes after the first processed input.`
    : `TICK duration frozen at ${frozen} seconds. Reset Simulation to configure a new duration.`;

  const transition = snapshot.latest_transition;
  elements.manualTransitionEmpty.hidden = Boolean(transition);
  elements.manualLatestTransition.hidden = !transition;
  if (transition) {
    elements.manualPreviousState.textContent = transition.previous_state;
    elements.manualLastInput.textContent = transition.input;
    elements.manualLastOutput.textContent = transition.output;
    elements.manualNextState.textContent = transition.next_state;
    elements.manualTransitionStep.textContent = String(transition.step);
    elements.manualOutputMeaning.textContent =
      OUTPUT_MEANINGS[transition.output] || "No additional external action was performed.";
  }
  updateManualControls();
  updateActiveDiagramHighlights();
}

function formatManualSeconds(seconds) {
  return `${formatClock(seconds)} (${seconds} seconds)`;
}

async function applyManualConfiguration(event) {
  event.preventDefault();
  if (manualState.manualActionInFlight) return;
  const duration = Number(elements.manualTickDuration.value);
  if (
    !Number.isSafeInteger(duration)
    || duration <= 0
    || duration > MAX_TICK_DURATION_SECONDS
  ) {
    setManualNotice(
      `Enter a whole-number TICK duration between 1 and ${MAX_TICK_DURATION_SECONDS} seconds.`,
      "error",
    );
    elements.manualTickDuration.focus();
    return;
  }

  manualState.manualActionInFlight = true;
  updateManualControls();
  try {
    const snapshot = await requestJson(API.manualConfigure, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tick_duration_seconds: duration }),
    });
    manualState.tickDurationDraftDirty = false;
    renderManualSession(snapshot);
    setManualNotice(
      `TICK duration configured to ${snapshot.selected_tick_duration_seconds} seconds.`,
      "success",
    );
  } catch (error) {
    setManualNotice(
      error.message || "Unable to configure the TICK duration.",
      "error",
    );
  } finally {
    manualState.manualActionInFlight = false;
    updateManualControls();
  }
}

async function submitManualInput(inputSymbol) {
  if (manualState.manualActionInFlight) return;
  manualState.manualActionInFlight = true;
  updateManualControls();
  try {
    const response = await requestJson(API.manualInput, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ input: inputSymbol }),
    });
    renderManualSession(response.snapshot);
    setManualNotice(
      `Processed ${response.transition.input}: ${response.transition.output}.`,
      "success",
    );
  } catch (error) {
    setManualNotice(
      error.message || "Unable to process the Manual Input symbol.",
      "error",
    );
  } finally {
    manualState.manualActionInFlight = false;
    updateManualControls();
  }
}

async function resetManualSimulation() {
  if (manualState.manualActionInFlight) return;
  if (!window.confirm("Reset only the Manual Input simulation?")) return;
  manualState.manualActionInFlight = true;
  updateManualControls();
  try {
    const snapshot = await requestJson(API.manualReset, { method: "POST" });
    manualState.tickDurationDraftDirty = false;
    renderManualSession(snapshot);
    setManualNotice(
      "Manual simulation reset. The selected TICK duration is preserved.",
      "success",
    );
  } catch (error) {
    setManualNotice(
      error.message || "Unable to reset the Manual Input simulation.",
      "error",
    );
  } finally {
    manualState.manualActionInFlight = false;
    updateManualControls();
  }
}

async function performManualTimerAction(endpoint, action) {
  if (manualState.manualActionInFlight) return;
  manualState.manualActionInFlight = true;
  updateManualControls();
  try {
    const snapshot = await requestJson(endpoint, { method: "POST" });
    renderManualSession(snapshot);
    setManualNotice(`Manual timer ${action}.`, "success");
  } catch (error) {
    const message = error.status === 409
      ? `Timer action conflict: ${error.message}`
      : error.message || `Unable to ${action} the Manual timer.`;
    setManualNotice(message, "error");
  } finally {
    manualState.manualActionInFlight = false;
    updateManualControls();
  }
}

async function refreshSession() {
  if (state.polling || state.actionInFlight) return;
  state.polling = true;
  try {
    const [userStatus, monitor] = await Promise.all([
      requestJson(API.userStatus),
      requestJson(API.monitor),
    ]);
    applySnapshots(userStatus, monitor);
    setConnection(true, "Connected");
    setMonitorError("");
  } catch (error) {
    setConnection(false, "Backend unavailable");
    setMonitorError(error.message || "Unable to read the backend session.");
    if (!state.userStatus) {
      setNotice("Cannot connect to the local backend. Start the server and retry.", "error");
    }
  } finally {
    state.polling = false;
  }
}

function applySnapshots(userStatus, monitor) {
  const previousOtpStatus = state.userStatus?.otp_status;
  if (state.sessionId && state.sessionId !== monitor.session_id) {
    elements.otpInput.value = "";
    state.selectedMapping = null;
    state.selectedEdge = null;
    if (state.expectedResetSessionId !== monitor.session_id) {
      setNotice("A new demonstration session was detected.", "info");
    }
  }
  if (state.expectedResetSessionId === monitor.session_id) {
    state.expectedResetSessionId = null;
  }
  state.sessionId = monitor.session_id;
  state.userStatus = userStatus;
  state.monitor = monitor;
  if (
    previousOtpStatus === "expired" &&
    userStatus.otp_status === "active" &&
    state.notice.toLowerCase().includes("expired")
  ) {
    setNotice("A replacement OTP is active. Enter the new code to continue.", "info");
  }
  state.countdownBase = userStatus.time_remaining_seconds;
  state.countdownAt = performance.now();
  state.nextTickBase = monitor.time_until_next_tick_seconds;
  state.nextTickAt = performance.now();

  renderUser(userStatus);
  renderMonitor(monitor);
}

function renderUser(status) {
  elements.userState.textContent = status.current_state;
  elements.authStatus.className = "status-badge";
  if (status.authenticated) {
    elements.authStatus.textContent = "Authenticated";
    elements.authStatus.classList.add("status-success");
  } else if (status.locked) {
    elements.authStatus.textContent = "Locked";
    elements.authStatus.classList.add("status-error");
  } else if (status.otp_status === "expired") {
    elements.authStatus.textContent = "OTP expired";
    elements.authStatus.classList.add("status-warning");
  } else if (status.otp_status === "active") {
    elements.authStatus.textContent = "OTP active";
    elements.authStatus.classList.add("status-active");
  } else {
    elements.authStatus.textContent = "Not authenticated";
    elements.authStatus.classList.add("status-neutral");
  }

  const terminal = status.authenticated || status.locked;
  const active = status.otp_status === "active";
  const expired = status.otp_status === "expired";
  const untouched = status.otp_status === "none" && !terminal;

  elements.requestOtpBtn.hidden = !untouched;
  elements.replacementBtn.hidden = !expired;
  elements.otpForm.hidden = !active;
  elements.otpInput.disabled = !active;
  elements.verifyBtn.disabled = state.actionInFlight || !active;
  elements.resendBtn.disabled = state.actionInFlight || !active;
  elements.requestOtpBtn.disabled = state.actionInFlight;
  elements.replacementBtn.disabled = state.actionInFlight;

  elements.userTimerCard.hidden = !active && !expired;
  if (active || expired) {
    elements.userPhase.textContent = expired ? "EXPIRED" : status.timer_phase;
    elements.userTicks.textContent = `${status.tick_count} / 3 TICKS`;
    updateCountdown();
  }

  if (expired && !state.notice.toLowerCase().includes("expired")) {
    setNotice("This OTP has expired. Request a replacement to continue.", "warning");
  } else if (status.authenticated && !state.notice.toLowerCase().includes("granted")) {
    setNotice("Authentication accepted by the backend.", "success");
  } else if (status.locked && !state.notice.toLowerCase().includes("locked")) {
    setNotice("The demonstration account is locked.", "error");
  } else {
    elements.userNotice.textContent = state.notice;
    elements.userNotice.className = `notice notice-${state.noticeKind}`;
  }
}

function updateCountdown() {
  const status = state.userStatus;
  if (!status || state.countdownBase === null) {
    elements.userCountdown.textContent = "—:—";
    elements.timerProgress.style.width = "0%";
    return;
  }
  const elapsed = Math.floor((performance.now() - state.countdownAt) / 1000);
  const remaining = Math.max(0, state.countdownBase - elapsed);
  elements.userCountdown.textContent = formatClock(remaining);
  elements.timerProgress.style.width = `${Math.max(0, Math.min(100, (remaining / 180) * 100))}%`;
}

function renderMonitor(monitor) {
  elements.monitorOtp.textContent = monitor.generated_otp || "— — — — — —";
  elements.monitorOtpStatus.textContent = monitor.generated_otp
    ? `${monitor.otp_status.toUpperCase()} CODE · VISIBLE TO DEVELOPER ONLY`
    : "No active code";
  elements.machineState.textContent = monitor.current_state;
  elements.attemptLevel.textContent = monitor.failed_attempt_level;
  elements.monitorPhase.textContent = monitor.timer_phase;
  elements.monitorTicks.textContent = `${monitor.tick_count} / 3`;
  elements.monitorAuth.textContent = monitor.authenticated
    ? "Authenticated"
    : monitor.locked
      ? "Locked"
      : "Not authenticated";
  elements.monitorRemaining.textContent = monitor.time_remaining_seconds === null
    ? "—"
    : formatClock(monitor.time_remaining_seconds);
  elements.monitorNextTick.textContent = monitor.time_until_next_tick_seconds === null
    ? "—"
    : formatClock(monitor.time_until_next_tick_seconds);

  renderLastResult(monitor.last_result);
  renderEventLog(monitor.event_log || []);
  renderOutputActions(monitor.output_actions || []);

  updateActiveDiagramHighlights();
  if (!state.selectedMapping) {
    elements.selectedTransition.textContent =
      "Select a transition to inspect its source, input, output, and destination.";
  }
  renderMappingRows();
}

async function loadSimulatorModel() {
  try {
    const model = await requestJson(API.model);
    state.model = model;
    const signature = JSON.stringify([model.states, model.mappings]);
    if (signature !== state.diagramSignature) {
      state.diagramSignature = signature;
      renderDiagram(model.states, model.mappings);
    }
    updateActiveDiagramHighlights();
    renderMappingRows();
  } catch (error) {
    setMonitorError(error.message || "Unable to load the formal machine model.");
  }
}

function renderLastResult(result) {
  if (!result) {
    elements.previousState.textContent = "—";
    elements.lastInput.textContent = "—";
    elements.lastOutput.textContent = "—";
    elements.nextState.textContent = "—";
    elements.lastOutputPill.textContent = "—";
    elements.lastOutputPill.className = "output-pill";
    elements.outputMeaning.textContent = "No machine event has been processed yet.";
    return;
  }
  elements.previousState.textContent = result.previous_state;
  elements.lastInput.textContent = result.input;
  elements.lastOutput.textContent = result.output;
  elements.nextState.textContent = result.next_state;
  elements.lastOutputPill.textContent = result.output;
  elements.lastOutputPill.className = `output-pill ${outputClass(result.output)}`;
  elements.outputMeaning.textContent = OUTPUT_MEANINGS[result.output] || "No additional action.";
}

function renderEventLog(entries) {
  elements.eventLog.replaceChildren();
  if (!entries.length) {
    const empty = document.createElement("li");
    empty.className = "empty-log";
    empty.textContent = "Waiting for the first machine event…";
    elements.eventLog.append(empty);
    return;
  }

  for (const entry of entries) {
    const item = document.createElement("li");
    item.className = eventClass(entry);

    const topline = document.createElement("div");
    topline.className = "event-topline";
    const title = document.createElement("span");
    title.className = "event-title";
    title.textContent = eventTitle(entry);
    const time = document.createElement("time");
    time.className = "event-time";
    time.dateTime = entry.at;
    time.textContent = formatTime(entry.at);
    topline.append(title, time);

    const detail = document.createElement("div");
    detail.className = "event-detail";
    detail.textContent =
      `${entry.previous_state} → ${entry.input} / ${entry.output} → ${entry.next_state}`;
    item.append(topline, detail);
    elements.eventLog.append(item);
  }
  elements.eventLog.scrollTop = elements.eventLog.scrollHeight;
}

function eventTitle(entry) {
  if (entry.output === "SEND_SMS") {
    return entry.input === "RESEND" ? "Replacement OTP issued" : "OTP requested · simulated code issued";
  }
  if (entry.output === "GRANT_ACC") return "Authentication granted";
  if (entry.output === "DENY") return "Verification failed";
  if (entry.output === "LOCK_WARN") return "Warning notification issued";
  if (entry.output === "LOCK_ACC") return "Account locked · notification simulated";
  if (entry.input === "TICK" && entry.next_state.startsWith("expired_")) return "OTP expired";
  if (entry.input === "TICK") return "Timer TICK received";
  return "Machine event processed · no external action";
}

function eventClass(entry) {
  if (entry.output === "LOCK_ACC" || entry.output === "DENY") return "event-error";
  if (entry.output === "LOCK_WARN") return "event-warn";
  if (entry.output === "GRANT_ACC") return "event-success";
  if (entry.input === "TICK") return "event-tick";
  return "";
}

function renderOutputActions(actions) {
  elements.outputActions.replaceChildren();
  if (!actions.length) {
    const empty = document.createElement("p");
    empty.className = "empty-actions";
    empty.textContent = "No output actions yet.";
    elements.outputActions.append(empty);
    return;
  }
  for (const entry of actions) {
    const item = document.createElement("div");
    item.className = "output-action";
    const topline = document.createElement("div");
    topline.className = "event-topline";
    const title = document.createElement("span");
    title.className = "action-title";
    title.textContent = entry.action;
    const time = document.createElement("time");
    time.className = "action-time";
    time.dateTime = entry.at;
    time.textContent = formatTime(entry.at);
    topline.append(title, time);
    item.append(topline);
    elements.outputActions.append(item);
  }
  elements.outputActions.scrollTop = elements.outputActions.scrollHeight;
}

function getNodePositions(states) {
  const positions = new Map();
  const activeX = [340, 515, 690];
  for (let index = 0; index < states.length; index += 1) {
    let point;
    if (index === 0) {
      point = { x: 90, y: 300 };
    } else if (index >= 1 && index <= 3) {
      point = { x: activeX[index - 1], y: 130 };
    } else if (index >= 4 && index <= 6) {
      point = { x: activeX[index - 4], y: 300 };
    } else if (index >= 7 && index <= 9) {
      point = { x: activeX[index - 7], y: 470 };
    } else if (index >= 10 && index <= 12) {
      point = { x: 925, y: [130, 300, 470][index - 10] };
    } else if (index === 13) {
      point = { x: 1150, y: 230 };
    } else if (index === 14) {
      point = { x: 1150, y: 435 };
    } else {
      point = { x: 250 + (index % 5) * 180, y: 545 };
    }
    positions.set(states[index], point);
  }
  return positions;
}

function renderDiagram(states, mappings) {
  elements.diagramLayer.replaceChildren();
  const positions = getNodePositions(states);
  const groups = new Map();

  for (const mapping of mappings) {
    const key = `${mapping.state}\u0000${mapping.next_state}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(mapping);
  }

  let edgeIndex = 0;
  for (const [key, groupedMappings] of groups) {
    const [source, destination] = key.split("\u0000");
    const start = positions.get(source);
    const end = positions.get(destination);
    if (!start || !end) continue;

    const edge = document.createElementNS("http://www.w3.org/2000/svg", "g");
    edge.classList.add("edge-group");
    edge.dataset.source = source;
    edge.dataset.destination = destination;
    edge.dataset.edgeKey = key;
    edge.setAttribute("tabindex", "0");
    edge.setAttribute("role", "button");
    edge.setAttribute(
      "aria-label",
      groupedMappings.map(mappingLabel).join("; "),
    );

    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.classList.add("edge-path");
    let labelX;
    let labelY;
    if (source === destination) {
      const radius = 39;
      path.setAttribute(
        "d",
        `M ${start.x - 19} ${start.y - radius + 1} C ${start.x - 70} ${start.y - radius - 65}, ${start.x + 70} ${start.y - radius - 65}, ${start.x + 19} ${start.y - radius + 1}`,
      );
      labelX = start.x;
      labelY = start.y - radius - 52;
    } else {
      const dx = end.x - start.x;
      const dy = end.y - start.y;
      const length = Math.max(1, Math.hypot(dx, dy));
      const offset = ((edgeIndex % 3) - 1) * 25;
      const controlX = (start.x + end.x) / 2 - (dy / length) * offset;
      const controlY = (start.y + end.y) / 2 + (dx / length) * offset;
      path.setAttribute(
        "d",
        `M ${start.x} ${start.y} Q ${controlX} ${controlY} ${end.x} ${end.y}`,
      );
      labelX = (start.x + 2 * controlX + end.x) / 4;
      labelY = (start.y + 2 * controlY + end.y) / 4 - 7;
    }
    edge.append(path);

    const label = groupedMappings.length === 1
      ? mappingLabel(groupedMappings[0])
      : `${groupedMappings.length} mappings`;
    const labelWidth = Math.max(54, label.length * 5.2 + 13);
    const labelBackground = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    labelBackground.classList.add("edge-label-bg");
    labelBackground.setAttribute("x", String(labelX - labelWidth / 2));
    labelBackground.setAttribute("y", String(labelY - 8));
    labelBackground.setAttribute("width", String(labelWidth));
    labelBackground.setAttribute("height", "16");
    labelBackground.setAttribute("rx", "5");
    edge.append(labelBackground);

    const labelText = document.createElementNS("http://www.w3.org/2000/svg", "text");
    labelText.classList.add("edge-label");
    labelText.setAttribute("x", String(labelX));
    labelText.setAttribute("y", String(labelY + 3));
    labelText.textContent = label;
    edge.append(labelText);

    const tooltip = document.createElementNS("http://www.w3.org/2000/svg", "title");
    tooltip.textContent = groupedMappings.map(mappingLabel).join("\n");
    edge.append(tooltip);

    edge.addEventListener("click", () => selectEdge(key, groupedMappings));
    edge.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectEdge(key, groupedMappings);
      }
    });
    elements.diagramLayer.append(edge);
    edgeIndex += 1;
  }

  for (const name of states) {
    const point = positions.get(name);
    const node = document.createElementNS("http://www.w3.org/2000/svg", "g");
    node.classList.add("node");
    node.dataset.state = name;
    node.setAttribute("role", "button");
    node.setAttribute("tabindex", "0");
    node.setAttribute("aria-label", `State ${name}`);

    const shape = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    shape.classList.add("node-shape");
    shape.setAttribute("x", String(point.x - 48));
    shape.setAttribute("y", String(point.y - 22));
    shape.setAttribute("width", "96");
    shape.setAttribute("height", "44");
    shape.setAttribute("rx", "11");
    node.append(shape);

    const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
    label.classList.add("node-label");
    label.setAttribute("x", String(point.x));
    label.setAttribute("y", String(point.y + 1));
    label.textContent = name;
    node.append(label);

    if (name === "verified" || name === "locked") {
      node.classList.add("terminal");
      const subtitle = document.createElementNS("http://www.w3.org/2000/svg", "text");
      subtitle.classList.add("node-subtitle");
      subtitle.setAttribute("x", String(point.x));
      subtitle.setAttribute("y", String(point.y + 14));
      subtitle.textContent = "terminal";
      node.append(subtitle);
    }
    node.addEventListener("click", () => {
      elements.stateFilter.value = name;
      renderMappingRows();
    });
    node.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        elements.stateFilter.value = name;
        renderMappingRows();
      }
    });
    elements.diagramLayer.append(node);
  }

  populateStateFilter(states);
  state.zoom = 1;
  state.panX = 0;
  state.panY = 0;
  updateDiagramTransform();
}

function populateStateFilter(states) {
  const selected = elements.stateFilter.value;
  elements.stateFilter.replaceChildren();
  const allOption = document.createElement("option");
  allOption.value = "";
  allOption.textContent = "All states";
  elements.stateFilter.append(allOption);
  for (const name of states) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    elements.stateFilter.append(option);
  }
  if (states.includes(selected)) elements.stateFilter.value = selected;
}

function renderMappingRows() {
  const model = state.model;
  if (!model) return;
  const monitor = state.monitor;
  const filterState = elements.stateFilter.value;
  const search = elements.mappingSearch.value.trim().toLowerCase();
  const latest = monitor?.last_result || null;
  const rows = model.mappings.filter((mapping) => {
    const matchesState = !filterState || mapping.state === filterState;
    const searchable = [
      mapping.state,
      mapping.input,
      mapping.output,
      mapping.next_state,
    ].join(" ").toLowerCase();
    return matchesState && searchable.includes(search);
  });

  elements.mappingRows.replaceChildren();
  elements.mappingCount.textContent = `${rows.length} / ${model.mappings.length} mappings`;
  for (const mapping of rows) {
    const row = document.createElement("tr");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "mapping-row-button";
    button.dataset.mappingKey = mappingKey(mapping);
    if (monitor && mapping.state === monitor.current_state) button.classList.add("current-state");
    if (isSameMapping(mapping, state.selectedMapping)) button.classList.add("selected");
    if (latest && isSameMapping(mapping, latest)) button.classList.add("selected");

    for (const value of [
      mapping.state,
      mapping.input,
      mapping.output,
      mapping.next_state,
    ]) {
      const cell = document.createElement("span");
      cell.textContent = value;
      cell.className = outputTextClass(value);
      button.append(cell);
    }

    const cell = document.createElement("td");
    cell.colSpan = 4;
    cell.append(button);
    row.append(cell);
    button.addEventListener("click", () => selectMapping(mapping));
    elements.mappingRows.append(row);
  }
}

function selectEdge(key, mappings) {
  state.selectedEdge = key;
  state.selectedMapping = mappings[0];
  const labels = mappings.map(mappingLabel).join("  ·  ");
  elements.selectedTransition.textContent =
    `${mappings[0].state} → ${mappings[0].next_state}  |  ${labels}`;
  updateActiveDiagramHighlights();
  renderMappingRows();
}

function selectMapping(mapping) {
  state.selectedMapping = mapping;
  state.selectedEdge = `${mapping.state}\u0000${mapping.next_state}`;
  elements.selectedTransition.textContent =
    `${mapping.state}  ·  ${mapping.input} / ${mapping.output}  →  ${mapping.next_state}`;
  updateActiveDiagramHighlights();
  renderMappingRows();
}

function updateActiveDiagramHighlights() {
  const session = state.activeSimulatorMode === "manual"
    ? manualState.manualSession
    : state.monitor;
  updateDiagramHighlights(session);
}

function updateDiagramHighlights(session) {
  const latest = session
    ? session.latest_transition || session.last_result
    : null;
  for (const node of elements.diagramLayer.querySelectorAll(".node")) {
    node.classList.toggle(
      "current",
      node.dataset.state === session?.current_state,
    );
    node.classList.toggle(
      "previous",
      node.dataset.state === latest?.previous_state,
    );
  }
  const latestKey = latest
    ? `${latest.previous_state}\u0000${latest.next_state}`
    : null;
  for (const edge of elements.diagramLayer.querySelectorAll(".edge-group")) {
    edge.classList.toggle("latest", edge.dataset.edgeKey === latestKey);
    edge.classList.toggle("selected", edge.dataset.edgeKey === state.selectedEdge);
  }
}

function mappingLabel(mapping) {
  return `${mapping.input} / ${mapping.output}`;
}

function mappingKey(mapping) {
  return [
    mapping.state,
    mapping.input,
    mapping.output,
    mapping.next_state,
  ].join("\u0000");
}

function isSameMapping(left, right) {
  if (!left || !right) return false;
  return (
    left.state === (right.state || right.previous_state) &&
    left.input === right.input &&
    left.output === right.output &&
    left.next_state === right.next_state
  );
}

function outputClass(output) {
  if (output === "GRANT_ACC") return "output-success";
  if (output === "LOCK_WARN") return "output-warning";
  if (output === "DENY" || output === "LOCK_ACC") return "output-danger";
  return "";
}

function outputTextClass(value) {
  if (value === "GRANT_ACC") return "output-grant";
  if (value === "LOCK_WARN") return "output-warn";
  if (value === "DENY" || value === "LOCK_ACC") return "output-deny";
  return "";
}

function formatClock(seconds) {
  const safe = Math.max(0, Math.floor(seconds));
  const minutes = Math.floor(safe / 60);
  const remainder = safe % 60;
  return `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
}

function formatTime(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "—"
    : date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

async function performUserAction(endpoint, body = null) {
  if (state.actionInFlight) return;
  state.actionInFlight = true;
  updateActionButtons();
  try {
    const response = await requestJson(endpoint, {
      method: "POST",
      ...(body === null
        ? {}
        : {
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          }),
    });
    state.userStatus = response.status;
    setNotice(response.message, responseTone(response.last_result?.output));
    if (
      response.last_result?.output === "SEND_SMS" &&
      endpoint !== API.verify
    ) {
      elements.otpInput.value = "";
    }
    const monitor = await requestJson(API.monitor);
    if (endpoint === API.verify) elements.otpInput.value = "";
    applySnapshots(monitor, monitor);
    setConnection(true, "Connected");
    setMonitorError("");
    if (monitor.otp_status === "active" && endpoint !== API.verify) {
      elements.otpInput.focus();
    }
  } catch (error) {
    setNotice(error.message || "The request could not be completed.", "error");
    setMonitorError(error.message || "The request could not be completed.");
  } finally {
    state.actionInFlight = false;
    updateActionButtons();
    void refreshSession();
  }
}

function responseTone(output) {
  if (output === "GRANT_ACC") return "success";
  if (output === "LOCK_WARN") return "warning";
  if (output === "DENY" || output === "LOCK_ACC") return "error";
  return "info";
}

function updateActionButtons() {
  const busy = state.actionInFlight;
  elements.requestOtpBtn.disabled = busy;
  elements.replacementBtn.disabled = busy;
  elements.verifyBtn.disabled = busy || !state.userStatus || state.userStatus.otp_status !== "active";
  elements.resendBtn.disabled = busy || !state.userStatus || state.userStatus.otp_status !== "active";
  elements.resetBtn.disabled = busy;
}

async function resetDemo() {
  if (state.actionInFlight) return;
  if (!window.confirm("Reset the complete local demonstration session?")) return;
  state.actionInFlight = true;
  updateActionButtons();
  try {
    const monitor = await requestJson(API.reset, { method: "POST" });
    state.expectedResetSessionId = monitor.session_id;
    state.selectedMapping = null;
    state.selectedEdge = null;
    elements.otpInput.value = "";
    setNotice("A new demonstration session has started.", "info");
    applySnapshots(monitor, monitor);
    setConnection(true, "Connected");
    setMonitorError("");
  } catch (error) {
    setNotice(error.message || "The demo session could not be reset.", "error");
    setMonitorError(error.message || "The demo session could not be reset.");
  } finally {
    state.actionInFlight = false;
    updateActionButtons();
    void refreshSession();
  }
}

function installDiagramControls() {
  elements.zoomInBtn.addEventListener("click", () => changeZoom(1.2));
  elements.zoomOutBtn.addEventListener("click", () => changeZoom(1 / 1.2));
  elements.zoomResetBtn.addEventListener("click", () => {
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    updateDiagramTransform();
  });
  elements.diagramScroller.addEventListener("wheel", (event) => {
    event.preventDefault();
    changeZoom(event.deltaY < 0 ? 1.08 : 1 / 1.08);
  }, { passive: false });
  elements.stateDiagram.addEventListener("pointerdown", (event) => {
    if (event.target.closest(".node, .edge-group")) return;
    state.dragging = { x: event.clientX, y: event.clientY, panX: state.panX, panY: state.panY };
    elements.stateDiagram.setPointerCapture(event.pointerId);
  });
  elements.stateDiagram.addEventListener("pointermove", (event) => {
    if (!state.dragging) return;
    const scale = elements.stateDiagram.clientWidth / 1320 || 1;
    state.panX = state.dragging.panX + (event.clientX - state.dragging.x) / scale;
    state.panY = state.dragging.panY + (event.clientY - state.dragging.y) / scale;
    updateDiagramTransform();
  });
  elements.stateDiagram.addEventListener("pointerup", () => {
    state.dragging = null;
  });
  elements.stateDiagram.addEventListener("pointercancel", () => {
    state.dragging = null;
  });
}

function changeZoom(factor) {
  state.zoom = Math.max(0.65, Math.min(2.2, state.zoom * factor));
  updateDiagramTransform();
}

function updateDiagramTransform() {
  elements.diagramLayer.setAttribute(
    "transform",
    `translate(${state.panX} ${state.panY}) scale(${state.zoom})`,
  );
}

elements.requestOtpBtn.addEventListener("click", () => {
  void performUserAction(API.requestOtp);
});
elements.replacementBtn.addEventListener("click", () => {
  void performUserAction(API.requestOtp);
});
elements.resendBtn.addEventListener("click", () => {
  void performUserAction(API.resend);
});
elements.otpForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const code = elements.otpInput.value.trim();
  if (!/^\d{6}$/.test(code)) {
    setNotice("Enter exactly six digits before submitting.", "warning");
    elements.otpInput.focus();
    return;
  }
  void performUserAction(API.verify, { code });
});
elements.otpInput.addEventListener("input", () => {
  elements.otpInput.value = elements.otpInput.value.replace(/\D/g, "").slice(0, 6);
});
elements.resetBtn.addEventListener("click", () => {
  void resetDemo();
});
elements.simulatorNavButton.addEventListener("click", () => {
  showMainView("simulator");
});
elements.transitionTableNavButton.addEventListener("click", () => {
  showMainView("transition-table");
});
elements.realLifeModeButton.addEventListener("click", () => {
  showSimulatorMode("real-life");
});
elements.manualModeButton.addEventListener("click", () => {
  showSimulatorMode("manual");
});
elements.manualConfigurationForm.addEventListener("submit", (event) => {
  void applyManualConfiguration(event);
});
elements.manualTickDuration.addEventListener("input", () => {
  manualState.tickDurationDraftDirty = true;
});
for (const button of elements.manualInputButtons) {
  button.addEventListener("click", () => {
    void submitManualInput(button.dataset.manualInput);
  });
}
elements.manualResetBtn.addEventListener("click", () => {
  void resetManualSimulation();
});
elements.manualStartTimerBtn.addEventListener("click", () => {
  void performManualTimerAction(API.manualTimerStart, "started");
});
elements.manualPauseTimerBtn.addEventListener("click", () => {
  void performManualTimerAction(API.manualTimerPause, "paused");
});
elements.manualResumeTimerBtn.addEventListener("click", () => {
  void performManualTimerAction(API.manualTimerResume, "resumed");
});
elements.stateFilter.addEventListener("change", renderMappingRows);
elements.mappingSearch.addEventListener("input", renderMappingRows);
installDiagramControls();

window.setInterval(() => {
  updateCountdown();
  if (state.monitor) {
    const elapsed = Math.floor((performance.now() - state.nextTickAt) / 1000);
    const remaining = state.nextTickBase === null
      ? null
      : Math.max(0, state.nextTickBase - elapsed);
    elements.monitorNextTick.textContent = remaining === null
      ? "—"
      : formatClock(remaining);
  }
}, 250);
window.setInterval(() => {
  void refreshSession();
}, 1000);
void loadSimulatorModel();
void refreshSession();
