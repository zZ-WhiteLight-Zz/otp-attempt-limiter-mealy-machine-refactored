import { API, requestJson } from "./api.js";
import { createDiagramController } from "./diagram.js";
import { createManualMode } from "./manual.js";
import { createRealLifeMode } from "./real-life.js";
import { createTransitionTable } from "./transition-table.js";

const nav = {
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
};

let activeSimulatorMode = "real-life";
let modelLoaded = false;
let modelLoading = false;

function isManualViewActive() {
  return !nav.simulatorView.hidden && activeSimulatorMode === "manual";
}

function updateActiveDiagramHighlights() {
  const session = activeSimulatorMode === "manual"
    ? manualMode.getSession()
    : realLifeMode.getMonitor();
  diagram.updateHighlights(session);
}

const transitionTable = createTransitionTable({
  onSelectMapping(mapping) {
    diagram.selectMapping(mapping);
    updateActiveDiagramHighlights();
  },
});

const diagram = createDiagramController({
  onSelectState(stateName) {
    transitionTable.setStateFilter(stateName);
  },
  onSelectMapping(mapping) {
    transitionTable.setSelectedMapping(mapping);
    updateActiveDiagramHighlights();
  },
});

const realLifeMode = createRealLifeMode({
  onMonitorUpdated(monitor) {
    if (!modelLoaded && !modelLoading) {
      void loadSimulatorModel();
    }
    transitionTable.setSession(monitor);
    updateActiveDiagramHighlights();
  },
  onResetSelection() {
    diagram.clearSelection();
    transitionTable.setSelectedMapping(null);
  },
});

const manualMode = createManualMode({
  isActive: isManualViewActive,
  onSessionUpdated() {
    updateActiveDiagramHighlights();
  },
});

function showMainView(view) {
  const simulatorVisible = view === "simulator";
  nav.simulatorView.hidden = !simulatorVisible;
  nav.transitionTableView.hidden = simulatorVisible;
  nav.simulatorNavButton.classList.toggle("is-active", simulatorVisible);
  nav.transitionTableNavButton.classList.toggle("is-active", !simulatorVisible);

  if (simulatorVisible) {
    nav.simulatorNavButton.setAttribute("aria-current", "page");
    nav.transitionTableNavButton.removeAttribute("aria-current");
  } else {
    nav.transitionTableNavButton.setAttribute("aria-current", "page");
    nav.simulatorNavButton.removeAttribute("aria-current");
  }
  manualMode.syncPolling();
}

function showSimulatorMode(mode) {
  const manualVisible = mode === "manual";
  activeSimulatorMode = manualVisible ? "manual" : "real-life";
  nav.realLifeMode.hidden = manualVisible;
  nav.manualMode.hidden = !manualVisible;
  nav.realLifeModeButton.classList.toggle("is-active", !manualVisible);
  nav.manualModeButton.classList.toggle("is-active", manualVisible);
  nav.realLifeModeButton.setAttribute("aria-selected", String(!manualVisible));
  nav.manualModeButton.setAttribute("aria-selected", String(manualVisible));

  if (manualVisible) {
    diagram.mountInside(nav.manualDiagramMount);
  } else {
    diagram.mountBefore(nav.monitorBottomGrid);
  }

  updateActiveDiagramHighlights();
  manualMode.syncPolling();
}

async function loadSimulatorModel() {
  if (modelLoading) return;
  modelLoading = true;
  try {
    const model = await requestJson(API.model);
    if (
      !model ||
      !Array.isArray(model.states) ||
      !Array.isArray(model.mappings)
    ) {
      throw new Error("The backend returned an invalid formal machine model.");
    }
    modelLoaded = true;
    diagram.render(model.states, model.mappings);
    transitionTable.setModel(model);
    updateActiveDiagramHighlights();
  } catch (error) {
    realLifeMode.setMonitorError(
      error.message || "Unable to load the formal machine model.",
    );
  } finally {
    modelLoading = false;
  }
}

nav.simulatorNavButton.addEventListener("click", () => {
  showMainView("simulator");
});
nav.transitionTableNavButton.addEventListener("click", () => {
  showMainView("transition-table");
});
nav.realLifeModeButton.addEventListener("click", () => {
  showSimulatorMode("real-life");
});
nav.manualModeButton.addEventListener("click", () => {
  showSimulatorMode("manual");
});

void loadSimulatorModel();
realLifeMode.start();
