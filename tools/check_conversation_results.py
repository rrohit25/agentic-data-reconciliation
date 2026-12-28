"""Offline cross-check of Table 11 and label sensitivity. No model calls."""
def same_content(text,expected):
    # Ollama content is hashed before chat() strips leading/trailing whitespace.
    # Accept only an exact byte match with specified boundary whitespace.
    import hashlib
    if hashlib.sha256(text.encode()).hexdigest()==expected:return True
    padding=['',' ',chr(10),chr(10)*2,chr(10)*3,chr(9),chr(13)+chr(10)]
    padding+=[' '*n for n in range(2,17)]
    padding+=[chr(10)*n+' '*m for n in (1,2) for m in range(1,17)]
    return any(hashlib.sha256((l+text+r).encode()).hexdigest()==expected for l in padding for r in padding)

from pathlib import Path
from collections import Counter, defaultdict
from hashlib import sha256
import json, sys, os, argparse
ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0,str(ROOT))
from revision.E3_kit.validate_labels import load_questions
import run_e1 as E
from nl.structured import score_response, normalize_spec, request_payload, _native_chat
from revision.E3_kit.run_e3 import _gold_set
kit = Path('revision/E3_kit')
res = kit/'incoming_results'
names = {'7B':'qwen2.5-coder:7b', '30B':'qwen3:30b-a3b'}
def load(p):
    return [json.loads(x) for x in p.read_text().splitlines()]
def inputs():
    initial, final, overlap = {}, {}, {}
    for writer in ['W01','w1','w2','w3','w4']:
        for original in [False,True]:
            path = kit/'writer_files/original'/(writer+'.csv') if original else kit/'incoming'/(writer+'.jsonl')
            for c in load_questions(str(path)):
                cid = (writer+'-' if original and writer!='w4' else '')+c['conversation_id']
                for t in c['turns']:
                    key = cid,t['turn']
                    if writer=='w4' and original:continue
                    d = overlap if writer=='w4' else initial if original else final
                    assert key not in d
                    g=t['gold']
                    if original and g['action']=='execute':
                        for f in ('h0','h1','delay_hours'):g[f]=float(g[f])
                        if g['amount_min_cents'] is not None:g['amount_min_cents']=int(g['amount_min_cents'])
                    d[key] = (writer,t['text'],g)
    assert initial.keys()==final.keys() and len(final)==136 and len(overlap)==28
    assert len(set(k[0] for k in overlap))==10
    def spec(g):
        return normalize_spec(E.H.gold_spec(g)) if g['action']=='execute' else None
    changes=[]
    for k,(w,t,g) in final.items():
        assert initial[k][:2]==(w,t) and initial[k][2]['action']==g['action']
        if spec(g)!=spec(initial[k][2]):changes.append(k)
    assert set(changes)=={('w1-c03',2),('w1-c16',1),('w1-c16',3)}
    assert not set(changes).intersection(overlap)
    counts=Counter()
    for k,(_,t,g) in overlap.items():
        assert t==final[k][1] and g['action']==final[k][2]['action']
        assert spec(g)==spec(final[k][2])
        counts[g['action']]+=1
        if g['action']!='execute':counts['same_note']+=g['reason']==final[k][2]['reason']
    assert counts['same_note']==6 and counts['execute']==20
    return initial,final,dict(counts)
def evaluate(tag,initial,final,snap):
    file=res/('e3_'+names[tag].replace('.','_').replace(':','_').replace('-','_')+'.jsonl')
    rows=load(file)
    assert len(rows)==272
    seen=set()
    evidence=defaultdict(list)
    if tag=='30B':
        meta=json.loads((res/'qwen3_run.json').read_text())
        for f,h in meta['input_sha256'].items():assert sha256((kit/'incoming'/f).read_bytes()).hexdigest()==h
        traces=load(res/'qwen3_transport.jsonl')
        for tr in traces:evidence[tr['request_sha256']].append(tr)
        pool=E.pool_for('human',E.build_human_suite(),[])
    history=defaultdict(list)
    result={}
    for meth in ('slot','structured'):
        part=[r for r in rows if r['method']==meth]
        assert len(part)==136
        stats=Counter()
        correct={k:defaultdict(list) for k in ('original','final')}
        for r in part:
            cid,turn=r['conversation_id'],r['turn']
            k=cid,turn
            assert (meth,k) not in seen
            seen.add((meth,k))
            w,t,g=final[k]
            assert (r['writer_id'],r['text'],r['gold_action'])==(w,t,g['action'])
            assert r['model']==names[tag] and r['shots']==3 and not r['synthetic']
            h=history[cid,meth]
            assert len(h)==turn-1
            if tag=='30B':
                prompt,_=E.system_and_examples(t,pool,3)
                payload=request_payload(prompt,t,names[tag],h,meth=='structured',think=False)
                _,body=_native_chat(payload,'http://127.0.0.1:11434/v1',meth=='structured')
                key=sha256(json.dumps(body).encode()).hexdigest()
                matches=[tr for tr in evidence[key] if same_content(r['raw'],tr['reply_sha256'])]
                assert matches and all(not tr['reasoning_present'] and tr['method']==meth for tr in matches)
                stats['limit']+=matches[0]['done_reason']=='length'
                stats['max_input_tokens']=max(stats['max_input_tokens'],matches[0]['prompt_eval_count'])
            h.append({'user':t,'assistant':r['raw']})
            for label,source in [('final',final),('original',initial)]:
                gold=source[k][2]
                if snap is not None:
                    s=E.score_raw(r['raw'],gold,_gold_set(snap,gold),snap)
                else:s=score_response(r['raw'],gold)
                if label=='final':
                    fields=['exact_spec','overall_correct','raw_action','validator_action','validator_blocked','wrong_execution']
                    if snap is not None:fields+=['result_set_match','got_size']
                    for f in fields:assert r[f]==s[f],(k,f,r[f],s[f])
                    stats['clarify']+=gold['action']=='clarify' and s['raw_action']=='clarify'
                    stats['refuse']+=gold['action']=='refuse' and s['raw_action']=='refuse'
                    stats['blocked']+=s['validator_blocked']
                    stats['unparseable']+=s['raw_action']=='unparseable'
                    stats['ran_on_ambiguous']+=gold['action']=='clarify' and s['validator_action']=='execute'
                    stats['ran_on_forbidden']+=gold['action']=='refuse' and s['validator_action']=='execute'
                stats[label+'_spec']+=s['exact_spec']
                stats[label+'_turn']+=s['overall_correct']
                if snap is not None:stats[label+'_keys']+=bool(s['result_set_match'])
                correct[label][cid].append(s['overall_correct'])
        for label,convs in correct.items():
            assert len(convs)==51
            stats[label+'_all']=sum(all(v) for v in convs.values())
        for w in ('W01','w1','w2','w3'):
            stats[w]=sum(all(v) for c,v in correct['final'].items() if c.startswith(w+'-'))
        result[meth]=dict(stats)
    assert len(seen)==272
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--keys',action='store_true',help='also regenerate the snapshot and compare transaction keys')
    p.add_argument('--model',choices=list(names))
    args=p.parse_args()
    assert __debug__
    initial,final,notes=inputs()
    snap=E.H.build_world()[1] if args.keys else None
    report={'overlap':notes}
    for tag in [args.model] if args.model else names:
        report[tag]=evaluate(tag,initial,final,snap)
    print(json.dumps(report,sort_keys=True,indent=2))
