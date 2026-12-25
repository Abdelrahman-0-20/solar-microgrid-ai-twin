import asyncio
import socket
import threading

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from backend.ai.forecaster import Forecast, Forecaster
from backend.api.schemas import AttackStatusResponse, SecurityEvent, StepResponse, TimestepState
from backend.engine.engine import SimulationEngine
from backend.grid.network import GridConfig, build_network
from backend.ot.client import ModbusTwinClient
from backend.ot.server import ModbusTwinServer
from backend.security.attacks import DosFloodAttack, MitmSpoofAttack, ReplayStaleAttack
from backend.security.detectors import Detector


ALLOWED_ORIGINS = frozenset({"http://localhost:3000"})


def _ws_origin_allowed(origin: str | None) -> bool:
    # Browsers always send Origin on WS upgrade; absent Origin models a
    # non-browser local client (curl/websocat), out of the CSWSH threat.
    return origin is None or origin in ALLOWED_ORIGINS


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


ATTACK_FACTORIES = {
    "mitm_spoof": MitmSpoofAttack,
    "replay_stale": ReplayStaleAttack,
    "dos_flood": DosFloodAttack,
}


def create_app(step_interval_s: float = 1.0, sim_dt: float = 60.0) -> FastAPI:
    app = FastAPI(title="Microgrid Digital Twin")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.state.step_interval_s = step_interval_s
    app.state.sim_dt = sim_dt
    app.state.config = GridConfig()
    app.state.engine = SimulationEngine(build_network(app.state.config), app.state.config)
    app.state.detector = Detector()
    app.state.port = _free_port()
    app.state.server = ModbusTwinServer(port=app.state.port)
    app.state.server.start()
    app.state.attacks: dict = {}
    app.state.latest: TimestepState | None = None
    app.state.step_events: list[SecurityEvent] = []
    app.state.events: list[SecurityEvent] = []
    app.state.history: list = []
    app.state.forecaster: Forecaster | None = None
    app.state._forecaster_len = -1
    app.state.subscribers: set[WebSocket] = set()
    app.state.running = False
    app.state.task: asyncio.Task | None = None
    app.state.step_lock = threading.Lock()  # cap concurrent solver steps

    def _read_observed():
        client = ModbusTwinClient(port=app.state.port)
        try:
            client.connect()
            return client.read_state()
        except Exception:
            return None
        finally:
            client.close()

    def _do_step() -> StepResponse:
        engine: SimulationEngine = app.state.engine
        state = engine.step(dt=app.state.sim_dt)
        published = state
        for attack in app.state.attacks.values():
            if hasattr(attack, "falsify"):
                published = attack.falsify(published)
        app.state.server.update_state(published)
        observed = _read_observed()
        events = app.state.detector.observe(state, observed)
        app.state.events.extend(events)
        app.state.events = app.state.events[-500:]
        app.state.step_events = events
        app.state.latest = state
        app.state.history.append(state)
        app.state.history = app.state.history[-2016:]
        return StepResponse(state=state, events=events, running=app.state.running)

    async def _broadcast(resp: StepResponse) -> None:
        msg = {"state": resp.state.model_dump(), "events": [e.model_dump() for e in resp.events]}
        for ws in list(app.state.subscribers):
            try:
                await ws.send_json(msg)
            except Exception:
                app.state.subscribers.discard(ws)

    async def _runner() -> None:
        while app.state.running:
            await asyncio.sleep(app.state.step_interval_s)
            if not app.state.step_lock.acquire(blocking=False):
                continue
            try:
                await _broadcast(_do_step())
            finally:
                app.state.step_lock.release()

    @app.get("/state", response_model=StepResponse)
    async def get_state():
        if app.state.latest is None:
            raise HTTPException(status_code=404, detail="no state yet; step first")
        return StepResponse(state=app.state.latest, events=[], running=app.state.running)

    @app.get("/forecast", response_model=Forecast)
    async def get_forecast():
        from backend.ai.features import MAX_LAG

        history = app.state.history
        if len(history) < MAX_LAG + 12 + 24:
            raise HTTPException(status_code=404, detail="insufficient history for forecast")
        if app.state.forecaster is None or app.state._forecaster_len != len(history):
            app.state.forecaster = Forecaster()
            app.state.forecaster.fit(history)
            app.state._forecaster_len = len(history)
        return app.state.forecaster.predict(history)

    @app.get("/events", response_model=list[SecurityEvent])
    async def get_events():
        return app.state.events

    @app.post("/simulate/step", response_model=StepResponse)
    async def simulate_step():
        if not app.state.step_lock.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="simulation step already running")
        try:
            resp = _do_step()
        finally:
            app.state.step_lock.release()
        await _broadcast(resp)
        return resp

    @app.post("/simulate/start", response_model=StepResponse)
    async def simulate_start():
        if not app.state.running:
            app.state.running = True
            app.state.task = asyncio.create_task(_runner())
        if app.state.latest is None:
            resp = _do_step()
            await _broadcast(resp)
            return resp
        return StepResponse(state=app.state.latest, events=[], running=True)

    @app.post("/simulate/pause", response_model=StepResponse)
    async def simulate_pause():
        app.state.running = False
        if app.state.task is not None:
            app.state.task.cancel()
            app.state.task = None
        if app.state.latest is None:
            raise HTTPException(status_code=404, detail="no state yet; step first")
        return StepResponse(state=app.state.latest, events=[], running=False)

    @app.post("/attack/start", response_model=AttackStatusResponse)
    async def attack_start(attack: str):
        if attack not in ATTACK_FACTORIES:
            raise HTTPException(status_code=404, detail=f"unknown attack: {attack}")
        if attack in app.state.attacks:
            return AttackStatusResponse(active=sorted(app.state.attacks))
        instance = ATTACK_FACTORIES[attack]()
        if isinstance(instance, DosFloodAttack):
            instance.port = app.state.port
            instance.start()
            instance.wait_saturated()
        else:
            instance.start()
        app.state.attacks[attack] = instance
        return AttackStatusResponse(active=sorted(app.state.attacks))

    @app.post("/attack/stop", response_model=AttackStatusResponse)
    async def attack_stop(attack: str):
        instance = app.state.attacks.pop(attack, None)
        if instance is not None:
            instance.stop()
        return AttackStatusResponse(active=sorted(app.state.attacks))

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket):
        if not _ws_origin_allowed(ws.headers.get("origin")):
            await ws.close(code=1008)
            return
        await ws.accept()
        app.state.subscribers.add(ws)
        if app.state.latest is not None:
            await ws.send_json(
                {
                    "state": app.state.latest.model_dump(),
                    "events": [e.model_dump() for e in app.state.events[-10:]],
                }
            )
        try:
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            app.state.subscribers.discard(ws)

    return app


app = create_app()
