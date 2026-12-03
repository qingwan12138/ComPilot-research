"""Proposal-formation boundary only; does not repair or validate any DSL."""
import re


def formed(response,arm):
    if arm=='A':
        if not isinstance(response,str):return False
        from phase2_stage1a.lexical import _body, _OPEN
        try:body=_body(response).strip()
        except ValueError:return False
        return bool(body) and body.upper()!='STOP' and bool(_OPEN.search(response) or re.match(r'comp[0-9]+\s*\.',body,re.I))
    return (isinstance(response,dict) and response.get('control')=='APPLY_DELTA'
            and isinstance(response.get('deltas'),list) and bool(response['deltas'])
            and all(isinstance(s,str) and bool(s.strip()) for s in response['deltas']))
