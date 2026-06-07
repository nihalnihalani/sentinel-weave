"""Quality scorers. Real weave.Scorer classes (used by Online Monitors + apply_scorer) plus a
deterministic classifier so the loop runs without any LLM/W&B key."""
import re

try:
    import weave

    class HallucinationScorer(weave.Scorer):
        @weave.op
        def score(self, output: str) -> dict:
            return {"hallucination": _hallucination_score(output)}

    class LazyScorer(weave.Scorer):
        @weave.op
        def score(self, output: str) -> dict:
            return {"lazy": len(str(output)) < 40}
except Exception:  # weave not installed
    HallucinationScorer = LazyScorer = None  # type: ignore


# Deterministic signal classification (no LLM needed) — the demo's "failure detector".
_HALLUCINATION_MARKERS = ("flat tire", "as far as i know", "i think it", "probably", "should be fine")


def _hallucination_score(output: str) -> float:
    o = (output or "").lower()
    hits = sum(1 for m in _HALLUCINATION_MARKERS if m in o)
    return round(min(0.4 + 0.25 * hits, 0.97), 2) if hits else 0.05


def classify(output: str) -> tuple[str, float]:
    """Return (signal, score). Pure/deterministic so the pipeline fails predictably for the demo."""
    h = _hallucination_score(output)
    if h >= 0.6:
        return "hallucination", h
    if len(str(output)) < 40:
        return "lazy", 0.55
    if re.search(r"\b(error|cannot|unable)\b", (output or "").lower()):
        return "bad-response", 0.50
    return "ok", 0.02
