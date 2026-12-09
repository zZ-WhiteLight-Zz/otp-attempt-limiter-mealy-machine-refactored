import {
  API,
  MAX_TICK_DURATION_SECONDS,
  OUTPUT_MEANINGS,
  formatManualSeconds,
  requestJson,
} from "./api.js";

const TIMER_STATUS_LABELS = {
  "not-issued": "Not issued",
  "not-started": "Not started",
  running: "Running",
  paused: "Paused",
  stopped: "Stopped",
};

export function updateManualControls(elements, manualState) {
  const busy = manualState.manualActionInFlight;
  const frozen =
    manualState.manualSession?.frozen_tick_duration_seconds !== null &&
    manualState.manualSession?.frozen_tick_duration_seconds !== undefined;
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

export function renderManualSession(elements, manualState, snapshot, onRendered) {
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
  elements.manualTimerStatus.textContent =
    TIMER_STATUS_LABELS[snapshot.timer_status] || "Unknown";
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

  updateManualControls(elements, manualState);
  onRendered?.(snapshot);
}

export function createManualMode({ isActive, onSessionUpdated }) {
  const elements = {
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

  function setNotice(message, kind = "info") {
    elements.manualNotice.textContent = message;
    elements.manualNotice.className = `manual-notice notice notice-${kind}`;
  }

  function applySnapshot(snapshot) {
    renderManualSession(elements, manualState, snapshot, onSessionUpdated);
  }

  async function pollSession() {
    if (
      !isActive() ||
      manualState.statusRequestInFlight ||
      manualState.manualActionInFlight
    ) {
      return;
    }

    manualState.statusRequestInFlight = true;
    const startingRevision = manualState.snapshotRevision;
    const startingViewGeneration = manualState.viewGeneration;
    try {
      const snapshot = await requestJson(API.manualStatus);
      if (
        isActive() &&
        !manualState.manualActionInFlight &&
        manualState.viewGeneration === startingViewGeneration &&
        manualState.snapshotRevision === startingRevision
      ) {
        const isInitialSnapshot = manualState.manualSession === null;
        applySnapshot(snapshot);
        if (isInitialSnapshot) {
          setNotice("Manual Input session loaded from the Python backend.", "info");
        }
      }
    } catch (error) {
      if (
        isActive() &&
        manualState.viewGeneration === startingViewGeneration &&
        !manualState.manualActionInFlight
      ) {
        setNotice(
          error.message || "Unable to refresh the Manual Input session.",
          "error",
        );
      }
    } finally {
      manualState.statusRequestInFlight = false;
      if (
        isActive() &&
        manualState.viewGeneration !== startingViewGeneration &&
        !manualState.manualActionInFlight
      ) {
        window.setTimeout(() => {
          void pollSession();
        }, 0);
      }
    }
  }

  function syncPolling() {
    if (isActive()) {
      if (manualState.pollingTimer === null) {
        manualState.viewGeneration += 1;
        void pollSession();
        manualState.pollingTimer = window.setInterval(() => {
          void pollSession();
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

  async function applyConfiguration(event) {
    event.preventDefault();
    if (manualState.manualActionInFlight) return;

    const duration = Number(elements.manualTickDuration.value);
    if (
      !Number.isSafeInteger(duration) ||
      duration <= 0 ||
      duration > MAX_TICK_DURATION_SECONDS
    ) {
      setNotice(
        `Enter a whole-number TICK duration between 1 and ${MAX_TICK_DURATION_SECONDS} seconds.`,
        "error",
      );
      elements.manualTickDuration.focus();
      return;
    }

    manualState.manualActionInFlight = true;
    updateManualControls(elements, manualState);
    try {
      const snapshot = await requestJson(API.manualConfigure, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tick_duration_seconds: duration }),
      });
      manualState.tickDurationDraftDirty = false;
      applySnapshot(snapshot);
      setNotice(
        `TICK duration configured to ${snapshot.selected_tick_duration_seconds} seconds.`,
        "success",
      );
    } catch (error) {
      setNotice(error.message || "Unable to configure the TICK duration.", "error");
    } finally {
      manualState.manualActionInFlight = false;
      updateManualControls(elements, manualState);
    }
  }

  async function submitInput(inputSymbol) {
    if (manualState.manualActionInFlight) return;
    manualState.manualActionInFlight = true;
    updateManualControls(elements, manualState);
    try {
      const response = await requestJson(API.manualInput, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ input: inputSymbol }),
      });
      applySnapshot(response.snapshot);
      setNotice(
        `Processed ${response.transition.input}: ${response.transition.output}.`,
        "success",
      );
    } catch (error) {
      setNotice(
        error.message || "Unable to process the Manual Input symbol.",
        "error",
      );
    } finally {
      manualState.manualActionInFlight = false;
      updateManualControls(elements, manualState);
    }
  }

  async function resetSimulation() {
    if (manualState.manualActionInFlight) return;
    if (!window.confirm("Reset only the Manual Input simulation?")) return;
    manualState.manualActionInFlight = true;
    updateManualControls(elements, manualState);
    try {
      const snapshot = await requestJson(API.manualReset, { method: "POST" });
      manualState.tickDurationDraftDirty = false;
      applySnapshot(snapshot);
      setNotice(
        "Manual simulation reset. The selected TICK duration is preserved.",
        "success",
      );
    } catch (error) {
      setNotice(
        error.message || "Unable to reset the Manual Input simulation.",
        "error",
      );
    } finally {
      manualState.manualActionInFlight = false;
      updateManualControls(elements, manualState);
    }
  }

  async function performTimerAction(endpoint, action) {
    if (manualState.manualActionInFlight) return;
    manualState.manualActionInFlight = true;
    updateManualControls(elements, manualState);
    try {
      const snapshot = await requestJson(endpoint, { method: "POST" });
      applySnapshot(snapshot);
      setNotice(`Manual timer ${action}.`, "success");
    } catch (error) {
      const message = error.status === 409
        ? `Timer action conflict: ${error.message}`
        : error.message || `Unable to ${action} the Manual timer.`;
      setNotice(message, "error");
    } finally {
      manualState.manualActionInFlight = false;
      updateManualControls(elements, manualState);
    }
  }

  elements.manualConfigurationForm.addEventListener("submit", (event) => {
    void applyConfiguration(event);
  });
  elements.manualTickDuration.addEventListener("input", () => {
    manualState.tickDurationDraftDirty = true;
  });
  for (const button of elements.manualInputButtons) {
    button.addEventListener("click", () => {
      void submitInput(button.dataset.manualInput);
    });
  }
  elements.manualResetBtn.addEventListener("click", () => {
    void resetSimulation();
  });
  elements.manualStartTimerBtn.addEventListener("click", () => {
    void performTimerAction(API.manualTimerStart, "started");
  });
  elements.manualPauseTimerBtn.addEventListener("click", () => {
    void performTimerAction(API.manualTimerPause, "paused");
  });
  elements.manualResumeTimerBtn.addEventListener("click", () => {
    void performTimerAction(API.manualTimerResume, "resumed");
  });

  return {
    syncPolling,
    getSession: () => manualState.manualSession,
  };
}
