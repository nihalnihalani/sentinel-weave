# SENTINEL — 3-minute demo (strictly enforced)

One driver, one narrator. Everything on the demo path is deterministic / pre-cached. A recorded
full-loop fallback is cued on a second machine.

| Time | On screen | Narration |
|---|---|---|
| **0:00–0:10** | Cockpit: `● MONITORING`, **EVALS ⟦7⟧**, three green traces, `🔒 GATE LOCKED` off (open). | "This is a live production agent, watched by Weave. Watch what happens when it breaks." |
| **0:10–0:22** | Click **Inject Hallucination**. A new trace row appears → turns **red (HALLUC)** and pulses; Weave's signal badge shows a confidence score. | "Weave's online monitor just caught a hallucination on run #209." |
| **0:22–0:32** | **EVALS ⟦7⟧ → ⟦8⟧** flashes; `EvalTimeline` row `#8 pending` slides in; `GATE` pill snaps to **🔒 LOCKED**. | "That failure is now eval test #8 — and the deploy gate just locked." |
| **0:32–0:48** | ForensicConsole streams: **FailureCapture** `Pulled trace #8 via W&B MCP` → **PatchSuggester** shows the guardrail patch **verbatim**. | "A forensic crew pulls the exact trace through the W&B MCP server and proposes a small, constrained fix." |
| **0:48–1:02** | **SandboxAgent** `re-running in OpenAI Sandbox…` → `PatchDiffCard` animates **0.91 ▸ 0.04** (red→green bars). | "It re-runs the patched agent in an OpenAI Sandbox. Before 0.91, after 0.04 — the regression is gone." |
| **1:02–1:18** | **`ApprovalCard`**: *Test #8 — regression confirmed fixed. Approve deployment?* Presenter turns to a **judge**. | "You're the operator. You ship it." |
| **1:18–1:30** | Judge clicks **Approve & deploy**. The trace row gets an **annotation ✓**; eval `#8 → ✓ fixed`; `GATE` → **🔓 OPEN**; green **`SENTINEL v2.1 shipped`** banner slides down. | "Your decision is now a labeled score written back into the original Weave trace. Self-healing CI for agents." |
| **1:30–1:55** | **Simulate Runaway Patcher**: the patch crew loops; Redis `INCR` crosses threshold; **`BreakerBanner`** red; `BreakerHealth` pulses; crew killed. | "The patch crew is agents too — they can run away. A real Redis circuit breaker kills it. Not a timer — durable Redis state." |
| **1:55–2:15** | Open the **Weave Monitors** view: signals over time, the annotated trace, EvaluationLogger count climbing. | "Every failure is a test, every test gates the next deploy, every decision is observable." |
| **2:15–2:45** | **One slide:** Problem (agents ship the same bug twice) → Solution (eval-driven deploy gate) → Market (every team shipping LLM features) → "Sentry for LLM regressions." | (deliver the pitch) |
| **2:45–3:00** | Back to the all-green cockpit. | "SENTINEL. The failure that burned you becomes the test that blocks it — and you just shipped a fix by clicking one button." |

## Q&A ammo
- *"What actually executed live?"* — "The monitor signal, the MCP trace pull, the sandbox re-run,
  the eval log, and the AnnotationSpec write-back are all live. We pre-cache only the AFTER score so
  the climax never stalls — and we'll happily re-run the breaker right now: [click **Force reset**]."
- *"Show me the patch."* — it's on screen verbatim (a constrained system-prompt guardrail clause).
- *"Why multi-agent?"* — the loop spans processes + time: a monitor fires, a separate consumer crew
  reacts over Redis Streams, a sandbox in another runtime re-executes, a human writes back into the
  source trace. A single LLM call can't do that.
