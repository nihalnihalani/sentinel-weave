import { CopilotRuntime, OpenAIAdapter, copilotRuntimeNextJSAppRouterEndpoint } from "@copilotkit/runtime";
import { NextRequest } from "next/server";
import OpenAI from "openai";

// Self-contained default agent so the CopilotKit React provider mounts cleanly (no remote-discovery
// dependency). The "Ask SENTINEL" popup is grounded by useCopilotReadable (live regression state).
// Fully real when OPENAI_API_KEY is set; with no key the components still render and expose state,
// the chat just declines to answer. The forensic generative UI is driven separately over AG-UI.
const openai = new OpenAI({ apiKey: process.env.OPENAI_API_KEY ?? "sk-noop-keyless-demo" });
const serviceAdapter = new OpenAIAdapter({ openai, model: "gpt-4o-mini" });
const runtime = new CopilotRuntime();

export const POST = async (req: NextRequest) => {
  const { handleRequest } = copilotRuntimeNextJSAppRouterEndpoint({
    runtime, serviceAdapter, endpoint: "/api/copilotkit",
  });
  return handleRequest(req);
};
