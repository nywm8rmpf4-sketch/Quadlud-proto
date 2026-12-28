"""Publish aggregates only, pinned to one orphan branch. No secrets in the child environment."""
import os,json,sys,subprocess,urllib.request,base64,urllib.error
branch='lab/soleil-lune-r185'
repo='nywm8rmpf4-sketch/Quadlud-proto'
assert os.environ['GITHUB_REPOSITORY']==repo and os.environ['GITHUB_REF']=='refs/heads/'+branch
token=os.environ.pop('PROGRESS_TOKEN')
def api(route,data=None):
    req=urllib.request.Request('https://api.github.com/repos/'+repo+route,
        headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','Content-Type':'application/json'},
        data=json.dumps(data).encode() if data else None,method='PUT' if data else 'GET')
    with urllib.request.urlopen(req,timeout=8) as r:return json.load(r)
p=subprocess.Popen([sys.executable,'-IB','search.py'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,
                   env={'PATH':os.environ['PATH'],'LANG':'C.UTF-8'})
head=os.environ['GITHUB_SHA'];sha=None;rows=[]
for s in p.stdout:
    r=json.loads(s)
    assert set(r)<=set('event phase checkpoint utc start elapsed_s cpu_s counts provisional techniques distinct_families engine engine_results selected selected_engine'.split())
    assert all(isinstance(v,(int,float,str)) or (isinstance(v,dict) and all(type(n)==int for n in v.values())) for v in r.values())
    print(json.dumps(r),flush=True)
    rows.append(r)
    try:
        if api('/git/ref/heads/'+branch)['object']['sha']!=head:raise ValueError()
        data=dict(branch=branch,message='Aggregate '+r['event']+' '+str(r.get('checkpoint',0))+' [skip ci]',
            content=base64.b64encode(json.dumps(rows,indent=2).encode()).decode())
        if sha:data['sha']=sha
        a=api('/contents/progress.json',data);head=a['commit']['sha'];sha=a['content']['sha']
    except Exception:
        print('Progress file unavailable, see cumulative job log',flush=True)
assert p.wait()==0 and rows[-1]['event']=='final'
