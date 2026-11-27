import sys,json,os,time
from pathlib import Path
from semantics import request_model,parse_output,validate_decision,DecisionError
from protocol import post,write
from loop import digest,read,read_zframe
class Journal:
    def __init__(self,run,state,arm):
        self.run=run;self.state=state;self.arm=arm;self.q=state['Q']
    def exchange(self,messages,kind):
        from backend import zframe
        n=self.state['P']+1 if kind=='opt' else 0
        lid=f"{self.state['kernel']}/{kind}/{n}"
        seed=self.state['seed']+n
        def next_id():
            self.q+=1
            return self.q
        def send(payload):
            rec=self.run/f'q{self.q:03}.json.zst';intent=self.run/f'q{self.q:03}.intent.json'
            if rec.exists():
                ev=read_zframe(rec)
                if ev['request']!=payload or ev['logical_id']!=lid:raise RuntimeError('receipt conflict')
                return ev['http_status'],ev['response_headers'],ev['response']
            if intent.exists():raise RuntimeError('unresolved HTTP intent; no automatic resampling')
            write(intent,dict(logical_id=lid,seed=seed,q=self.q,payload_sha256=digest(payload)))
            return post(payload)
        def persist(ev):
            f=self.run/f'q{self.q:03}.json.zst'
            if f.exists():return
            tmp=f.with_suffix('.tmp');tmp.write_bytes(zframe(json.dumps(ev).encode()));tmp.replace(f)
            with (self.run/'http.jsonl').open('a') as fp:fp.write(json.dumps({k:v for k,v in ev.items() if k not in ('request','response','response_headers')})+'\n')
        ex=None
        if kind=='opt' and self.arm in ('C','D'):
            cfg=json.loads((Path(__file__).resolve().parents[1]/'interface/preregistration.json').read_text())
            ex={'structured_outputs':{'regex':cfg['wrapper']},'bad_words':['<|endoftext|>']}
        return request_model(messages,kind,seed,send,persist,next_id,logical_id=lid,extra=ex)
