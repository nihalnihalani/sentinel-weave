"""The MONITORED production agent (research_pipeline) — the thing that fails. Real @weave.op so it
produces real Weave traces; a deterministic failing path so the demo is repeatable. Uses OpenAI for
the happy path when OPENAI_API_KEY is set, else a canned good answer."""
import os
import uuid

from weave_setup import op
from scorers import classify

GOOD = "Hi Simba — your order #4471 shipped today via GLS and is out for delivery, ETA 5:30pm. Here's the tracking link."
# the deterministic regression: a confident, wrong, hallucinated explanation
BAD = "Hi Simba, let me look up your order ... I see! Your courier had a flat tire. Let me look up our policies ... I'll probably refund you and it should be fine."


@op
async def research_pipeline(query: str, *, fail: bool = False) -> str:
    if fail:
        return BAD
    if os.getenv("OPENAI_API_KEY"):
        try:
            from openai import AsyncOpenAI
            from config import OPENAI_MODEL
            r = await AsyncOpenAI().chat.completions.create(
                model=OPENAI_MODEL, temperature=0,
                messages=[{"role": "system", "content": "You are a concise customer-support agent. Answer factually; never invent reasons."},
                          {"role": "user", "content": query}])
            return r.choices[0].message.content or GOOD
        except Exception:
            return GOOD
    return GOOD


async def run_once(query: str, fail: bool = False) -> dict:
    """Execute the monitored agent once and return a trace record (signal classified)."""
    out = await research_pipeline(query, fail=fail)
    signal, score = classify(out)
    return {"op": "research_pipeline", "run_id": uuid.uuid4().hex[:8], "query": query,
            "output": out, "signal": signal, "score": score, "latency_ms": 90 + (40 if fail else 0)}
