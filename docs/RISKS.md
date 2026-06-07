# SENTINEL — Risk register (pre-mapped)

Severity: 🔴 BLOCKER · 🟠 MAJOR · 🟡 MINOR. Items marked **[pre-solved]** were already hit and fixed
in BLAST-RADIUS — the mitigation is proven.

| # | Risk | Sev | Mitigation |
|---|---|---|---|
| 1 | **CopilotKit `useCoAgent().run()` never reaches the agent** (1.59.5 + py 0.1.94 discovery). | 🔴 | **[pre-solved]** Drive via `@ag-ui/client` `HttpAgent` directly; pass subscriber to `runAgent(params, sub)`. |
| 2 | `on_interrupt` value is a JSON **string**. | 🟠 | **[pre-solved]** `JSON.parse` before use in the ApprovalCard. |
| 3 | Python class/endpoint renames in copilotkit 0.1.94. | 🟠 | **[pre-solved]** `LangGraphAGUIAgent` + `copilotkit.integrations.fastapi`; serve raw AG-UI via `ag_ui_langgraph.add_langgraph_fastapi_endpoint`. |
| 4 | **`CIRCUIT_BREAKER_TRIPPED` CustomEvent dropped/delayed** (langgraph #2574; bg-task emits no-op). | 🟠 | **[pre-solved]** Emit `ag_ui.core.CustomEvent` from inside the run context via a pubsub→`asyncio.Queue` listener; back it up with `state.breaker_open`. Spike hour 1. |
| 5 | **Weave Online Monitor is UI-only** (no `weave.create_monitor()`); may be plan-gated. | 🟠 | **[pre-solved]** Budget 15 min to click it; **fallback**: fire the loop from `apply_scorer` on the captured call (no plan dependency). |
| 6 | **`EvaluationLogger` is a newer API** — may have rough edges. | 🟡 | Keep `weave.Evaluation().evaluate()` as fallback; test both locally first. The counter can read `eval_count()` either way. |
| 7 | **W&B MCP call latency/auth** at the climax. | 🟠 | Verify `WANDB_API_KEY` Bearer works against `mcp.withwandb.com/mcp` on arrival; pre-warm; cache the trace-pull result for the demo path (live for Q&A re-run). |
| 8 | **OpenAI Sandbox cold start / provider availability.** | 🟠 | Use the **Docker provider** (local, free, no signup); pre-warm a sandbox before walking on stage; SandboxAgent appears instantly. |
| 9 | **AFTER score scored live could take 8s** and kill the climax. | 🟠 | **[pre-solved pattern]** Pre-compute + cache the AFTER score; only the BEFORE score (a known-bad output, fast) runs live. Say so honestly. |
| 10 | **Python 3.14 lacks wheels** for weave/langgraph/pydantic-core. | 🟠 | **[pre-solved]** Use a **Python 3.12** venv. |
| 11 | **Redis free tier 30-conn cap** under demo load (consumers + pubsub + JSON). | 🟠 | **[pre-solved]** Use `redis-stack` Docker locally, or Redis Cloud paid tier (coupon `WEAVEHACKS_4`). |
| 12 | **`recursion_limit=25`** GraphRecursionError on the runaway-patcher loop. | 🟡 | **[pre-solved]** Trip the Redis breaker at count 5 (below 25); short-circuit with `Command(goto=...)`. |
| 13 | **Merge-at-hour-17** integration failure. | 🔴 | Integration gates at Sat 15:00, Sat eve, Sun 11:00 (see IMPLEMENTATION_PLAN). Thin vertical slice first. |
| 14 | **Live demo stalls** (the reliability product fails on reliability). | 🔴 | Deterministic injection, pre-cached AFTER, pre-warmed sandbox, localhost Redis, **recorded fallback video** cued. |
| 15 | **"Is it really agentic?"** (skeptical CTO judge). | 🟠 | The loop provably spans processes + time + a sandbox + a human write-back; OpenAI does real reasoning in PatchSuggester; show the Weave trace tree of the whole crew. |
| 16 | **CLHF / unbuilt CopilotKit features** claimed. | 🟡 | **[pre-solved]** Never claim "Coming Soon" features as built. |

## Cut list (drop in this order if behind)
1. Bloom-filter dedup → accept duplicate evals.
2. `WeaveMonitor` sparkline → static screenshot link to the real Weave Monitors page.
3. RedisJSON patch versioning → in-memory patch.
4. Multiple production traces in the feed → one deterministic failing run.
5. The runaway-patcher reliability beat → keep only if Phase F passes by Sun 09:00.

**Never cut:** the EvaluationLogger counter, the MCP trace pull, the ApprovalCard + AnnotationSpec
write-back, one Weave trace shown. Those four are the Best-Weave score.
