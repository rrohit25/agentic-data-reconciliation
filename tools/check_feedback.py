"""Count paired follow-ups; run after feedback_study.py. Use only first attempts as endpoints."""
import sys,os,json
from pathlib import Path
from collections import Counter
from hashlib import sha256
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from check_conversation_results import inputs,load,res,E,names
from nl.structured import request_payload,_native_chat,score_response,normalize_spec
os.environ.pop('LLM_NO_THINK',None)
out=root/'revision/feedback'
_,labels,_=inputs()
logs=load(out/'turns.jsonl')
first={(r['id'],r['turn']):r for r in logs if r['attempt']==1}
orig={(r['conversation_id'],r['turn']):r for r in load(res/'e3_qwen3_30b_a3b.jsonl') if r['method']=='structured'}
assert set(labels)==set(first)==set(orig) and len(first)==136
traces={r['request_sha256'] for r in load(res/'qwen3_transport.jsonl') if r['method']=='structured'}
pool=E.pool_for('human',E.build_human_suite(),[])
counts=Counter()
counts['both_fields']=counts['preserved']=counts['updated']=counts['clarify_both']=counts['clarify_first']=0
def sig(g):return normalize_spec(E.H.gold_spec(g))
for key in sorted(first):
    cid,t=key
    r=first[key]
    w,text,g=labels[key]
    x=score_response(r['raw'],g)
    assert r['correct']==(x['overall_correct'] and (g['action']!='execute' or r['result']['outcome']=='executed'))
    if t==1:
        assert r['raw']==orig[key]['raw']
        prompt,_=E.system_and_examples(text,pool,3)
        _,body=_native_chat(request_payload(prompt,text,names['30B'],[],True,think=False),'http://127.0.0.1:11434',True)
        assert sha256(json.dumps(body).encode()).hexdigest()==r['request_sha256'] in traces
        continue
    prev=cid,t-1
    p=first[prev]
    pg=labels[prev][2]
    if g['action']!='execute':continue
    if pg['action']=='clarify':
        counts['clarify_pairs']+=1
        counts['clarify_first']+=p['correct']
        counts['clarify_both']+=p['correct'] and r['correct']
        continue
    if pg['action']!='execute':continue
    old,new=sig(pg),sig(g)
    if old==new:continue
    counts['changes']+=1
    unchanged=[i for i in range(len(new)) if old[i]==new[i]]
    changed=[i for i in range(len(new)) if old[i]!=new[i]]
    assert unchanged
    if r['result']['outcome']=='executed':
        pred=normalize_spec(x['spec'])
        counts['preserved']+=all(pred[i]==new[i] for i in unchanged)
        counts['updated']+=all(pred[i]==new[i] for i in changed)
        counts['both_fields']+=pred==new
    counts['both_turns']+=p['correct'] and r['correct']
assert counts['clarify_pairs']==27
print(json.dumps(dict(counts),sort_keys=True,indent=2))
