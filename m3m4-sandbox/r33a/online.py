"""Online prompt and ticket adapters for the frozen R3 search session."""
from collections import Counter
from copy import copy, deepcopy
import json
from time import monotonic

from phase2_g.messages import WindowExceeded
from r2.execution import ensure_safe_outcome
from r3.context import enforce_window
from r3.feedback import rejection_class
from r3.pilot import NeutralPost
from r3.prompt import sanitize
from r3.session import Session

from .compact import render_messages, request_sections
from .protocol import menu_request, menu_system_prompt
from .session import OfflineMenuArm

ARMS = ('C', 'C-Compact', 'Menu')
EVENTS = ('INVALID_ACTION_ID', 'MODEL_STOP', 'MENU_EMPTY', 'NATIVE_REJECTED')


class CompactPost(NeutralPost):
    """Change only the model view. Menu uses the frozen raw-text transport path."""

    def __init__(self, post, serials, *, menu=False):
        super().__init__(post)
        self.serials = serials
        self.transport = post
        if menu:
            self.transport = copy(post)
            self.transport.arm = 'A+'  # Frozen transport bypasses legacy action parsing.

    def prepare(self, request, post_index=0, *, menu=None):
        try:
            prepared = super().prepare(request, post_index)
        except WindowExceeded as exc:
            prepared = exc.evidence
        payload = sanitize(prepared['payload'], self.serials)
        system, user = (msg['content'] for msg in payload['messages'])
        program, separator, facts = user.rpartition('\n\n{')
        if not separator:
            raise ValueError('missing frozen request JSON')
        request = json.loads('{' + facts)
        if menu is not None:
            request = menu_request(request, menu)
            system = menu_system_prompt(system)
        payload['messages'] = render_messages(system, program, request_sections(request))
        prepared['payload'] = payload
        return prepared

    def send_prepared(self, prepared):
        return self.transport.send_prepared(prepared)


class MechanismJournal:
    """Observe existing events without affecting action selection or search state."""

    def __init__(self, arm, sink):
        self.arm, self.sink = arm, sink
        self.current = None
        self.cse = None
        self.events = Counter(dict.fromkeys(EVENTS, 0))
        self.actions = Counter()
        self.selections = Counter()
        self.digests = Counter()
        self.hist_filtered = self.repeated = self.attempts = 0
        self.parts = []
        self.run_metrics = None
        self.last_budget = dict(http=0, candidates=0, costs={})

    def __call__(self, event):
        self.sink(event)
        status = event['status']
        if status == 'CSE_REBUILT':
            self.cse = event['cse']
            self.current = dict(state_id=event['state']['state_id'], event_counts=dict.fromkeys(EVENTS, 0),
                                candidates_this_round=0, repeated_actions=0)
            self.started = monotonic()
        elif status == 'RUN_FINISHED':
            result = event['result']
            if self.current is not None:
                self._finish_round(result)
            self.run_metrics = dict(status='MECHANISM_RUN', arm=self.arm, events=dict(self.events),
                action_id_selections=dict(self.selections), repeated_menu_digests=sum(
                    count - 1 for count in self.digests.values()), history_filtered=self.hist_filtered,
                comparable_candidate_actions=self.attempts, same_state_repeated_actions=self.repeated,
                same_state_repeat_rate=self.repeated / self.attempts if self.attempts else None,
                full_input_tokens=self.parts, http=result['http'], candidates=result['candidates'],
                physical_costs=result['costs'], wall_seconds=result['wall_seconds'],
                final_confirmed_speedup=result.get('finalizer', {}).get('final_confirmed_speedup'))
            self.sink(self.run_metrics)
        elif self.current is not None:
            self._observe(status, event)

    def _observe(self, status, event):
        row = self.current
        if status == 'ACTION_MENU':
            audit = event['menu']['audit']
            digest = audit['menu_digest']
            row.update(menu_id=event['menu']['menu_id'], menu_digest=digest,
                       repeated_menu_digest=bool(self.digests[digest]), history_filtered=audit['history_filtered'])
            self.digests[digest] += 1
            self.hist_filtered += audit['history_filtered']
        elif status == 'ACTION_SELECTED':
            action_id = event['lineage']['action_id']
            row['action_id'] = action_id
            self.selections[action_id] += 1
        elif status == 'CONTEXT_WINDOW':
            row.update(input_tokens=event['after_tokens'], window_decision=event['decision'])
            self.parts.append(event['after_tokens'])
        elif status == 'POST_STARTED':
            row['http_ordinal'] = event['http_ordinal']
        elif status == 'POST_FINISHED':
            receipt = event['receipt']
            row.update(provider_input_tokens=receipt.get('input_tokens'),
                       provider_output_tokens=receipt.get('output_tokens'))
            if receipt.get('status') == 'PROVIDER_RESPONSE_ERROR':
                raise RuntimeError('invalid provider reply envelope')
            if self.arm != 'Menu' and receipt.get('response') == {'control': 'STOP'}:
                self._count('MODEL_STOP')
        elif status in EVENTS:
            self._count(status)
            if status == 'MENU_EMPTY':
                self._finish_round(self.last_budget)
        elif status == 'CONTEXT_BUDGET_EXHAUSTED':
            self._finish_round(self.last_budget)
        elif status == 'CANDIDATE_RESERVED':
            row['candidates_this_round'] += 1
        elif status == 'CANDIDATE_FINISHED':
            candidate = event['result']
            if self.arm != 'Menu' and rejection_class(candidate) == 'NATIVE_LEGALITY':
                self._count('NATIVE_REJECTED')
            proposal = candidate.get('proposal')
            if proposal and proposal.get('deltas'):
                key = (candidate['parent_state_id'], tuple(proposal['deltas']))
                repeated = bool(self.actions[key])
                self.attempts += 1
                self.repeated += repeated
                row['repeated_actions'] += repeated
                self.actions[key] += 1
        elif status == 'ROUND_FINISHED':
            self._finish_round(event)

    def _count(self, status):
        self.events[status] += 1
        self.current['event_counts'][status] += 1

    def _finish_round(self, outcome):
        current_costs = outcome['costs']
        round_costs = {key: current_costs.get(key, 0) - self.last_budget['costs'].get(key, 0)
                       for key in 'BVE'}
        self.sink(dict(status='MECHANISM_ROUND', arm=self.arm, **self.current,
                       http=outcome['http'], candidates=outcome['candidates'], costs=outcome['costs'],
                       http_this_round=outcome['http'] - self.last_budget['http'], round_costs=round_costs,
                       round_wall_seconds=monotonic() - self.started))
        self.last_budget = {key: outcome[key] for key in ('http', 'candidates', 'costs')}
        self.current = None


