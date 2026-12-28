"""Run the supplementary 30B check locally. Do not send any study data off-host."""
import os,sys,json,hashlib,platform,datetime,urllib.request as u
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0,str(root))
from revision.E3_kit import ingest_study as harness
base='http://127.0.0.1:11434'
model='qwen3:30b-a3b'
kit=Path('revision/E3_kit')
out=kit/'incoming_results'
out.mkdir(exist_ok=True)
os.environ.update(LLM_BASE_URL=base+'/v1',LLM_API_KEY='ollama',LLM_MODEL=model,E3_SHOTS='3',NO_PROXY='*',no_proxy='*')
os.environ.pop('LLM_NO_THINK',None)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def get(s):return json.loads(u.urlopen(base+s,timeout=10).read())
tag=next(x for x in get('/api/tags')['models'] if x['name']==model)
assert tag['digest'].startswith('ad815644918f')
assert sys.version_info[:2]==(3,11) and np.__version__=='2.4.6'
metadata=dict(model=model,digest=tag['digest'],runtime=get('/api/version'),python=platform.python_version(),numpy=np.__version__,shots=3,seed=0,temperature=0,num_predict=1500,think=False,methods=['slot','structured'],input_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((kit/'incoming').glob('*.jsonl'))})
mp=out/'qwen3_run.json'
if mp.exists():assert json.loads(mp.read_text())==metadata
else:mp.write_text(json.dumps(metadata,indent=2)+'\n')
print(now(),metadata,flush=True)
# Record Ollama's stop reason and token counts without storing the requests.
from nl import structured
orig=u.urlopen
class Reply:
 def __init__(self,b):self.b=b
 def read(self):return self.b
 def __enter__(self):return self
 def __exit__(self,*args):pass
def monitored(req,*args,**kw):
 assert req.full_url==base+'/api/chat'
 body=json.loads(req.data)
 assert body['model']==model and body['think']==False and body['options']==dict(temperature=0,seed=0,num_predict=1500)
 with orig(req,*args,**kw) as r:b=r.read()
 info=json.loads(b)
 assert info.get('done') and 'message' in info
 rec={k:info.get(k) for k in ('model','done_reason','prompt_eval_count','eval_count')}
 rec.update(utc=now(),method='structured' if 'format' in body else 'slot',request_sha256=hashlib.sha256(req.data).hexdigest(),reply_sha256=hashlib.sha256(info['message']['content'].encode()).hexdigest(),reasoning_present=bool(info['message'].get('thinking')))
 with (out/'qwen3_transport.jsonl').open('a') as h:h.write(json.dumps(rec)+'\n')
 return Reply(b)
u.urlopen=monitored
sys.argv=['ingest_study.py','--dir',str(kit/'incoming')]
harness.main()
print(now(),'DONE')
