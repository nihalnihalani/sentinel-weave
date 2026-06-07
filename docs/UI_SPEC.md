# SENTINEL — UI Specification (complete)

The whole product is a single-screen **mission-control cockpit**. It is a generative UI: every panel
is driven by the SENTINEL agent's streamed state over **AG-UI** (see `COPILOTKIT_UI.md`). Dark,
dense, Weave-flavored. Nothing here is mocked at the UI layer — every number comes from a real
agent event.

---

## 1. Layout

```
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│  🛡 SENTINEL   regression-gating control plane     ● MONITORING        EVALS  ⟦ 8 ⟧   🔒 GATE LOCKED │  ← TopBar
├───────────────────────────────────────────────┬──────────────────────────────────────────────┤
│  PRODUCTION TRACE FEED            (live)        │   OPERATOR CONSOLE          (CopilotKit)       │
│  ┌───────────────────────────────────────────┐ │   ┌──────────────────────────────────────────┐ │
│  │ ▸ research_pipeline  run #207   ✓ ok  120ms│ │   │ 🤖 FailureCapture                          │ │
│  │ ▸ research_pipeline  run #208   ✓ ok   98ms│ │   │   Pulled trace #208 via W&B MCP …          │ │
│  │ ▸ research_pipeline  run #209  ⚠ HALLUC ●  │◀┼── │   ✓ logged as eval test #8                  │ │
│  │   └ "Simba, your courier had a flat tire…" │ │   ├──────────────────────────────────────────┤ │
│  └───────────────────────────────────────────┘ │   │ 🤖 PatchSuggester                          │ │
│                                                 │   │   + system-prompt guardrail clause         │ │
│  EVAL TIMELINE  (failures → tests)              │   │   <patch shown verbatim>                   │ │
│  ┌───────────────────────────────────────────┐ │   ├──────────────────────────────────────────┤ │
│  │ #6  bad-response   0.40   ✓ fixed          │ │   │ 🤖 SandboxAgent  (OpenAI Sandbox · Docker) │ │
│  │ #7  lazy           0.55   ✓ fixed          │ │   │   re-running candidate …                   │ │
│  │ #8  hallucination  0.91   ◔ pending  ◀ NEW │ │   ├──────────────────────────────────────────┤ │
│  └───────────────────────────────────────────┘ │   │ ╔══ APPROVAL ════════════════════════════╗ │ │
│                                                 │   │ ║ Test #8 — regression confirmed fixed   ║ │ │
│  WEAVE MONITOR  (signals over time)             │   │ ║ hallucination  0.91 ▸ 0.04             ║ │ │
│  ┌───────────────────────────────────────────┐ │   │ ║ [ Approve & deploy ]   [ Reject ]      ║ │ │
│  │ ▁▁▂▁▃▁▁█  hallucination · lazy · bad        │ │   │ ╚════════════════════════════════════════╝ │ │
│  └───────────────────────────────────────────┘ │   └──────────────────────────────────────────┘ │
├───────────────────────────────────────────────┴──────────────────────────────────────────────┤
│  ▶ Inject Hallucination     💥 Simulate Runaway Patcher     ↻ Force breaker reset                 │  ← Controls
└──────────────────────────────────────────────────────────────────────────────────────────────┘
   (on breaker trip, a red banner pushes down from the top; on approve, a green "shipped" banner)
```

Grid: CSS `grid-template-columns: 1fr 420px` (feed/timeline left, CopilotKit console right);
left column stacks TraceFeed → EvalTimeline → WeaveMonitor.

---

## 2. Components (every one, with props + behavior)

