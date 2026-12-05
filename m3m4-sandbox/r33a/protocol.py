"""One-shot, transport-correlated Menu selection without response repair."""
from copy import deepcopy
import json

from .menu import MENU_VERSION, History, build_menu, delta_request, digest, menu_identity, state_hash


INVALID = "INVALID_ACTION_ID"


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON member")
        out[key] = value
    return out


def menu_request(base_request, menu):
    request = deepcopy(base_request)
    request["action_menu"] = {
        "name": menu["name"],
        "menu_id": menu["menu_id"],
        "actions": [{key: deepcopy(row[key]) for key in ("action_id", "target", "action",
                      "parameter_source", "structural_status", "native_feasibility")}
                    for row in menu["actions"]],
    }
    return request


def menu_system_prompt(system):
    """Menu-arm-only renderer. Keep the frozen objective, target and neutral CSE facts."""
    from r3.pilot import NEUTRAL_TEXT

    marker = "\nReturn exactly one JSON object. Allowed controls:"
    domain, boundary, rest = system.partition(marker)
    if not boundary or NEUTRAL_TEXT not in rest or not rest.rstrip().endswith(NEUTRAL_TEXT.rstrip()):
        raise ValueError("expected the frozen neutral grounded system prompt")
    return (
        domain + "\n\n" + NEUTRAL_TEXT.strip() + "\n\n"
        'Read the current Structurally Admissible Action Menu. Reply with exactly one JSON object: '
        '{"action_id":"A3"} selecting an ID offered in this request, or {"control":"STOP"}. '
        "Do not output DSL or additional keys. Structural PASS and NOT_PROBED describe "
        "preconditions and uncertainty; the compiler still certifies any selected action."
    )


class MenuProtocol:
    """The caller supplies the menu ID from request metadata, never from model text."""
    def __init__(self, *, run_seed, history=None):
        self.run_seed = run_seed
        self.history = history if history is not None else History()
        self.request_ordinal = 0
        self.current = None

    def issue(self, state, full_cse):
        self.current = build_menu(state, full_cse, run_seed=self.run_seed,
                                  request_ordinal=self.request_ordinal, history=self.history)
        self.request_ordinal += 1
        return deepcopy(self.current)

    def resolve(self, text, *, request_menu_id, state, full_cse):
        menu = self.current
        if menu is None or request_menu_id != menu["menu_id"]:
            return dict(status=INVALID, reason="stale or missing request menu ID", request_accepted=False)
        self.current = None  # Even a malformed reply consumes the current ticket.
        binding, actions = menu["binding"], menu["actions"]
        ident = full_cse["identity"]
        if (binding["state_hash"] != state_hash(state) or binding["state_id"] != state.state_id
                or binding["state_serial"] != ident["state_version"]
                or binding["program_id"] != ident["program_id"]
                or binding["cse_digest"] != digest(full_cse)
                or binding["policy_version"] != MENU_VERSION
                or menu_identity(binding, actions) != menu["menu_id"]
                or digest(actions) != menu["audit"]["menu_digest"]):
            return dict(status=INVALID, reason="state or menu commitment changed", request_accepted=True)
        if not actions:
            return dict(status="MENU_EMPTY", menu_id=menu["menu_id"], request_accepted=False)
        try:
            reply = json.loads(text, object_pairs_hook=_unique) if isinstance(text, str) else text
        except ValueError:
            reply = None
        if type(reply) is dict and reply == {"control": "STOP"}:
            return dict(status="MODEL_STOP", response=reply, menu_id=menu["menu_id"], request_accepted=True)
        if type(reply) is dict and set(reply) == {"action_id"} and isinstance(reply["action_id"], str):
            action = next((item for item in actions if item["action_id"] == reply["action_id"]), None)
            if action:
                return dict(status="ACTION_SELECTED", response=delta_request(binding["state_serial"], action["action"]),
                            lineage={"menu_id": menu["menu_id"], "action_id": action["action_id"]},
                            request_accepted=True)
        return dict(status=INVALID, reason="expected exactly an offered action_id or STOP", request_accepted=True)
