"""R3.2A configuration and batch control; this module's CLI is offline only.

Reviewed execution lives in scripts/run_r3_2a.py and uses runtime_v2's factory.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import yaml
from .tokenizer import count
from .vg_unroll_v2 import verify_manifest

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
PROMPT_VERSION='r3.2a-neutral-v1'
NEUTRAL_TEXT=(HERE/'r32-neutral-prompt.txt').read_text(encoding='utf8').rstrip('\n')
OPERATORS=('gemm','covariance','jacobi-2d','seidel-2d')
SEEDS=(301,401,501)
NORMAL_ENDINGS={'MODEL_STOP','HTTP_BUDGET_EXHAUSTED','CANDIDATE_BUDGET_EXHAUSTED',
    'NO_LEGAL_CANDIDATE','ALL_CANDIDATES_DEGRADED','CONTEXT_BUDGET_EXHAUSTED'}


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def config_hash(config):return sha256(canonical(config)).hexdigest()
def file_hash(path):return sha256(path.read_bytes()).hexdigest()


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seeds',type=int,nargs='+',default=list(SEEDS))
    p.add_argument('--operators',nargs='+',choices=OPERATORS,default=list(OPERATORS))
    p.add_argument('--arms',nargs='+',choices=['B','C'],default=['B','C'])
    p.add_argument('--max-http-requests',type=int,default=15)
    p.add_argument('--max-candidate-attempts',type=int,default=30)
    p.add_argument('--check',action='store_true');p.add_argument('--out',type=Path)
    return p


def effective_config(a):
    for key in ('seeds','operators','arms'):
        values=getattr(a,key)
        if len(values)!=len(set(values)):raise ValueError('duplicate '+key)
    if set(a.arms)!={'B','C'}:raise ValueError('paired B/C required')
    if any(s<0 for s in a.seeds):raise ValueError('negative seed')
    if not 1<=a.max_http_requests<=30 or not 1<=a.max_candidate_attempts<=30:raise ValueError('invalid dual budget')
    profile=yaml.safe_load((ROOT/'configs/model_profile.yaml').read_text(encoding='utf8'))
    cert=verify_manifest();runs=[];pair=0
    for seed in a.seeds:
        for operator in a.operators:
            pair+=1
            for arm in (a.arms if pair%2 else list(reversed(a.arms))):
                index=len(runs)+1
                runs.append(dict(index=index,pair=pair,run_id=f'{index:02d}-{operator}-MEDIUM-s{seed}-{arm}',
                    operator=operator,seed=seed,arm=arm,cse_enabled=arm=='C',size='MEDIUM',
                    max_http_requests=a.max_http_requests,max_candidate_attempts=a.max_candidate_attempts))
    sandbox=ROOT/'m3m4-sandbox'
    # Include transitive search, binding, billing and fail-closed policy code;
    # a hand-picked entry-point list silently misses safety dependencies.
    paths=['r3/r32-neutral-prompt.txt','phase2_g/B-double-prime.txt',
        'scripts/run_r3_0c_census.py','scripts/run_r3_2a.py',
        'scripts/stage2b1_native_recovery.py']
    paths+=sorted(str(p.relative_to(sandbox)).replace('\\','/')
        for package in ('r3','r2','phase2_g','phase2_stage1a','m3_search','m4_static')
        for p in (sandbox/package).rglob('*.py'))
    return dict(schema='r3.2a-paired-v1',preparation_base='2ac06e393a161400725b323bbda92a9a4fc976a2',
        seeds=list(a.seeds),operators=list(a.operators),arms=list(a.arms),size='MEDIUM',
        deferred={'cholesky':'R3.2B'},budgets={'http':a.max_http_requests,'candidates':a.max_candidate_attempts},
        total_limits={'http':len(runs)*a.max_http_requests,'candidates':len(runs)*a.max_candidate_attempts},
        runs=runs,order_policy='seed-major; supplied operator order; alternate B/C and C/B paired blocks',
        prompt=dict(version=PROMPT_VERSION,sha256=file_hash(HERE/'r32-neutral-prompt.txt'),shared_by=['B','C']),
        certification=dict(version=cert['version'],commit='2ac06e393a161400725b323bbda92a9a4fc976a2',
            manifest_sha256=file_hash(HERE/'vg_unroll_v2/manifest.json'),files=cert['files']),
        history_policy=dict(version='r3.2-shared-history-v1',recent_complete_cohorts=2,
            grouping='full parent state identity + normalized actions',retain_internal_logs=True,
            context_soft=7168,context_hard=7680,compression='lossless duplicate references; never truncate core'),
        model=dict(repo=profile['repo'],revision=profile['revision'],service_name=profile['service_name'],
            fingerprints=profile['weight_sha256'],model_profile_sha256=file_hash(ROOT/'configs/model_profile.yaml'),
            runtime_dtype=profile['runtime_dtype'],quantization=profile['quantization'],serving=profile['serving'],
            temperature=1.0,top_p=1.0,max_model_len=8192,max_output_tokens=512,
            seed_policy='run seed + zero-based HTTP index',enable_thinking=False),
        mechanisms=dict(p_v2=True,thresholds='frozen r3/state.py',finalizer='frozen phase2_g/finalizer.py',
            online_extra_native_probes=0,online_feasibility='NOT_PROBED',historical_evidence_injection=False,
            recommendations=False,force_deduplication=False,stop_allowed=True),
        termination=dict(normal=sorted(NORMAL_ENDINGS),finalize_incumbent=True,continue_after_normal=True,
            abort_on=['NUMERICAL_INVALID','EVIDENCE_ERROR','ENVIRONMENT_ERROR','INFRASTRUCTURE_ERROR','FINALIZER_FAILED']),
        source_fingerprints={p:file_hash(ROOT/'m3m4-sandbox'/p) for p in paths},
        automatic_next_experiment=False,native_acceptance_required_before_execution=True)


def parse_config(argv=None):return effective_config(parser().parse_args(argv))


def require_frozen(config):
    frozen=json.loads((HERE/'r32a.frozen.json').read_bytes())
    if frozen['config_sha256']!=config_hash(frozen['effective_config']):raise ValueError('frozen manifest corrupt')
    if config_hash(config)!=frozen['config_sha256']:raise ValueError('effective configuration differs from frozen R3.2A')
    return frozen['config_sha256']


class NeutralPost:
    """Append identical instructions before the final real-token gate in Session."""
    def __init__(self,post):self.post=post;self.tokenizer=post.tokenizer
    def prepare(self,request,post_index=0):
        from phase2_g.messages import WindowExceeded
        try:prepared=self.post.prepare(request,post_index=post_index)
        except WindowExceeded as exc:prepared=exc.evidence
        prepared=deepcopy(prepared);messages=prepared['payload']['messages']
        if not messages or messages[0]['role']!='system':raise ValueError('missing base system prompt')
        if NEUTRAL_TEXT in messages[0]['content']:raise ValueError('neutral prompt already installed')
        messages[0]['content']+='\n\n'+NEUTRAL_TEXT
        prepared['input_tokens']=count(self.tokenizer,messages)
        if prepared['input_tokens']+prepared['reserved_output_tokens']>prepared['max_model_len']:raise WindowExceeded(prepared)
        return prepared
    def send_prepared(self,prepared):return self.post.send_prepared(prepared)


def make_session(spec,config,root,backend,post,*,sink,root_access=None):
    """Shared B/C boundary: require an already constructed versioned runtime."""
    from .session import Session
    require_frozen(config)
    if spec not in config['runs']:raise ValueError('unregistered run')
    model=config['model']
    expected=dict(arm='A+G',model=model['service_name'],seed=spec['seed'],window=model['max_model_len'],
        reserve=model['max_output_tokens'],temperature=model['temperature'],top_p=model['top_p'])
    if any(getattr(post,k,None)!=v for k,v in expected.items()):
        raise ValueError('transport differs from effective model/sampling configuration')
    from .runtime_v2 import validate_runtime
    try:validate_runtime(backend.runtime)
    except (AttributeError,KeyError,ValueError) as exc:
        raise ValueError('backend requires actual versioned certification construction') from exc
    if root is not backend.runtime.root_state:raise ValueError('session ROOT differs from versioned runtime')
    return Session(root,backend,NeutralPost(post),program_id=spec['operator'],size=spec['size'],
        cse_enabled=spec['cse_enabled'],http_limit=spec['max_http_requests'],candidate_limit=spec['max_candidate_attempts'],sink=sink,root_access=root_access)


def run_batch(config,session_factory,sink):
    """Injected local control primitive. CLI never supplies a live factory.

    An ordinary lack of search coverage is not a batch error. A failed Finalizer,
    invalid numerical result or exception remains fatal, with partial evidence.
    """
    digest=require_frozen(config);results=[];http=candidates=0
    sink(dict(status='BATCH_STARTED',config_sha256=digest,effective_config=deepcopy(config)))
    for spec in config['runs']:
        sink(dict(status='RUN_STARTED',run=deepcopy(spec),config_sha256=digest))
        try:
            result=session_factory(deepcopy(spec),deepcopy(config)).run()
            if result.get('status')!='PASS' or result.get('finalizer',{}).get('status')!='PASS':raise RuntimeError('run or Finalizer failed')
            if result.get('stop_reason') not in NORMAL_ENDINGS:raise RuntimeError('unclassified termination')
            for name,cap in [('http',spec['max_http_requests']),('candidates',spec['max_candidate_attempts'])]:
                if type(result.get(name)) is not int or not 0<=result[name]<=cap:raise RuntimeError('budget receipt invalid')
            http+=result['http'];candidates+=result['candidates']
            if http>config['total_limits']['http'] or candidates>config['total_limits']['candidates']:raise RuntimeError('aggregate budget exceeded')
            row=dict(run=spec,result=result,config_sha256=digest);results.append(row)
            sink(dict(status='RUN_COMPLETE',**row))
        except BaseException as exc:
            sink(dict(status='BATCH_ABORTED',run=spec,error=repr(exc),completed=len(results),config_sha256=digest));raise
    sink(dict(status='BATCH_COMPLETE',runs=len(results),http=http,candidates=candidates,config_sha256=digest))
    return results


def main(argv=None):
    a=parser().parse_args(argv);config=effective_config(a)
    if a.check:require_frozen(config)
    result=dict(config_sha256=config_hash(config),effective_config=config)
    if a.out:a.out.write_bytes(json.dumps(result,ensure_ascii=False,indent=2).encode()+b'\n')
    else:print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
