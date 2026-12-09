import unittest
import asyncio

from httpx import ASGITransport, AsyncClient

from src.application.manual_session import (
    MAX_TICK_DURATION_SECONDS,
    ManualSession,
)
from src.application.real_life_session import RealLifeSession
from src.machine.alphabets import InputSymbol, OutputSymbol
from src.machine.outputs import OUTPUTS
from src.machine.states import State
from src.machine.transitions import TRANSITIONS
from src.web.app import create_app


class TestWebApi(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = create_app()
        self.lifespan = self.app.router.lifespan_context(self.app)
        await self.lifespan.__aenter__()
        self.client = AsyncClient(
            transport=ASGITransport(app=self.app),
            base_url="http://test",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.lifespan.__aexit__(None, None, None)

    async def test_user_api_never_exposes_generated_code(self):
        response = await self.client.post("/api/user/request-otp")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("generated_otp", response.json())
        self.assertNotIn("otp", response.json())
        self.assertEqual(response.json()["status"]["time_elapsed_seconds"], 0)

        monitor = await self.client.get("/api/developer/monitor")
        code = monitor.json()["generated_otp"]
        self.assertRegex(code, r"^\d{6}$")
        self.assertEqual(monitor.json()["demo_mode_label"], "LOCAL DEMO ONLY")
        self.assertEqual(monitor.json()["time_elapsed_seconds"], 0)

        status = await self.client.get("/api/user/status")
        self.assertEqual(status.status_code, 200)
        self.assertNotIn(code, status.text)
        self.assertNotIn(code, monitor.json()["event_log"].__str__())

    async def test_elapsed_time_api_field_tracks_and_freezes_for_user_and_monitor(self):
        now = [0.0]

        async def never_wake(_delay: float) -> None:
            await asyncio.Future()

        session = RealLifeSession(clock=lambda: now[0], sleep=never_wake)
        app = create_app(real_life_session_factory=lambda: session)
        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        )
        try:
            initial = await client.get("/api/user/status")
            self.assertIsNone(initial.json()["time_elapsed_seconds"])

            request = await client.post("/api/user/request-otp")
            self.assertEqual(request.json()["status"]["time_elapsed_seconds"], 0)
            self.assertNotIn("generated_otp", request.json())

            now[0] = 37.8
            user_status = await client.get("/api/user/status")
            monitor = await client.get("/api/developer/monitor")
            self.assertEqual(user_status.json()["time_elapsed_seconds"], 37)
            self.assertEqual(monitor.json()["time_elapsed_seconds"], 37)

            code = monitor.json()["generated_otp"]
            now[0] = 48.2
            verified = await client.post(
                "/api/user/verify",
                json={"code": code},
            )
            self.assertEqual(
                verified.json()["status"]["time_elapsed_seconds"],
                48,
            )
            self.assertNotIn(code, verified.text)

            now[0] = 100.0
            stopped_user_status = await client.get("/api/user/status")
            stopped_monitor = await client.get("/api/developer/monitor")
            self.assertEqual(
                stopped_user_status.json()["time_elapsed_seconds"],
                48,
            )
            self.assertEqual(stopped_monitor.json()["time_elapsed_seconds"], 48)
        finally:
            await client.aclose()
            await lifespan.__aexit__(None, None, None)

    async def test_api_verifies_correct_code_and_prevents_reuse(self):
        await self.client.post("/api/user/request-otp")
        code = (
            await self.client.get("/api/developer/monitor")
        ).json()["generated_otp"]

        response = await self.client.post(
            "/api/user/verify",
            json={"code": code},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["last_result"]["output"],
            "GRANT_ACC",
        )
        self.assertNotIn(code, response.text)

        replay = await self.client.post(
            "/api/user/verify",
            json={"code": code},
        )
        self.assertEqual(replay.status_code, 409)

    async def test_simulator_model_endpoint_contains_all_machine_definitions(self):
        response = await self.client.get("/api/simulator/model")
        model = response.json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(model["initial_state"], State.IDLE.value)
        self.assertEqual(model["states"], [state.value for state in State])
        self.assertEqual(model["inputs"], [symbol.value for symbol in InputSymbol])
        self.assertEqual(model["outputs"], [symbol.value for symbol in OutputSymbol])
        self.assertEqual(len(model["mappings"]), 75)
        expected = {
            (
                state.value,
                symbol.value,
                OUTPUTS[state][symbol].value,
                TRANSITIONS[state][symbol].value,
            )
            for state in State
            for symbol in InputSymbol
        }
        actual = {
            (
                item["state"],
                item["input"],
                item["output"],
                item["next_state"],
            )
            for item in model["mappings"]
        }
        self.assertEqual(actual, expected)

    async def test_monitor_focuses_on_live_session_without_static_mappings(self):
        response = await self.client.get("/api/developer/monitor")
        monitor = response.json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(monitor["failed_attempt_level"], "W0 · 0 failed")
        self.assertTrue(monitor["session_id"])
        self.assertNotIn("states", monitor)
        self.assertNotIn("mappings", monitor)

    async def test_reset_creates_a_fresh_machine_without_formal_reset_input(self):
        await self.client.post("/api/user/request-otp")
        monitor = (
            await self.client.get("/api/developer/monitor")
        ).json()
        self.assertIsNotNone(monitor["generated_otp"])

        reset = await self.client.post("/api/developer/reset")
        self.assertEqual(reset.status_code, 200)
        self.assertEqual(reset.json()["current_state"], State.IDLE.value)
        self.assertIsNone(reset.json()["generated_otp"])
        self.assertNotEqual(reset.json()["session_id"], monitor["session_id"])

    async def test_frontend_assets_are_served_by_fastapi(self):
        page = await self.client.get("/")
        stylesheet = await self.client.get("/static/styles.css")

        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.headers.get("cache-control"), "no-store")
        self.assertIn("OTP attempt limiter", page.text)
        self.assertIn('/static/js/main.js', page.text)
        self.assertEqual(stylesheet.status_code, 200)
        self.assertEqual(stylesheet.headers.get("cache-control"), "no-store")

        for module_name in (
            "main.js",
            "api.js",
            "diagram.js",
            "transition-table.js",
            "real-life.js",
            "manual.js",
        ):
            with self.subTest(module=module_name):
                asset = await self.client.get(f"/static/js/{module_name}")
                self.assertEqual(asset.status_code, 200)
                self.assertEqual(
                    asset.headers.get("cache-control"),
                    "no-store",
                )

    async def test_exact_expiration_is_processed_before_api_verification(self):
        now = [0.0]

        async def never_wake(_delay: float) -> None:
            await asyncio.Future()

        session = RealLifeSession(clock=lambda: now[0], sleep=never_wake)
        app = create_app(real_life_session_factory=lambda: session)
        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        )
        try:
            await client.post("/api/user/request-otp")
            code = (
                await client.get("/api/developer/monitor")
            ).json()["generated_otp"]
            now[0] = 180.0

            response = await client.post(
                "/api/user/verify",
                json={"code": code},
            )

            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.json()["last_result"]["input"],
                InputSymbol.OTP_OK.value,
            )
            self.assertEqual(
                response.json()["last_result"]["output"],
                "NA",
            )
            self.assertEqual(
                response.json()["status"]["current_state"],
                State.EXPIRED_W0.value,
            )
        finally:
            await client.aclose()
            await lifespan.__aexit__(None, None, None)

    async def test_manual_status_starts_idle_with_default_duration(self):
        response = await self.client.get("/api/manual/status")

        self.assertEqual(response.status_code, 200)
        snapshot = response.json()
        self.assertEqual(snapshot["current_state"], State.IDLE.value)
        self.assertEqual(snapshot["selected_tick_duration_seconds"], 60)
        self.assertIsNone(snapshot["frozen_tick_duration_seconds"])
        self.assertEqual(snapshot["timing_status"], "not-issued")
        self.assertEqual(snapshot["timer_status"], "not-issued")
        self.assertEqual(snapshot["transition_history"], [])

    async def test_manual_timer_start_pause_and_resume_endpoints(self):
        resume_before_pause = await self.client.post("/api/manual/timer/resume")
        self.assertEqual(resume_before_pause.status_code, 409)

        not_ready = await self.client.post("/api/manual/timer/start")
        self.assertEqual(not_ready.status_code, 409)

        issued = await self.client.post(
            "/api/manual/input",
            json={"input": InputSymbol.REQ_OTP.value},
        )
        self.assertEqual(issued.status_code, 200)
        self.assertEqual(issued.json()["snapshot"]["timer_status"], "not-started")

        pause_before_start = await self.client.post("/api/manual/timer/pause")
        self.assertEqual(pause_before_start.status_code, 409)

        started = await self.client.post("/api/manual/timer/start")
        self.assertEqual(started.status_code, 200)
        self.assertEqual(started.json()["timer_status"], "running")
        self.assertTrue(started.json()["timer_active"])

        resume_while_running = await self.client.post("/api/manual/timer/resume")
        self.assertEqual(resume_while_running.status_code, 200)
        self.assertEqual(resume_while_running.json()["timer_status"], "running")

        paused = await self.client.post("/api/manual/timer/pause")
        self.assertEqual(paused.status_code, 200)
        self.assertEqual(paused.json()["timer_status"], "paused")
        self.assertFalse(paused.json()["timer_active"])

        resumed = await self.client.post("/api/manual/timer/resume")
        self.assertEqual(resumed.status_code, 200)
        self.assertEqual(resumed.json()["timer_status"], "running")
        await self.client.post("/api/manual/reset")

    async def test_application_shutdown_cancels_running_manual_timer(self):
        sleep_started = asyncio.Event()
        sleep_cancelled = asyncio.Event()

        async def blocked_sleep(_delay: float) -> None:
            sleep_started.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                sleep_cancelled.set()
                raise

        manual_session = ManualSession(sleep=blocked_sleep)
        app = create_app(manual_session_factory=lambda: manual_session)
        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        )
        try:
            issued = await client.post(
                "/api/manual/input",
                json={"input": InputSymbol.REQ_OTP.value},
            )
            started = await client.post("/api/manual/timer/start")
            self.assertEqual(issued.status_code, 200)
            self.assertEqual(started.status_code, 200)
            await sleep_started.wait()
        finally:
            await client.aclose()
            await lifespan.__aexit__(None, None, None)

        self.assertTrue(sleep_cancelled.is_set())
        self.assertEqual(
            (await manual_session.snapshot())["timer_status"],
            "stopped",
        )

    async def test_manual_duration_can_be_configured(self):
        response = await self.client.post(
            "/api/manual/configure",
            json={"tick_duration_seconds": 30},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["selected_tick_duration_seconds"],
            30,
        )

    async def test_manual_invalid_durations_are_rejected(self):
        invalid_durations = (
            0,
            -1,
            1.5,
            "30",
            MAX_TICK_DURATION_SECONDS + 1,
        )
        for duration in invalid_durations:
            with self.subTest(duration=duration):
                response = await self.client.post(
                    "/api/manual/configure",
                    json={"tick_duration_seconds": duration},
                )
                self.assertEqual(response.status_code, 422)

    async def test_manual_boolean_duration_is_rejected(self):
        response = await self.client.post(
            "/api/manual/configure",
            json={"tick_duration_seconds": True},
        )

        self.assertEqual(response.status_code, 422)

    async def test_manual_frozen_duration_reconfiguration_conflicts(self):
        await self.client.post(
            "/api/manual/configure",
            json={"tick_duration_seconds": 30},
        )
        await self.client.post(
            "/api/manual/input",
            json={"input": InputSymbol.TICK.value},
        )

        response = await self.client.post(
            "/api/manual/configure",
            json={"tick_duration_seconds": 45},
        )

        self.assertEqual(response.status_code, 409)

    async def test_manual_request_returns_actual_transition_and_matching_snapshot(
        self,
    ):
        response = await self.client.post(
            "/api/manual/input",
            json={"input": InputSymbol.REQ_OTP.value},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            payload["transition"],
            {
                "previous_state": State.IDLE.value,
                "input": InputSymbol.REQ_OTP.value,
                "output": "SEND_SMS",
                "next_state": State.W0_T3.value,
                "step": 1,
            },
        )
        self.assertEqual(
            payload["snapshot"]["current_state"],
            payload["transition"]["next_state"],
        )
        self.assertEqual(
            payload["snapshot"]["latest_transition"],
            payload["transition"],
        )
        self.assertEqual(payload["snapshot"]["step_count"], 1)

    async def test_every_formal_input_is_accepted(self):
        for symbol in InputSymbol:
            with self.subTest(symbol=symbol):
                await self.client.post("/api/manual/reset")
                response = await self.client.post(
                    "/api/manual/input",
                    json={"input": symbol.value},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["transition"]["input"], symbol.value)
                self.assertEqual(response.json()["snapshot"]["step_count"], 1)

    async def test_manual_unsupported_inputs_and_missing_payloads_are_rejected(
        self,
    ):
        invalid_input = await self.client.post(
            "/api/manual/input",
            json={"input": "OTP_UNKNOWN"},
        )
        missing_input = await self.client.post("/api/manual/input", json={})
        missing_duration = await self.client.post(
            "/api/manual/configure",
            json={},
        )

        self.assertEqual(invalid_input.status_code, 422)
        self.assertEqual(missing_input.status_code, 422)
        self.assertEqual(missing_duration.status_code, 422)

    async def test_manual_input_request_processes_exactly_one_symbol(self):
        response = await self.client.post(
            "/api/manual/input",
            json={"input": InputSymbol.TICK.value},
        )

        self.assertEqual(response.status_code, 200)
        snapshot = response.json()["snapshot"]
        self.assertEqual(snapshot["step_count"], 1)
        self.assertEqual(len(snapshot["transition_history"]), 1)
        self.assertEqual(
            snapshot["transition_history"][0]["input"],
            InputSymbol.TICK.value,
        )

    async def test_manual_reset_preserves_duration_and_does_not_reset_real_life(
        self,
    ):
        now = [0.0]

        async def never_wake(_delay: float) -> None:
            await asyncio.Future()

        session = RealLifeSession(clock=lambda: now[0], sleep=never_wake)
        app = create_app(real_life_session_factory=lambda: session)
        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        )
        try:
            await client.post("/api/user/request-otp")
            real_life_status_before = (
                await client.get("/api/user/status")
            ).json()
            real_life_monitor_before = (
                await client.get("/api/developer/monitor")
            ).json()
            timer_fields = (
                "timer_phase",
                "tick_count",
                "time_remaining_seconds",
                "time_until_next_tick_seconds",
                "time_elapsed_seconds",
            )
            self.assertEqual(real_life_status_before["timer_phase"], "T3")
            self.assertGreater(
                real_life_status_before["time_remaining_seconds"],
                0,
            )
            self.assertGreater(
                real_life_status_before["time_until_next_tick_seconds"],
                0,
            )

            await client.post(
                "/api/manual/configure",
                json={"tick_duration_seconds": 30},
            )
            await client.post(
                "/api/manual/input",
                json={"input": InputSymbol.REQ_OTP.value},
            )
            started = await client.post("/api/manual/timer/start")
            self.assertEqual(started.status_code, 200)
            self.assertEqual(started.json()["timer_status"], "running")
            await client.post(
                "/api/manual/input",
                json={"input": InputSymbol.TICK.value},
            )

            reset = await client.post("/api/manual/reset")
            real_life_status_after = (
                await client.get("/api/user/status")
            ).json()
            real_life_monitor_after = (
                await client.get("/api/developer/monitor")
            ).json()

            self.assertEqual(reset.status_code, 200)
            manual_snapshot = reset.json()
            self.assertEqual(manual_snapshot["current_state"], State.IDLE.value)
            self.assertEqual(
                manual_snapshot["selected_tick_duration_seconds"],
                30,
            )
            self.assertIsNone(manual_snapshot["frozen_tick_duration_seconds"])
            self.assertEqual(manual_snapshot["elapsed_seconds"], 0)
            self.assertIsNone(manual_snapshot["remaining_seconds"])
            self.assertFalse(manual_snapshot["timer_active"])
            self.assertEqual(manual_snapshot["transition_history"], [])
            for field in timer_fields:
                self.assertEqual(
                    real_life_status_after[field],
                    real_life_status_before[field],
                )
            self.assertEqual(
                real_life_monitor_after["session_id"],
                real_life_monitor_before["session_id"],
            )
            self.assertEqual(
                real_life_monitor_after["current_state"],
                real_life_monitor_before["current_state"],
            )
            self.assertEqual(
                real_life_monitor_after["generated_otp"],
                real_life_monitor_before["generated_otp"],
            )
        finally:
            await client.aclose()
            await lifespan.__aexit__(None, None, None)

    async def test_real_life_reset_does_not_change_manual_session(self):
        await self.client.post(
            "/api/manual/input",
            json={"input": InputSymbol.REQ_OTP.value},
        )
        manual_before = (await self.client.get("/api/manual/status")).json()

        real_life_reset = await self.client.post("/api/developer/reset")
        manual_after = (await self.client.get("/api/manual/status")).json()

        self.assertEqual(real_life_reset.status_code, 200)
        self.assertEqual(manual_after, manual_before)

    async def test_manual_and_real_life_states_and_histories_are_independent(
        self,
    ):
        await self.client.post("/api/user/request-otp")
        real_life = (
            await self.client.get("/api/developer/monitor")
        ).json()
        manual = await self.client.post(
            "/api/manual/input",
            json={"input": InputSymbol.OTP_BAD.value},
        )
        manual_snapshot = manual.json()["snapshot"]

        self.assertEqual(real_life["current_state"], State.W0_T3.value)
        self.assertEqual(manual_snapshot["current_state"], State.IDLE.value)
        self.assertEqual(len(real_life["event_log"]), 1)
        self.assertEqual(len(manual_snapshot["transition_history"]), 1)
        self.assertEqual(
            manual_snapshot["transition_history"][0]["input"],
            InputSymbol.OTP_BAD.value,
        )

    async def test_create_app_instances_have_independent_manual_sessions(self):
        app_one = create_app()
        app_two = create_app()
        lifespan_one = app_one.router.lifespan_context(app_one)
        lifespan_two = app_two.router.lifespan_context(app_two)
        await lifespan_one.__aenter__()
        await lifespan_two.__aenter__()
        client_one = AsyncClient(
            transport=ASGITransport(app=app_one),
            base_url="http://test",
        )
        client_two = AsyncClient(
            transport=ASGITransport(app=app_two),
            base_url="http://test",
        )
        try:
            changed = await client_one.post(
                "/api/manual/input",
                json={"input": InputSymbol.REQ_OTP.value},
            )
            untouched = await client_two.get("/api/manual/status")

            self.assertEqual(changed.status_code, 200)
            self.assertEqual(
                changed.json()["snapshot"]["current_state"],
                State.W0_T3.value,
            )
            self.assertEqual(untouched.status_code, 200)
            self.assertEqual(
                untouched.json()["current_state"],
                State.IDLE.value,
            )
            self.assertEqual(untouched.json()["step_count"], 0)
        finally:
            await client_one.aclose()
            await client_two.aclose()
            await lifespan_one.__aexit__(None, None, None)
            await lifespan_two.__aexit__(None, None, None)

    async def test_concurrent_manual_input_responses_are_internally_consistent(
        self,
    ):
        responses = await asyncio.gather(
            self.client.post(
                "/api/manual/input",
                json={"input": InputSymbol.REQ_OTP.value},
            ),
            self.client.post(
                "/api/manual/input",
                json={"input": InputSymbol.OTP_BAD.value},
            ),
            self.client.post(
                "/api/manual/input",
                json={"input": InputSymbol.RESEND.value},
            ),
        )

        self.assertTrue(all(response.status_code == 200 for response in responses))
        steps = set()
        for response in responses:
            payload = response.json()
            transition = payload["transition"]
            snapshot = payload["snapshot"]
            latest = snapshot["latest_transition"]
            self.assertEqual(snapshot["current_state"], transition["next_state"])
            self.assertEqual(latest, transition)
            self.assertEqual(snapshot["step_count"], transition["step"])
            self.assertEqual(snapshot["transition_history"][-1], transition)
            steps.add(transition["step"])
        self.assertEqual(steps, {1, 2, 3})

    async def test_real_life_response_contract_remains_unchanged(self):
        response = await self.client.post("/api/user/request-otp")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            set(payload["last_result"]),
            {"previous_state", "input", "output", "next_state"},
        )
        self.assertEqual(payload["last_result"]["input"], InputSymbol.REQ_OTP.value)
        self.assertNotIn("generated_otp", payload)
        self.assertNotIn("transition_history", payload["status"])


if __name__ == "__main__":
    unittest.main()
