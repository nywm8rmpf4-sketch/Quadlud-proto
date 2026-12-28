"""Synthetic orthogonal full covers. Public arguments to counters and proof: size, pairs only."""
import random,json,time,sys,subprocess,gzip,signal
from pathlib import Path
from collections import Counter
from functools import lru_cache
rng=random.SystemRandom()
class Limit(Exception):pass
class Deadline(Exception):pass
@lru_cache(None)
def graph(n):
 return [tuple(j for j in (i-n,i-1,i+1,i+n) if 0<=j<n*n and abs(i%n-j%n)+abs(i//n-j//n)==1) for i in range(n*n)]
def edge(i,j):return (min(i,j),max(i,j))
def pairs(paths):return sorted(edge(p[0],p[-1]) for p in paths)
def edges(paths):return {edge(i,j) for p in paths for i,j in zip(p,p[1:])}
def valid(n,P,paths):
 return sorted(i for p in paths for i in p)==list(range(n*n)) and all(len(p)>=2 and all(y in graph(n)[x] for x,y in zip(p,p[1:])) for p in paths) and pairs(paths)==P
def orbit(n,P):
 def at(i,t):
  y,x=divmod(i,n)
  if t>=4:y=n-1-y
  for _ in range(t%4):x,y=y,n-1-x
  return y*n+x
 return n,min(tuple(sorted(edge(at(i,t),at(j,t)) for i,j in P)) for t in range(8))
def build(n):
 # Rewire two disjoint paths by exchanging tails at a contact.
 a=graph(n);paths=[list(range(i,i+n)) for i in range(0,n*n,n)]
 def clean(p):return all(not set(a[v]).intersection(p[:j-1]) for j,v in enumerate(p) if j>=2)
 for _ in range(10*n*n):
  i=rng.randrange(n);p=paths[i][::rng.choice([-1,1])]
  v=rng.choice(a[p[-1]])
  if v in p:continue
  j=next(j for j,q in enumerate(paths) if v in q)
  q=paths[j][::rng.choice([-1,1])];k=q.index(v)
  if k<3:continue
  r=p+q[k:];s=q[:k]
  if clean(r):paths[i]=r;paths[j]=s
 return paths

def path_count(n,P,budget=12000):
 # Extend a single frontier, reserving all other terminals. Path direction fixed.
 A=graph(n);empty=set(range(n*n))-{i for p in P for i in p}
 total=nodes=0
 def rec(active,free):
  nonlocal total,nodes
  nodes+=1
  if nodes>budget:raise Limit
  if not active:
   total+=int(not free);return
  ends={i for p in active for i in p}
  if any(sum(y in free or y in ends for y in A[x])<2 for x in free):return
  best=5
  for k,(s,t) in enumerate(active):
   moves=[x for x in A[s] if x in free or x==t]
   if not moves or not any(x in free or x==s for x in A[t]):return
   if len(moves)<best:best=len(moves);choice=(k,t,moves)
   if len(moves)>1:
    reach={s};queue=[s]
    for v in queue:
     for x in A[v]:
      if x in free and x not in reach:reach.add(x);queue.append(x)
    if not reach.intersection(A[t]):return
  k,t,moves=choice
  for x in moves:
   if x==t:rec(active[:k]+active[k+1:],free)
   else:rec(active[:k]+[(x,t)]+active[k+1:],free-{x})
   if total>=2:return
 rec(list(P),empty);return total

class Puzzle:
 def __init__(self,n,P):
  self.n=n;self.P=P;self.A=graph(n);self.I=range(n*n)
  self.labels={x:k for k,p in enumerate(P) for x in p}
  assert len(self.labels)==2*len(P)
  self.E=[(i,j) for i in self.I for j in self.A[i] if i<j]
  self.inc=[[] for i in self.I]
  for e,(x,y) in enumerate(self.E):self.inc[x].append(e);self.inc[y].append(e)
  self.req=[1 if i in self.labels else 2 for i in self.I]
 def close(self,s,bridge,tr,waves=None):
  while True:
   changed=False
   for i,inc in enumerate(self.inc):
    need=self.req[i]-sum(s[e]==1 for e in inc)
    free=[e for e in inc if not s[e]]
    if need<0 or need>len(free):return ['degree_conflict',i]
    if free and need in (0,len(free)):
     v=1 if need else -1
     for e in free:s[e]=v
     changed=True
     if tr is not None:tr.append(['exit' if need else 'full',i,free])
   if changed:continue
   root=list(self.I);lab=dict(self.labels)
   def find(x):
    while root[x]!=x:x=root[x]
    return x
   for e,(i,j) in enumerate(self.E):
    if s[e]!=1:continue
    x,y=find(i),find(j)
    if x==y:return ['cycle_conflict',e]
    if x in lab and y in lab and lab[x]!=lab[y]:return ['link_conflict',e]
    root[y]=x
    if y in lab:lab[x]=lab[y]
   if waves==0:return None
   if waves is not None:waves-=1
   for e,(i,j) in enumerate(self.E):
    if s[e]:continue
    x,y=find(i),find(j)
    if x==y or x in lab and y in lab and lab[x]!=lab[y]:
     s[e]=-1;changed=True
     if tr is not None:tr.append(['cycle' if x==y else 'separate',e])
   if changed:continue
   if not bridge or 0 not in s:return None
   # A cut in the still possible graph must be crossed for any separated pair.
   possible=[[] for i in self.I]
   for e,(i,j) in enumerate(self.E):
    if s[e]!=-1:possible[i].append((j,e));possible[j].append((i,e))
   disc={};low={};cuts=[]
   def visit(i,parent):
    disc[i]=low[i]=len(disc);mask=1<<i
    for j,e in possible[i]:
     if j==parent:continue
     if j in disc:low[i]=min(low[i],disc[j]);continue
     sub=visit(j,i);mask|=sub;low[i]=min(low[i],low[j])
     if low[j]>disc[i] and not s[e]:cuts.append((e,sub))
    return mask
   def crossing(mask):
    return [k for k,(i,j) in enumerate(self.P) if ((mask>>i)^(mask>>j))&1]
   for i in self.I:
    if i not in disc:
     region=visit(i,-1);q=crossing(region)
     if q:return ['disconnected',q[0],hex(region)]
   for e,sub in cuts:
    q=crossing(sub)
    if len(q)>1:return ['bottleneck',e,q,hex(sub)]
    s[e]=1 if q else -1;changed=True
    if tr is not None:tr.append(['passage' if q else 'cut_unused',e,q,hex(sub)])
   if not changed:return None
 def count(self,budget=12000):
  nodes=total=0
  def dfs(s):
   nonlocal nodes,total
   nodes+=1
   if nodes>budget:raise Limit
   if self.close(s,False,None):return
   if 0 not in s:total+=1;return
   k=s.index(0)
   for v in (1,-1):
    b=s.copy();b[k]=v;dfs(b)
    if total>=2:return
  dfs([0]*len(self.E));return total
 def prove(self,ceiling=3):
  s=[0]*len(self.E);tr=[];stops=[];calls=0
  def contradiction(b,depth):
   nonlocal calls
   calls+=1
   if calls>600:raise Limit
   trace=[]
   err=self.close(b,cap==3,trace,None if cap==3 else cap-1)
   if err:return [trace,err]
   if depth:
    for k,v in enumerate(b):
     if v:continue
     both=[]
     for w in (1,-1):
      child=b.copy();child[k]=w
      hit=contradiction(child,0)
      if not hit:break
      both.append(hit)
     if len(both)==2:return [trace,['fork',k,both]]
   return None
  for cap in range(ceiling+1):
   while True:
    if self.close(s,cap>0,tr):return None
    if 0 not in s:
     if self.close(s,False,None):return None
     return cap,tr,stops,{e for i,e in enumerate(self.E) if s[i]==1}
    if cap<1:break
    hit=None
    for k,v in enumerate(s):
     if v:continue
     for w in (1,-1):
      b=s.copy();b[k]=w
      hit=contradiction(b,0)
      if hit:break
     if hit:break
    if not hit and cap==3 and sum(v==0 for v in s)<=24:
     for k,v in enumerate(s):
      if v:continue
      for w in (1,-1):
       b=s.copy();b[k]=w
       hit=contradiction(b,1)
       if hit:break
      if hit:break
    if not hit:break
    s[k]=-w;tr.append(['refute2' if hit[1][0]=='fork' else 'trial_wave_'+str(cap-1) if cap<3 else 'propagated_trial',k,w,hit])
   stops.append(len(tr))
  return None
def topology(n,paths):
 # Explanatory features, never rating thresholds.
 turns=detours=contacts=0
 for p in paths:
  turns+=sum(a-b!=b-c for a,b,c in zip(p,p[1:],p[2:]))
  x,y=p[0],p[-1]
  detours+=int(len(p)-1>abs(x//n-y//n)+abs(x%n-y%n))
 for x in range(n*n):
  if x//n in (0,n-1) or x%n in (0,n-1):
   contacts+=sum(x in p[1:-1] for p in paths)
 return dict(turns=turns,detoured_routes=detours,interior_visits_to_rim=contacts,
             lengths=sorted(map(len,paths)))
def smoke():
 for n,p,k in [(2,[(0,3)],0),(2,[(0,1)],1),(3,[(0,8)],2)]:
  assert path_count(n,p)==Puzzle(n,p).count()==k
 assert valid(2,[(0,1)],[[0,2,3,1]])
 assert not valid(2,[(0,1)],[[0,1]])
 assert orbit(5,[(1,4),(2,9)])==orbit(5,[(15,22),(20,23)])
 for f in [path_count,lambda n,p,k:Puzzle(n,p).count(k)]:
  try:f(3,[(0,8)],0)
  except Limit:pass
  else:raise AssertionError()
def seal(data,recipient):
 return subprocess.run(['node','seal.cjs',recipient],input=gzip.compress(json.dumps(data).encode()),capture_output=True,check=True,timeout=15).stdout
def stop(sig,frame):raise Deadline
def run(seconds=1800,quota=144):
 start=time.monotonic();stamp=time.time();counts=Counter();seen=set();hist=Counter();kept=[];check=0
 def report(event):
  rules=Counter(x[0] for r in kept for x in r['trace'])
  print(json.dumps(dict(event=event,checkpoint=check,utc=time.time(),start=stamp,elapsed_s=time.monotonic()-start,
    cpu_s=time.process_time(),counts=counts,techniques=rules,distinct_families=len(kept),
    engine='generic-orthogonal-v1',selected=len(kept),provisional=Counter(r['n'] for r in kept),
    selected_engine={i:sum(r['tier']==i for r in kept) for i in range(4)})),flush=True)
 signal.signal(signal.SIGALRM,stop)
 report('start')
 try:
  signal.setitimer(signal.ITIMER_REAL,seconds)
  picked=[0]*4
  while min(picked)<quota:
   elapsed=time.monotonic()-start
   if elapsed>=300*(check+1):check+=1;report('progress')
   if elapsed>=seconds:break
   target=rng.choice([t for t in range(4) if picked[t]==min(picked)])
   n=rng.choice([(5,6,7,8,9),(6,6,7,7,8),(6,7,8,9),(7,7,8,8,9)][target])
   if counts['attempts']%10==0:n=5+(counts['attempts']//10)%5
   counts['attempts']+=1
   paths=build(n);P=pairs(paths);assert valid(n,P,paths)
   features=topology(n,paths)
   if features['turns']<3:counts['straight']+=1;continue
   key=orbit(n,P)
   if key in seen:counts['repeat']+=1;continue
   game=Puzzle(n,P)
   try:proof=game.prove()
   except Limit:counts['trial_limit']+=1;continue
   if not proof:counts['unresolved']+=1;continue
   t,tr,blocks,sol=proof
   assert sol==edges(paths) and len(blocks)==t and len(sol)==n*n-len(P)
   if picked[t]>=quota or hist[t,n]>=max(1,quota//2):counts['size_or_quota']+=1;continue
   freq=Counter(x[0] for x in tr)
   sig=(n,t,tuple(sorted(freq.items())),tuple(features['lengths']))
   if hist[sig]>=3:counts['profile_cap']+=1;continue
   try:
    assert game.count()==1
    assert path_count(n,P)==1
   except Limit:counts['counter_limit']+=1;continue
   kept.append(dict(n=n,pairs=P,solution=paths,trace=tr,tier=t,lower_blocked_after=blocks,
               topology=features,occurrences=freq,human=None,unique=['edge','paths']))
   hist[sig]+=1;hist[t,n]+=1;picked[t]+=1;seen.add(key)
 except Deadline:counts['deadline']=1
 finally:signal.setitimer(signal.ITIMER_REAL,0)
 if kept:Path('sealed.bin').write_bytes(seal(dict(schema='generic-orthogonal-v1',records=kept),'recipient.pem'))
 report('final')
if __name__=='__main__':
 try:
  assert __debug__
  smoke();run()
 except BaseException:
  print('{"event":"failed"}',flush=True);sys.exit(1)
