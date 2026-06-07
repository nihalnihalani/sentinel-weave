# CopilotKit / AG-UI frontend — pre-solved (lessons from BLAST-RADIUS)

> This is the single biggest source of wasted time in the sibling project. Everything below is the
> **already-proven** path. Do NOT rediscover these.

## Versions (pin these exactly)
- `@copilotkit/react-core` / `react-ui` / `runtime` **1.59.5**
- `@ag-ui/client` (comes transitively; used directly) — **0.0.53**
- Python `copilotkit` **0.1.94**, `ag-ui-langgraph` **0.0.40**
- `next` 15.x, React 18, `@xyflow/react` only if you add a graph view.

## ⚠ The five traps (all hit + solved in BLAST-RADIUS)

1. **`useCoAgent().run()` never reaches the agent.** The CopilotKit runtime's agent discovery
   reports *"No agents registered" / "No default agent"* with this JS+Python version combo. **Do not
   use the `useCoAgent` runtime path.** → Drive the agent with **`@ag-ui/client` `HttpAgent`
   directly** (it IS CopilotKit's AG-UI library).
2. **Persistent `agent.subscribe()` subscribers don't get run events.** → Pass the subscriber to
   **`runAgent(params, subscriber)`**.
3. **`on_interrupt` value arrives as a JSON *string*.** → `JSON.parse` it before use.
4. **Python class/endpoint names changed in 0.1.94:** agent class is **`LangGraphAGUIAgent`**;
   FastAPI helper is **`copilotkit.integrations.fastapi.add_fastapi_endpoint`**. Serve the raw AG-UI
   endpoint with **`ag_ui_langgraph.add_langgraph_fastapi_endpoint(app, agent, "/agent")`**.
5. **Resume protocol:** re-run with **`runAgent({forwardedProps:{command:{resume:"approved"}}})`** on
   the **same `threadId`** (the `HttpAgent` keeps it). `ExperimentalEmptyAdapter` if you keep a runtime.

## The hook (copy from BLAST-RADIUS `lib/useBlastAgent.ts`, rename → `useSentinelAgent.ts`)

```ts
const AGENT_URL = process.env.NEXT_PUBLIC_AGENT_HTTP_URL ?? "http://localhost:8000/agent";

export function useSentinelAgent() {
  const agentRef = useRef<HttpAgent | null>(null);
  const [state, setState] = useState<SentinelState | null>(null);   // see UI_SPEC §3
  const [interrupt, setInterrupt] = useState<ApprovalInfo | null>(null);
  const [running, setRunning] = useState(false);
  const [breakerNode, setBreakerNode] = useState<string | null>(null);

  const sub = useCallback((): AgentSubscriber => ({
    onStateSnapshotEvent: () => setState({ ...(agentRef.current!.state as SentinelState) }),
    onStateDeltaEvent:   () => setState({ ...(agentRef.current!.state as SentinelState) }),
    onCustomEvent: ({ event }) => {
      if (event?.name === "on_interrupt") {
        let v: any = event.value; if (typeof v === "string") v = JSON.parse(v);
        setInterrupt(v);
      } else if (event?.name === "CIRCUIT_BREAKER_TRIPPED") {
        const v = typeof event.value === "string" ? JSON.parse(event.value) : event.value;
        setBreakerNode(v?.agent_id ?? null);
      }
    },
    onRunFinishedEvent: () => setRunning(false),
    onRunFailed: () => setRunning(false),
  }), []);

  const inject = useCallback(async (kind: "hallucination"|"runaway") => {
    const agent = new HttpAgent({ url: AGENT_URL, threadId: crypto.randomUUID() });
    agentRef.current = agent;
    agent.setState({ trigger: kind } as any);
    setState(null); setInterrupt(null); setRunning(true);
    try { await agent.runAgent({}, sub()); } finally { setRunning(false); }
  }, [sub]);

  const resume = useCallback(async (approved: boolean) => {
    const a = agentRef.current; if (!a) return;
    setInterrupt(null); setRunning(true);
    try { await a.runAgent({ forwardedProps:{ command:{ resume: approved?"approved":"rejected" }}}, sub()); }
    finally { setRunning(false); }
  }, [sub]);

  return { state, interrupt, running, breakerNode, inject, resume };
}
```

## Component → data wiring (from UI_SPEC)

| Component | Source |
|---|---|
| `EvalCounter` | `state.evals.length` (flash on length increase) |
| `TraceFeed` | `state.traces` |
| `EvalTimeline` | `state.evals` |
| `ForensicConsole` cards | `state.forensic` (streamed per node) |
| `PatchDiffCard` | `state.patch {before, after, text}` |
| `ApprovalCard` | `interrupt` (the `on_interrupt` value) → `resume(true/false)` |
| `BreakerHealth` / `BreakerBanner` | `breakerNode` (CustomEvent) ‖ `state.breaker_open` |
| `DeployBanner` | fires on a successful `resume(true)` (or `state.deploy_locked` → false) |
| `Controls` | `inject("hallucination")`, `inject("runaway")`, `POST /demo/force-reset` |

## CopilotKit components actually used (for the prize narrative)
- **`CopilotSidebar`** hosts the `ForensicConsole` (real CopilotKit UI on screen).
- The whole cockpit is **Static Generative UI over AG-UI** — pre-built React components the agent
  populates via streamed state + custom events. This is CopilotKit's flagship pattern; `@ag-ui/client`
  is CopilotKit's own protocol library, so "Best CopilotKit" is legitimately in play.
- If `useCoAgent`/`useLangGraphInterrupt` start working in a newer CopilotKit, they're drop-in —
  but **do not block on them**; ship the AG-UI-client path.

## Backend wiring (mirror BLAST-RADIUS `services/agent/main.py`)
```python
from ag_ui_langgraph import LangGraphAgent as AGUIAgent, add_langgraph_fastapi_endpoint
add_langgraph_fastapi_endpoint(app, AGUIAgent(name="sentinel", graph=GRAPH, description="..."), "/agent")
```
State must extend `copilotkit.CopilotKitState` to auto-stream `STATE_DELTA`. Emit the breaker event
via `ag_ui.core.CustomEvent` from inside the run context (a pubsub→asyncio.Queue listener, not a
background task).
