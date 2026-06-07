"""The forensic LangGraph harness (served as AG-UI /agent), streaming SentinelState to the cockpit.

  monitor ─(failing?)→ capture ─→ patch ─→ sandbox ─(runaway?)→ recover → approval → END
                     └ ok → END

monitor    : run the monitored agent; classify the signal; apply_scorer (BEFORE); XADD failure event
capture    : pull the trace via the W&B MCP server; EvaluationLogger logs it as eval #N (the counter)
patch      : PatchSuggester proposes a constrained guardrail clause (RedisJSON versioned)
sandbox    : re-run the candidate in an OpenAI Sandbox -> AFTER score; OR (runaway) trip the REAL
             Redis breaker on the patch crew and recover
approval   : graph-enforced human gate (interrupt) -> on approve, AnnotationSpec write-back + open gate

State is JSON-safe (no Call objects in the stream); the captured Weave Call is held in a process-local
registry for the annotation write-back. Linear flow -> plain last-write-wins channels (no reducers).
"""
import asyncio
from typing import Annotated

from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, interrupt

from checkpointer import get_checkpointer
from weave_setup import op, agent_attributes
from redis_client import get_redis
from breaker import record_failure, is_open
from streams import ensure_group, enqueue_failure, consume_one, is_duplicate
import gate
from config import BREAKER_THRESHOLD, DEMO_STEP_DELAY, DEMO_BREAKER_HOLD
import monitored
import scorers
import evals
import patch as patchmod
import mcp_client
import sandbox
import annotation

try:
    from copilotkit import CopilotKitState
except Exception:
    from typing import TypedDict
    class CopilotKitState(TypedDict, total=False):  # type: ignore
        pass

# process-local registry of captured Weave Call objects (not JSON-serializable -> not in stream)
_calls: dict = {}


class SentinelState(CopilotKitState):
    trigger: str
    monitoring: bool
    deploy_locked: bool
    traces: list
    evals: list
    forensic: list
    patch: dict
    signal_history: list
    breaker_open: bool
    tripped_agent: str | None
    gate_version: int
    weave_monitor_url: str
    weave_trace_url: str
    # internal
    trace_id: str
    query: str
    signal: str
    before_score: float


_QUERY = "Where is my order #4471? It's late."


@op
async def monitor_node(state: SentinelState):
    fail = state.get("trigger") in ("hallucination", "runaway")
    # capture the Weave Call for later annotation write-back, if weave is active
    call = None
    try:
        result, call = await monitored.research_pipeline.call(_QUERY, fail=fail)
        out = result
    except Exception:
        out = await monitored.research_pipeline(_QUERY, fail=fail)
    signal, score = scorers.classify(out)
    tid = __import__("uuid").uuid4().hex[:8]
    if call is not None:
        _calls[tid] = call
        try:
            await call.apply_scorer(scorers.HallucinationScorer())   # BEFORE score, off hot path
        except Exception:
            pass
    r = await get_redis()
    await ensure_group(r)
    trace = {"op": "research_pipeline", "run_id": tid, "signal": signal,
             "score": score, "latency_ms": 90 + (40 if fail else 0), "failing": signal != "ok"}
    if signal != "ok":
        await enqueue_failure(r, {"trace_id": tid, "signal": signal, "score": str(score), "query": _QUERY})
    if DEMO_STEP_DELAY:
        await asyncio.sleep(DEMO_STEP_DELAY)
    return {"monitoring": True, "trace_id": tid, "query": _QUERY, "signal": signal,
            "before_score": score, "traces": [*state.get("traces", []), trace],
            "signal_history": [*state.get("signal_history", []), {"signal": signal}]}


def route_after_monitor(state: SentinelState):
    return "capture" if state.get("signal") != "ok" else END


@op
async def capture_node(state: SentinelState):
    tid, q, sig, score = state["trace_id"], state["query"], state["signal"], state["before_score"]
    r = await get_redis()
    await consume_one(r)                                          # claim+ACK the failure off the Streams bus
    dup = await is_duplicate(r, tid)                              # Bloom dedup -> don't re-spam evals
    with agent_attributes("FailureCapture", tid, "CLOSED", tid):
        pull = await mcp_client.pull_trace(tid, q, sig)
        if not dup:
            evals.log_failure(tid, q, monitored.BAD, sig, score)  # eval #N (the counter ticks)
    eval_id = len(state.get("evals", [])) + 1
    await gate.block_deploy(r, eval_id, tid)                      # the deploy gate is a REAL Redis key
    cards = [*state.get("forensic", []),
             {"agent": "FailureCapture", "status": "done",
              "detail": f"Pulled trace {tid} via {pull['via']} → eval #{eval_id} · gate BLOCKED" + (" (dup)" if dup else "")}]
    rows = [*state.get("evals", []), {"id": eval_id, "signal": sig, "score": score, "status": "pending"}]
    if DEMO_STEP_DELAY:
        await asyncio.sleep(DEMO_STEP_DELAY)
    return {"deploy_locked": True, "gate_version": eval_id, "evals": rows, "forensic": cards}


