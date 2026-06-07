"""SENTINEL agent backend. Serves the forensic graph as a raw AG-UI endpoint and the demo controls."""
import asyncio
import contextlib
import json
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from config import AGENT_NAME, ALLOWED_ORIGINS
from logging_setup import configure_logging, get_logger
from weave_setup import init_weave
from checkpointer import setup_checkpointer
from redis_client import get_redis, close_redis
from breaker import keyspace_listener, force_reset
from streams import ensure_group, dlq_drain, dlq_depth
from graph import build_graph
import annotation
import gate

configure_logging()
log = get_logger("sentinel.main")

_trip_queue: "asyncio.Queue[tuple[str, str]]" = asyncio.Queue()
_subscribers: set[asyncio.Queue] = set()
_bg: list[asyncio.Task] = []


async def _fan_out():
    while True:
        kind, agent_id = await _trip_queue.get()
        payload = json.dumps({"kind": kind, "agent_id": agent_id})
        for q in list(_subscribers):
            with contextlib.suppress(asyncio.QueueFull):
                q.put_nowait(payload)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    init_weave()
    annotation.ensure_spec()
    await setup_checkpointer()
    r = await get_redis()
    await ensure_group(r)
    _shutdown = asyncio.Event()
    app.state.shutdown = _shutdown
    _bg.append(asyncio.create_task(keyspace_listener(r, _trip_queue)))
    _bg.append(asyncio.create_task(_fan_out()))
    _bg.append(asyncio.create_task(dlq_drain(r, _shutdown)))     # real DLQ consumer (nothing lost silently)
    log.info("startup complete (agent=%s)", AGENT_NAME)
    yield
    for t in _bg:
        t.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await t
    await close_redis()


app = FastAPI(title="SENTINEL agent", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS,
                   allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["*"])


@app.exception_handler(Exception)
async def _unhandled(request: Request, exc: Exception):
    log.exception("unhandled on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"error": "internal_error", "detail": str(exc)})


GRAPH = build_graph()
_DESC = "Regression-gating control plane: turns production agent failures into eval-gated deploys."

try:
    from ag_ui_langgraph import LangGraphAgent as AGUIAgent, add_langgraph_fastapi_endpoint
    add_langgraph_fastapi_endpoint(app, AGUIAgent(name=AGENT_NAME, graph=GRAPH, description=_DESC), "/agent")
    log.info("AG-UI agent '%s' mounted at /agent", AGENT_NAME)
except Exception as e:
    log.exception("AG-UI endpoint NOT mounted: %s", e)

try:
    from copilotkit import CopilotKitRemoteEndpoint, LangGraphAGUIAgent
    from copilotkit.integrations.fastapi import add_fastapi_endpoint
    sdk = CopilotKitRemoteEndpoint(agents=[LangGraphAGUIAgent(name=AGENT_NAME, description=_DESC, graph=GRAPH)])
    add_fastapi_endpoint(app, sdk, "/copilotkit")
    log.info("CopilotKit agent mounted at /copilotkit")
except Exception as e:
    log.warning("CopilotKit endpoint NOT mounted: %s", e)


@app.get("/events/breaker")
async def breaker_events() -> StreamingResponse:
    q: asyncio.Queue = asyncio.Queue(maxsize=64)
    _subscribers.add(q)

    async def gen() -> AsyncIterator[str]:
        try:
            yield "event: ping\ndata: {}\n\n"
            while True:
                yield f"data: {await q.get()}\n\n"
        finally:
            _subscribers.discard(q)

    return StreamingResponse(gen(), media_type="text/event-stream")


class ResetBody(BaseModel):
    agent_id: str = "patch-crew"


@app.post("/demo/force-reset")
async def demo_force_reset(body: ResetBody):
    r = await get_redis()
    await force_reset(r, body.agent_id)
    return {"ok": True, "agent_id": body.agent_id}


@app.get("/gate/{version}")
async def get_gate(version: int):
    """The deploy gate as REAL Redis state (CI / cockpit can poll this)."""
    r = await get_redis()
    return await gate.gate_status(r, version)


@app.get("/infra/status")
async def infra_status():
    """Live Redis state across the planes: deploy gate + DLQ depth + patch versions."""
    r = await get_redis()
    try:
        patch_v = int(await r.get("sentinel:patch:version") or 0)
    except Exception:
        patch_v = 0
    return {"gate": await gate.gate_status(r), "dlq_depth": await dlq_depth(r),
            "patch_versions": patch_v, "any_blocked": await gate.any_blocked(r)}


@app.get("/healthz")
async def healthz():
    return {"ok": True, "agent": AGENT_NAME}


@app.get("/healthz/dlq-depth")
async def healthz_dlq():
    r = await get_redis()
    return {"dlq_depth": await dlq_depth(r)}


@app.get("/readyz")
async def readyz():
    try:
        r = await get_redis()
        return {"ready": bool(await r.ping())}
    except Exception as e:
        return JSONResponse(status_code=503, content={"ready": False, "error": str(e)})
