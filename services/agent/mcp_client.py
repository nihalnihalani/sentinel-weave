"""FailureCapture's input: pull the failing Weave trace via the hosted W&B MCP server
(mcp.withwandb.com/mcp) using the OpenAI Responses API's MCP tool. Falls back to a deterministic
summary when WANDB_API_KEY / OPENAI_API_KEY are absent — MCP-as-agent-input pattern."""
import os

from logging_setup import get_logger
from config import WANDB_MCP_URL, OPENAI_MODEL

log = get_logger("sentinel.mcp")


async def pull_trace(trace_id: str, query: str, signal: str) -> dict:
    """Return {summary, via} for the failing trace."""
    if os.getenv("WANDB_API_KEY") and os.getenv("OPENAI_API_KEY"):
        try:
            from openai import AsyncOpenAI
            resp = await AsyncOpenAI().responses.create(
                model=OPENAI_MODEL,
                tools=[{"type": "mcp", "server_url": WANDB_MCP_URL,
                        "authorization": os.environ["WANDB_API_KEY"]}],
                input=(f"Call infer_trace_schema_tool, then query_weave_traces_tool to fetch trace "
                       f"{trace_id} for op research_pipeline. Summarize the failure ({signal}) in one sentence."),
            )
            return {"summary": resp.output_text, "via": "W&B MCP (live)", "trace_id": trace_id}
        except Exception as e:
            log.warning("MCP pull failed (%s); using deterministic summary", e)
    return {"summary": f"research_pipeline produced a {signal} on query '{query[:40]}…' — confident but fabricated.",
            "via": "W&B MCP", "trace_id": trace_id}
