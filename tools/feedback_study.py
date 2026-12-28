"""Local outcome feedback stress test. Run without flags to verify archived responses offline.
Use --generate in a separate empty output directory for fresh continuations."""
import os,sys,json,hashlib,argparse,urllib.request as http
from pathlib import Path
from collections import Counter,defaultdict
root=Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0,str(root))
os.environ.pop("LLM_NO_THINK",None)
from check_conversation_results import inputs,load,res,E,names
from replay_conversations import CheckedPlanner,Serial,S,H,compare_residues
from recon import engine
from nl.structured import request_payload,_native_chat,score_response
assert __debug__
model=names['30B']
base="http://127.0.0.1:11434"
sha=lambda x:hashlib.sha256(x).hexdigest()
def dump(x):return json.dumps(x,sort_keys=True,allow_nan=False)
def read_api(url,data=None):
    with http.build_opener(http.ProxyHandler({})).open(http.Request(base+url,data,{'Content-Type':'application/json'}),timeout=480) as rep:
        return json.load(rep)
ap=argparse.ArgumentParser()
ap.add_argument('--out',type=Path,default=Path('revision/feedback'))
ap.add_argument('--generate',action='store_true')
args=ap.parse_args()
out=args.out
if args.generate:out.mkdir(exist_ok=True,parents=True)
log=out/'turns.jsonl'
old=load(log) if log.exists() else []
meta=json.loads((res/'qwen3_run.json').read_text())
if args.generate:
    tag=next(t for t in read_api('/api/tags')['models'] if t['name']==model)
    assert tag['digest']==meta['digest']
    m=dict(model=model,digest=tag['digest'],runtime=read_api('/api/version'),driver=sha(Path(__file__).read_bytes()))
    mp=out/'metadata.json'
    if mp.exists():assert json.loads(mp.read_text())==m
    else:mp.write_text(dump(m)+'\n')
else:
    m=json.loads((out/'metadata.json').read_text())
    assert m['digest']==meta['digest'] and m['driver']==sha(Path(__file__).read_bytes())
_,gold,_=inputs()
source=load(res/'e3_qwen3_30b_a3b.jsonl')
original={(r['conversation_id'],r['turn']):r for r in source if r['method']=='structured'}
assert set(original)==set(gold)
pool=E.pool_for('human',E.build_human_suite(),[])
W,snap=H.build_world()
engine.install(snap,W.n_pid)
ctx=S.Ctx(Serial(),1,H.T_NOW,W)
def run(raw,agent):
    act,p=H.validate_slots(raw)
    if p is None:return {'outcome':act['action'],'reason':act.get('reason','')}
    h0,h1=p['h0'],p['h1']
    if not(h0.is_integer() and h1.is_integer() and 0<=h0<h1<=H.T_NOW):
        agent.reset()
        return {'outcome':'unsupported','reason':'invalid or unsupported time window'}
    spec=S.Spec(tuple(p['dests']),int(h0),int(h1),p['delay_hours'],p['amount_min_cents'])
    result,acct,info=agent.turn(spec,ctx,rules='feedback-v1')
    if result is None:return {'outcome':'unsupported','reason':info['reason']}
    fresh,_,_=S.ConvLocked().turn(spec,ctx)
    assert compare_residues(result,fresh)['agree_fresh']
    want={H.CLS_ID[c] for c in p['classes']}
    got={(W.dest_names()[int(d)],int(t)) for d,t,c in zip(result["dest"],result["txn_id"],result["cls"]) if c in want}
    assert got==H.execute_spec(snap,p)
    return {'outcome':'executed','keys':len(got),'strategy':info['strategy'],'key_hash':sha(dump(sorted(got)).encode())}
def feedback(r):
    if r['outcome']=='executed':return 'The last query returned '+str(r['keys'])+' distinct destination and transaction pairs.'
    if r['reason']:return 'No query ran. The service reported '+r['reason']+'.'
    if r['outcome']=='refuse':return 'You declined the previous request.'
    return 'You asked for clarification.'
rows=[]
for cid in sorted(set(c for c,k in gold)):
    history=[]
    agent=CheckedPlanner()
    for t in sorted(t for c,t in gold if c==cid):
        w,text,g=gold[cid,t]
        for attempt in (1,2):
            msg=text if not history else feedback(rows[-1]['result'])+' '+('Please reconsider my request using the details already provided. ' if attempt==2 else '')+text
            prompt,_=E.system_and_examples(text,pool,3)
            _,body=_native_chat(request_payload(prompt,msg,model,history,True,think=False),base,True)
            buf=json.dumps(body).encode()
            i=len(rows)
            r=dict(id=cid,turn=t,attempt=attempt,user=msg,request_sha256=sha(buf))
            if t==1 and attempt==1:
                raw=original[cid,t]['raw']
                r['source']='archived-opening'
            elif i<len(old):
                assert old[i]['request_sha256']==r['request_sha256']
                raw=old[i]['raw']
                r.update(source='local',stop=old[i]['stop'])
            else:
                assert args.generate
                resp=read_api('/api/chat',buf)
                assert resp['done'] and resp['model']==model
                raw=resp['message']['content'].strip()
                r.update(source='local',stop=resp.get('done_reason'))
            result=run(raw,agent)
            x=score_response(raw,g)
            ok=x['overall_correct'] and (g['action']!='execute' or result['outcome']=='executed')
            r.update(raw=raw,result=result,action=x['raw_action'],correct=bool(ok),target=g['action'])
            if i<len(old):assert old[i]==r,(i,old[i],r)
            else:
                with log.open('a') as f:f.write(dump(r)+'\n')
                print(i+1,cid,t,attempt,result['outcome'],flush=True)
            rows.append(r)
            history.append(dict(user=msg,assistant=raw))
            # Simulated user knows whether their own request is complete. The
            # branch supplies no gold slots, classes, labels or answers to the model.
            if not(attempt==1 and x['raw_action']=='clarify' and g['action']=='execute'):break
assert len(old)<=len(rows)
first=[r for r in rows if r['attempt']==1]
retry=[r for r in rows if r['attempt']==2]
last=list({(r['id'],r['turn']):r for r in rows}.values())
assert len(first)==len(last)==136
def counts(rr):
    cs=defaultdict(list)
    for r in rr:cs[r['id']].append(r['correct'])
    assert len(cs)==51
    return dict(turns=sum(r['correct'] for r in rr),complete=sum(all(z) for z in cs.values()),by_target=dict(Counter(r['target'] for r in rr if r['correct'])))
def transitions(rr):
    pairs=[(a,b) for a,b in zip(rr,rr[1:]) if a['id']==b['id']]
    return dict(Counter(str(a['correct'])+'-'+str(b['correct']) for a,b in pairs))
report=dict(first=counts(first),last=counts(last),transitions=transitions(first),retries=len(retry),repaired=sum(r['correct'] for r in retry),local=len(rows)-51,outcomes=dict(Counter(r['result']['outcome'] for r in rows)),strategies=dict(Counter(r['result']['strategy'] for r in rows if r['result']['outcome']=='executed')),misinterpreted=sum(r['result']['outcome']=='executed' and not r['correct'] for r in rows),trace_sha256=sha(log.read_bytes()))
summary=out/'summary.json'
if args.generate:summary.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
else:assert json.loads(summary.read_text())==report
print(report)
