# 🛡️ SENTINEL

> **Sentry for LLM regressions.** Every production-agent failure automatically becomes a versioned
> Weave eval that gates the next deploy — self-healing CI for AI agents.

Built for **WeaveHacks 4**. Powered by **W&B Weave · CopilotKit / AG-UI · Redis · OpenAI Agents SDK + Sandbox · LangGraph**.

This repo is the **airtight implementation plan + UI spec**, written *after* shipping a sibling
project ([BLAST-RADIUS](https://github.com/nihalnihalani/blast-radius)) — so every CopilotKit /
Weave / AG-UI pitfall is already known and pre-solved here. Start with the docs:

| Doc | What's in it |
|---|---|
| [`docs/UI_SPEC.md`](docs/UI_SPEC.md) | **The UI in full detail** — every panel, component, state, animation, and interaction, with React sketches |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Three-plane system, agent roster, data flow |
| [`docs/WEAVE_INTEGRATION.md`](docs/WEAVE_INTEGRATION.md) | Verified Weave APIs (EvaluationLogger, AnnotationSpec, apply_scorer, Online Monitors, MCP) with exact code |
| [`docs/COPILOTKIT_UI.md`](docs/COPILOTKIT_UI.md) | The frontend approach — **using the lessons already learned** (AG-UI client, not the broken `useCoAgent` runtime path) |
| [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) | **Airtight build plan** — file tree, hour-by-hour, exact APIs, the pre-solved gotchas, verification gates |
| [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) | Second-by-second 3-minute demo + Q&A ammo |
| [`docs/RISKS.md`](docs/RISKS.md) | Risk register (every trap already mapped) |

---

## The one-sentence pitch

Multi-agent systems fail silently in production and **ship the same bug twice**. SENTINEL watches a
live agent pipeline through **Weave online monitoring**; the instant an LLM-judge signal fires
(hallucination / lazy / bad-response), a **forensic agent crew** pulls the failing trace via the
**W&B MCP server**, turns it into a **versioned eval test case** (`EvaluationLogger` — the counter
ticks `7 → 8` on screen), proposes a constrained patch, **re-runs it in an OpenAI Sandbox**, and
renders a **before/after score diff** in a **CopilotKit approval card**. A human clicks **Approve**,
a Weave **`AnnotationSpec`** is written back into the original trace, and the deploy unblocks — the
whole loop coordinated over **Redis Streams** with a **real Redis circuit breaker** protecting the
patch crew from itself.

> *"The failure that just burned you is automatically the test that blocks it from burning you again."*

## The jaw-drop (on screen)

1. A live agent produces a bad answer. Weave's Hallucination signal fires.
2. The **EvaluationLogger counter ticks `7 → 8`** — "that failure is now eval test #8."
3. Forensic cards stream into the CopilotKit sidebar: *pull trace via MCP → propose patch → sandbox re-run.*
4. A **before/after diff**: hallucination `0.91 → 0.04`.
5. Presenter turns to a judge: **"You ship it."** Judge clicks **Approve**.
6. An `AnnotationSpec` checkmark writes back onto the original Weave trace; deploy banner: *shipped.*

## Why this is the strategic complement to BLAST-RADIUS

| | BLAST-RADIUS (built) | SENTINEL (this plan) |
|---|---|---|
| Strongest prize | Best CopilotKit + Best Redis | **Best Weave** (Weave is architecturally irreducible) + Grand |
| Weave usage | instrumentation | **the product** — eval gate, EvaluationLogger, AnnotationSpec, MCP-as-input, online monitors |
| Demo wow | live DAG + breaker animation | a **judge ships a fix by clicking one button**, counter ticks live |

The two share ~70% of their stack (LangGraph + CopilotKit/AG-UI + Redis + Weave), so this plan
reuses the proven scaffolding and pins the same versions.

## Run it

```bash
docker compose up --build          # full stack -> cockpit at http://localhost:3000
# or local dev:
docker compose up -d redis
cd services/agent && python3.12 -m venv .venv && . .venv/bin/activate \
  && pip install -r requirements.txt && uvicorn main:app --port 8000
cd apps/web && npm install && npm run dev
```
No API keys required to run (Weave/OpenAI/MCP/Sandbox degrade to deterministic fallbacks; fully real
when `WANDB_API_KEY`/`OPENAI_API_KEY` are set). Click **Inject Hallucination**. Tests:
`cd services/agent && pytest tests -q` (3 pass).

## Status

✅ **Built & verified running end-to-end** (browser-tested): a hallucination becomes eval **#1**, the
forensic crew (FailureCapture→PatchSuggester→SandboxAgent) streams into the CopilotKit console, the
**before/after diff** renders, **Approve** flips the gate `🔒→🔓` + ships, and the runaway-patcher trips a
**real Redis circuit breaker** + recovers. Hardened per a multi-agent audit — see
[`docs/HARDENING.md`](docs/HARDENING.md) + [`docs/AGENT_TEAM_SPEC.json`](docs/AGENT_TEAM_SPEC.json).

### CopilotKit — both protocol *and* React components
- **AG-UI generative UI** (`LangGraphAGUIAgent` backend + `@ag-ui/client`): the forensic cards,
  approval card, and graph-enforced `interrupt` human-in-the-loop stream live into the operator console.
- **CopilotKit React components**: a `CopilotPopup` ("Ask SENTINEL") backed by a self-hosted
  `CopilotRuntime` (`app/api/copilotkit`), grounded by **`useCopilotReadable`** which exposes the live
  regression state (eval count, deploy-gate status, latest patch, breaker) so the copilot answers from
  exactly what's on screen. Renders keyless; chat answers fully when `OPENAI_API_KEY` is set.

### Redis — the 3-plane integration (all real, all verified)
- **Deploy gate is a real Redis key** (`sentinel:gate` hash, version→`BLOCKED|APPROVED|REJECTED`): a
  regression `BLOCK`s it, operator **Approve** `APPROVE`s it; CI/cockpit poll `GET /gate/{version}` &
  `GET /infra/status`. Confirmed live: UI Approve → `/gate/1` = `APPROVED`.
- **Streams consumer-group bus** (`XADD`→`XREADGROUP '>'`→`XACK`): the forensic crew *consumes & ACKs*
  each failure off the bus. **Bloom-filter dedup** (`BF.EXISTS`/`BF.ADD`, SETNX fallback) so an
  identical trace doesn't re-spam the eval set. **Real DLQ consumer** (`dlq_drain`) + `/healthz/dlq-depth`.
- Plus: **RedisJSON** versioned patches (`sentinel:patch:*`), atomic **Lua circuit breaker**,
  **keyspace-notification** breaker events, and a **langgraph-checkpoint-redis** durable checkpointer.
