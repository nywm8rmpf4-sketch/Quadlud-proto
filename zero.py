import argparse,collections,gzip,json,os,pathlib,random,resource,signal,subprocess,sys,time,hashlib,math
import generic as g,mutlib as m,csplib as c
assert __debug__
ROOT=pathlib.Path(__file__).parent; rng=random.SystemRandom(); SOFT=155648; HARD=160*1024*1024
H=lambda x:hashlib.sha256(x).hexdigest();J=lambda x:json.dumps(x,separators=(',',':'),ensure_ascii=False).encode(); SPECS={'cover':'generic.py','csp':'csplib.py','profile':'generic.py'};PINS={k:H((ROOT/v).read_bytes()) for k,v in SPECS.items()};SOURCES={x:H((ROOT/x).read_bytes()) for x in ('generic.py','mutlib.py','csplib.py','seal.cjs','zero.py')};ENV={'PATH':os.environ.get('PATH',''),'LANG':'C.UTF-8'}
class Cut(Exception): pass
class Divergence(Exception): pass
def valid(d):
 return isinstance(d,list) and 1<=len(d)<=81 and all(isinstance(z,list) and len(z)==2 and isinstance(z[0],list) and 1<=len(z[0])<=4 and all(type(i) is int and 0<=i<81 for i in z[0]) and type(z[1]) is int and 1<=z[1]<=30 for z in d) and g.valid(d)
def worker(mode):
 resource.setrlimit(resource.RLIMIT_AS,(HARD,HARD));resource.setrlimit(resource.RLIMIT_CPU,(5,6));signal.signal(signal.SIGALRM,lambda *_:(_ for _ in ()).throw(Cut()));signal.setitimer(signal.ITIMER_REAL,4.9)
 t=time.monotonic();cpu=time.process_time();raw=sys.stdin.buffer.read();q={'status':'ERROR','count':None,'nodes':None,'profile':None}
 try:
  d=json.loads(raw)
  if not valid(d):q['status']='INVALID'
  elif mode=='cover':q.update(status='COUNT',count=g.cover(d))
  elif mode=='csp':
   x=c.count(d);q.update(status=x['status'],count=x['count'],nodes=x['nodes'])
  elif mode=='profile':
   x=g.profile(d)
   if x is None:q['status']='STALLED'
   else:
    tier,tr,blocks,b=x;g.verify(d,b,tier,tr,blocks);q.update(status='COMPLETE',profile={'provisionalTier':tier,'trace':tr,'lowerBlockedAfter':blocks,'occurrences':dict(collections.Counter(z[0] for z in tr))})
  else:raise ValueError()
 except (g.Limit,c.Limit):q.update(status='LIMIT',count=None,profile=None)
 except (Cut,c.Deadline):q.update(status='TIMEOUT',count=None,profile=None)
 except MemoryError:q.update(status='RSS_LIMIT',count=None,profile=None)
 except Exception:q.update(status='ERROR',count=None,profile=None)
 finally:signal.setitimer(signal.ITIMER_REAL,0)
 rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
 if rss>=SOFT:q.update(status='RSS_LIMIT',count=None,profile=None)
 q.update(defSHA=H(raw),sourceSHA=PINS[mode],wallMs=(time.monotonic()-t)*1000,cpuMs=(time.process_time()-cpu)*1000,rssKiB=rss)
 print(json.dumps(q),flush=True)
if len(sys.argv)==3 and sys.argv[1]=='worker':worker(sys.argv[2]);raise SystemExit

def cpu():
 q=resource.getrusage(resource.RUSAGE_CHILDREN);return time.process_time()+q.ru_utime+q.ru_stime
