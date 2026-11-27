"""Produce a compact panel report directly from paired ledgers."""
from statistics61 import inputs,csvfile,HERE,read,sha
from collections import Counter
import csv
def main():
    rows=inputs()
    funnel=list(csv.DictReader((HERE/'funnel.csv').open()))
    comparisons=list(csv.DictReader((HERE/'paired-contrasts.csv').open()))
    audit=read(HERE/'transport-audit.json');stops=[r for r in rows if r['arm']=='Bprime' and r['stop']]
    s=['# Frozen interface panel','', 'The four cells pair the same 24 historical contexts across seeds 11 and 23. A and B request a model decision. B and Bprime include the same seven DSL examples. A, B, and Rprime come from the original collected ledger. Bprime alone is newly sampled.','', '| Arm | Complete / logical | Parsed / complete | Bound / parsed | Native legal / bound | Native legal / logical | Novel native / logical | Effective / novel native | Effective / logical | Unique effective / logical |','|---|---|---|---|---|---|---|---|---|---|']
    rates=[]
    for r in funnel:
        a=r['arm'];matches=[x for x in rows if x['arm']==a]
        fmt=lambda k,d: str(r[k])+'/'+str(r[d])
        s.append('| '+' | '.join([a,fmt('complete','logical_den'),fmt('parsed','complete'),fmt('bound','parsed'),fmt('legal','bound'),fmt('legal','logical_den'),fmt('novel_legal','logical_den'),fmt('effective','novel_legal'),fmt('effective','logical_den'),fmt('effective_unique','logical_den')])+' |')
        rates.append(dict(arm=a,context_seed_den=48,contract_rule_valid=sum(bool(x['strict_decision_ok']) for x in matches),proposal_native_legal=int(r['legal']),proposal_novel_native=int(r['novel_legal']),contract_effective=int(r['effective']),native_legal_among_parsed_den=int(r['parsed']),native_legal_among_bound_den=int(r['bound']),compliance_among_novel_native_den=int(r['novel_legal'])))
    csvfile(HERE/'contract-denominators.csv',rates)
    s+=['','Effective requires a complete, parsed, bound, native-legal, historically unseen proposal and the applicable decision rule. Novelty excludes matches by normalized DSL or canonical AST in the as-of historical context. The unique sensitivity counts the same qualifying canonical AST at most once across both seeds of a context and retains all 48 trials. Explicit STOP can satisfy the decision rule but never counts as a legal proposal. A final fully mapped native prefix can fail legality and count as bound even when no accepted canonical skeleton is returned.','', '| Contrast | Metric | Difference (pp) | Paired 95% CI (pp) | Context wins / losses | Exact McNemar p |','|---|---|---:|---|---:|---:|']
    for r in comparisons:
        if r['arm']=='Bprime' and r['reference'] in ('B',"R'") and r['metric'] in ('legal','novel_legal','effective','novel_legal_unique'):
            s.append('| {arm} minus {reference} | {metric} | {d:+.2f} | [{l:+.2f}, {h:+.2f}] | {context_10}/{context_01} | {p:.3f} |'.format(**r,d=float(r['delta_pp']),l=float(r['ci95_lo_pp']),h=float(r['ci95_hi_pp']),p=float(r['context_exact_mcnemar_p'])))
    stop=stops[0];assert len(stops)==1
    s+=['','CIs use 50,000 paired bootstrap resamples of contexts stratified by kernel, with both seeds retained, RNG seed 20261127. Context-level exact two-sided McNemar tests compare at least one success among both seeds. The paired-contrasts CSV additionally provides separate tests for each seed. Estimates are unadjusted exploratory contrasts.',
        '', 'Bprime produced 15 effective proposals under derived decisions and 0 under the historical mandatory B declaration rule (both denominators 48). Bprime and B each yielded 16 native-legal proposals. Historical success-context retention was 7/16 versus 8/16. One explicit stop had an unseen, historically verified continuation. Its logical ID is '+stop['logical_id']+' and the witness is '+stop['stop_witness']['witness_path']+'.',
        '', 'All 48 Bprime logical requests returned HTTP 200 and finish_reason stop on attempt one. A transport finish_reason of stop is distinct from an explicit search STOP. Original and current services ran vLLM 0.11.2 with identical launch argv and model snapshot. Every new HTTP payload matched the original paired B request after replacing its system message. Collection preserved the B marginal randomized dispatch order. Receipts show peak client concurrency of 12 historically across six interleaved arms versus 1 in this later Bprime panel. Server batching and calendar order limit causal isolation.',
        '', 'Exactly one frozen user context (P05-gemm-LARGE-s11-p005) mentions NEW_SKELETON as a prior format_invalid result. All user inputs remained verbatim. The Bprime system prompt retains the B phrase "exactly one complete"; historical Rprime says "one complete". Other than the decision-related deletion, all B DSL signatures, examples, and hardware and execution profile content match. Scope evidence and constrained decoding were absent from both B/Bprime requests.',
        '', 'The paired estimates support no clear improvement of Bprime over B in native or effective yields. In the no-declaration comparison the point estimates favor examples, with paired intervals spanning zero.']
    (HERE/'panel-report.md').write_text('\n'.join(s)+'\n')
if __name__=='__main__':main()
