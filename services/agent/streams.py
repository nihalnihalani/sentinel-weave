"""Redis Streams: the failure->deploy bus + dead-letter queue (consumer groups)."""
import redis.asyncio as redis

from config import DLQ_REDELIVERY_THRESHOLD

FAILURES = "sentinel:failures"          # production failures -> forensic crew
DLQ = "sentinel:dlq"
GROUP = "forensic"


async def ensure_group(r: redis.Redis) -> None:
    try:
        await r.xgroup_create(FAILURES, GROUP, id="$", mkstream=True)
    except redis.ResponseError as e:
        if "BUSYGROUP" not in str(e):
            raise


async def enqueue_failure(r: redis.Redis, fields: dict) -> str:
    return await r.xadd(FAILURES, fields)


async def claim_new(r: redis.Redis, consumer: str, count: int = 10, block_ms: int = 2000):
    return await r.xreadgroup(GROUP, consumer, {FAILURES: ">"}, count=count, block=block_ms)


async def ack(r: redis.Redis, msg_id: str) -> int:
    return await r.xack(FAILURES, GROUP, msg_id)


async def reap_to_dlq(r: redis.Redis, consumer: str, min_idle_ms: int = 2000) -> int:
    moved = 0
    _next, claimed, _del = await r.xautoclaim(FAILURES, GROUP, consumer, min_idle_ms, "0")
    for msg_id, fields in claimed:
        pend = await r.xpending_range(FAILURES, GROUP, min=msg_id, max=msg_id, count=1)
        if pend and pend[0]["times_delivered"] >= DLQ_REDELIVERY_THRESHOLD:
            await r.xadd(DLQ, fields)
            await r.xack(FAILURES, GROUP, msg_id)
            moved += 1
    return moved
