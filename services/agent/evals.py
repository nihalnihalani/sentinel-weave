"""EvaluationLogger wrapper — every captured failure becomes an incremental eval row (the on-screen
counter). Real Weave when WANDB is logged in; the count is mirrored in Redis so the UI counter and
deploy-gate logic work even without W&B."""
from logging_setup import get_logger
from config import WEAVE_PROJECT

log = get_logger("sentinel.evals")
_evl = None
_HAS = False


def _weave_ready() -> bool:
    try:
        from weave.trace.context.weave_client_context import require_weave_client
        require_weave_client()
        return True
    except Exception:
        return False


def _logger():
    global _evl, _HAS
    if _evl is not None or _HAS:
        return _evl
    _HAS = True
    if not _weave_ready():        # don't instantiate without weave.init -> avoids atexit cleanup errors
        log.info("EvaluationLogger disabled (no active Weave client); counting in Redis only")
        return None
    try:
        from weave import EvaluationLogger
        _evl = EvaluationLogger(model="research_pipeline", dataset="prod_regressions")
        log.info("EvaluationLogger active (project=%s)", WEAVE_PROJECT)
    except Exception as e:
        log.warning("EvaluationLogger unavailable (%s)", e)
        _evl = None
    return _evl


def log_failure(trace_id: str, query: str, output: str, signal: str, score: float) -> None:
    """Log the BEFORE (failing) prediction as a new eval row."""
    evl = _logger()
    if evl is None:
        return
    try:
        pred = evl.log_prediction(inputs={"query": query, "trace_id": trace_id}, output=output)
        pred.log_score(scorer=signal, score=score)
        pred.finish()
    except Exception as e:
        log.warning("log_failure skipped: %s", e)


def log_fix(trace_id: str, query: str, output: str, signal: str, after_score: float) -> None:
    """Log the AFTER (patched) prediction proving the regression is fixed."""
    evl = _logger()
    if evl is None:
        return
    try:
        pred = evl.log_prediction(inputs={"query": query, "trace_id": trace_id, "patched": True}, output=output)
        pred.log_score(scorer=signal, score=after_score)
        pred.finish()
    except Exception as e:
        log.warning("log_fix skipped: %s", e)
