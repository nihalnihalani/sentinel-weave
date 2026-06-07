# SENTINEL — Production hardening status

The build was audited by a multi-agent team (research + devil's-advocate + feasibility) — the full
spec is in `AGENT_TEAM_SPEC.json`. Status of the audit's 20 hardening points:

## Done (in this build)
- ✅ Keyless-runnable end-to-end with deterministic fallbacks (Weave/OpenAI/MCP/Sandbox all degrade); fully real when keys present.
- ✅ Loop-aware async Redis client (one client per event loop — no cross-loop "Event loop is closed").
- ✅ Durable Redis checkpointer (`langgraph-checkpoint-redis`) with MemorySaver fallback.
- ✅ Atomic Lua circuit breaker (INCR+EXPIRE+SET EX) on the patch crew; trips below recursion_limit.
- ✅ Redis Streams failure->deploy bus (consumer group) + RedisJSON versioned patches + keyspace control plane.
- ✅ Structured logging, `/healthz` + `/readyz`, env-driven CORS, Pydantic request models, global exception handler.
- ✅ EvaluationLogger guarded (no atexit error without weave.init); AnnotationSpec write-back on approve.
- ✅ Single source of truth state over AG-UI; on_interrupt JSON-string parsed; CustomEvent breaker pulse.
- ✅ Tests (graph loop + runaway/breaker), Dockerfiles, docker-compose, GitHub Actions CI.

## Backlog (from the audit — apply for true prod scale; see AGENT_TEAM_SPEC.json)
- Redis client on `app.state` + distributed lifespan lock (`SET NX EX`) for multi-instance.
- Breaker explicit HALF_OPEN single-probe (`SET NX`) state.
- Keyspace notifications verified via `CONFIG GET` + 2s polling fallback for managed Redis.
- Real DLQ draining consumer + `/healthz/dlq-depth`; dedup via Bloom/`SETNX` after eval logging.
- Single-use OpenAI Sandbox containers, 30s timeout, live-container check.
- MCP single-turn `allowed_tools` call; `weave.init` in executor + `wait_for(10s)`.
- `/gate/{version}` poll backstop for the cockpit if the keyspace event is dropped.

## Known limits
- The monitored "production" pipeline + sandbox use real LLM/Docker only when configured; otherwise
  deterministic. No auth/multi-tenancy/rate-limiting yet.
