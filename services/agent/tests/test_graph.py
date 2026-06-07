"""End-to-end forensic loop: failure -> eval -> patch -> sandbox -> approval -> gate flip, and the
runaway-patcher -> real Redis breaker -> recovery path."""
import sys
from pathlib import Path

import pytest
from langgraph.types import Command

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import graph as g  # noqa: E402


async def _drive(c, init, tid, approve=True):
    cfg = {"configurable": {"thread_id": tid}, "recursion_limit": 60}
    res = await c.ainvoke(init, cfg)
    steps = 0
    while isinstance(res, dict) and "__interrupt__" in res and steps < 10:
        res = await c.ainvoke(Command(resume="approved" if approve else "rejected"), cfg)
        steps += 1
    return res


@pytest.mark.asyncio
async def test_hallucination_becomes_gated_eval_then_ships():
    c = g.build_graph()
    cfg = {"configurable": {"thread_id": "t-hall"}, "recursion_limit": 60}
    res = await c.ainvoke({"trigger": "hallucination"}, cfg)
    assert "__interrupt__" in res                      # paused at the approval gate
    assert res["evals"][-1]["status"] == "pending"
    assert res["deploy_locked"] is True
    assert res["patch"]["before"] >= 0.6 and res["patch"]["after"] <= 0.1
    cards = {f["agent"] for f in res["forensic"]}
    assert cards == {"FailureCapture", "PatchSuggester", "SandboxAgent"}
    res2 = await c.ainvoke(Command(resume="approved"), cfg)
    assert res2["deploy_locked"] is False
    assert res2["evals"][-1]["status"] == "fixed"


@pytest.mark.asyncio
async def test_ok_run_does_not_open_gate():
    c = g.build_graph()
    res = await c.ainvoke({"trigger": "none"}, {"configurable": {"thread_id": "t-ok"}, "recursion_limit": 60})
    assert "__interrupt__" not in res                  # no failure -> no forensic loop
    assert not res.get("deploy_locked")


@pytest.mark.asyncio
async def test_runaway_patcher_trips_breaker_then_recovers():
    import breaker
    r = __import__("redis.asyncio", fromlist=["Redis"]).Redis.from_url("redis://localhost:6379", decode_responses=True)
    await breaker.force_reset(r, "patch-crew")
    await r.aclose()
    c = g.build_graph()
    res = await _drive(c, {"trigger": "runaway"}, "t-runaway")
    assert res["deploy_locked"] is False               # recovered + approved
    assert any("recovered" in f.get("detail", "") for f in res["forensic"])
