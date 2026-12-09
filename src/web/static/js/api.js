export const MAX_TICK_DURATION_SECONDS = 3600;

export const API = {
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

export const OUTPUT_MEANINGS = {
  SEND_SMS: "Simulated OTP issuance. The code is generated and held by the backend.",
  GRANT_ACC: "Demonstration access granted; the OTP and timer are invalidated.",
  DENY: "The submitted code was incorrect. The active OTP remains available.",
  LOCK_WARN: "Attempt denied; a warning indicates one incorrect attempt remains.",
  LOCK_ACC: "Demonstration account locked; the OTP and timer are stopped.",
  NA: "No additional external action was performed.",
};

export async function requestJson(url, options = {}) {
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

export function formatClock(seconds) {
  const safe = Math.max(0, Math.floor(seconds));
  const minutes = Math.floor(safe / 60);
  const remainder = safe % 60;
  return `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
}

export function formatManualSeconds(seconds) {
  return `${formatClock(seconds)} (${seconds} seconds)`;
}

export function formatTime(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "—"
    : date.toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
}

export function outputClass(output) {
  if (output === "GRANT_ACC") return "output-success";
  if (output === "LOCK_WARN") return "output-warning";
  if (output === "DENY" || output === "LOCK_ACC") return "output-danger";
  return "";
}

export function outputTextClass(value) {
  if (value === "GRANT_ACC") return "output-grant";
  if (value === "LOCK_WARN") return "output-warn";
  if (value === "DENY" || value === "LOCK_ACC") return "output-deny";
  return "";
}

export function mappingLabel(mapping) {
  return `${mapping.input} / ${mapping.output}`;
}

export function mappingKey(mapping) {
  return [
    mapping.state,
    mapping.input,
    mapping.output,
    mapping.next_state,
  ].join("\u0000");
}

export function isSameMapping(left, right) {
  if (!left || !right) return false;
  return (
    left.state === (right.state || right.previous_state) &&
    left.input === right.input &&
    left.output === right.output &&
    left.next_state === right.next_state
  );
}
