"""R3 native-node alias adapter; frozen G2 remains the final scope authority."""
from copy import deepcopy
import json
import re
from r2.core import normalize as frozen_normalize
from phase2_g.transition import Rejection, _SIGNATURES


def axis_proof(state, roles):
    """Require the complete owner set and the entire native ancestor path."""
    tree = state.tree
    signatures = []
    evidence = []
    try:
        for role in roles:
            path = tree[role['receiver']][role['computation']]['levels'][:role['level']+1]
            if len(path) != role['level']+1: raise ValueError('missing ancestor')
            signature = [(n['node_id'], sorted(n['members'])) for n in path]
            if any(not n['node_id'] or not n['members'] for n in path): raise ValueError('missing identity')
            signatures.append(json.dumps(signature, sort_keys=True))
            evidence.append(dict(alias=role['id'], computation=role['computation'], path=signature))
        if not signatures or len(set(signatures)) != 1: raise ValueError('distinct native axes')
        node = path[-1]; owners = set(node['members']); observed = set()
        for block in tree.values():
            for name, spec in block.items():
                for level, other in enumerate(spec['levels']):
                    if other.get('node_id') == node['node_id']:
                        candidate = [(n['node_id'], sorted(n['members'])) for n in spec['levels'][:level+1]]
                        if json.dumps(candidate, sort_keys=True) != signatures[0]:
                            raise ValueError('owner/ancestor mismatch')
                        observed.add(name)
        if observed != owners or not {r['computation'] for r in roles} <= owners:
            raise ValueError('incomplete owner membership')
    except (KeyError, TypeError, ValueError) as exc:
        raise Rejection('INVALID_SUBMISSION', 'UNKNOWN native alias identity: '+str(exc)) from exc
    return dict(native_node_id=node['node_id'], owners=sorted(owners), ancestor_path=signature,
                representative=min(r['id'] for r in roles), aliases=evidence)


def normalize(state, serial, response, *, enabled, expected_base_id):
    original = deepcopy(response); proposal = deepcopy(response); proofs = []
    # Frozen validation checks malformed envelopes, stale identities and all primitives.
    if (enabled and isinstance(proposal, dict) and isinstance(proposal.get('deltas'), list)
            and state.state_id == expected_base_id):
        roles = [r for group in state.prompt_contract(serial)['SCOPE_GROUPS'] for r in group['roles']]
        for index, dsl in enumerate(proposal['deltas']):
            match = re.fullmatch(r'(comp\d+)\.([A-Za-z0-9]+)\(([^()]*)\)', dsl) if isinstance(dsl, str) else None
            if not match or match[2] not in _SIGNATURES: continue
            receiver, op, body = match.groups(); axes, _ = _SIGNATURES[op]; offset = int(op == 'Fuse')
            spans = list(re.finditer(r'[^,]+', body)); edits = []
            for span in spans[offset:offset+axes]:
                token = span.group().strip()
                if token.startswith('@'): continue  # never repair an explicit old/cross-receiver role
                level = re.fullmatch(r'L(\d+)', token)
                matches = [r for r in roles if r['receiver'] == receiver and
                           (r['level'] == int(level[1]) if level else r['role'] == token)]
                if len(matches) <= 1: continue
                proof = axis_proof(state, matches)
                start = match.start(3)+span.start()+len(span.group())-len(span.group().lstrip())
                edits.append((start, start+len(token), proof['representative']))
                proofs.append(dict(proof, action_index=index, token=token))
            for start, end, replacement in reversed(edits): dsl = dsl[:start]+replacement+dsl[end:]
            proposal['deltas'][index] = dsl
    result, audit = frozen_normalize(state, serial, proposal, enabled=enabled, expected_base_id=expected_base_id)
    audit.update(original=original, axis_proofs=proofs, adapter='r3.1a-native-node-v1')
    return result, audit
