from typing import Literal

from pydantic import BaseModel, Field, StrictInt

from src.application.manual_session import MAX_TICK_DURATION_SECONDS
from src.machine.alphabets import InputSymbol


class VerifyRequest(BaseModel):
    code: str


class ManualInputRequest(BaseModel):
    input: InputSymbol


class ManualDurationRequest(BaseModel):
    tick_duration_seconds: StrictInt = Field(
        gt=0,
        le=MAX_TICK_DURATION_SECONDS,
    )


class MachineMappingResponse(BaseModel):
    state: str
    input: str
    output: str
    next_state: str


class SimulatorModelResponse(BaseModel):
    initial_state: str
    states: list[str]
    inputs: list[str]
    outputs: list[str]
    mappings: list[MachineMappingResponse]


class MachineResultResponse(BaseModel):
    previous_state: str
    input: str
    output: str
    next_state: str


class UserStatusResponse(BaseModel):
    current_state: str
    authenticated: bool
    locked: bool
    otp_status: str
    timer_phase: str
    tick_count: int
    time_remaining_seconds: int | None
    time_until_next_tick_seconds: int | None
    time_elapsed_seconds: int | None


class ActionResponse(BaseModel):
    message: str
    status: UserStatusResponse
    last_result: MachineResultResponse | None


class MonitorResponse(UserStatusResponse):
    session_id: str
    failed_attempt_level: str
    demo_mode_label: str
    generated_otp: str | None
    last_result: MachineResultResponse | None
    output_actions: list[dict[str, str]]
    event_log: list[dict[str, object]]


class ManualTransitionResponse(BaseModel):
    previous_state: str
    input: str
    output: str
    next_state: str
    step: int


class ManualSessionSnapshotResponse(BaseModel):
    current_state: str
    selected_tick_duration_seconds: int
    frozen_tick_duration_seconds: int | None
    total_validity_seconds: int | None
    elapsed_seconds: int
    remaining_seconds: int | None
    timer_active: bool
    timing_status: Literal["not-issued", "known"]
    timer_status: Literal[
        "not-issued",
        "not-started",
        "running",
        "paused",
        "stopped",
    ]
    time_until_next_tick_seconds: int | None
    active_tick_count: int
    step_count: int
    latest_transition: ManualTransitionResponse | None
    transition_history: list[ManualTransitionResponse]


class ManualInputResponse(BaseModel):
    transition: ManualTransitionResponse
    snapshot: ManualSessionSnapshotResponse
