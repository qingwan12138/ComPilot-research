"""Shared target and program context; explicit Phase 2 wire protocols and POST budget."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

BDOUBLE_PATH = Path(__file__).with_name("B-double-prime.txt")
B_SHA = "5af4c63d1ea61f9be9e3616a3ff82be3f80affb21b3eee54a5dfba59275f9ca1"
ARMS = ("A+", "A+G", "D+G")
ACTIONS = "APPLY_DELTA"
REQUEST_PROTOCOL = dict(version=5, phase="Phase 2", grounded_prompt_revision="short-role-syntax-v3-scope",
                        feedback_revision="rejected-delta-v1",
                        initial_analysis_requests=0,
                        http_budget_scope="optimization_only_including_retries",
                        optimization_http_cap=30, total_stage2a_http_cap=900)

GROUNDED_WIRE_GUIDE = """Action strings use receiver.Operation(arguments), with the receiver before the dot.
Supported signatures (replace every placeholder with values from the current input):
receiver.Parallelize(@axis)
receiver.Reverse(@axis)
receiver.Interchange(@axis1,@axis2)
receiver.Skew(@axis1,@axis2)
receiver.Tile2D(@axis1,@axis2,size1,size2)
receiver.Tile3D(@axis1,@axis2,@axis3,size1,size2,size3)
receiver.Unroll(@axis,factor)
receiver.Fuse(otherReceiver,@axis)
An @axis argument is the complete id string from SCOPE_GROUPS, including @S<number>, receiver and role suffix. Copy it exactly. L0/L1 describe loop levels, not accepted wire arguments. Bare loop names are not role IDs. Parallelize(comp00,i) and Parallelize(L0) are invalid; the receiver belongs before the dot.
For Parallelize the selected role's numeric level must be 0 or 1; a role at level 2 or deeper cannot be parallelized by this interface even if its iterations appear independent. A shared SCOPE_GROUP contains aliases for one physical loop: one action on one receiver addresses all members of that subtree. Shared ownership itself does not forbid a single action. Multiple actions on aliases of the same shared loop are not an independent batch. Native verification remains required.
Copy state_id and integer state_version from the current input for every reply. Do not increment state_version or invent a new state_id. A rejected proposal leaves the state unchanged. Submit only new delta actions; do not repeat active_prefix. Multiple dependent transformations require separate requests; a single batch may contain only independent Parallelize actions.
Do not echo the input state, SCOPE_GROUPS, performance records or this guide. Return only the response JSON, without reasoning or Markdown fences.
These are syntax-only toy input/output pairs for fictitious comp91. They do not recommend an action for the actual workload. Use the actual input's receiver, state and role IDs instead of copying toy IDs.
Toy input: state_id=S91, state_version=91. comp91 has an independent outer row role @S91.comp91.row. The proposed action is Parallelize on that role.
Toy output: {"control":"APPLY_DELTA","base_state_id":"S91","state_version":91,"deltas":["comp91.Parallelize(@S91.comp91.row)"]}
Toy input: state_id=S92, state_version=92. comp91 has consecutive private roles @S92.comp91.row and @S92.comp91.col. The proposed action is Tile2D with factors 4,8.
Toy output: {"control":"APPLY_DELTA","base_state_id":"S92","state_version":92,"deltas":["comp91.Tile2D(@S92.comp91.row,@S92.comp91.col,4,8)"]}
Toy input: state_id=S93, state_version=93. An earlier Parallelize is already active. The proposed new action is Reverse on comp91's inner role @S93.comp91.col. Keep the earlier prefix implicitly.
Toy output: {"control":"APPLY_DELTA","base_state_id":"S93","state_version":93,"deltas":["comp91.Reverse(@S93.comp91.col)"]}
Toy input: exploration is finished.
Toy output: {"control":"STOP"}"""


def read_bdouble(path=BDOUBLE_PATH):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != B_SHA:
        raise ValueError("Frozen B-double-prime hash mismatch")
    return data.decode("utf8")


def split_domain(bdouble):
    """Extract the common target, objective and domain semantics from the pinned text."""
    if hashlib.sha256(bdouble.encode()).hexdigest() != B_SHA:
        raise ValueError("Unexpected B-double-prime version")
    lines = bdouble.splitlines()
    _, semantics = lines[3].split(" Positive factors", 1)
    return "\n".join([lines[0], "Positive factors" + semantics,
                      *[line for line in lines if line.startswith((
                          "Effective target:", "Frozen target profile:", "Frozen execution profile:"))]])


def allowed_controls(arm):
    if arm not in ("A+G", "D+G"):
        raise ValueError("expected a grounded arm")
    return ("APPLY_DELTA", "REVERT_INCUMBENT", "RESET_ROOT", "STOP") if arm == "A+G" else ("APPLY_DELTA", "STOP")


def _serialize_request(request):
    def compact(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    def group_text(group):
        rows = ",\n".join(compact(role) for role in group["roles"])
        items = [compact(k) + ":" + compact(v) for k,v in group.items() if k != "roles"]
        items.append('"roles":[\n' + rows + ']')
        return "{" + ",".join(items) + "}"
    fields = []
    for key, value in request.items():
        if key == "SCOPE_GROUPS":
            value_text = "[\n" + ",\n".join(map(group_text,value)) + "]"
        else:
            value_text = compact(value)
        fields.append(compact(key) + ":" + value_text)
    return "{\n" + ",\n".join(fields) + "\n}"


def make_messages(arm: str, shared_program: str, request: dict, bdouble: str):
    if arm not in ARMS or not isinstance(shared_program, str) or not shared_program.strip():
        raise ValueError("invalid arm or missing shared program")
    common = split_domain(bdouble)
    if arm == "A+":
        # Retain all of the frozen linear prompt's examples and full-schedule instructions.
        lines = bdouble.splitlines()
        # Keep protocol-specific signatures, semantics of full schedules and every toy example.
        linear = [lines[1], lines[2], lines[3].split(" Positive factors", 1)[0], lines[4]]
        examples = bdouble.split("\n\n", 1)[1]
        system = common + "\n" + "\n".join(linear) + "\n\n" + examples
        # This is the frozen *initial* scope, never the currently transformed tree.
        if request.get("scope_prompt"):
            system += "\n\n" + request["scope_prompt"]
    else:
        system = common + "\nReturn exactly one JSON object. Allowed controls: " + ", ".join(allowed_controls(arm)) + "."
        system += (
            '\nFor APPLY_DELTA copy the current state_id into base_state_id, copy integer state_version, '
            'and submit deltas as a JSON list of action strings. For other controls return only control. '
            'Use the selected receiver and its exact versioned @role IDs from SCOPE_GROUPS. '
            'For multi-axis Tile/Interchange/Skew, axes must have compatible ownership under native '
            'scope rules (Tile may pad a shorter computation). Parallelize addresses L0/L1 and affects '
            'the target subtree. Fuse names a distinct computation at the same native level. '
            'Send one delta or up to three independent Parallelize actions in the given order. '
            'A whole batch commits or rolls back. Minimize confirmed paired time.'
        )
        system += "\n\n" + GROUNDED_WIRE_GUIDE
    # Program, computation identities and problem size are identical for all arms.
    wire_request = {key:value for key,value in request.items() if not (arm == "A+" and key == "scope_prompt")}
    user = shared_program + "\n\n" + _serialize_request(wire_request)
    return [{"role":"system", "content":system}, {"role":"user", "content":user}]


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON field: {key}")
        out[key] = value
    return out


def parse_g_reply(content, arm):
    if not isinstance(content, str):
        raise ValueError("missing JSON response")
    text = content.strip()
    fence = chr(96) * 3
    if text.startswith(fence):
        match = re.fullmatch(fence + r"(?:json)?[ \t]*\r?\n([\s\S]*?)\r?\n" + fence, text, re.IGNORECASE)
        if not match:
            raise ValueError("malformed JSON fence")
        text = match.group(1)
    obj = json.loads(text, object_pairs_hook=_unique)
    if type(obj) is not dict or obj.get("control") not in allowed_controls(arm):
        raise ValueError("invalid control for selected arm")
    if obj["control"] != ACTIONS:
        if set(obj) != {"control"}:
            raise ValueError("unexpected control fields")
        return obj
    if (set(obj) != {"control", "base_state_id", "state_version", "deltas"}
            or type(obj["base_state_id"]) is not str or not obj["base_state_id"]
            or type(obj["state_version"]) is not int or obj["state_version"] < 0
            or type(obj["deltas"]) is not list or not 1 <= len(obj["deltas"]) <= 3
            or any(type(s) is not str or not s.strip() for s in obj["deltas"])):
        raise ValueError("invalid delta object")
    return obj


class WindowExceeded(ValueError):
    def __init__(self, evidence):
        self.evidence = evidence
        super().__init__("input_tokens + reserved_output_tokens exceed max_model_len")


def load_tokenizer(path):
    from transformers import AutoTokenizer
    if not Path(path).is_dir():
        raise ValueError("a provisioned local tokenizer directory is required")
    return AutoTokenizer.from_pretrained(str(path), local_files_only=True, trust_remote_code=False)


class WindowedPost:
    def __init__(self, *, arm, program, bdouble, tokenizer, base_url, model, seed,
                 max_model_len=8192, reserved_output_tokens=512, temperature=1.0, top_p=1.0,
                 timeout=120, send=None):
        if arm not in ARMS or not 0 < reserved_output_tokens <= max_model_len:
            raise ValueError("invalid arm or output/window budget")
        self.arm, self.program, self.bdouble = arm, program, bdouble
        self.tokenizer, self.model, self.seed = tokenizer, model, seed
        self.base_url = base_url.rstrip("/")
        self.window, self.reserve = max_model_len, reserved_output_tokens
        self.temperature, self.top_p, self.timeout = temperature, top_p, timeout
        self.send = send or self._http

    def prepare(self, request, post_index=0):
        messages = make_messages(self.arm, self.program, request, self.bdouble)
        tokens = self.tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                                                    enable_thinking=False, return_dict=False)
        if type(tokens) is dict:
            tokens = tokens["input_ids"]
        payload = dict(model=self.model, messages=messages, max_tokens=self.reserve,
                       temperature=self.temperature, top_p=self.top_p, seed=self.seed + post_index,
                       chat_template_kwargs={"enable_thinking":False})
        prepared = dict(payload=payload, input_tokens=len(tokens), max_model_len=self.window,
                        reserved_output_tokens=self.reserve)
        if len(tokens) + self.reserve > self.window:
            raise WindowExceeded(prepared)
        return prepared

    def _http(self, payload):
        request = Request(self.base_url + "/chat/completions", data=json.dumps(payload).encode(),
                          headers={"Content-Type":"application/json"}, method="POST")
        with build_opener(ProxyHandler({})).open(request, timeout=self.timeout) as stream:
            return json.load(stream)

    def send_prepared(self, prepared):
        payload = prepared["payload"]
        row = dict(response=None, retry=False, input_tokens=0, output_tokens=0,
                   raw_request=payload, preflight_input_tokens=prepared["input_tokens"])
        try:
            result = self.send(payload)
        except HTTPError as exc:
            # HTTP response conclusively received; never reclassify as a model syntax error.
            row.update(status="HTTP_ERROR", http_status=exc.code, error=exc.read(2048).decode(errors="replace"),
                       retry=exc.code in (429,502,503,504))
            return row
        # If connection drops after dispatch, execution/usage is uncertain.
        # Propagate and leave the durable POST_STARTED reservation for reconciliation.
        row["raw_response"] = result
        usage = result.get("usage") or {}
        if any(type(usage.get(k)) is not int or usage[k] < 0 for k in ("prompt_tokens","completion_tokens")):
            raise ValueError("response missing accountable usage; reconcile the outstanding POST")
        row.update(input_tokens=usage["prompt_tokens"], output_tokens=usage["completion_tokens"],
                   request_id=result.get("id"))
        choices = result.get("choices", [])
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            row.update(status="PROVIDER_RESPONSE_ERROR", error="expected one choice")
            return row
        choice = choices[0]
        row["finish_reason"] = choice.get("finish_reason")
        if row["finish_reason"] != "stop":
            row["status"] = "TRUNCATED" if row["finish_reason"] == "length" else "PROVIDER_RESPONSE_ERROR"
            return row
        content = (choice.get("message") or {}).get("content")
        try:
            if not isinstance(content, str):
                raise ValueError("missing text")
            row["response"] = content if self.arm == "A+" else parse_g_reply(content,self.arm)
        except ValueError as exc:
            row.update(status="PARSE_FAILED", error=str(exc))
            return row
        row["status"] = "OK"
        return row

    def __call__(self, request):
        return self.send_prepared(self.prepare(request))
