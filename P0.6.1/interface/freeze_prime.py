from pathlib import Path
import difflib,re
HERE=Path(__file__).resolve().parent
OLD=HERE.parents[1]/'P0.6-final/interface'
b=(OLD/'prompts/B.txt').read_text()
s=b.replace('one decision line and ','')
s=re.sub(r'Use NEW_SKELETON.*?current skeleton\. ', '', s)
s=s.replace('Reasoning, Decision and Schedule','Reasoning and Schedule').replace('Keep all reasoning before Decision, and only','Keep only')
s=re.sub('^Decision: .*\n','',s,flags=re.M)
assert s!=b and not re.search('Decision|NEW_SKELETON|STRUCTURAL_MUTATE|TUNE_PARAMETERS',s)
it=iter(b)
assert all(c in it for c in s)
assert s.split('Effective target:')[1].split('For an optimization')[0]==b.split('Effective target:')[1].split('For an optimization')[0]
assert re.findall(r'<schedule>.*?</schedule>',s)==re.findall(r'<schedule>.*?</schedule>',b)
(HERE/'Bprime.txt').write_text(s)
(HERE/'B-Bprime.diff').write_text(''.join(difflib.unified_diff(b.splitlines(True),s.splitlines(True),'B','Bprime')))
