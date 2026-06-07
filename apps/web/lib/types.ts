export type Signal = "ok" | "lazy" | "bad-response" | "hallucination";

export interface Trace { op: string; run_id: string; signal: Signal; score: number; latency_ms: number; failing?: boolean; annotated?: boolean; }
export interface EvalRow { id: number; signal: string; score: number; status: "pending" | "fixed" | "regressed"; }
export interface ForensicCard { agent: "FailureCapture" | "PatchSuggester" | "SandboxAgent"; status: "thinking" | "acting" | "done"; detail: string; patch?: string; }

export interface SentinelState {
  monitoring?: boolean;
  deploy_locked?: boolean;
  traces?: Trace[];
  evals?: EvalRow[];
  forensic?: ForensicCard[];
  patch?: { before: number; after: number; text: string };
  signal_history?: { t: number; signal: string }[];
  breaker_open?: boolean;
  tripped_agent?: string | null;
  weave_monitor_url?: string;
  weave_trace_url?: string;
}

export interface ApprovalInfo { test_id: number; before: number; after: number; patch: string; node?: string; }
