# SENTINEL — Architecture

## Three planes

```
╔══ MONITORED PRODUCTION PLANE ════════════════════════════════════════════════╗
║ research_pipeline (a real LangGraph agent, @weave.op on every node)          ║
║ Weave Online Monitor runs an LLM-judge signal on live traces (sampled)       ║
║ a failing run -> emits a Redis Stream event (XADD agents:failures)           ║
╚══════════════════════════════════════════════════════════════════════════════╝
                                   │  failure event
                                   ▼
╔══ REGRESSION CONTROL PLANE (the product) ════════════════════════════════════╗
║ SENTINEL forensic graph (LangGraph, served as AG-UI /agent):                 ║
║   FailureCapture ─MCP→ pulls trace + EvaluationLogger.log_prediction (#N)    ║
║        │ (Redis Streams consumer group: XREADGROUP '>' / XACK / DLQ)         ║
║   PatchSuggester → a CONSTRAINED system-prompt guardrail clause (RedisJSON)  ║
║   SandboxAgent  → re-runs candidate in an OpenAI Sandbox (Docker provider)   ║
║   ApprovalGate  → interrupt() ⇒ AG-UI on_interrupt ⇒ CopilotKit ApprovalCard ║
║   on Approve → AnnotationSpec write-back + flip Redis deploy-gate key         ║
╚══════════════════════════════════════════════════════════════════════════════╝
                                   │  state stream (STATE_DELTA) + CustomEvent
                                   ▼
╔══ GOVERNANCE / UI PLANE ═════════════════════════════════════════════════════╗
║ Next.js cockpit (UI_SPEC) consumes AG-UI via @ag-ui/client HttpAgent         ║
║ Patch crew protected by a REAL Redis circuit breaker (INCR + SET EX + Lua);  ║
║ Keyspace Notifications -> CIRCUIT_BREAKER_TRIPPED CustomEvent -> red pulse    ║
╚══════════════════════════════════════════════════════════════════════════════╝
```

## Agent roster (the harness — genuinely not collapsible to one LLM call)

| Agent | Role | Tools / mechanism |
|---|---|---|
| `research_pipeline` | the **monitored** production agent (Triage→Research→Respond) | OpenAI; `@weave.op`; the thing that fails |
| `FailureCapture` | pull the failing trace, log it as eval #N | **W&B MCP server as input** + `EvaluationLogger` |
| `PatchSuggester` | propose a small, constrained guardrail patch | GPT-5.5, versioned in RedisJSON |
| `SandboxAgent` | re-run the candidate in isolation | **OpenAI Sandbox (Docker provider)** |
| `ApprovalGate` | graph-enforced human gate | LangGraph `interrupt()` ↔ AG-UI `on_interrupt` |
| (governance) | protect the patch crew from itself | **real Redis circuit breaker** |

**Why a single LLM call can't do this:** the loop spans process boundaries + time — a signal fires
on one trace, a separate consumer crew picks it up asynchronously over Streams, a sandbox in another
runtime re-executes a candidate, and a human decision later writes state back into the *original*
trace, while an external breaker can kill the patch crew mid-flight. Delete any plane and the loop
breaks.

## Orchestration protocols (sponsor-prize critical)
- **MCP** as agent *input* (FailureCapture → W&B MCP server).
- **Redis Streams** consumer groups as the failure→deploy bus (`XADD`/`XREADGROUP '>'`/`XACK` + DLQ).
- **AG-UI** as the agent↔UI protocol (state + interrupt + custom events).
- **A2A/handoffs** between forensic agents (LangGraph edges or OpenAI Agents SDK handoffs).

## Tech stack (reuse BLAST-RADIUS, pinned)
- **Backend:** Python 3.12, FastAPI, `langgraph` + `langgraph-checkpoint-redis` (durable),
  `copilotkit` 0.1.94 + `ag-ui-langgraph` 0.0.40, `weave` 0.52.x, `redis` (redis-stack),
  `openai` (Agents SDK + Sandbox), `docker` (sandbox provider).
- **Frontend:** Next.js 15, `@copilotkit/*` 1.59.5 + `@ag-ui/client` (the proven path).
- **Infra:** `redis-stack` (JSON/Streams/Bloom + keyspace notifications), Docker (sandbox).

## Redis usage (beyond cache — for Best Redis)
1. **Streams** consumer group = failure→deploy bus (+ dead-letter).
2. **Circuit breaker** on the patch crew (`INCR` + `SET EX` + Lua atomic).
3. **Keyspace Notifications** = zero-polling trip control plane → `CustomEvent`.
4. **RedisJSON** = versioned candidate patches + the eval/regression index.
5. **Durable checkpointer** (`langgraph-checkpoint-redis`) = interrupted approvals survive restarts.
6. **Bloom filter** (`BF.ADD`) = dedup identical failures so the eval set isn't spammed.
