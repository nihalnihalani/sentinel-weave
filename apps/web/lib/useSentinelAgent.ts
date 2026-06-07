"use client";
import { useCallback, useRef, useState } from "react";
import { HttpAgent, type AgentSubscriber } from "@ag-ui/client";
import type { SentinelState, ApprovalInfo } from "./types";

// Pure AG-UI protocol client (CopilotKit's @ag-ui/client) — the PROVEN path from BLAST-RADIUS.
// STATE_SNAPSHOT/DELTA -> cockpit; on_interrupt CUSTOM event -> ApprovalCard; CIRCUIT_BREAKER_TRIPPED
// CUSTOM event -> red pulse; resume = runAgent({forwardedProps:{command:{resume}}}) on the same threadId.
const AGENT_URL = process.env.NEXT_PUBLIC_AGENT_HTTP_URL ?? "http://localhost:8000/agent";

export function useSentinelAgent() {
  const agentRef = useRef<HttpAgent | null>(null);
  const [state, setStateObj] = useState<SentinelState | null>(null);
  const [interrupt, setInterrupt] = useState<ApprovalInfo | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [breakerAgent, setBreakerAgent] = useState<string | null>(null);

  const applyState = useCallback(() => {
    const s = agentRef.current?.state as SentinelState | undefined;
    if (!s) return;
    setStateObj((prev) => ({ ...prev, ...s }));
    if (s.breaker_open === false) setBreakerAgent(null);
  }, []);

  const subscriber = useCallback((): AgentSubscriber => ({
    onStateSnapshotEvent: () => applyState(),
    onStateDeltaEvent: () => applyState(),
    onCustomEvent: (p: { event: { name?: string; value?: unknown } }) => {
      const { name, value } = p.event ?? {};
      if (name === "on_interrupt") {
        let v: unknown = value;
        if (typeof v === "string") { try { v = JSON.parse(v); } catch { /* keep */ } }
        setInterrupt(v as ApprovalInfo);
      } else if (name === "CIRCUIT_BREAKER_TRIPPED") {
        const v = (typeof value === "string" ? safeParse(value) : value) as { agent_id?: string };
        setBreakerAgent(v?.agent_id ?? "patch-crew");
      }
    },
    onRunFinishedEvent: () => { applyState(); setRunning(false); },
    onRunFailed: (p: { error?: unknown }) => { console.error("[AGUI] run failed", p); setError(String(p?.error ?? "agent run failed")); setRunning(false); },
  }), [applyState]);

  const inject = useCallback(async (trigger: "hallucination" | "runaway") => {
    const agent = new HttpAgent({ url: AGENT_URL, threadId: crypto.randomUUID() });
    agentRef.current = agent;
    agent.setState({ trigger } as SentinelState & { trigger: string });
    setInterrupt(null); setError(null); setBreakerAgent(null); setRunning(true);
    try { await agent.runAgent({}, subscriber()); }
    catch (e) { console.error(e); setError(e instanceof Error ? e.message : "could not reach the agent backend"); }
    finally { setRunning(false); }
  }, [subscriber]);

  const resume = useCallback(async (approved: boolean) => {
    const agent = agentRef.current;
    if (!agent) return;
    setInterrupt(null); setRunning(true);
    try { await agent.runAgent({ forwardedProps: { command: { resume: approved ? "approved" : "rejected" } } }, subscriber()); }
    catch (e) { console.error(e); setError(e instanceof Error ? e.message : "resume failed"); }
    finally { setRunning(false); }
  }, [subscriber]);

  return { state, interrupt, running, error, breakerAgent, inject, resume };
}

function safeParse(s: string): unknown { try { return JSON.parse(s); } catch { return null; } }
