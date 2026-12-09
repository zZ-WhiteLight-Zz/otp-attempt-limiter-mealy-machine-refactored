import {
  API,
  OUTPUT_MEANINGS,
  formatClock,
  formatTime,
  outputClass,
  requestJson,
} from "./api.js";

function eventTitle(entry) {
  if (entry.output === "SEND_SMS") {
    return entry.input === "RESEND"
      ? "Replacement OTP issued"
      : "OTP requested · simulated code issued";
  }
  if (entry.output === "GRANT_ACC") return "Authentication granted";
  if (entry.output === "DENY") return "Verification failed";
  if (entry.output === "LOCK_WARN") return "Warning notification issued";
  if (entry.output === "LOCK_ACC") return "Account locked · notification simulated";
  if (entry.input === "TICK" && entry.next_state.startsWith("expired_")) {
    return "OTP expired";
  }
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

function responseTone(output) {
  if (output === "GRANT_ACC") return "success";
  if (output === "LOCK_WARN") return "warning";
  if (output === "DENY" || output === "LOCK_ACC") return "error";
  return "info";
}

export function createRealLifeMode({ onMonitorUpdated, onResetSelection }) {
  const elements = {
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
    eventLog: document.querySelector("#eventLog"),
    outputActions: document.querySelector("#outputActions"),
    monitorError: document.querySelector("#monitorError"),
  };

  const state = {
    actionInFlight: false,
    polling: false,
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
  };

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
    elements.timerProgress.style.width =
      `${Math.max(0, Math.min(100, (remaining / 180) * 100))}%`;
  }

  function updateActionButtons() {
    const busy = state.actionInFlight;
    const isActive = state.userStatus?.otp_status === "active";
    elements.requestOtpBtn.disabled = busy;
    elements.replacementBtn.disabled = busy;
    elements.verifyBtn.disabled = busy || !isActive;
    elements.resendBtn.disabled = busy || !isActive;
    elements.resetBtn.disabled = busy;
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
    updateActionButtons();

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
    elements.outputMeaning.textContent =
      OUTPUT_MEANINGS[result.output] || "No additional action.";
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
    onMonitorUpdated?.(monitor);
  }

  function applySnapshots(userStatus, monitor) {
    const previousOtpStatus = state.userStatus?.otp_status;
    if (state.sessionId && state.sessionId !== monitor.session_id) {
      elements.otpInput.value = "";
      onResetSelection?.();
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
        setNotice(
          "Cannot connect to the local backend. Start the server and retry.",
          "error",
        );
      }
    } finally {
      state.polling = false;
    }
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

  async function resetDemo() {
    if (state.actionInFlight) return;
    if (!window.confirm("Reset the complete local demonstration session?")) return;
    state.actionInFlight = true;
    updateActionButtons();
    try {
      const monitor = await requestJson(API.reset, { method: "POST" });
      state.expectedResetSessionId = monitor.session_id;
      onResetSelection?.();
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

  function start() {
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
    void refreshSession();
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

  return {
    start,
    setMonitorError,
    getMonitor: () => state.monitor,
  };
}