### 2.1 `TopBar`
- **Brand** `🛡 SENTINEL` + subtitle.
- **Monitoring pill** — `● MONITORING` (green, slow pulse) when the production pipeline is live; `○ IDLE` otherwise. Source: `state.monitoring`.
- **`EvalCounter`** — the hero number. Big tabular-nums `⟦ N ⟧`. On increment it **flashes amber + scales 1.0→1.25→1.0** over 500ms and emits a tick sound (optional). Source: `state.evals.length`. *This is the on-stage "7 → 8".*
- **`DeployGatePill`** — `🔒 GATE LOCKED` (red) while any eval is `pending`; `🔓 GATE OPEN` (green) when all fixed/approved. Source: `state.deploy_locked`.

### 2.2 `TraceFeed` (live production traces)
- A scrolling list of the monitored agent's recent runs. Each row: op name, run id, **signal badge**, latency.
- **Signal badge** colors: `ok` → green ✓; `lazy`/`bad-response` → amber ⚠; `hallucination` → red ⚠ with a **left-edge pulse** on the active failing row.
- The failing row is **highlighted + connected by an animated line** to the matching ForensicConsole card (the "we pulled THIS trace" link).
- Source: `state.traces[]` (each `{op, run_id, signal, score, latency_ms, failing}`).

### 2.3 `EvalTimeline` (failures become tests)
- Vertical list of eval test cases `#1..#N`. Each: `#id`, signal label, score, status chip (`✓ fixed` green / `◔ pending` amber / `✗ regressed` red).
- The **newest row animates in** (slide + amber glow) the instant `EvaluationLogger` logs it — synchronized with the counter flash.
- Source: `state.evals[]` (`{id, signal, score, status}`).

### 2.4 `WeaveMonitor` (signals over time)
- A compact sparkline/bar strip of signal counts over the recent window — evokes the Weave Monitors dashboard. Click → opens the real Weave Monitors URL in a new tab (`state.weave_monitor_url`).
- Source: `state.signal_history[]`.

### 2.5 `ForensicConsole` (CopilotKit sidebar — the agent crew)
- Hosted inside `CopilotSidebar` (CopilotKit UI). Streams a **status card per forensic agent node** as the graph executes:
  - **FailureCapture** — `Pulled trace #N via W&B MCP` → `logged as eval test #N`.
  - **PatchSuggester** — shows the **constrained patch verbatim** (a system-prompt guardrail clause) in a monospace block.
  - **SandboxAgent** — `re-running candidate in OpenAI Sandbox (Docker)…` → `before 0.91 / after 0.04`.
- Each card: agent emoji + name, a state badge (`THINKING / ACTING / DONE`), and a one-line detail.
- Implementation: per-node generative cards (see `COPILOTKIT_UI.md`). Cards stream in sequence; everything else on screen freezes to focus attention.

### 2.6 `ApprovalCard` (the human gate — the climax)
- Full-width card inside the console (or an overlay). Renders when the agent hits the LangGraph
  `interrupt()` (surfaced as the AG-UI `on_interrupt` event).
- Content: `Test #{id} — regression confirmed fixed`, the **before/after score diff** with an
  animated bar (`0.91 ▸ 0.04`, red→green), the patch summary, and two buttons:
  - **`Approve & deploy`** (green) → resumes the agent with `resume="approved"`.
  - **`Reject`** (red) → `resume="rejected"` (eval stays pending, gate stays locked).
- On Approve: the card collapses into a ✓, the matching trace row gets an **annotation checkmark**
  (the `AnnotationSpec` write-back), the eval chip flips to `✓ fixed`, and `DeployBanner` slides down.

### 2.7 `PatchDiffCard`
- The before/after visualization. Two stacked bars (BEFORE red 0.91, AFTER green 0.04) that animate
  width on reveal. The patch text in a `<pre>` so a CTO judge who asks "show me the patch" is satisfied.

### 2.8 `BreakerHealth` + `BreakerBanner`
- A small heart-rate-style indicator for the **patch crew's** own circuit breaker.
- On the `CIRCUIT_BREAKER_TRIPPED` AG-UI CustomEvent: the indicator **pulses red**, a top banner
  pushes down — `⚠ PATCH CREW BREAKER OPEN — runaway patcher killed`, and the forensic cards freeze.
