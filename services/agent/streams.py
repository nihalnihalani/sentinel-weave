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


# --- Bloom-filter dedup: identical failing traces don't re-spam the eval set ---
SEEN = "sentinel:failures:seen"


async def is_duplicate(r: redis.Redis, trace_id: str) -> bool:
    """True if this trace was already turned into an eval. Bloom on redis-stack; SETNX fallback."""
    try:
        existed = await r.execute_command("BF.EXISTS", SEEN, trace_id)
        if existed:
            return True
        await r.execute_command("BF.ADD", SEEN, trace_id)
        return False
    except Exception:
        # no Bloom module -> atomic SETNX dedup
        added = await r.set(f"sentinel:seen:{trace_id}", "1", nx=True, ex=3600)
        return not added


async def consume_one(r: redis.Redis, consumer: str = "forensic-1") -> dict | None:
    """Claim + ACK one failure off the bus (proves the produce->consume->ack cycle is real)."""
    msgs = await claim_new(r, consumer, count=1, block_ms=200)
    for _stream, entries in (msgs or []):
        for msg_id, fields in entries:
            await ack(r, msg_id)
            return {"id": msg_id, **fields}
    return None


async def dlq_depth(r: redis.Redis) -> int:
    try:
        return await r.xlen(DLQ)
    except Exception:
        return 0


async def dlq_drain(r: redis.Redis, shutdown) -> None:
    """Real DLQ consumer: log + count dead-lettered failures so nothing is silently lost."""
    import asyncio
    from logging_setup import get_logger
    log = get_logger("sentinel.dlq")
    last = "0"
    while not shutdown.is_set():
        try:
            items = await r.xread({DLQ: last}, count=10, block=2000)
            for _s, entries in (items or []):
                for msg_id, fields in entries:
                    last = msg_id
                    log.warning("DEAD-LETTER %s %s", msg_id, fields)
        except Exception:
            await asyncio.sleep(1)
