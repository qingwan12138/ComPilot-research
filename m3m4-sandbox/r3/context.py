"""Lossless wire compression and real-token hard gate, without a model client."""
from copy import deepcopy
import json
from .tokenizer import count

SOFT=7168
HARD=7680


def enforce_window(prepared,tokenizer):
    result=deepcopy(prepared)
    if result.get('max_model_len')!=8192 or result.get('reserved_output_tokens')!=512:
        raise ValueError('R3 context contract requires 8192/512')
    before=count(tokenizer,result['payload']['messages'])
    if before is None:raise ValueError('real local tokenizer required')
    attempted=before>SOFT
    if attempted:
        for message in result['payload']['messages']:
            text=message['content'];start=text.find('\n\n{')
            if start<0:continue
            try:value=json.loads(text[start+2:])
            except ValueError:continue
            cse=value.get('compiler_semantic_environment')
            if isinstance(cse,dict):
                # Replace exact duplicates only. Fixed semantic core is retained.
                for key in ('feedback','history'):
                    if key in value and cse.get(key)==value[key]:cse[key]={'same_as':'/'+key}
                    elif key=='history' and isinstance(cse.get(key),dict) and isinstance(value.get(key),dict):
                        for field,fact in value[key].items():
                            if cse[key].get(field)==fact:cse[key][field]={'same_as':'/history/'+field}
            # JSON whitespace only; recent cohorts and global ledger remain complete.
            message['content']=text[:start+2]+json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    after=count(tokenizer,result['payload']['messages']);result['input_tokens']=after
    return dict(status='READY' if after<=HARD else 'CONTEXT_BUDGET_EXHAUSTED',
        compression_attempted=attempted,before_tokens=before,after_tokens=after,prepared=result)
