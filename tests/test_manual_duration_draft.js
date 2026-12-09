const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const appSource = fs.readFileSync(
  path.join(__dirname, "..", "src", "web", "static", "app.js"),
  "utf8",
);

function extractFunction(name) {
  const declaration = `function ${name}(`;
  const start = appSource.indexOf(declaration);
  assert.notEqual(start, -1, `${name} is present in app.js`);

  const openBrace = appSource.indexOf("{", start);
  let depth = 0;
  for (let index = openBrace; index < appSource.length; index += 1) {
    if (appSource[index] === "{") depth += 1;
    if (appSource[index] === "}") {
      depth -= 1;
      if (depth === 0) return appSource.slice(start, index + 1);
    }
  }

  assert.fail(`${name} has a balanced function body`);
}

function createRenderContext() {
  const elements = new Proxy({}, {
    get(target, key) {
      if (!(key in target)) {
        target[key] = { disabled: false, hidden: false, textContent: "", value: "" };
      }
      return target[key];
    },
  });
  elements.manualInputButtons = [];

  const context = {
    elements,
    manualState: {
      manualSession: null,
      manualActionInFlight: false,
      tickDurationDraftDirty: false,
      snapshotRevision: 0,
    },
    OUTPUT_MEANINGS: { SEND_SMS: "OTP issued." },
    formatManualSeconds: (seconds) => `${seconds}s`,
    updateActiveDiagramHighlights() {},
  };
  vm.createContext(context);
  vm.runInContext(
    `${extractFunction("updateManualControls")}\n${extractFunction("renderManualSession")}`,
    context,
  );
  return context;
}

function manualSnapshot({ frozenDuration = null, latestTransition = null } = {}) {
  return {
    current_state: frozenDuration === null ? "IDLE" : "WAIT_OTP",
    selected_tick_duration_seconds: 60,
    frozen_tick_duration_seconds: frozenDuration,
    total_validity_seconds: frozenDuration === null ? null : 180,
    elapsed_seconds: 0,
    remaining_seconds: frozenDuration === null ? null : 180,
    timer_active: false,
    timing_status: frozenDuration === null ? "not-issued" : "known",
    timer_status: frozenDuration === null ? "not-issued" : "not-started",
    time_until_next_tick_seconds: null,
    active_tick_count: 0,
    step_count: latestTransition === null ? 0 : latestTransition.step,
    latest_transition: latestTransition,
  };
}

test("a successful input clears an unsaved duration draft when Python freezes 60 seconds", () => {
  const { elements, manualState, renderManualSession } = createRenderContext();
  renderManualSession(manualSnapshot());
  elements.manualTickDuration.value = "5";
  manualState.tickDurationDraftDirty = true;

  const transition = {
    previous_state: "IDLE",
    input: "REQ_OTP",
    output: "SEND_SMS",
    next_state: "WAIT_OTP",
    step: 1,
  };
  renderManualSession(manualSnapshot({
    frozenDuration: 60,
    latestTransition: transition,
  }));

  assert.equal(elements.manualTickDuration.value, "60");
  assert.equal(manualState.tickDurationDraftDirty, false);
  assert.equal(elements.manualTickDuration.disabled, true);
});

test("an unfrozen snapshot does not discard an unsaved duration draft", () => {
  const { elements, manualState, renderManualSession } = createRenderContext();
  renderManualSession(manualSnapshot());
  elements.manualTickDuration.value = "5";
  manualState.tickDurationDraftDirty = true;

  renderManualSession(manualSnapshot());

  assert.equal(elements.manualTickDuration.value, "5");
  assert.equal(manualState.tickDurationDraftDirty, true);
});

test("a polling snapshot clears the draft when it detects a frozen duration", () => {
  const { elements, manualState, renderManualSession } = createRenderContext();
  renderManualSession(manualSnapshot());
  elements.manualTickDuration.value = "5";
  manualState.tickDurationDraftDirty = true;

  renderManualSession(manualSnapshot({ frozenDuration: 60 }));

  assert.equal(elements.manualTickDuration.value, "60");
  assert.equal(manualState.tickDurationDraftDirty, false);
  assert.equal(elements.manualTickDuration.disabled, true);
});
