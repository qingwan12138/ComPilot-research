"""Opt-in Stage 1A adapter at the frozen planner protocol boundary."""
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
import sys

PLANNER = Path(__file__).resolve().parents[2] / "P0.5" / "planner"
sys.path.insert(0, str(PLANNER))
try:
    import protocol
finally:
    sys.path.remove(str(PLANNER))

_FENCE = chr(96) * 3
_OPEN = re.compile(r"(?:F\s*<schedule\s*>|<schedule\s*>|Fschedule>?|F(?=\s*\n))".replace("F", _FENCE), re.I)
_CLOSE = re.compile(r"</schedule\s*>\s*(?:F)?|F".replace("F", _FENCE), re.I)
_CONFLICT = re.compile(r"</?\s*schedule\b|F|\bcomp[0-9]+\s*\.\s*[a-z][a-z0-9]*\s*\(".replace("F", _FENCE), re.I)
_ORPHAN = re.compile(r"\b(?:" + "|".join(protocol.OPS) + r")\s*\(", re.I)
_TERM = re.compile(r"(comp[0-9]+)\s*\.\s*([a-z][a-z0-9]*)\s*\(([^()]*)\)", re.I)
_CHAIN = re.compile(r"\.\s*([a-z][a-z0-9]*)\s*\(([^()]*)\)", re.I)
_SEPARATOR = re.compile(r"\s*[+;]\s*|\s+")


@dataclass(frozen=True)
class LexicalResult:
    proposal: protocol.Proposal
    raw_response: str
    raw_schedule: str
    canonical_schedule: str
    normalization_rule: str
    status: str


class LexicalError(protocol.ProposalError):
    def __init__(self, reason, raw_response, raw_schedule=None):
        super().__init__(reason)
        self.raw_response = raw_response
        self.raw_schedule = raw_schedule
        self.canonical_schedule = None
        self.normalization_rule = "rejected"


def _body(text):
    opener = _OPEN.search(text)
    if opener:
        closer = _CLOSE.search(text, opener.end())
        if not closer:
            raise ValueError("no_unique_closing_delimiter")
        outside = text[:opener.start()] + "\n" + text[closer.end():]
        if _CONFLICT.search(outside) or _ORPHAN.search(outside):
            raise ValueError("competing_blocks_or_external_DSL")
        return text[opener.end():closer.start()]
    closers = list(_CLOSE.finditer(text))
    if closers:
        if len(closers) != 1 or text[closers[0].end():].strip():
            raise ValueError("ambiguous_missing_opener")
        text = text[:closers[0].start()]
    bare = protocol.bare_block(text)
    if _ORPHAN.search(text[:text.find(bare)]):
        raise ValueError("orphan_action_before_schedule")
    return bare


def _terms(body):
    parts, rules = [], []
    body = body.strip()
    i = 0
    while i < len(body):
        term = _TERM.match(body, i)
        if not term:
            raise ValueError("incomplete_or_unrecognized_action")
        receiver, op, args = term.groups()
        parts.append(f"{receiver}.{op}({args})")
        i = term.end()
        while chain := _CHAIN.match(body, i):
            op, args = chain.groups()
            parts.append(f"{receiver}.{op}({args})")
            rules.append("explicit_receiver_dot_chain")
            i = chain.end()
        if i == len(body):
            break
        sep = _SEPARATOR.match(body, i)
        if not sep or sep.end() == len(body):
            raise ValueError("bad_or_trailing_delimiter")
        if sep.group().strip() != "+":
            rules.append("semicolon" if ";" in sep.group() else "whitespace")
        i = sep.end()
    return "+".join(parts), rules


def _check_terms(proposal, ids):
    for action in proposal.actions:
        if action.comp not in ids or (action.op == "Fuse" and action.args[0] not in ids):
            raise ValueError("unknown_comp")
        for kind, arg in zip(protocol.OPS[action.op.lower()][1], action.args):
            if kind == "N" and not 1 <= int(arg) <= 2147483647:
                raise ValueError("factor_out_of_range")
        ref = action.args[0]
        if action.op == "Parallelize" and ref.startswith("L") and int(ref[1:]) > 1:
            raise ValueError("parallel_level_out_of_range")


