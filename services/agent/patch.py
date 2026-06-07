"""PatchSuggester — proposes a SMALL, constrained system-prompt guardrail clause (never a logic
rewrite). Versioned in RedisJSON. Uses OpenAI when configured, else a deterministic guardrail."""
import os

import redis.asyncio as redis

_GUARDRAIL = ("NEVER invent reasons for delays or outcomes. If you do not have a fact from a tool "
             "result, say you will check — do not speculate (no 'flat tire', 'probably', 'should be fine').")


async def suggest_patch(r: redis.Redis, signal: str, failing_output: str) -> dict:
    text = _GUARDRAIL
    if os.getenv("OPENAI_API_KEY"):
        try:
            from openai import AsyncOpenAI
            from config import OPENAI_MODEL
            resp = await AsyncOpenAI().chat.completions.create(
                model=OPENAI_MODEL, temperature=0,
                messages=[{"role": "system", "content": "Propose ONE short system-prompt guardrail clause (<2 sentences) that prevents the shown failure. Output only the clause."},
                          {"role": "user", "content": f"Signal: {signal}\nFailing output: {failing_output}"}])
            text = (resp.choices[0].message.content or _GUARDRAIL).strip()
        except Exception:
            text = _GUARDRAIL
    # version it in RedisJSON
    try:
        ver = await r.incr("sentinel:patch:version")
        await r.json().set(f"sentinel:patch:{ver}", "$", {"version": ver, "signal": signal, "text": text})
    except Exception:
        ver = 1
    return {"version": ver, "text": text}
