"""Lossless wire compression and real-token hard gate, without a model client."""
from copy import deepcopy
import json
from .tokenizer import count

SOFT=7168
HARD=7680


def compact_view(value):
    """Exact JSON-pointer aliases in the wire copy; never discard a fact.

    Base history is visited first, identically for B/C. CSE may reference it,
    never the reverse. Fixed compiler facts are not interned or truncated.
    """
    value=deepcopy(value);seen={}
    def visit(item,path):
        encoded=json.dumps(item,sort_keys=True,ensure_ascii=False,separators=(',',':'))
        eligible=(isinstance(item,(dict,list)) and len(encoded)>=80 or isinstance(item,str) and len(item)>=120)
        if eligible and encoded in seen:return {'same_as':seen[encoded]}
        if eligible:seen[encoded]=path
        if isinstance(item,dict):return {k:visit(v,path+'/'+k.replace('~','~0').replace('/','~1')) for k,v in item.items()}
        if isinstance(item,list):return [visit(v,path+'/'+str(i)) for i,v in enumerate(item)]
        return item
    for key in ('history','feedback','cohort_feedback','last_outcome','state_management','idempotence_feedback'):
        if key in value:value[key]=visit(value[key],'/'+key)
    cse=value.get('compiler_semantic_environment')
    if isinstance(cse,dict):
        for key in ('history','feedback'):
            if key in cse:cse[key]=visit(cse[key],'/compiler_semantic_environment/'+key)
    return value


def enforce_window(prepared,tokenizer):
    result=deepcopy(prepared)
    if result.get('max_model_len')!=8192 or result.get('reserved_output_tokens')!=512:
        raise ValueError('R3 context contract requires 8192/512')
    before=count(tokenizer,result['payload']['messages'])
    if before is None:raise ValueError('real local tokenizer required')
    attempted=before>SOFT
    # Default lossless sharing, even below the soft limit.
    for message in result['payload']['messages']:
        text=message['content'];start=text.find('\n\n{')
        if start<0:continue
        try:value=json.loads(text[start+2:])
        except ValueError:continue
        value=compact_view(value)
        # Exact aliases plus JSON whitespace; no semantic truncation.
        message['content']=text[:start+2]+json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    after=count(tokenizer,result['payload']['messages']);result['input_tokens']=after
    return dict(status='READY' if after<=HARD else 'CONTEXT_BUDGET_EXHAUSTED',
        compression_attempted=attempted,default_lossless_sharing=True,
        before_tokens=before,after_tokens=after,prepared=result)
