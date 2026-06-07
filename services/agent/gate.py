"""The deploy gate as REAL Redis state (not in-memory). A regression blocks the gate; operator
approval opens it. Keyed by patch version so the cockpit / CI can poll /gate/{version}."""
import redis.asyncio as redis

GATE = "sentinel:gate"          # hash: version -> BLOCKED|APPROVED|REJECTED
CURRENT = "sentinel:gate:current"


async def block_deploy(r: redis.Redis, version: int, trace_id: str) -> None:
    await r.hset(GATE, str(version), "BLOCKED")
    await r.set(CURRENT, str(version))


async def approve_deploy(r: redis.Redis, version: int) -> None:
    await r.hset(GATE, str(version), "APPROVED")


async def reject_deploy(r: redis.Redis, version: int) -> None:
    await r.hset(GATE, str(version), "REJECTED")


async def gate_status(r: redis.Redis, version: int | None = None) -> dict:
    if version is None:
        cur = await r.get(CURRENT)
        version = int(cur) if cur else 0
    state = (await r.hget(GATE, str(version))) or "OPEN"
    return {"version": version, "state": state, "locked": state == "BLOCKED"}


async def any_blocked(r: redis.Redis) -> bool:
    states = await r.hvals(GATE)
    return any(s == "BLOCKED" for s in (states or []))
