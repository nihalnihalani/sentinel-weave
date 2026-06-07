# SENTINEL — Airtight Implementation Plan

> Written after shipping BLAST-RADIUS, which shares ~70% of this stack. Every API here is
> version-verified; every known trap is pre-solved (see `COPILOTKIT_UI.md` §traps). Build order is
> dependency-correct with a **verification gate** after each phase — do not advance until the gate
> passes.

## 0. Reuse, don't rebuild
Clone the proven scaffolding from BLAST-RADIUS and adapt:
- `services/agent/{redis_client,breaker,streams,checkpointer,weave_setup,logging_setup,events,llm}.py`
  → copy verbatim (Redis client, Lua breaker, Streams+DLQ, durable checkpointer, structured logging,
  AG-UI CustomEvent emit, optional-OpenAI helper). These are battle-tested.
- `apps/web/lib/useBlastAgent.ts` → rename `useSentinelAgent.ts`, swap the state type.
- `apps/web/components/{DagNode,DagCanvas}` → not needed; SENTINEL uses panels (UI_SPEC).
- Dockerfiles, `docker-compose.yml`, `.github/workflows/ci.yml` → copy + rename.
- **Pin the exact versions** from BLAST-RADIUS `requirements.txt` / `package.json`.

## 1. File tree (target)
```
sentinel/
├── services/agent/
│   ├── main.py              # FastAPI: AG-UI /agent, /demo/inject, /demo/force-reset, /infra/status, /healthz,/readyz
│   ├── graph.py             # forensic LangGraph: capture→patch→sandbox→approval→ship
│   ├── monitored.py         # research_pipeline (the agent that fails); deterministic failure path
│   ├── mcp_client.py        # W&B MCP tool calls (query_weave_traces_tool via OpenAI Responses)
│   ├── evals.py             # EvaluationLogger wrapper (log failure as eval #N; before/after scores)
│   ├── annotation.py        # AnnotationSpec publish + feedback write-back on approve
│   ├── sandbox.py           # OpenAI Sandbox (Docker provider) re-run of a candidate patch
│   ├── patch.py             # constrained guardrail-clause generator (+ RedisJSON versioning)
│   ├── scorers.py           # HallucinationScorer / LazyScorer (weave.Scorer) for monitors + apply_scorer
│   ├── breaker.py streams.py checkpointer.py redis_client.py weave_setup.py logging_setup.py events.py config.py llm.py
│   ├── requirements.txt  .env.example  Dockerfile
│   └── tests/ (conftest.py, test_core.py, test_graph.py, test_evals.py, test_checkpointer.py)
├── apps/web/
│   ├── app/{layout,page,error,globals.css}
│   ├── lib/{useSentinelAgent.ts, types.ts}
│   └── components/{TopBar,EvalCounter,DeployGatePill,TraceFeed,EvalTimeline,WeaveMonitor,
│                   ForensicConsole,ApprovalCard,PatchDiffCard,BreakerBanner,DeployBanner,Controls}.tsx
├── docker-compose.yml  .github/workflows/ci.yml  README.md  docs/
```

## 2. Phased build (with verification gates)

### Phase A — infra + skeleton  (reuse)
- Copy the BLAST-RADIUS backend infra modules + Redis-stack compose. `weave.init`, `/healthz`,`/readyz`.
- **GATE A:** `uvicorn` boots; `/readyz` → `{ready:true}`; redis-stack reachable; `weave.init` logs project.

### Phase B — monitored pipeline + failure signal
- `monitored.py`: a real 3-node `research_pipeline` (@weave.op). A **deterministic** failing path
  (the "courier flat tire" hallucination) triggered by `inject="hallucination"`.
- `scorers.py`: `HallucinationScorer` (weave.Scorer). On a failing run, `apply_scorer` on the call
  AND `XADD agents:failures {trace_id, signal, score}`.
- **GATE B:** invoking the pipeline with the failure flag produces a Weave trace + a Stream event;
  `apply_scorer` attaches a score to the call (verify in Weave UI).

### Phase C — forensic graph (capture → patch → sandbox)
- `evals.py`: `EvaluationLogger` — `log_prediction(... )` → `log_score("hallucination", 0.91)` →
  `finish()`; expose `eval_count()`.
- `mcp_client.py`: OpenAI Responses with the hosted W&B MCP server; `infer_trace_schema_tool` then
  `query_weave_traces_tool` to fetch the failing trace by id.