class OnlineSession(Session):
    """Use the frozen execution/finalization loop with a Menu reply boundary."""

    def __init__(self, root, backend, post, *, arm, program_id, root_access, sink):
        if arm not in ARMS or (post.arm, post.window, post.reserve, post.temperature, post.top_p) != (
                'A+G', 8192, 512, 1.0, 1.0) or post.tokenizer is None:
            raise ValueError('invalid R3.3B arm, transport or window')
        self.arm = arm
        self.metrics = MechanismJournal(arm, sink)
        super().__init__(root, backend, NeutralPost(post), program_id=program_id, sink=self.metrics,
                         http_limit=15, candidate_limit=30, root_access=root_access)
        if arm != 'C':
            self.post = CompactPost(post, self.f.serials, menu=(arm == 'Menu'))
        if arm == 'Menu':
            self.menu = OfflineMenuArm(self.f, program_id, run_seed=post.seed, sink=self.sink)

    def step(self):
        if self.arm != 'Menu':
            return super().step()
        request = self.request()
        if request is None:
            return False
        f = self.f
        state = f.manager.states[f.manager.active_state]
        menu = self.menu.offer(state, self.metrics.cse)
        if menu is None:
            self.stop_reason = 'MENU_EMPTY'
            return False
        ticket = menu['menu_id']
        prepared = self.post.prepare(request, f.budget.http, menu=menu)
        window = enforce_window(prepared, self.post.tokenizer)
        prepared = window.pop('prepared')
        status = window.pop('status')
        self.sink(dict(status='CONTEXT_WINDOW', decision=status, **window))
        if status == 'CONTEXT_BUDGET_EXHAUSTED':
            self.menu.protocol.current = None
            self.stop_reason = status
            f.stopped = True
            self.sink(dict(status=status, prepared=prepared, menu_id=ticket))
            return False

        self.menu.reserve_http(ticket)
        self.sink(dict(status='POST_STARTED', http_ordinal=f.budget.http, menu_id=ticket, prepared=prepared))
        response = self.post.send_prepared(prepared)
        f.budget.usage(dict(prompt_tokens=response.get('input_tokens'), completion_tokens=response.get('output_tokens')))
        self.sink(dict(status='POST_FINISHED', http_ordinal=f.budget.http, menu_id=ticket, receipt=response))
        ensure_safe_outcome(response)
        if f.budget.missing_usage:
            raise RuntimeError('missing model usage: reconcile reserved POST')
        raw = response.get('response') if response.get('status') == 'OK' else None
        selected = self.menu.apply(raw, request_menu_id=ticket, certify=self.backend.certify,
                                   build=self.backend.build, evaluate=self.backend.evaluate,
                                   contract=self.backend.contract)
        if selected['status'] == 'MODEL_STOP':
            self.stop_reason = 'MODEL_STOP'
        self.sink(dict(status='ROUND_FINISHED', http=f.budget.http, candidates=f.budget.candidates,
                       costs=deepcopy(f.budget.costs), results=selected.get('candidates', []),
                       registry=deepcopy(f.serials), active=f.manager.active_state,
                       incumbent=f.manager.incumbent_state))
        return not f.stopped