def rss():return max(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
a=argparse.ArgumentParser();a.add_argument('--smoke',action='store_true');a.add_argument('--roots',type=int,default=480);a.add_argument('--seconds',type=int,default=1800);a.add_argument('--recipient');a.add_argument('--sealed-output');args=a.parse_args();roots=12 if args.smoke else args.roots;seconds=min(30,args.seconds) if args.smoke else args.seconds
assert (args.smoke or roots in (120,480)) and 0<seconds<=1800 and (args.smoke or (args.recipient and args.sealed_output))
if args.sealed_output:assert not pathlib.Path(args.sealed_output).exists()
t0=time.monotonic();stamp=time.time();c0=cpu();counts=collections.Counter();records=[];lines=[];families=set();finals=set();geoms=set();checkpoint=0
NAMES={'status','count','nodes','profile','defSHA','sourceSHA','wallMs','cpuMs','rssKiB'}
def remain():return min(seconds-(time.monotonic()-t0),seconds-(cpu()-c0))
def guard(reserve=0):
 if remain()<=reserve or rss()>=SOFT:raise Cut()
def one(q):return q['status']=='COUNT' and q['count']==1
def count(mode,d,reserve=0):
 guard(reserve+.05);wire=J(d);pin=H(wire);t=time.monotonic();ct=cpu()
 try:
  r=subprocess.run([sys.executable,str(ROOT/'zero.py'),'worker',mode],input=wire,capture_output=True,timeout=min(5,remain()-reserve),env=ENV);q=json.loads(r.stdout) if r.returncode==0 else None
 except subprocess.TimeoutExpired:q={'status':'TIMEOUT','count':None,'nodes':None,'profile':None,'defSHA':pin,'sourceSHA':PINS[mode],'wallMs':1000*(time.monotonic()-t),'cpuMs':1000*(cpu()-ct),'rssKiB':rss()}
 except (ValueError,TypeError):q=None
 if q is None or set(q)!=NAMES or q['defSHA']!=pin or q['sourceSHA']!=PINS[mode]:raise Divergence('worker_identity')
 if not all(type(q[k]) in (int,float) and math.isfinite(q[k]) and q[k]>=0 for k in ('wallMs','cpuMs','rssKiB')) or q['rssKiB']>=SOFT:raise Divergence('worker_resource')
 allowed={'COUNT','LIMIT','TIMEOUT','RSS_LIMIT','INVALID'} if mode in ('cover','csp') else {'COMPLETE','STALLED','LIMIT','TIMEOUT','RSS_LIMIT','INVALID'}
 if q['status'] not in allowed:raise Divergence('worker_status')
 if q['status'] in ('COUNT','COMPLETE') and (q['wallMs']>5000 or q['cpuMs']>5000):raise Divergence('worker_metrics')
 if q['status']=='COUNT':assert type(q['count']) is int and q['count'] in (0,1,2) and q['profile'] is None
 if mode=='csp' and q['status']=='COUNT':assert type(q['nodes']) is int and 1<=q['nodes']<=6000
 if q['status']=='COUNT':pass
 elif q['status'] in ('LIMIT','TIMEOUT','RSS_LIMIT','INVALID','STALLED'):assert q['count'] is None and q['profile'] is None
 elif q['status']=='COMPLETE':assert mode=='profile' and q['count'] is None and isinstance(q['profile'],dict)
 else:raise Divergence('worker_error')
 if q['nodes'] is not None:assert type(q['nodes']) is int and 0<=q['nodes']<=6000
 counts[mode+'_'+q['status']]+=1;guard(reserve);return q

def final_allowed(cover,csp):
 assert one(cover)
 if csp['status']=='COUNT' and csp['count']!=1:raise Divergence('counter_disagreement')
 return one(csp)
def receipt(d,q):return {'definition':d,'defSHA':H(J(d)),'canonicalSHA':H(repr(m.canon(d)).encode()),'singleton':m.sig(d)[0],'cover':q}
def fixtures():
 b=[1+(i%9+3*(i//9)+i//27)%9 for i in range(81)];onegrid=[([i],b[i]) for i in range(81)];bad=onegrid.copy();bad[0]=([0],b[1]);many=[([i,i+9],b[i]+b[i+9])for i in range(9)]+onegrid[18:]
 for d,n in [(bad,0),(onegrid,1),(many,2)]:
  for mode in ('cover','csp'):
   q=count(mode,d);assert q['status']=='COUNT' and q['count']==n
 for mode in ('cover','csp'):
  for invalid in [dict(definition=onegrid,solution=b),[([0,80],7)]+onegrid[1:-1]]:assert count(mode,invalid)['status']=='INVALID'
 try:final_allowed({'status':'COUNT','count':1},{'status':'COUNT','count':2})
 except Divergence:pass
 else:raise AssertionError('divergence accepted')
 counts['fixtures_pass']=1

def lineage(i,reserve):
 guard(reserve);b=g.solution();cs=g.build(b,3);m.check(cs,b);assert g.fits(cs,b);f=g.family(b)
 if f in families:counts['family_repeat']+=1;return
 families.add(f);calls=1;q=count('cover',cs,reserve)
 if q['status']=='INVALID' or q['status']=='COUNT' and q['count']==0:raise Divergence('known_solution_missing')
 if not one(q):counts['root_not_unique']+=1;lines.append({'i':i,'checks':calls,'zero':False});return
 first=receipt(cs,q);tested={m.canon(cs)};best=m.sig(cs)[0]
 for branch in range(2):
  cur=cs[:];n=m.sig(cur)[0];branch_calls=0;path=[first]
  while n and branch_calls<19:
   guard(reserve);opts=list(m.moves(cur,b));rng.shuffle(opts);opts.sort(key=lambda t:-t[0]);cand=None
   for gain,a,z,ps in opts:
    x=[v for j,v in enumerate(cur) if j not in (a,z)]+ps;k=m.canon(x)
    if k not in tested:cand=x;tested.add(k);break
   if cand is None:break
   m.check(cand,b);assert g.fits(cand,b);nn=m.sig(cand)[0];assert nn<n and n-nn==gain
   calls+=1;branch_calls+=1;q=count('cover',cand,reserve)
   if q['status']=='INVALID' or q['status']=='COUNT' and q['count']==0:raise Divergence('known_solution_missing')
   if one(q):cur=cand;n=nn;best=min(best,n);counts['accepted']+=1;path.append(receipt(cur,q))
  if n==0:
   calls+=1;assert calls<=40;k=m.canon(cur);geo=m.canon(cur,True);q=count('csp',cur,reserve)
   if q['status']=='INVALID':raise Divergence('invalid_final')
   admitted=final_allowed(path[-1]['cover'],q) and k not in finals and geo not in geoms
   if admitted:
    finals.add(k);geoms.add(geo);root_id=H(repr(f).encode());rec={'cages':cur,'solution':b,'defSHA':H(J(cur)),'canonicalSHA':H(repr(k).encode()),'geometrySHA':H(repr(geo).encode()),'lineageSHA':root_id,'singleton':0,'path':path,'finalCover':path[-1]['cover'],'finalCSP':q,'genericProfile':{'status':'NOT_RUN','provisionalTier':None},'human':None};records.append(rec);counts['zero_dual_unique']+=1
    if remain()>reserve+5:
     pr=count('profile',cur,reserve);assert pr['status']!='INVALID';rec['genericProfile']={'status':pr['status'],'provisionalTier':None,'receipt':{k:v for k,v in pr.items() if k!='profile'}}
     if pr['status']=='COMPLETE':
      p=pr['profile'];assert len(p['trace'])==81 and all(b[z[1]]==z[2] for z in p['trace']);rec['genericProfile'].update(p)
   lines.append({'i':i,'checks':calls,'zero':True,'retained':admitted});return
 assert calls<=39;lines.append({'i':i,'checks':calls,'zero':False,'bestSingletons':best})
def report(event):return {'event':event,'checkpoint':checkpoint,'utc':time.time(),'start':stamp,'elapsed_s':time.monotonic()-t0,'cpu_s':cpu()-c0,'counts':dict(counts),'selected':len(records),'distinct_families':len({r['lineageSHA'] for r in records}),'engine':'generic-cages-9-zero-v1'}
def validate_records():
 assert len(records)<=120 and len({r['canonicalSHA'] for r in records})==len({r['geometrySHA'] for r in records})==len({r['lineageSHA'] for r in records})==len(records)
 for r in records:
  d,b=r['cages'],r['solution'];m.check(d,b);assert g.fits(d,b) and m.sig(d)[0]==r['singleton']==0 and r['human'] is None
  assert H(repr(m.canon(d)).encode())==r['canonicalSHA'] and H(repr(m.canon(d,True)).encode())==r['geometrySHA'] and H(repr(g.family(b)).encode())==r['lineageSHA']
  assert r['finalCover']==r['path'][-1]['cover']
  assert H(J(d))==r['defSHA']==r['finalCover']['defSHA']==r['finalCSP']['defSHA']==r['path'][-1]['defSHA'] and one(r['finalCover']) and one(r['finalCSP']) and r['finalCover']['sourceSHA']==PINS['cover'] and r['finalCSP']['sourceSHA']==PINS['csp']
  for j,step in enumerate(r['path']):
   m.check(step['definition'],b);assert H(J(step['definition']))==step['defSHA']==step['cover']['defSHA'] and one(step['cover']) and step['cover']['sourceSHA']==PINS['cover'] and m.sig(step['definition'])[0]==step['singleton'] and H(repr(m.canon(step['definition'])).encode())==step['canonicalSHA']
   if j:
    prior=r['path'][j-1];assert prior['singleton']-step['singleton'] in (1,2)
    a={(tuple(sorted(c)),t) for c,t in prior['definition']};z={(tuple(sorted(c)),t) for c,t in step['definition']};removed=a-z;added=z-a
    assert len(removed)==2 and len(added) in (1,2) and any(len(c)==1 for c,t in removed) and all(2<=len(c)<=4 for c,t in added)
    assert {i for c,t in removed for i in c}=={i for c,t in added for i in c}
  assert r['path'][-1]['definition']==r['cages']
  pr=r['genericProfile'];assert pr['status'] in ('NOT_RUN','COMPLETE','STALLED','LIMIT','TIMEOUT','RSS_LIMIT')
  if pr['status']!='NOT_RUN':assert pr['receipt']['defSHA']==r['defSHA'] and pr['receipt']['sourceSHA']==PINS['profile'] and pr['receipt']['status']==pr['status']
  if pr['status']=='COMPLETE':
   t=pr['provisionalTier'];assert type(t) is int and 0<=t<=3 and len(pr['trace'])==81 and len(pr['lowerBlockedAfter'])==t and dict(collections.Counter(z[0] for z in pr['trace']))==pr['occurrences'] and all(b[z[1]]==z[2] for z in pr['trace'])
  else:assert pr['provisionalTier'] is None
reason='DONE';print(json.dumps(report('start')),flush=True)
try:
 fixtures();reserve=4 if args.smoke else 16
 for i in range(roots):
  guard(reserve);counts['root_attempts']+=1
  try:lineage(i,reserve)
  except g.Limit:counts['construction_limit']+=1
  if len(records)>=(1 if args.smoke else 120):break
  if time.monotonic()-t0>=300*(checkpoint+1):checkpoint+=1;print(json.dumps(report('progress')),flush=True)
except Cut:reason='BUDGET_STOP'
except (Divergence,AssertionError):reason='FAIL_CLOSED';records.clear()
if reason!='FAIL_CLOSED' and counts['fixtures_pass']==1:
 try:
  guard(.1);validate_records();payload=gzip.compress(J({'schema':'generic-cages-9-zero-v1','sourceManifest':SOURCES,'records':records,'lineages':lines}))
  if args.smoke:
   assert records,'nonempty smoke required'
   r=subprocess.run(['node',str(ROOT/'sealcheck.cjs')],input=payload,capture_output=True,timeout=min(5,remain()),check=True,env=ENV);assert r.stdout==b'PASS';counts['seal_roundtrip_pass']=1
  elif records:
   r=subprocess.run(['node',str(ROOT/'seal.cjs'),args.recipient],input=payload,capture_output=True,timeout=min(15,remain()),check=True,env=ENV);guard(.01)
   with os.fdopen(os.open(args.sealed_output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as out:out.write(r.stdout)
 except (Cut,subprocess.SubprocessError,AssertionError):counts['seal_not_run_or_failed']=1;reason='SEAL_NOT_QUALIFIED'
counts['terminal_'+reason]=1;print(json.dumps(report('final')),flush=True)
if reason in ('FAIL_CLOSED','SEAL_NOT_QUALIFIED'):sys.exit(1)