- `patch.py`: produce a **constrained** system-prompt guardrail clause; version it in RedisJSON.
- `sandbox.py`: OpenAI Sandbox (Docker provider) — re-run the patched pipeline on the captured input;
  return the AFTER score (**pre-cache this value for the demo**; only BEFORE is scored live).
- `graph.py`: wire `capture → patch → sandbox` as LangGraph nodes streaming `forensic[]` + `patch{}`
  into `SentinelState`. Each node `@weave.op` + `weave.attributes`.
- **GATE C:** a failure flows end-to-end to a `patch{before,after,text}` in state; eval count increments.

### Phase D — approval gate + AnnotationSpec write-back
- `graph.py`: `ApprovalGate` node calls `interrupt({test_id, before, after, patch})`.
- `annotation.py`: on resume `"approved"`, `call.feedback.add("wandb.annotation.deploy-approval-scorer", …, annotation_ref=…)`;
  flip the Redis deploy-gate key; mark eval `fixed`.
- **GATE D:** drive the graph in a test → it pauses at the interrupt → resume `"approved"` → the
  annotation appears on the original call in Weave; gate key flips.

### Phase E — AG-UI + frontend (the proven path)
- Serve `add_langgraph_fastapi_endpoint(app, AGUIAgent("sentinel", GRAPH), "/agent")`.
- `useSentinelAgent.ts` (copy from BLAST-RADIUS; the 5 traps already solved).
- Build the panels per UI_SPEC, wired per `COPILOTKIT_UI.md` table.
- **GATE E (browser):** click **Inject Hallucination** → trace feed shows the red row, **counter
  ticks `7→8`**, forensic cards stream, `PatchDiffCard` animates, `ApprovalCard` appears, **Approve**
  flips the gate + shows the annotation ✓. Verify with a real browser run.

### Phase F — reliability beat (real Redis breaker on the patch crew)
- Copy `breaker.py` + keyspace listener; `Simulate Runaway Patcher` loops PatchSuggester → breaker
  trips → `CIRCUIT_BREAKER_TRIPPED` CustomEvent → red `BreakerBanner`.
- **GATE F (browser):** runaway trips the breaker visibly; `Force breaker reset` clears it.

### Phase G — harden + demo
- Durable Redis checkpointer; Online Monitor configured in the Weave UI (15 min); pre-cache AFTER
  score; deterministic fixtures; recorded fallback video; rehearse the 3-min script ×5.

## 3. The single hardest integration (do it FIRST, in a spike)
**The W&B MCP-as-input call** (Phase C) and **emitting the `CIRCUIT_BREAKER_TRIPPED` CustomEvent**
(Phase F) are the two novel risks. Spike both in hour 1 with throwaway scripts before building the
graph around them. (In BLAST-RADIUS, the AG-UI custom event was the #1 time sink — pre-solved here:
emit `ag_ui.core.CustomEvent` from inside the run context via a pubsub→`asyncio.Queue` listener.)

## 4. Hour-by-hour (4 builders, ~18h)
- **Sat AM (all):** Phase A + spikes (MCP call, custom event). GATE A.
- **Sat midday — A:** monitored pipeline + scorer + Stream event (B). **C:** EvaluationLogger + MCP capture.
- **Sat midday — B:** Redis breaker + Streams/DLQ + keyspace. **D:** Next.js + `useSentinelAgent` + panels.
- **Sat 15:00 — INTEGRATION GATE:** failure → state → DAG renders → counter ticks (end-to-end thin slice).
- **Sat PM:** patch + sandbox (C), approval + AnnotationSpec (D). GATE C, D.
- **Sat eve — INTEGRATION GATE:** full forensic loop + approve in browser (E). Lock the demo path; pre-cache AFTER.
- **Sun AM:** reliability beat (F), Online Monitor UI, polish, fallback video.
- **Sun 11–13:** rehearse ×5, slide + README, submit before 1pm.

## 5. Definition of done (per the judging criteria)
- [ ] Counter ticks `7→8` live from a real `EvaluationLogger` entry.
- [ ] Forensic crew pulls the trace via the **real W&B MCP server**.
- [ ] Candidate re-runs in a **real OpenAI Sandbox**.
- [ ] A judge clicks **Approve** → real `AnnotationSpec` written back into the original trace.
- [ ] Real Redis breaker trips + recovers on the runaway-patcher beat.
- [ ] 3-min demo lands with a recorded fallback; backend tests green; one slide.
