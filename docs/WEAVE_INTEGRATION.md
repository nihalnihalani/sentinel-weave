# Weave integration (verified APIs — June 2026)

Weave is **architecturally irreducible** in SENTINEL: delete it and there is no product. Versions
pinned from the BLAST-RADIUS build: `weave==0.52.x`. Every API below was verified against the live
docs; the "⚠ gotcha" notes are pre-learned from shipping BLAST-RADIUS.

## 1. Init + tracing the monitored pipeline

```python
import weave
weave.init("sentinel")                      # at FastAPI startup

@weave.op
async def research_pipeline(query: str) -> str:   # the MONITORED production agent
    ...
```
Every call becomes a trace. We tag spans so the forensic crew can find them:
```python
with weave.attributes({"pipeline": "research", "deploy_version": VERSION}):
    out = await research_pipeline(query)
```
⚠ **LangGraph has no native Weave adapter** — wrap node functions with `@weave.op` manually (proven
in BLAST-RADIUS).

## 2. EvaluationLogger — "the failure becomes eval test #N" (the counter)

Verified imperative API:
```python
from weave import EvaluationLogger

# one logger for the live regression suite
evl = EvaluationLogger(model="research_pipeline", dataset="prod_regressions")

# when a failure is captured, log it incrementally as a new eval row:
pred = evl.log_prediction(inputs={"query": q, "trace_id": tid}, output=bad_output)
pred.log_score(scorer="hallucination", score=0.91)     # the BEFORE score (scored live, fast)
pred.finish()
# ... after the sandbox re-run proves the fix:
pred2 = evl.log_prediction(inputs={"query": q, "trace_id": tid, "patched": True}, output=fixed_output)
pred2.log_score(scorer="hallucination", score=0.04)    # the AFTER score (pre-cached for the demo)
pred2.finish()
evl.log_summary({"open_regressions": open_count})
```
The **count of eval predictions** is what the UI counter shows (`7 → 8`). EvaluationLogger is the
right primitive precisely because the dataset/scorers aren't known up front — failures arrive
incrementally. ⚠ It's a newer API (announced 2025); keep `weave.Evaluation().evaluate()` as a
fallback if it throws in the 24h window.

## 3. apply_scorer — score a SPECIFIC live call off the hot path

```python
result, call = research_pipeline.call(query)          # two-value return -> the Call object
# attach a custom recovery/quality scorer to THIS exact failing call, async, off the hot path:
await call.apply_scorer(HallucinationScorer())
```
This is the rarely-demoed feature Nina/Sam recognize instantly. Use it to score the captured
failing call without adding latency to production.

## 4. AnnotationSpec — the human approval written BACK into the trace

Verified:
```python
import weave
from weave.flow.annotation_spec import AnnotationSpec

spec = AnnotationSpec(
    name="deploy_approval",
    description="Operator decision on a gated regression fix",
    field_schema={"type": "string", "enum": ["approved", "rejected"]},
)
weave.publish(spec, "deploy-approval-scorer")          # once, at startup

# on the operator's click, write the annotation onto the ORIGINAL failing call:
call.feedback.add(
    "wandb.annotation.deploy-approval-scorer",          # specially-named annotation feedback
    payload={"value": decision},                        # "approved" / "rejected"
    annotation_ref=spec.ref.uri(),
)
```
This is the on-stage "the human decision is now a labeled score **inside** the original Weave
trace" — structured, queryable, irreducible.

## 5. Online Monitors — the live signals that START the loop

⚠ **UI-only configuration — there is NO `weave.create_monitor()`** (confirmed in BLAST-RADIUS).
Budget 15 min on setup to click **Add Monitor** in the Weave UI: pick the `research_pipeline` op,
attach an LLM-judge scorer (built-in `HallucinationFreeScorer(model_id="openai/gpt-4o")` or a custom
one), set a sample rate. The **scorer classes live in code**; the wiring is in the UI.

```python
from weave.scorers import HallucinationFreeScorer       # litellm-backed; no client needed
# custom signal:
class LazyScorer(weave.Scorer):
    @weave.op
    def score(self, output: str) -> dict:
        return {"lazy": len(output) < 40}
```
For the demo, the **Inject Hallucination** button produces a deterministic failing run; the monitor
signal (or a direct `apply_scorer`) fires the forensic crew. If the hackathon account lacks Monitors
(plan-gated), fall back to firing the loop from `apply_scorer` on the captured call — no plan dependency.

## 6. W&B MCP server — the forensic crew's INPUT (MCP-as-agent-input)

Hosted, no install: `https://mcp.withwandb.com/mcp` (Bearer = `WANDB_API_KEY`). Verified tools:
- `infer_trace_schema_tool` — **call first** so the agent knows valid fields/filters.
- `query_weave_traces_tool` — query Weave traces with filters/sort/pagination → pull the failing trace by id.
- `count_weave_traces_tool` — counts without fetching (project scope).
- `query_wandb_tool` — runs/sweeps.

The **FailureCaptureAgent's input is literally an MCP tool call** into the observability layer:
```python
# OpenAI Responses API can consume the hosted MCP server directly:
resp = client.responses.create(
    model="gpt-5.5",
    tools=[{"type": "mcp", "server_url": "https://mcp.withwandb.com/mcp",
            "authorization": os.environ["WANDB_API_KEY"]}],
    input=f"Use infer_trace_schema_tool then query_weave_traces_tool to fetch trace {trace_id} and summarize the failure.",
)
```

## 7. What each judge sees

- **Nina Olding / Sam Stowers (Weave):** EvaluationLogger as the product, `apply_scorer` on a live
  call, `AnnotationSpec` write-back, online monitor signal, MCP-as-input — the deepest Weave usage
  in the room. **Best Weave.**
- **Dominik Kundel (OpenAI):** OpenAI Sandbox re-runs the candidate patch (his mandate).
- **Guy Royse (Redis):** Streams + breaker (see ARCHITECTURE).
