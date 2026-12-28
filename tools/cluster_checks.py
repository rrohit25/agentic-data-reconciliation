"""Sensitivity to one writer or cloud seed. No model calls or significance tests."""
from pathlib import Path
from collections import defaultdict
from statistics import mean
import json
root=Path(__file__).resolve().parents[1]/'revision'
def rows(p):
    return [json.loads(s) for s in p.read_text().splitlines()]
cloud={}
for seed in (7,8,9):
    data=rows(root/f'window/cloud/e8_e8_aligned_10m_s{seed}_seed{seed}.jsonl')
    assert len(data)==42 and all(r['seed']==seed for r in data)
    def total(arm):
        obs=[r for r in data if r['system']==arm]
        assert len(obs)==len(set(r['turn'] for r in obs))==7
        return sum(r['wall_s'] for r in obs)
    cloud[seed]=total('proposed_record')-total('mv_full_refresh')
result={'record_minus_view_s':cloud,'without_seed':{k:mean(v for j,v in cloud.items() if j!=k) for k in cloud}}
writers=['W01','w1','w2','w3']
scores={}
for model,name in [('7B','qwen2_5_coder_7b'),('30B','qwen3_30b_a3b')]:
    data=rows(root/f'E3_kit/incoming_results/e3_{name}.jsonl')
    for method in ['slot','structured']:
        by=defaultdict(list)
        for r in data:
            if r['method']==method:by[(r['writer_id'],r['conversation_id'])].append(r)
        assert len(by)==51 and sum(map(len,by.values()))==136
        assert all(sorted(r['turn'] for r in v)==list(range(1,v[0]['n_turns']+1)) for v in by.values())
        scores[model+'_'+method]={k:all(r['overall_correct'] for r in v) for k,v in by.items()}
keys=set(scores['30B_slot'])
assert all(set(v)==keys for v in scores.values())
def study(sub):
    def diff(a,b):
        return sum(int(scores[a][k])-int(scores[b][k]) for k in sub)
    return dict(n=len(sub),complete={x:sum(z[k] for k in sub) for x,z in scores.items()},
                format_gap=diff('30B_structured','30B_slot'),configuration_gap=diff('30B_structured','7B_structured'))
result['all']=study(keys)
result['without_writer']={w:study([k for k in keys if k[0]!=w]) for w in writers}
result['by_writer']={w:study([k for k in keys if k[0]==w]) for w in writers}
print(json.dumps(result,indent=2,sort_keys=True))
