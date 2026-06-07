"""Central config loaded from env. See .env.example."""
import os
from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
WEAVE_PROJECT = os.getenv("WEAVE_PROJECT", "sentinel")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.5")
AGENT_NAME = os.getenv("AGENT_NAME", "sentinel")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
ALLOWED_ORIGINS = [o.strip() for o in os.getenv(
    "ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()]

# Patch-crew circuit breaker
BREAKER_THRESHOLD = int(os.getenv("BREAKER_THRESHOLD", "5"))
BREAKER_WINDOW_SECONDS = int(os.getenv("BREAKER_WINDOW_SECONDS", "10"))
BREAKER_OPEN_TTL_SECONDS = int(os.getenv("BREAKER_OPEN_TTL_SECONDS", "10"))
DLQ_REDELIVERY_THRESHOLD = int(os.getenv("DLQ_REDELIVERY_THRESHOLD", "3"))
RECURSION_LIMIT = int(os.getenv("RECURSION_LIMIT", "50"))

# W&B MCP server (forensic agent input)
WANDB_MCP_URL = os.getenv("WANDB_MCP_URL", "https://mcp.withwandb.com/mcp")

# Demo pacing (0 disables)
DEMO_STEP_DELAY = float(os.getenv("DEMO_STEP_DELAY", "0.5"))
DEMO_BREAKER_HOLD = float(os.getenv("DEMO_BREAKER_HOLD", "2.5"))
