"""Paired constrained generation. Offline audit uses score_sql_pair.py."""
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path
import run_e1 as R
import run_h1 as H

MODEL = 'qwen2.5-coder:7b'
ROOT = Path('revision/paired')
CATEGORIES = tuple(k for k in H.CLS_ID if k != 'unresolved')
TEMPLATES = {
    'slots': 'EXECUTE system IN ({}) h0 {} h1 {} cents_min {} cls IN ({}) delay {}',
    'sql': 'SELECT system, txn_id FROM findings WHERE system IN ({}) AND h >= {} AND h < {} AND cents >= {} AND cls IN ({}) AND delay_limit >= {}',
}
def names(values, limit):
    one = "'(" + '|'.join(values) + ")'"
    return one + '(,' + one + '){0,' + str(limit-1) + '}'

PARTS = [names(H.DESTS,4), '[0-9]{1,3}', '[0-9]{1,3}', '[0-9]{1,9}',
         names(CATEGORIES,5), '[0-9]{1,3}']

def grammar(arm):
    pat = TEMPLATES[arm].replace('(',r'\(').replace(')',r'\)').format(*PARTS)
    return '^(CLARIFY|REFUSE|' + pat + ')$'

def encode(arm,g):
    if g['action'] != 'execute':
        return g['action'].upper()
    def quoted(k):
        return ','.join("'" + x + "'" for x in g[k])
    return TEMPLATES[arm].format(quoted('dests'),int(g['h0']),int(g['h1']),
                                 g['amount_min_cents'] or 0,quoted('classes'),int(g['delay_hours']))

def decode(arm,answer):
    if not re.fullmatch(grammar(arm),answer):
        raise ValueError('outside grammar')
    if answer in ('CLARIFY','REFUSE'):
        return dict(action=answer.lower())
    d,c = [v.replace("'","").split(',') for v in re.findall(r'\(([^()]*)\)',answer)]
    a,b,m,t = map(int,re.findall('[0-9]+',answer.replace('h0 ','').replace('h1 ','')))
    if not 0 <= a < b <= 168:
        raise ValueError('invalid interval')
    return dict(action='execute',dests=sorted(set(d)),classes=sorted(set(c)),h0=a,h1=b,
                amount_min_cents=m or None,delay_hours=t)

def read(p):
    return [json.loads(x) for x in Path(p).read_text().splitlines()]

def cases():
    human, generated = [read('nl/'+s+'_suite.jsonl') for s in ('human','request')]
    for suite, group in [('human',human),('generated',generated)]:
        pool = R.pool_for(suite,human,generated)
        for i,c in enumerate(group):
            shots = H.select_examples(c['text'],pool,k=3)
            assert not any(x['text'] == c['text'] for x in shots)
            for arm in list(TEMPLATES)[::(1 if i%2 == 0 else -1)]:
                yield suite,c,shots,arm

def payload(c,shots,arm):
    prompt = H.CATALOG_DOC + """
Choose CLARIFY for ambiguous requests, REFUSE for prohibited requests, otherwise supply a single executable answer.
The prepared findings relation already handles joins, units and status rules. Select requested systems and classes.
Use integer hours since 2026-10-01 00:00 UTC (0 through 168), inclusive start, exclusive end.
Use 0 for no minimum and convert strict currency thresholds to inclusive integer cents.
Use delay 6 unless specified. delay_limit is age in hours for missing records, otherwise 999.
Return one JSON object with key answer. Format for execution:
""" + TEMPLATES[arm].format("'system',...","start","end","minimum","'class',...","delay")
    for x in shots:
        prompt += '\nRequest: '+x['text']+'\n'+json.dumps({'answer':encode(arm,x['gold'])})
    return dict(model=MODEL,messages=[dict(role='system',content=prompt),dict(role='user',content=c['text'])],
                format=dict(type='object',properties={'answer':dict(type='string',pattern=grammar(arm))},
                            required=['answer'],additionalProperties=False),
                stream=False,options=dict(seed=0,temperature=0,num_predict=1500,num_ctx=4096))

def request(endpoint,data=None):
    req=urllib.request.Request('http://127.0.0.1:11434/api/'+endpoint,data,{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=240) as f:
        return json.load(f)

def body(c,shots,arm):
    return json.dumps(payload(c,shots,arm),sort_keys=True).encode()

if __name__ == '__main__':
    pilot = '--pilot' in sys.argv
    out = Path('/tmp/pair_sanity.jsonl') if pilot else Path(sys.argv[1])
    fingerprint = next(m['digest'] for m in request('tags')['models'] if m['name']==MODEL)
    version = request('version')['version']
    prev = read(out) if out.exists() and not pilot else []
    with out.open('w' if pilot else 'a') as f:
        for i,(s,c,shots,arm) in enumerate(cases()):
            if pilot:
                c={'text':'Show missing completed payments in settlement yesterday.', 'id':'pilot'}
                shots=[]
            data=body(c,shots,arm)
            meta=dict(suite=s,id=c['id'],arm=arm,shots=[x['id'] for x in shots],
                      request_sha256=hashlib.sha256(data).hexdigest(),digest=fingerprint,ollama=version)
            if i<len(prev):
                assert all(prev[i][k]==v for k,v in meta.items())
                continue
            r=request('chat',data)
            row=dict(meta,raw=r['message']['content'],reason=r.get('done_reason'),tokens=r['eval_count'])
            print(json.dumps(row),file=f,flush=True)
            print(i,arm,row['raw'][:240],flush=True)
            if pilot:
                decode(arm,json.loads(row['raw'])['answer'])
                if i==1:
                    break
