"""One bounded exploration branch; thresholds frozen before offline regression."""
import math
from r2.core import Exhausted

NOISE=0.02
SEVERE_RATIO=0.90
MAX_DEPTH=2


class StateManager:
    def __init__(self,root):
        self.states={root.state_id:root};self.scores={root.state_id:1.0}
        self.base_state=self.active_state=self.incumbent_state=root.state_id
        self.branch=None;self.audit=[];self.classifications={root.state_id:'root'}

    def retain(self,parent,candidate,speedup):
        """Called only after VALID/CONFIRMED and contract validation by the adapter."""
        self.states[candidate.state_id]=candidate;self.scores[candidate.state_id]=speedup
        ratio=speedup/self.scores[parent]
        self.classifications[candidate.state_id]=('severe_degradation' if ratio<SEVERE_RATIO else
            'below_parent' if ratio<1 else 'noise_band' if ratio<=1+NOISE else 'improved')

    def feedback(self,serials):
        short=lambda identity:f'S{serials[identity]}'
        return dict(active=short(self.active_state),incumbent=short(self.incumbent_state),
            exploration=dict(anchor=short(self.branch['anchor']),remaining_depth=MAX_DEPTH-self.branch['depth']) if self.branch else None,
            retained_states=[dict(state_id=short(identity),speedup=self.scores[identity],classification=self.classifications[identity])
                for identity in sorted(self.scores,key=lambda x:serials[x])])

    def select(self,identity,*,remaining):
        if remaining<=0:raise Exhausted('explicit exploration requires candidate budget')
        if identity not in self.scores:raise ValueError('state lacks valid confirmed performance')
        if identity==self.active_state:return
        if self.branch:
            raise ValueError('only one exploration branch; revert before selecting another')
        self.branch={'anchor':self.active_state,'depth':1}
        self.active_state=identity
        self.audit.append(dict(decision='EXPLICIT_SELECTION',state=identity,branch=dict(self.branch)))

    def revert(self):
        self.active_state=self.branch['anchor'] if self.branch else self.incumbent_state
        self.branch=None

    def rejected_attempt(self):
        """A consumed expansion cannot keep a bounded branch alive for free."""
        if self.branch:
            self.branch['depth']+=1
            if self.branch['depth']>=MAX_DEPTH:self.revert()

    def observe(self,parent,candidate,speedup,*,changed,validation='VALID',measurement='CONFIRMED',evaluation_reused=False):
        if parent!=self.active_state:raise ValueError('cohort parent must be active')
        if validation!='VALID':raise ValueError('numerical validation failed; stop')
        identity=candidate.state_id;self.states[identity]=candidate
        decision='UNCONFIRMED'
        valid=measurement=='CONFIRMED' and type(speedup) in (int,float) and math.isfinite(speedup) and speedup>0
        if valid:
            self.retain(parent,candidate,speedup)
            ratio=speedup/self.scores[parent]
            if changed and not evaluation_reused and speedup>self.scores[self.incumbent_state]*(1+NOISE):
                self.incumbent_state=identity
            if not changed:decision='NO_STRUCTURE_CHANGE'
            elif ratio<SEVERE_RATIO:decision='SEVERE_RETAINED'
            else:
                anchor=self.branch['anchor'] if self.branch else parent
                if ratio>1+NOISE and speedup>self.scores[anchor]*(1+NOISE):
                    self.active_state=identity;self.branch=None;decision='IMPROVED'
                else:
                    depth=self.branch['depth']+1 if self.branch else 1
                    if depth>=MAX_DEPTH:
                        self.active_state=anchor;self.branch=None;decision='ROLLBACK_DEPTH'
                    else:
                        self.branch=dict(anchor=anchor,depth=depth);self.active_state=identity
                        decision='EXPLORE_MILD' if ratio<1-NOISE else 'EXPLORE_NOISE'
        if decision in ('SEVERE_RETAINED','NO_STRUCTURE_CHANGE','UNCONFIRMED') and self.branch:
            self.rejected_attempt()
            if self.branch is None:decision='ROLLBACK_DEPTH'
        row=dict(decision=decision,parent=parent,candidate=identity,active=self.active_state,
                 incumbent=self.incumbent_state,branch=dict(self.branch) if self.branch else None)
        self.audit.append(row);return row