def parse_reply(raw_response, *, enabled=False, finish_reason="stop", computation_ids=()):
    """Parse one model reply. The opt-in path requires the program's actual IDs."""
    if not enabled:
        proposal = protocol.parse_reply(raw_response)
        return LexicalResult(proposal, raw_response, raw_response, proposal.dsl, "disabled", "ORIGINAL")
    body = None
    try:
        if finish_reason != "stop":
            raise ValueError("length_truncated" if finish_reason == "length" else "unfinished_response")
        if not isinstance(raw_response, str) or not raw_response.strip():
            raise ValueError("empty response")
        decisions = protocol.DEC_LINE.findall(raw_response)
        if len(decisions) > 1:
            raise ValueError("multiple decision declarations")
        try:
            original = protocol.parse_reply(raw_response)
        except protocol.ProposalError:
            original = None
        # Frozen protocol additionally accepts a single fenced block with a language name.
        if original and original.form == "tag":
            tag = re.search(r"<schedule\s*>(.*?)</schedule\s*>", raw_response, re.S | re.I)
            before, after = raw_response[:tag.start()], raw_response[tag.end():]
            # A tagged schedule may itself be enclosed in one Markdown code fence.
            if before.count(_FENCE) == 1 and after.count(_FENCE) == 1:
                before = before.replace(_FENCE, "")
                after = after.replace(_FENCE, "")
            elif before.count(_FENCE) == 1 and _FENCE not in after:
                before = re.sub(_FENCE + r"[ \t]*[\w-]*\s*$", "", before)
            if _CONFLICT.search(before + "\n" + after) or _ORPHAN.search(before + "\n" + after):
                raise ValueError("competing_blocks_or_external_DSL")
            body = tag.group(1)
        elif original and original.form == "fence":
            fence = re.search(r"^" + _FENCE + r"[^\n]*\n(.*?)^" + _FENCE + r"\s*$",
                              raw_response, re.M | re.S)
            outside = raw_response[:fence.start()] + "\n" + raw_response[fence.end():]
            if _CONFLICT.search(outside) or _ORPHAN.search(outside):
                raise ValueError("competing_blocks_or_external_DSL")
            body = fence.group(1)
        else:
            body = _body(raw_response)
        if original:
            _check_terms(original, computation_ids)
            return LexicalResult(original, raw_response, body, original.dsl, "identity", "ORIGINAL")
        canonical, rules = _terms(body)
        decision = decisions[0].upper() + "\n" if decisions else ""
        proposal = protocol.parse_reply(decision + "<schedule>" + canonical + "</schedule>")
        _check_terms(proposal, computation_ids)
        if _FENCE in raw_response:
            rules.append("single_fence_or_tag")
        return LexicalResult(proposal, raw_response, body, proposal.dsl,
                             "+".join(dict.fromkeys(rules)) or "single_block", "LEXICALLY_RECOVERED")
    except ValueError as exc:
        raise LexicalError(str(exc), raw_response, body) from exc


@dataclass(frozen=True)
class ReceiptContext:
    kernel: str
    size: str
    source_sha256: str
    generator_sha256: str
    server_sha256: str
    execution_profile_sha256: str
    target: str
    server: str


def _bound_final(result, receipt):
    """Return final legality DSL only for a complete, continuous accepted binder trace."""
    actions = result.proposal.actions
    steps, calls = receipt["steps"], receipt["calls"]
    if not actions or len(steps) != len(actions) or receipt["proposal_dsl"] != result.proposal.dsl:
        return None
    previous = None
    last_index = -1
    for n, (action, step) in enumerate(zip(actions, steps), 1):
        if (step["step"] != n or step["action"] != action.render() or step.get("error")
                or not step["before"] or not step["after"] or not step["bindings"]
                or not step["affected_computations"] or not step["native_action"]
                or (previous is not None and previous != step["before"])):
            return None
        previous = step["after"]
        indices = step["native_call_indices"]
        if (not indices or any(type(i) != int or i < 0 or i >= len(calls) for i in indices)
                or indices != sorted(set(indices)) or indices[0] <= last_index):
            return None
        last_index = indices[-1]
        prefix_calls = [calls[i] for i in indices]
        if any(call.get("exception") or call.get("legality") is False for call in prefix_calls):
            return None
        witnesses = [call for call in prefix_calls if call["operation"] == "legality"
                     and call["schedule"] == step["canonical_prefix"] and call["legality"] is True
                     and call["isl_ast"] and call["isl_ast"] == step["witness_ast"] and call["legality_dsl"]]
        if not witnesses:
            return None
    if receipt["canonical"] != steps[-1]["canonical_prefix"]:
        return None
    return witnesses[-1]["legality_dsl"]


def receipt_stages(result, *, expected_context, receipt_bytes, trusted_sha256):
    """Consume a full frozen-binder trace authenticated by a trusted evidence store.

    trusted_sha256 must come from the store independently of receipt_bytes. The
    envelope contains context, proposal_dsl, canonical, steps, calls, and optionally
    native_process. Omitted independent final process evidence leaves binding accepted.
    """
    stages = (result.status,)
    if (result.status not in ("LEXICALLY_RECOVERED", "ORIGINAL")
            or result.canonical_schedule != result.proposal.dsl
            or hashlib.sha256(receipt_bytes).hexdigest() != trusted_sha256):
        return stages
    scope = asdict(expected_context)
    if any(not isinstance(v, str) or not v or (k.endswith("_sha256") and not re.fullmatch("[0-9a-f]{64}", v))
           for k, v in scope.items()):
        return stages
    try:
        receipt = json.loads(receipt_bytes)
        if (receipt["context"] != scope or receipt.get("error") or receipt.get("truncated")
                or receipt.get("status", "BINDING_ACCEPTED") not in {"BINDING_ACCEPTED", "NATIVELY_CERTIFIED"}
                or receipt.get("finish_reason", "stop") != "stop"):
            return stages
        final = _bound_final(result, receipt)
        if not final:
            return stages
        stages += ("BINDING_ACCEPTED",)
        process = receipt.get("native_process")
        if (process and process["server_sha256"] == expected_context.server_sha256
                and type(process["rc"]) is int and process["rc"] == 0
                and process["argv"] == [expected_context.server, "legality", final]):
            outcome = json.loads(process["stdout"], strict=False)
            if outcome["success"] == 1 and outcome["legality"] == 1:
                stages += ("NATIVELY_CERTIFIED",)
    except (IndexError, KeyError, TypeError, ValueError, AttributeError):
        pass
    return stages