- Source: CustomEvent `{agent_id, failure_count}` + `state.breaker_open`.

### 2.9 `DeployBanner`
- Slides down on Approve: `✅ SENTINEL v{n} shipped — regression #{id} gated`. Auto-dismisses after 4s.

### 2.10 `Controls` (deterministic demo drivers)
- **`Inject Hallucination`** → triggers a deterministic failing production run (the demo's entry point).
- **`Simulate Runaway Patcher`** → makes the PatchSuggester loop so the **real Redis breaker** trips.
- **`Force breaker reset`** → clears the breaker key (for Q&A repeats).

---

## 3. State model (single source — the AG-UI agent state)

```ts
interface SentinelState {
  monitoring: boolean;
  deploy_locked: boolean;
  traces: { op: string; run_id: string; signal: "ok"|"lazy"|"bad-response"|"hallucination";
            score: number; latency_ms: number; failing?: boolean }[];
  evals:  { id: number; signal: string; score: number; status: "pending"|"fixed"|"regressed" }[];
  forensic: { agent: "FailureCapture"|"PatchSuggester"|"SandboxAgent"; status: "thinking"|"acting"|"done";
              detail: string; patch?: string }[];
  patch?: { before: number; after: number; text: string };
  signal_history: { t: number; signal: string }[];
  breaker_open: boolean;
  tripped_agent?: string | null;
  weave_monitor_url?: string;
  weave_trace_url?: string;     // deep link to the annotated trace (shown after approve)
}
```
Streamed via AG-UI `STATE_SNAPSHOT` / `STATE_DELTA`; approval via `on_interrupt`; breaker via the
`CIRCUIT_BREAKER_TRIPPED` `CUSTOM` event. (Exactly the channels proven in BLAST-RADIUS.)

---

## 4. Interaction timeline (what the operator sees, in order)

1. Page = `MONITORING`, counter `7`, three green traces in the feed.
2. **Inject Hallucination** → a new trace row appears, turns **red (HALLUC)**, left-edge pulses.
3. Counter **flashes `7 → 8`**; EvalTimeline row `#8 pending` slides in; gate pill stays `🔒`.
4. ForensicConsole: FailureCapture card (`Pulled trace #8 via W&B MCP`) → PatchSuggester (patch verbatim) → SandboxAgent (`re-running…`).
5. `PatchDiffCard` animates `0.91 ▸ 0.04`.
6. `ApprovalCard` appears: **judge clicks Approve**.
7. Trace row gets an **annotation ✓**; eval `#8` flips `✓ fixed`; gate pill → `🔓 GATE OPEN`; `DeployBanner` slides down.
8. (Reliability beat) **Simulate Runaway Patcher** → `BreakerBanner` red, `BreakerHealth` pulses, patch crew killed; **Force reset** clears it.

---

## 5. Visual system

- **Type:** `ui-sans-serif`; numbers `font-variant-numeric: tabular-nums`; patches/code `ui-monospace`.
- **Palette:** bg `#09090b`, panel `#18181b`, border `#27272a`; ok `#22c55e`, warn `#f59e0b`,
  fail `#ef4444`, accent `#a78bfa` (Weave-ish violet).
- **Motion:** counter flash (`scale + amber`), trace pulse, card slide-in (120ms), diff-bar width
  ease, breaker `pulseRed` keyframe (reuse BLAST-RADIUS's), banner slide-down.
- **Sound (optional):** a soft tick on counter increment; a low alert on breaker trip.

---

## 6. Accessibility / demo-safety notes

- All motion respects `prefers-reduced-motion`.
- The "Inject Hallucination" path is **deterministic** (a fixed failing run), and the **AFTER score
  is pre-computed/cached** so the climax never stalls — only the BEFORE score (a known-bad output)
  is scored live. State this honestly in Q&A (see `RISKS.md`).
- A recorded full-loop fallback video is cued on a second machine.
