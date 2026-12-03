"""Sanitize copies of frozen requests, including nested message JSON."""
from copy import deepcopy
import json
import re

HASH=re.compile(r'(?<![0-9a-fA-F])[0-9a-fA-F]{64}(?![0-9a-fA-F])')


def sanitize(value,serials):
    aliases={k:f'S{v}' for k,v in serials.items()}
    aliases.update({k.removeprefix('state-'):v for k,v in list(aliases.items())})
    def walk(item):
        if isinstance(item,dict):
            return {walk(k):walk(v) for k,v in item.items() if not any(x in k.lower() for x in ('elf','sha256','state_digest'))}
        if isinstance(item,(list,tuple)):return [walk(v) for v in item]
        if isinstance(item,str):
            try:
                decoded=json.loads(item)
                if isinstance(decoded,(dict,list)):
                    return json.dumps(walk(decoded),sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
            except (ValueError,TypeError):pass
            for full,short in sorted(aliases.items(),key=lambda p:-len(p[0])):item=item.replace(full,short)
            return HASH.sub('[fingerprint omitted]',item)
        return item
    return walk(deepcopy(value))


def payload_bytes(payload,serials):
    return json.dumps(sanitize(payload,serials),sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf8')
