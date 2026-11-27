"""Two-stage decision interpretation shared by the offline and formal experiments."""
from pathlib import Path
import importlib.util
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("frozen_semantics", ROOT/"P0.6-final/vg/semantics.py")
frozen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(frozen)
from protocol import ProposalError
DecisionError = frozen.DecisionError
parse_output = frozen.parse_output
validate_decision = frozen.validate_decision
request_model = frozen.request_model
numeric = frozen.numeric

class DuplicateError(DecisionError):
    pass

def parse_arm(text, arm):
    try:
        proposal, declared, raw = parse_output(text)
        if arm == "Bprime" and declared == "__MULTIPLE__" and raw:
            labels = [next(group for group in m.groups() if group).strip().upper()
                      for m in frozen.META.finditer(raw)]
            if "STOP" in labels and proposal.actions:
                declared = "STOP"
        return proposal, declared, raw
    except ProposalError as exc:
        if isinstance(text, str):
            outside = frozen.BLOCK.split(text)[::2]
            tags = [m.group().strip() for part in outside for m in frozen.META.finditer(part)]
            exc.raw_decision_tag = chr(10).join(tags) or None
        raise

def precheck(arm, declared, proposal, has_active):
    if arm not in ("B", "Bprime"):
        raise ValueError("unknown interface")
    if arm == "Bprime":
        if declared == "STOP" and proposal.actions:
            raise DecisionError("STOP cannot contain transformations")
        return
    if proposal.decision == "STOP" and declared is None:
        declared = "STOP"
    if declared not in frozen.DECISIONS:
        raise DecisionError("missing, unknown or ambiguous decision")
    if declared == "STOP" and proposal.actions:
        raise DecisionError("STOP cannot contain transformations")
    if declared != "STOP" and not proposal.actions:
        raise DecisionError("action sequence required for non-STOP decision")
    if declared in ("TUNE_PARAMETERS", "STRUCTURAL_MUTATE") and not has_active:
        raise DecisionError("this decision requires an active skeleton")

def classify(arm, declared, proposal, current, skeleton, current_skeleton,
             canonical=None, current_canonical=None):
    precheck(arm, declared, proposal, current is not None)
    if proposal.decision == "STOP":
        return "STOP"
    if skeleton is None or (current is not None and current_skeleton is None):
        raise ValueError("complete bound skeleton required")
    if current is None:
        derived = "NEW_SKELETON"
    elif canonical is not None and canonical == current_canonical:
        raise DuplicateError("Repeated native canonical AST.")
    elif skeleton != current_skeleton:
        derived = "STRUCTURAL_MUTATE"
    elif numeric(proposal) != numeric(current):
        derived = "TUNE_PARAMETERS"
    else:
        raise DuplicateError("Unchanged semantic schedule.")
    if arm == "Bprime":
        return derived
    return validate_decision(declared, proposal, current, skeleton=skeleton, current_skeleton=current_skeleton)
