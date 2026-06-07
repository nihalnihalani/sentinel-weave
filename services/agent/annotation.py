"""AnnotationSpec — the operator's Approve/Reject is written BACK into the original Weave trace as a
structured human annotation. No-ops gracefully without a W&B login."""
from logging_setup import get_logger

log = get_logger("sentinel.annotation")
_spec = None
_ready = False
ANNOTATION_NAME = "deploy-approval"


def ensure_spec() -> None:
    global _spec, _ready
    if _ready:
        return
    _ready = True
    try:
        import weave
        from weave.flow.annotation_spec import AnnotationSpec
        _spec = AnnotationSpec(
            name="deploy_approval",
            description="Operator decision on a gated regression fix",
            field_schema={"type": "string", "enum": ["approved", "rejected"]},
        )
        weave.publish(_spec, ANNOTATION_NAME + "-scorer")
        log.info("AnnotationSpec published")
    except Exception as e:
        log.warning("AnnotationSpec unavailable (%s)", e)
        _spec = None


def write_back(call, decision: str) -> bool:
    """Attach the operator decision as annotation feedback on the original failing call."""
    if _spec is None or call is None:
        return False
    try:
        call.feedback.add(
            f"wandb.annotation.{ANNOTATION_NAME}-scorer",
            payload={"value": decision},
            annotation_ref=_spec.ref.uri(),
        )
        return True
    except Exception as e:
        log.warning("annotation write-back skipped: %s", e)
        return False
