from contextlib import asynccontextmanager
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.application.manual_session import ManualSession, ManualSessionConflict
from src.application.real_life_session import (
    RealLifeSession,
    SessionConflict,
)
from src.machine.alphabets import InputSymbol, OutputSymbol
from src.machine.mealy_machine import MachineResult
from src.machine.outputs import OUTPUTS
from src.machine.states import State
from src.machine.transitions import TRANSITIONS
from src.web.schemas import (
    ActionResponse,
    MachineMappingResponse,
    MachineResultResponse,
    ManualDurationRequest,
    ManualInputRequest,
    ManualInputResponse,
    ManualSessionSnapshotResponse,
    ManualTransitionResponse,
    MonitorResponse,
    SimulatorModelResponse,
    UserStatusResponse,
    VerifyRequest,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(
    real_life_session_factory: Callable[[], RealLifeSession] = RealLifeSession,
    manual_session_factory: Callable[[], ManualSession] = ManualSession,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        real_life_session = real_life_session_factory()
        manual_session: ManualSession | None = None
        try:
            manual_session = manual_session_factory()
            application.state.real_life_session = real_life_session
            application.state.manual_session = manual_session
            yield
        finally:
            try:
                if manual_session is not None:
                    await manual_session.shutdown()
            finally:
                await real_life_session.shutdown()

    application = FastAPI(
        title="OTP Attempt Limiter — Local Demonstrator",
        description=(
            "Local-only OTP and account-lockout demonstration. "
            "Not for production authentication."
        ),
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def disable_static_caching(request: Request, call_next):
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    application.mount(
        "/static",
        StaticFiles(directory=STATIC_DIR),
        name="static",
    )

    @application.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @application.get(
        "/api/simulator/model",
        response_model=SimulatorModelResponse,
    )
    async def simulator_model() -> SimulatorModelResponse:
        return _build_simulator_model()

    @application.post(
        "/api/user/request-otp",
        response_model=ActionResponse,
    )
    async def request_otp(request: Request) -> ActionResponse:
        session = _real_life_session(request)
        status, result = await _run_action(session.request_otp)
        message = (
            "A simulated OTP was issued."
            if result.output == OutputSymbol.SEND_SMS
            else "The request was ignored by the current machine state."
        )
        return _action_response(message, status, result)

    @application.post("/api/user/resend", response_model=ActionResponse)
    async def resend(request: Request) -> ActionResponse:
        session = _real_life_session(request)
        status, result = await _run_action(session.resend)
        message = (
            "A replacement simulated OTP was issued."
            if result.output == OutputSymbol.SEND_SMS
            else "No replacement was issued in the current machine state."
        )
        return _action_response(message, status, result)

    @application.post("/api/user/verify", response_model=ActionResponse)
    async def verify(
        body: VerifyRequest,
        request: Request,
    ) -> ActionResponse:
        session = _real_life_session(request)
        try:
            status, result = await session.verify(body.code)
        except SessionConflict as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

        messages = {
            OutputSymbol.GRANT_ACC: "OTP accepted; demo access granted.",
            OutputSymbol.DENY: "OTP incorrect; attempt denied.",
            OutputSymbol.LOCK_WARN: (
                "OTP incorrect; warning issued that one attempt remains."
            ),
            OutputSymbol.LOCK_ACC: "OTP incorrect; demo account locked.",
        }
        message = messages.get(
            result.output,
            "The machine did not accept an authentication action.",
        )
        if status["otp_status"] == "expired":
            message = "OTP expired; the machine ignored the verification input."
        return _action_response(message, status, result)

    @application.get(
        "/api/user/status",
        response_model=UserStatusResponse,
    )
    async def user_status(request: Request) -> UserStatusResponse:
        session = _real_life_session(request)
        try:
            status = await session.user_status()
        except SessionConflict as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        return UserStatusResponse(**status)

    @application.get(
        "/api/developer/monitor",
        response_model=MonitorResponse,
    )
    async def developer_monitor(request: Request) -> MonitorResponse:
        session = _real_life_session(request)
        try:
            monitor = await session.developer_monitor()
        except SessionConflict as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        return MonitorResponse(**monitor)

    @application.post(
        "/api/developer/reset",
        response_model=MonitorResponse,
    )
    async def developer_reset(request: Request) -> MonitorResponse:
        session = _real_life_session(request)
        try:
            monitor = await session.reset()
        except SessionConflict as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        return MonitorResponse(**monitor)

    @application.get(
        "/api/manual/status",
        response_model=ManualSessionSnapshotResponse,
    )
    async def manual_status(
        request: Request,
    ) -> ManualSessionSnapshotResponse:
        snapshot = await _manual_session(request).snapshot()
        return ManualSessionSnapshotResponse(**snapshot)

    @application.post(
        "/api/manual/configure",
        response_model=ManualSessionSnapshotResponse,
    )
    async def manual_configure(
        body: ManualDurationRequest,
        request: Request,
    ) -> ManualSessionSnapshotResponse:
        try:
            snapshot = await _manual_session(
                request
            ).configure_tick_duration_with_snapshot(
                body.tick_duration_seconds
            )
        except ManualSessionConflict as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return ManualSessionSnapshotResponse(**snapshot)

    @application.post(
        "/api/manual/input",
        response_model=ManualInputResponse,
    )
    async def manual_input(
        body: ManualInputRequest,
        request: Request,
    ) -> ManualInputResponse:
        result, snapshot = await _manual_session(
            request
        ).process_with_snapshot(body.input)
        step = snapshot["step_count"]
        if not isinstance(step, int) or isinstance(step, bool):
            raise RuntimeError("The ManualSession returned an invalid step count.")
        return ManualInputResponse(
            transition=ManualTransitionResponse(
                previous_state=result.current_state.value,
                input=result.input_symbol.value,
                output=result.output.value,
                next_state=result.next_state.value,
                step=step,
            ),
            snapshot=ManualSessionSnapshotResponse(**snapshot),
        )

    @application.post(
        "/api/manual/reset",
        response_model=ManualSessionSnapshotResponse,
    )
    async def manual_reset(
        request: Request,
    ) -> ManualSessionSnapshotResponse:
        snapshot = await _manual_session(request).reset()
        return ManualSessionSnapshotResponse(**snapshot)

    @application.post(
        "/api/manual/timer/start",
        response_model=ManualSessionSnapshotResponse,
    )
    async def manual_timer_start(
        request: Request,
    ) -> ManualSessionSnapshotResponse:
        return await _manual_timer_control(
            _manual_session(request).start_timer,
        )

    @application.post(
        "/api/manual/timer/pause",
        response_model=ManualSessionSnapshotResponse,
    )
    async def manual_timer_pause(
        request: Request,
    ) -> ManualSessionSnapshotResponse:
        return await _manual_timer_control(
            _manual_session(request).pause_timer,
        )

    @application.post(
        "/api/manual/timer/resume",
        response_model=ManualSessionSnapshotResponse,
    )
    async def manual_timer_resume(
        request: Request,
    ) -> ManualSessionSnapshotResponse:
        return await _manual_timer_control(
            _manual_session(request).resume_timer,
        )

    return application


def _build_simulator_model() -> SimulatorModelResponse:
    return SimulatorModelResponse(
        initial_state=State.IDLE.value,
        states=[state.value for state in State],
        inputs=[symbol.value for symbol in InputSymbol],
        outputs=[symbol.value for symbol in OutputSymbol],
        mappings=[
            MachineMappingResponse(
                state=state.value,
                input=symbol.value,
                output=OUTPUTS[state][symbol].value,
                next_state=TRANSITIONS[state][symbol].value,
            )
            for state in State
            for symbol in InputSymbol
        ],
    )


async def _manual_timer_control(
    control: Callable[[], Awaitable[dict[str, object]]],
) -> ManualSessionSnapshotResponse:
    try:
        snapshot = await control()
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return ManualSessionSnapshotResponse(**snapshot)


def _real_life_session(request: Request) -> RealLifeSession:
    return request.app.state.real_life_session


def _manual_session(request: Request) -> ManualSession:
    return request.app.state.manual_session


async def _run_action(
    action: Callable[
        [],
        Awaitable[tuple[dict[str, object], MachineResult]],
    ],
) -> tuple[dict[str, object], MachineResult]:
    try:
        return await action()
    except SessionConflict as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


def _action_response(
    message: str,
    status: dict[str, object],
    result: MachineResult,
) -> ActionResponse:
    serialized_result = MachineResultResponse(
        previous_state=result.current_state.value,
        input=result.input_symbol.value,
        output=result.output.value,
        next_state=result.next_state.value,
    )
    return ActionResponse(
        message=message,
        status=UserStatusResponse(**status),
        last_result=serialized_result,
    )


app = create_app()
