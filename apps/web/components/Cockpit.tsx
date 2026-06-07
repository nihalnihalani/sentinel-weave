"use client";
import { useEffect, useRef, useState } from "react";
import { useCopilotReadable } from "@copilotkit/react-core";
import { CopilotPopup } from "@copilotkit/react-ui";
import { useSentinelAgent } from "../lib/useSentinelAgent";
import type { Trace, EvalRow, ForensicCard } from "../lib/types";

const BACKEND = process.env.NEXT_PUBLIC_BACKEND_URL ?? "http://localhost:8000";
const AGENT_EMOJI: Record<string, string> = { FailureCapture: "🔎", PatchSuggester: "🩹", SandboxAgent: "📦" };

export function Cockpit() {
  const { state, interrupt, running, error, breakerAgent, inject, resume } = useSentinelAgent();
  const evalCount = state?.evals?.length ?? 0;
  const [flash, setFlash] = useState(false);
  const prev = useRef(0);
  useEffect(() => {
    if (evalCount > prev.current) { setFlash(true); const t = setTimeout(() => setFlash(false), 500); prev.current = evalCount; return () => clearTimeout(t); }
    prev.current = evalCount;
  }, [evalCount]);

  const locked = state?.deploy_locked;
  const breakerOpen = state?.breaker_open || !!breakerAgent;

  // Expose the live regression state to CopilotKit so the "Ask SENTINEL" copilot is grounded in
  // exactly what's on screen (eval count, deploy gate, current patch, breaker) — no hallucinated context.
  useCopilotReadable({
    description: "Live SENTINEL regression-gating state: eval count, deploy-gate status, latest forensic patch, and circuit-breaker state.",
    value: {
      eval_count: evalCount,
      deploy_gate: locked ? "LOCKED (a regression is blocking deploy)" : "OPEN (clear to ship)",
      patch_breaker: breakerOpen ? `OPEN — runaway patcher ${breakerAgent ?? state?.tripped_agent} killed` : "closed",
      latest_patch: state?.patch?.text ?? null,
      before_after: state?.patch ? { before: state.patch.before, after: state.patch.after } : null,
      recent_evals: (state?.evals ?? []).slice(-5),
    },
  });

  return (
    <main className="cockpit">
      <header className="top">
        <span className="top__brand">🛡 SENTINEL</span>
        <span className="top__sub">regression-gating control plane</span>
        {(state?.monitoring || running) && <span className="pill pill--mon">MONITORING</span>}
        <div className="counter">
          <span className="counter__label">EVALS</span>
          <span className={`counter__n num ${flash ? "flash" : ""}`}>{evalCount}</span>
          <span className={`pill ${locked ? "pill--lock" : "pill--open"}`}>{locked ? "🔒 GATE LOCKED" : "🔓 GATE OPEN"}</span>
        </div>
      </header>

      {error && <div className="err">⚠️ {error} — is the agent backend running on :8000?</div>}
      {breakerOpen && (
        <div className="breaker pulse-red">⚠️ PATCH-CREW BREAKER OPEN — runaway patcher <b>{breakerAgent ?? state?.tripped_agent}</b> killed · recovering…</div>
      )}
      <DeployBanner locked={locked} />

      <div className="grid">
        <div className="left">
          <TraceFeedPanel traces={state?.traces ?? []} />
          <EvalTimelinePanel evals={state?.evals ?? []} />
          <WeaveMonitorPanel history={state?.signal_history ?? []} url={state?.weave_monitor_url} />
        </div>

        <div className="console">
          <div className="console__h">Operator Console · CopilotKit</div>
          {(state?.forensic ?? []).length === 0 && !interrupt && (
            <div className="hint">Click <b>Inject Hallucination</b> to watch a production failure become an eval-gated deploy.</div>
          )}
          {(state?.forensic ?? []).map((c, i) => <ForensicCardView key={i} card={c} />)}
          {interrupt && (
            <div className="approve">
              <div className="approve__h">Test #{interrupt.test_id} — regression confirmed fixed</div>
              <ScoreDiff before={interrupt.before} after={interrupt.after} />
              {interrupt.patch && <div className="fcard__patch mono">{interrupt.patch}</div>}
              <div style={{ display: "flex", gap: 10, marginTop: 12 }}>
                <button className="btn btn--approve" onClick={() => resume(true)}>Approve &amp; deploy</button>
                <button className="btn btn--reject" onClick={() => resume(false)}>Reject</button>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="controls">
        <button className="btn" disabled={running} onClick={() => inject("hallucination")}>▶ Inject Hallucination</button>
        <button className="btn btn--danger" disabled={running} onClick={() => inject("runaway")}>💥 Simulate Runaway Patcher</button>
        <button className="btn" onClick={() => fetch(`${BACKEND}/demo/force-reset`, { method: "POST", headers: { "content-type": "application/json" }, body: "{}" })}>↻ Force breaker reset</button>
      </div>

      <CopilotPopup
        instructions="You are SENTINEL's operator copilot. Use the provided regression-gating state to answer questions about the current deploy gate, the captured failure, the proposed patch, and the before/after eval scores. Be concise and operational."
        labels={{ title: "Ask SENTINEL", initial: "Ask about the current regression, the deploy gate, or the proposed patch." }}
      />
    </main>
  );
}

function TraceFeedPanel({ traces }: { traces: Trace[] }) {
  return (
    <div className="panel"><div className="panel__h">Production trace feed · live</div><div className="panel__b">
      {traces.length === 0 && <div className="trace"><span className="trace__op">monitoring research_pipeline…</span></div>}
      {traces.map((t) => (
        <div key={t.run_id} className={`trace ${t.failing ? "fail" : ""}`}>
          {t.failing && <span className="dot" />}
          <span className={`badge ${t.signal}`}>{t.signal}</span>
          <span className="trace__op">research_pipeline</span>
          <span className="trace__id">run #{t.run_id}{t.annotated ? " ✓" : ""}</span>
          <span className="trace__lat num">{t.latency_ms}ms</span>
        </div>
      ))}
    </div></div>
  );
}

function EvalTimelinePanel({ evals }: { evals: EvalRow[] }) {
  return (
    <div className="panel"><div className="panel__h">Eval timeline · failures become tests</div><div className="panel__b">
      {evals.length === 0 && <div className="eval"><span className="eval__sig">no regressions yet</span></div>}
      {evals.map((e, i) => (
        <div key={e.id} className={`eval ${i === evals.length - 1 ? "new" : ""}`}>
          <span className="eval__id num">#{e.id}</span>
          <span className="eval__sig">{e.signal}</span>
          <span className="eval__sc num">{e.score}</span>
          <span className={`chip ${e.status}`}>{e.status}</span>
        </div>
      ))}
    </div></div>
  );
}

function WeaveMonitorPanel({ history, url }: { history: { signal: string }[]; url?: string }) {
  const bad = history.filter((h) => h.signal !== "ok").length;
  return (
    <div className="panel"><div className="panel__h">Weave monitor · signals</div><div className="panel__b" style={{ display: "flex", alignItems: "center", gap: 10, padding: 12 }}>
      <span className="mono" style={{ letterSpacing: 2 }}>{history.map((h) => (h.signal === "ok" ? "▁" : "█")).join("") || "▁▁▁"}</span>
      <span style={{ color: "#71717a", fontSize: 12 }}>{bad} signal{bad !== 1 ? "s" : ""} · {history.length} runs</span>
      {url && <a className="sbadge" href={url} target="_blank" rel="noreferrer">open in Weave →</a>}
    </div></div>
  );
}

function ForensicCardView({ card }: { card: ForensicCard }) {
  return (
    <div className="fcard">
      <div className="fcard__top">{AGENT_EMOJI[card.agent] ?? "🤖"} {card.agent}<span className="sbadge">{card.status}</span></div>
      <div className="fcard__detail">{card.detail}</div>
      {card.patch && <div className="fcard__patch mono">{card.patch}</div>}
    </div>
  );
}

function ScoreDiff({ before, after }: { before: number; after?: number | null }) {
  return (
    <div className="diff">
      <div className="diff__row"><span style={{ width: 46, color: "#fca5a5" }}>BEFORE</span><div className="diff__bar before" style={{ width: `${(before ?? 0) * 100}%` }} /><span className="num">{before}</span></div>
      <div className="diff__row"><span style={{ width: 46, color: "#86efac" }}>AFTER</span><div className="diff__bar after" style={{ width: `${(after ?? 0) * 100}%` }} /><span className="num">{after ?? "…"}</span></div>
    </div>
  );
}

function DeployBanner({ locked }: { locked?: boolean }) {
  const [show, setShow] = useState(false);
  const wasLocked = useRef(false);
  useEffect(() => {
    if (wasLocked.current && locked === false) { setShow(true); const t = setTimeout(() => setShow(false), 4000); return () => clearTimeout(t); }
    wasLocked.current = !!locked;
  }, [locked]);
  return show ? <div className="deploy">✅ SENTINEL deploy shipped — regression gated &amp; annotated in Weave</div> : null;
}
