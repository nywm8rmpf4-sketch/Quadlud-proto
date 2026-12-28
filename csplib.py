import time,resource,itertools
ALL=1022
DIG=range(1,10)
CELLS=range(81)
U=[[9*r+c for c in range(9)]for r in range(9)]+[[9*r+c for r in range(9)]for c in range(9)]+[[9*(br+r)+bc+c for r in range(3)for c in range(3)]for br in (0,3,6)for bc in (0,3,6)]
PEERS=[set().union(*(set(u)for u in U if i in u))-{i}for i in CELLS]
def bits(m):
 while m:
  b=m&-m;yield b;m-=b
class Limit(Exception):pass
class Deadline(Exception):pass
def count(g):
 start=time.monotonic();cpu=time.process_time();nodes=0;n=0; deadline=start+4.9
 def guard():
  if time.monotonic()>=deadline:raise Deadline
  if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss>=155648:raise MemoryError
 assert isinstance(g,list) and sorted(i for c,t in g for i in c)==list(CELLS)
 C=[]
 for cells,t in g:
  assert 1<=len(cells)<=4 and isinstance(t,int)
  seen={cells[0]};front=[cells[0]]
  while front:
   i=front.pop();q={j for j in cells if j not in seen and abs(i//9-j//9)+abs(i%9-j%9)==1};seen|=q;front+=list(q)
  assert len(seen)==len(cells)
  support=[[0]*10 for _ in cells];k=0
  for values in itertools.permutations(DIG,len(cells)):
   if sum(values)!=t:continue
   for j,d in enumerate(values):support[j][d]|=1<<k
   k+=1
  assert k;C.append((cells,support,(1<<k)-1))
 def propagate(D):
  while True:
   guard();changed=False
   for u in U:
    fixed=0
    for i in u:
     x=D[i]
     if not x:return False
     if not(x&(x-1)):
      if x&fixed:return False
      fixed|=x
    for i in u:
     x=D[i]
     if x&(x-1):
      y=x&~fixed
      if not y:return False
      if y!=x:D[i]=y;changed=True
    for d in DIG:
     b=1<<d;q=[i for i in u if D[i]&b]
     if not q:return False
     if len(q)==1 and D[q[0]]!=b:D[q[0]]=b;changed=True
   for cells,support,active in C:
    for i,pos in enumerate(cells):
     q=0
     for bit in bits(D[pos]):q|=support[i][bit.bit_length()-1]
     active&=q
     if not active:return False
    for i,pos in enumerate(cells):
     x=D[pos];y=0
     for b in bits(x):
      if active&support[i][b.bit_length()-1]:y|=b
     if not y:return False
     if y!=x:D[pos]=y;changed=True
   if not changed:return True
 def visit(D):
  nonlocal nodes,n
  guard()
  if nodes>=6000:raise Limit
  nodes+=1
  if not propagate(D):return
  q=[i for i in CELLS if D[i]&(D[i]-1)]
  if not q:
   vals=[x.bit_length()-1 for x in D];assert all(set(vals[i]for i in u)==set(DIG)for u in U);assert all(len({vals[i]for i in c})==len(c) and sum(vals[i]for i in c)==t for c,t in g);n+=1;return
  i=min(q,key=lambda i:(D[i].bit_count(),-sum(bool(D[j]&(D[j]-1))for j in PEERS[i]),i))
  for b in bits(D[i]):
   nxt=D.copy();nxt[i]=b;visit(nxt)
   if n>=2:return
 status='COUNT';value=None
 try:visit([ALL]*81);value=n
 except Limit:status='LIMIT'
 except Deadline:status='TIMEOUT'
 except MemoryError:status='RSS_LIMIT'
 return {'status':status,'count':value,'nodes':nodes,'wallMs':1000*(time.monotonic()-start),'cpuMs':1000*(time.process_time()-cpu),'rssKiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
