"""Public aggregate-only publisher, isolated synthetic computation, no credentials inherited by children."""
import os,json,sys,subprocess,urllib.request,base64,math,hashlib,pathlib
branch='lab/killer9-zero-r319';repo='nywm8rmpf4-sketch/Quadlud-proto'
assert os.environ['GITHUB_REPOSITORY']==repo and os.environ['GITHUB_REF']=='refs/heads/'+branch
assert not pathlib.Path('sealed.bin').exists()
token=os.environ.pop('PROGRESS_TOKEN')
keys=set('event checkpoint utc start elapsed_s cpu_s counts selected distinct_families engine'.split());allowed={'fixtures_pass','root_attempts','accepted','root_not_unique','zero_dual_unique','family_repeat','construction_limit','seal_roundtrip_pass','seal_not_run_or_failed','terminal_DONE','terminal_BUDGET_STOP','terminal_FAIL_CLOSED','terminal_SEAL_NOT_QUALIFIED'}|{a+'_'+b for a in ('cover','csp','profile') for b in ('COUNT','LIMIT','TIMEOUT','RSS_LIMIT','INVALID','COMPLETE','STALLED')}
def valid(r,last):
 assert set(r)==keys and r['engine']=='generic-cages-9-zero-v1' and r['event'] in ('start','progress','final')
 assert all(type(r[k]) is int and r[k]>=0 for k in ('checkpoint','selected','distinct_families')) and r['selected']==r['distinct_families']<=120
 assert all(type(r[k]) in (int,float) and math.isfinite(r[k]) and r[k]>=0 for k in ('utc','start','elapsed_s','cpu_s')) and isinstance(r['counts'],dict) and set(r['counts'])<=allowed and all(type(v) is int and v>=0 for v in r['counts'].values())
 assert r['counts'].get('root_attempts',0)<=480
 terminal=[k for k in r['counts'] if k.startswith('terminal_')]
 if r['event']=='final':assert len(terminal)==1 and r['counts'][terminal[0]]==1
 else:assert not terminal
 if last:
  assert last['event']!='final' and r['event']!='start' and r['checkpoint']>=last['checkpoint'] and r['selected']>=last['selected'] and r['elapsed_s']>=last['elapsed_s'] and r['cpu_s']>=last['cpu_s'] and r['start']==last['start']
 else:assert r['event']=='start' and r['checkpoint']==0
 return r
def api(route,data=None):
 req=urllib.request.Request('https://api.github.com/repos/'+repo+route,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','Content-Type':'application/json'},data=json.dumps(data).encode() if data else None,method='PUT' if data else 'GET')
 with urllib.request.urlopen(req,timeout=8) as r:return json.load(r)
p=subprocess.Popen([sys.executable,'-B','-E','-s','zero.py','--roots','480','--seconds','1800','--recipient','recipient.pem','--sealed-output','sealed.bin'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,env={'PATH':os.environ['PATH'],'LANG':'C.UTF-8'})
head=os.environ['GITHUB_SHA'];sha=None;rows=[]
try:
 for s in p.stdout:
  r=valid(json.loads(s),rows[-1] if rows else None);print(json.dumps(r),flush=True);rows.append(r)
  try:
   if api('/git/ref/heads/'+branch)['object']['sha']!=head:raise ValueError()
   data=dict(branch=branch,message='Aggregate '+r['event']+' '+str(r.get('checkpoint',0))+' [skip ci]',content=base64.b64encode(json.dumps(rows,indent=2).encode()).decode())
   if sha:data['sha']=sha
   a=api('/contents/progress.json',data);head=a['commit']['sha'];sha=a['content']['sha']
  except Exception:print('Progress file unavailable, see cumulative job log',flush=True)
 assert p.wait()==0 and rows and rows[-1]['event']=='final'
 selected=rows[-1]['selected'];assert pathlib.Path('sealed.bin').is_file()==bool(selected)
except BaseException:
 if p.poll() is None:p.kill();p.wait()
 raise SystemExit(1)
