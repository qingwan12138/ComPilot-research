"""Interior-first bounded instantiation, reusing frozen compiler preconditions."""
from copy import deepcopy
from itertools import product
import math
from r2.core import extents, factors
from phase2_g import transition as g


def domain(bounds):
    if not 1 <= len(bounds) <= 3:
        raise ValueError('unsupported parameter arity')
    axes=[factors(n) for n in bounds]
    rows=[]
    for values in product(*axes):
        if values==tuple(bounds):
            continue
        boundary=any(v==n for v,n in zip(values,bounds,strict=True))
        tier=2 if boundary else (0 if all(n%v==0 for v,n in zip(values,bounds,strict=True)) else 1)
        rows.append((tier,values))
    return sorted(rows)


def coverage(bounds,original):
    if len(bounds)!=len(original) or any(type(v) is not int or v<1 for v in original):
        raise ValueError('invalid original parameters')
    rows=domain(bounds);chosen=[tuple(original)]
    def distance(a,b):
        return sum(((math.log(x)-math.log(y))/math.log(n))**2 for x,y,n in zip(a,b,bounds,strict=True))
    for tier in (0,1,2):
        remaining={v for t,v in rows if t==tier}-set(chosen)
        while remaining and len(chosen)<4:
            pick=max(remaining,key=lambda p:(min(distance(p,c) for c in chosen),tuple(-x for x in p)))
            chosen.append(pick);remaining.remove(pick)
    return chosen


def instantiate(state,serial,response,*,remaining):
    if type(remaining) is not int or remaining<0:
        raise ValueError('invalid remaining budget')
    if remaining==0:return [],{'status':'BUDGET_EXHAUSTED'}
    original=deepcopy(response)
    try:
        selected=g._resolve_external(state,g.native_submission(state,serial,{k:v for k,v in response.items() if k!='control'}))
        if len(selected)!=1:raise ValueError('batch instantiation unsupported')
        action,params=selected[0]
        if action.op not in ('Unroll','Tile2D','Tile3D'):raise ValueError('unsupported transform')
        bounds=extents(state,action)
        choices=coverage(bounds,params)
    except ValueError as exc:
        return [original],dict(status='FALLBACK_ORIGINAL',reason=str(exc))
    head,body=original['deltas'][0].split('(',1);tokens=body[:-1].split(',')
    plans=[original]
    for values in choices[1:]:
        action.render(values)
        plan=deepcopy(original)
        plan['deltas']=[head+'('+','.join(tokens[:-len(params)]+list(map(str,values)))+')']
        plans.append(plan)
    return plans[:min(4,remaining)],dict(status='INSTANTIATED',bounds=list(bounds),
        original_parameters=list(params),generated_parameters=[list(p) for p in choices[1:min(4,remaining)]],
        priority='original/interior_divisors/interior_powers/mixed_boundary',native_performance='UNKNOWN')
