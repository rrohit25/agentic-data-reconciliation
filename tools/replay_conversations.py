"""Offline interface check using every archived model reply. No new model calls."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import numpy as np
import run_h1 as H
from recon import engine as E, systems as S
from recon.mv_baseline import compare_residues
from checked_planner import CheckedPlanner

class Serial:
    def map(self, fn, items, chunksize=1):
        return list(map(fn,items))

def replay(model="7B"):
    data=Path("revision/E3_kit/incoming_results/e3_qwen2_5_coder_7b.jsonl")
    if model=="30B": data=data.with_name("e3_qwen3_30b_a3b.jsonl")
    rows=list(map(json.loads,data.read_text().splitlines()))
    if len(rows)!=272: raise ValueError("Expected all 272 replies")
    W,snap=H.build_world()
    E.install(snap,W.n_pid)
    ctx=S.Ctx(Serial(),1,H.T_NOW,W)
    replies=sorted(rows,key=lambda r:(r['writer_id'],r['conversation_id'],r['method'],r['turn']))
    out=[]
    last=None
    for row in replies:
        key=row['writer_id'],row['conversation_id'],row['method']
        if key!=last:
            agent=CheckedPlanner()
            last=key
            turn=0
        turn+=1
        if turn!=row['turn']: raise ValueError("Missing or duplicate turn")
        act,parsed=H.validate_slots(row['raw'] or '')
        if act['action']!=row['validator_action']: raise ValueError('Changed validation')
        record=dict(writer=key[0],conversation=key[1],method=key[2],turn=turn,
                    action=act['action'],language_correct=row['overall_correct'])
        out.append(record)
        if parsed is None:
            record.update(status="no_execution")
            continue
        h0,h1=parsed['h0'],parsed['h1']
        if not (h0.is_integer() and h1.is_integer() and 0<=h0<h1<=H.T_NOW):
            record.update(status="unsupported_window",h0=h0,h1=h1)
            agent.reset()
            continue
        spec=S.Spec(tuple(parsed['dests']),int(h0),int(h1),parsed['delay_hours'],parsed['amount_min_cents'])
        result,acct,info=agent.turn(spec,ctx,rules="fixed-replay-v1")
        if result is None:
            record.update(status="unsupported_input",reason=info["reason"])
            continue
        fresh,_,_=S.ConvLocked().turn(spec,ctx)
        agreement=compare_residues(result,fresh)
        want={H.CLS_ID[c] for c in parsed['classes']}
        got={(W.dest_names()[int(d)],int(t)) for d,t,c in zip(result["dest"],result["txn_id"],result["cls"]) if c in want}
        direct=H.execute_spec(snap,parsed)
        record.update(status='executed',strategy=info['strategy'],full_fresh=agreement['agree_fresh'],
                      direct_equal=got==direct,logged_size_equal=len(direct)==row['got_size'],
                      missing=len(direct-got),extra=len(got-direct),rows_scanned=acct["rows_scanned"])
    return dict(source_sha256=hashlib.sha256(data.read_bytes()).hexdigest(),records=out)

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',required=True)
    ap.add_argument('--model',choices=['7B','30B'],default='7B')
    args=ap.parse_args()
    report=replay(args.model)
    bad=[]
    for method in ('slot','structured'):
        rows=[r for r in report['records'] if r['method']==method]
        print(method,Counter(r['status'] for r in rows),Counter(r.get('strategy') for r in rows))
        bad.extend(r for r in rows if r['status']=='executed' and not (r['full_fresh'] and r['direct_equal'] and r['logged_size_equal']))
    print("Differences",len(bad),bad[:2])
    Path(args.out).write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    if bad: raise SystemExit(1)
