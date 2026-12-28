"""Synthetic cage lab. Only the nine-cell configuration is qualified here."""
from itertools import permutations,product
from functools import lru_cache
from collections import Counter
from pathlib import Path
import random,time,sys,json,subprocess,gzip
rng=random.SystemRandom()
N,H,W=9,3,3
V=set(range(1,N+1));I=range(N*N);R=range(N)
def units(n,h,w):
    assert h*w==n
    return [[i for i in range(n*n) if f(i)==k] for f in
            (lambda i:i//n,lambda i:i%n,lambda i:i//n//h*(n//w)+i%n//w) for k in range(n)]
U=units(N,H,W)
P=[set().union(*(u for u in U if i in u))-{i} for i in I]
A=[{j for j in I if abs(i//N-j//N)+abs(i%N-j%N)==1} for i in I]
@lru_cache(None)
def orders(k,total):
    return tuple(p for p in permutations(sorted(V),k) if sum(p)==total)
def solution():
    b=[0]*len(I)
    nodes=0
    def go():
        nonlocal nodes
        nodes+=1
        if nodes>6000:raise Limit
        best=None
        for i in I:
            if b[i]:continue
            d=V-{b[j] for j in P[i]}
            if not d:return False
            if best is None or len(d)<len(best):best=d;cell=i
        if best is None:return True
        for v in rng.sample(sorted(best),len(best)):
            b[cell]=v
            if go():return True
        b[cell]=0
        return False
    assert go()
    return b
def build(b,target):
    # Mutate a singleton partition by local merges, preserving connectivity.
    cuts=[{i} for i in I]
    k=[(54,59),(48,53),(44,49),(39,46)][target]
    k=rng.randint(*k)
    edges=[(i,j) for i in I for j in A[i] if i<j]
    rng.shuffle(edges)
    for i,j in edges:
        if len(cuts)<=k:break
        a=next(c for c in cuts if i in c);d=next(c for c in cuts if j in c)
        if a is d or len(a)+len(d)>4:continue
        c=a|d
        if len({b[x] for x in c})!=len(c):continue
        cuts.remove(a);cuts.remove(d);cuts.append(c)
    return sorted((sorted(c),sum(b[x] for x in c)) for c in cuts)
def valid(g):
    if sorted(i for c,s in g for i in c)!=list(I):return False
    for c,s in g:
        if not 1<=len(c)<=4 or not orders(len(c),s):return False
        seen={c[0]}
        for _ in c:seen.update(set(c)&set().union(*(A[x] for x in seen)))
        if seen!=set(c):return False
    return True
def fits(g,b):
    return valid(g) and all({b[i] for i in u}==V for u in U) and all(len({b[i] for i in c})==len(c) and sum(b[i] for i in c)==s for c,s in g)
class Limit(Exception):pass
def mrv(g):
    b=[0]*len(I);n=nodes=0
    def visit():
        nonlocal n,nodes
        nodes+=1
        if nodes>6000:raise Limit
        best=None
        for c,s in g:
            left=[i for i in c if not b[i]]
            if not left:continue
            used={b[i] for i in c}
            avail=V-used;rem=s-sum(b[i] for i in c)
            possible={v for v in avail if any(not set(q)&used and v not in q for q in orders(len(left)-1,rem-v))}
            for i in left:
                d=possible-{b[j] for j in P[i]}
                if not d:return
                if best is None or len(d)<len(best):best=d;cell=i
        if best is None:n+=1;return
        for v in sorted(best):
            b[cell]=v;visit();b[cell]=0
            if n>=2:return
    visit();return n
def cover(g):
    # Exact cover. A row fixes one entire cage and consumes unit-digit columns.
    idx=[set() for _ in range(len(g)+3*N*N)];cols=[]
    for k,(c,s) in enumerate(g):
        for p in orders(len(c),s):
            a=[k]
            for i,v in zip(c,p):
                r,j=divmod(i,N)
                a.extend(len(g)+u*N+v-1 for u in (r,N+j,2*N+r//H*(N//W)+j//W))
            for x in a:idx[x].add(len(cols))
            cols.append(a)
    n=nodes=0
    def rec(opened,live):
        nonlocal n,nodes
        nodes+=1
        if nodes>6000:raise Limit
        if not opened:n+=1;return
        rows=min((idx[j]&live for j in opened),key=len)
        for i in rows:
            rec(opened.difference(cols[i]),live.difference(*(idx[x] for x in cols[i])))
            if n>=2:return
    rec(set(range(len(idx))),set(range(len(cols))))
    return n
def step(b,g,cap):
    d={i:V-{b[j] for j in P[i]} for i in I if not b[i]}
    choices=[]
    for k,(c,s) in enumerate(g):
        left=[i for i in c if not b[i]]
        if not left:continue
        used=[i for i in c if b[i]];rem=s-sum(b[i] for i in used)
        if len(left)==1:return ['remainder',left[0],rem,k,used]
        if cap:choices.append((k,left,rem,used))
    for i,x in d.items():
        if len(x)==1:return ['single',i,min(x)]
    for u,c in enumerate(U):
        for v in sorted(V-{b[i] for i in c}):
            a=[i for i in c if not b[i] and v in d[i]]
            if len(a)==1:return ['position',a[0],v,u]
    best=None
    for k,left,rem,used in choices:
        opts=orders(len(left),rem)
        if len(left)==2:
            tier=2 if used or len(opts)>2 else 1
            name='residual' if used else ('pair' if tier==1 else 'multi_pair')
        else:tier=3;name='cage_support'
        if tier>cap or best and tier>=best[0]:continue
        ok=[p for p in opts if not set(p)&{b[i] for i in used} and all(v in d[i] for i,v in zip(left,p))]
        assert ok
        for j,i in enumerate(left):
            if all(p[j]==ok[0][j] for p in ok):
                best=(tier,[name,i,ok[0][j],k,used,left,rem,ok]);break
    return best and best[1]
def profile(g):
    b=[0]*len(I);trace=[];blocks=[]
    for cap in range(4):
        while 0 in b:
            z=step(b,g,cap)
            if not z:break
            _,i,v=z[:3];assert not b[i] and v in V
            b[i]=v;trace.append(z)
        if 0 not in b:return cap,trace,blocks,b
        blocks.append(len(trace))
    return None
def verify(g,b,t,tr,blocks):
    assert fits(g,b) and len(blocks)==t and len(tr)==len(I)
    p=[0]*len(I)
    for j,z in enumerate(tr):
        for k,m in enumerate(blocks):
            if m==j:assert step(p,g,k) is None
        assert step(p,g,t)==z and not p[z[1]] and z[2]==b[z[1]]
        p[z[1]]=z[2]
    assert p==b
import itertools as it
def family(g):
    # Invariant under row/column permutations, digit renaming and transpose.
    # Reject ties conservatively, including possible collisions.
    def axis(lines):
        a=[]
        for x,y in it.combinations(lines,2):
            p={g[i]:g[j] for i,j in zip(x,y)}
            sizes=[]
            while p:
                i=next(iter(p));n=0
                while i in p:i=p.pop(i);n+=1
                sizes.append(n)
            a.append(tuple(sorted(sizes)))
        return tuple(sorted(a))
    return tuple(sorted((axis(U[:9]),axis(U[9:18]))))

def geometry(g):
    # Invariant under Sudoku-preserving transformations, ignoring sums.
    def signature(c):
        axes=[tuple(sorted(sum(i in u for i in c) for u in us)) for us in (U[:9],U[9:18],U[18:])]
        return (tuple(sorted(axes[:2])),axes[2])
    return tuple(sorted(signature(c) for c,s in g))
def smoke():
    b=[1+(i%9+3*(i//9)+i//27)%9 for i in I]
    one=[([i],b[i]) for i in I]
    bad=one.copy();bad[0]=([0],b[1])
    # Swapping the first two rows in a band preserves every vertical pair.
    many=[([i,i+9],b[i]+b[i+9]) for i in R]+one[18:]
    assert not valid([([0,80],7)]+one[1:-1])
    for g,n in [(bad,0),(one,1),(many,2)]:assert valid(g) and cover(g)==n and mrv(g)==n
    assert profile(one)[0]==0 and profile(many) is None
    assert family(b)==family([10-v for v in b[::-1]])
    assert geometry(many)==geometry([([80-i for i in c],s) for c,s in many])
def seal(data,recipient):
    # No plaintext file. Built-in Node crypto with a fresh per-envelope key.
    return subprocess.run(['node','seal.cjs',recipient],input=gzip.compress(json.dumps(data).encode()),
        check=True,capture_output=True,timeout=15).stdout
import signal
class Deadline(Exception):pass
def stop(sig,frame):raise Deadline
def run(seconds=1800,quota=144):
    start=time.monotonic();stamp=time.time()
    counts=Counter();rules=Counter();hist=Counter();seen=set();families=Counter();picked=[0]*4;kept=[];check=0
    def report(event):
        print(json.dumps(dict(event=event,checkpoint=check,utc=time.time(),start=stamp,elapsed_s=time.monotonic()-start,
            cpu_s=time.process_time(),counts=counts,techniques=rules,distinct_families=len(families),
            engine='generic-cages-9-v1',selected=len(kept),selected_engine=dict(enumerate(picked)))),flush=True)
    signal.signal(signal.SIGALRM,stop)
    report('start')
    try:
        signal.setitimer(signal.ITIMER_REAL,seconds)
        while min(picked)<quota:
            elapsed=time.monotonic()-start
            if elapsed>=300*(check+1):check+=1;report('progress')
            if elapsed>=seconds:break
            target=rng.choice([i for i,v in enumerate(picked) if v==min(picked)])
            counts['attempts']+=1
            try:b=solution()
            except Limit:counts['construction_limit']+=1;continue
            g=build(b,target)
            assert fits(g,b)
            proof=profile(g)
            if not proof:counts['blocked']+=1;continue
            t,tr,blocks,final=proof
            assert final==b
            if picked[t]>=quota:counts['full']+=1;continue
            freq=Counter(z[0] for z in tr);sig=(t,tuple(sorted(freq.items())))
            if hist[sig]>=8:counts['profile_cap']+=1;continue
            try:
                assert mrv(g)==cover(g)==1
            except Limit:counts['node_limit']+=1;continue
            counts['verified']+=1
            key=geometry(g)
            if key in seen:counts['geometry']+=1;continue
            f=family(b)
            if families[f]>=1:counts['lineage_cap']+=1;continue
            verify(g,b,t,tr,blocks)
            kept.append(dict(cages=g,solution=b,tier=t,human=None,trace=tr,lower_blocked_after=blocks,
                             occurrences=freq,unique=['cell_mrv','cage_cover']))
            picked[t]+=1;hist[sig]+=1;seen.add(key);families[f]+=1;rules.update(freq)
    except Deadline:counts['deadline']=1
    finally:signal.setitimer(signal.ITIMER_REAL,0)
    if counts["deadline"]:
        picked=[sum(x["tier"]==j for x in kept) for j in range(4)]
        rules=Counter(z[0] for x in kept for z in x["trace"])
        families=Counter(family(x["solution"]) for x in kept)
    if kept:Path('sealed.bin').write_bytes(seal(dict(schema='generic-cages-9-v1',records=kept),'recipient.pem'))
    report('final')
if __name__=='__main__':
    try:
        assert __debug__ and (N,H,W)==(9,3,3)
        smoke();run()
    except BaseException:
        print('{"event":"failed"}',flush=True);sys.exit(1)