@op
async def patch_node(state: SentinelState):
    r = await get_redis()
    with agent_attributes("PatchSuggester", state["trace_id"], "CLOSED", state["trace_id"]):
        p = await patchmod.suggest_patch(r, state["signal"], monitored.BAD)
    cards = [*state.get("forensic", []),
             {"agent": "PatchSuggester", "status": "done",
              "detail": f"proposed guardrail v{p['version']}", "patch": p["text"]}]
    if DEMO_STEP_DELAY:
        await asyncio.sleep(DEMO_STEP_DELAY)
    return {"patch": {"text": p["text"], "before": state["before_score"], "after": None}, "forensic": cards}


@op
async def sandbox_node(state: SentinelState):
    r = await get_redis()
    if state.get("trigger") == "runaway":
        # the patch crew itself goes runaway -> trip the REAL Redis breaker
        agent_id = "patch-crew"
        for _ in range(BREAKER_THRESHOLD + 2):
            count = await record_failure(r, agent_id)
            if await is_open(r, agent_id):
                from events import emit_breaker_tripped
                await emit_breaker_tripped(agent_id, agent_id, count)
                return Command(goto="recover", update={"breaker_open": True, "tripped_agent": agent_id})
    with agent_attributes("SandboxAgent", state["trace_id"], "CLOSED", state["trace_id"]):
        res = await sandbox.rerun_candidate(state["query"], state["patch"]["text"])
        evals.log_fix(state["trace_id"], state["query"], res["output"], state["signal"], res["after_score"])
    cards = [*state.get("forensic", []),
             {"agent": "SandboxAgent", "status": "done",
              "detail": f"re-ran in {res['via']} → after {res['after_score']}"}]
    if DEMO_STEP_DELAY:
        await asyncio.sleep(DEMO_STEP_DELAY)
    return {"patch": {**state["patch"], "after": res["after_score"]}, "forensic": cards}


@op
async def recover_node(state: SentinelState):
    r = await get_redis()
    if DEMO_BREAKER_HOLD:
        await asyncio.sleep(DEMO_BREAKER_HOLD)
    # breaker reset; re-run the candidate safely, then proceed to approval
    with agent_attributes("recovery", state["trace_id"], "HALF_OPEN", state["trace_id"]):
        res = await sandbox.rerun_candidate(state["query"], state.get("patch", {}).get("text", ""))
        evals.log_fix(state["trace_id"], state["query"], res["output"], state["signal"], res["after_score"])
    return {"breaker_open": False, "tripped_agent": None,
            "patch": {**state.get("patch", {}), "after": res["after_score"]},
            "forensic": [*state.get("forensic", []),
                         {"agent": "SandboxAgent", "status": "done", "detail": "recovered via safe fallback"}]}


@op
async def approval_node(state: SentinelState):
    eval_id = state["evals"][-1]["id"] if state.get("evals") else 1
    decision = interrupt({"test_id": eval_id, "before": state["before_score"],
                          "after": state.get("patch", {}).get("after"), "patch": state.get("patch", {}).get("text", "")})
    approved = (str(decision).strip().lower() in ("approved", "approve", "true", "yes", "1")
                if not isinstance(decision, dict) else bool(decision.get("approved")))
    r = await get_redis()
    if approved:
        annotation.write_back(_calls.get(state["trace_id"]), "approved")
        await gate.approve_deploy(r, eval_id)                    # flip the REAL Redis deploy gate
        rows = [{**e, "status": "fixed"} if e["id"] == eval_id else e for e in state.get("evals", [])]
        return {"deploy_locked": False, "evals": rows}
    annotation.write_back(_calls.get(state["trace_id"]), "rejected")
    await gate.reject_deploy(r, eval_id)
    return {"deploy_locked": True}


def build_graph():
    g = StateGraph(SentinelState)
    g.add_node("monitor", monitor_node)
    g.add_node("capture", capture_node)
    g.add_node("patch", patch_node)
    g.add_node("sandbox", sandbox_node)
    g.add_node("recover", recover_node)
    g.add_node("approval", approval_node)

    g.add_edge(START, "monitor")
    g.add_conditional_edges("monitor", route_after_monitor, ["capture", END])
    g.add_edge("capture", "patch")
    g.add_edge("patch", "sandbox")
    g.add_conditional_edges("sandbox", lambda s: "recover" if s.get("breaker_open") else "approval",
                            ["recover", "approval"])
    g.add_edge("recover", "approval")
    g.add_edge("approval", END)
    return g.compile(checkpointer=get_checkpointer())
