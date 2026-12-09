import assert from "node:assert/strict";
import test from "node:test";

import { renderManualSession } from "../src/web/static/js/manual.js";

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

  const manualState = {
    manualSession: null,
    manualActionInFlight: false,
    tickDurationDraftDirty: false,
    snapshotRevision: 0,
  };

  return {
    elements,
    manualState,
    render(snapshot) {
      renderManualSession(elements, manualState, snapshot);
    },
  };
}

function manualSnapshot({ frozenDuration = null, latestTransition = null } = {}) {
  return {
    current_state: frozenDuration === null ? "idle" : "W0_T3",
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
  const { elements, manualState, render } = createRenderContext();
  render(manualSnapshot());
  elements.manualTickDuration.value = "5";
  manualState.tickDurationDraftDirty = true;

  const transition = {
    previous_state: "idle",
    input: "REQ_OTP",
    output: "SEND_SMS",
    next_state: "W0_T3",
    step: 1,
  };
  render(manualSnapshot({
    frozenDuration: 60,
    latestTransition: transition,
  }));

  assert.equal(elements.manualTickDuration.value, "60");
  assert.equal(manualState.tickDurationDraftDirty, false);
  assert.equal(elements.manualTickDuration.disabled, true);
});

test("an unfrozen snapshot does not discard an unsaved duration draft", () => {
  const { elements, manualState, render } = createRenderContext();
  render(manualSnapshot());
  elements.manualTickDuration.value = "5";
  manualState.tickDurationDraftDirty = true;

  render(manualSnapshot());

  assert.equal(elements.manualTickDuration.value, "5");
  assert.equal(manualState.tickDurationDraftDirty, true);
});

test("a polling snapshot clears the draft when it detects a frozen duration", () => {
  const { elements, manualState, render } = createRenderContext();
  render(manualSnapshot());
  elements.manualTickDuration.value = "5";
  manualState.tickDurationDraftDirty = true;

  render(manualSnapshot({ frozenDuration: 60 }));

  assert.equal(elements.manualTickDuration.value, "60");
  assert.equal(manualState.tickDurationDraftDirty, false);
  assert.equal(elements.manualTickDuration.disabled, true);
});
