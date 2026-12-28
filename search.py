"""Classic 9x9. Random fixed completions, clue-only mutations, no external data."""
import time, itertools as it, random, json, os, sys, gzip, datetime, subprocess
from pathlib import Path
from time import monotonic as clock
from collections import Counter
I=range(81)
V=set(range(1,10))
U=([tuple(range(9*i,9*i+9)) for i in range(9)]+
   [tuple(range(i,81,9)) for i in range(9)]+
   [tuple(27*(b//3)+3*(b%3)+9*(j//3)+j%3 for j in range(9)) for b in range(9)])
units=[tuple(k for k,u in enumerate(U) if i in u) for i in I]
P=[set().union(*(U[k] for k in units[i]))-{i} for i in I]

class Bound(Exception):pass

def mrv(board,rng=None):
    """Capped at two for counting. Randomized fill mode returns one solution."""
    bits=[0]*27
    cells=list(board)
    for i,v in enumerate(cells):
        if v:
            for k in units[i]:
                if bits[k] & (1<<v):return 0
                bits[k]|=1<<v
    nodes=0
    def visit():
        nonlocal nodes
        nodes+=1
        if nodes>18000:raise Bound()
        pick=-1;best=10
        for i,v in enumerate(cells):
            if not v:
                a,b,c=units[i];mask=1022 & ~(bits[a]|bits[b]|bits[c])
                n=mask.bit_count()
                if not n:return 0
                if n<best:
                    best,pick,opts=n,i,mask
                    if best==1:break
        if pick<0:return tuple(cells) if rng else 1
        values=[]
        while opts:
            bit=opts&-opts;opts-=bit;values.append(bit)
        if rng:rng.shuffle(values)
        count=0
        for bit in values:
            cells[pick]=bit.bit_length()-1
            for k in units[pick]:bits[k]|=bit
            child=visit()
            if rng and child:return child
            cells[pick]=0
            for k in units[pick]:bits[k]^=bit
            count+=child
            if count>=2:return 2
        return count
    return visit()

def cover(board):
    """Independent exact cover of cells, row-digit, column-digit and box-digit."""
    columns=[set() for _ in range(324)]
    rows={}
    for r,c,d in it.product(range(9),repeat=3):
        p=9*r+c
        if board[p] not in (0,d+1):continue
        key=9*p+d
        rows[key]=(p,81+9*r+d,162+9*c+d,243+9*(3*(r//3)+c//3)+d)
        for x in rows[key]:columns[x].add(key)
    nodes=0
    def search(left,active):
        nonlocal nodes
        nodes+=1
        if nodes>18000:raise Bound()
        if not left:return 1
        best=min((columns[x]&active for x in sorted(left)),key=len)
        count=0
        for key in sorted(best):
            ids=rows[key]
            count+=search(left.difference(ids),active.difference(*(columns[x] for x in ids)))
            if count>=2:return 2
        return count
    return search(set(range(324)),set(rows))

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

def advanced(d):
    for axis in (0,9):
        for v in range(1,10):
            pairs={}
            for r in range(9):
                support=tuple(j for j,i in enumerate(U[axis+r]) if v in d.get(i,()))
                if len(support)!=2:continue
                if support in pairs:
                    a=pairs[support]
                    cuts=[[U[axis+k][j],v] for j in support for k in range(9)
                          if k not in (r,a) and v in d.get(U[axis+k][j],())]
                    if cuts:return ['xwing',axis,v,[a,r],list(support),cuts]
                pairs[support]=r
    for i,s in d.items():
        if len(s)!=2:continue
        wings=[j for j in sorted(P[i]) if j in d and len(d[j])==2 and len(s&d[j])==1]
        for a,b in it.combinations(wings,2):
            z=(d[a]&d[b])-s
            if len(z)!=1 or d[a]==d[b]:continue
            v=min(z)
            cuts=[[j,v] for j in sorted(P[a]&P[b]) if v in d.get(j,())]
            if cuts:return ['xywing',i,a,b,v,cuts]
    # Discharge a trial only after explicit forced singles empty a domain.
    for i in sorted(d,key=lambda j:(len(d[j]),j)):
        if len(d[i])!=2:continue
        for v in sorted(d[i]):
            z={j:x.copy() for j,x in d.items()}
            z[i]={v};chain=[]
            while len(chain)<=24:
                j=next((p for p in z if not z[p]),None)
                if j is not None:return ['refute',i,v,chain,j,[[i,v]]]
                j=next((p for p in z if len(z[p])==1),None)
                if j is None:break
                w=min(z.pop(j));chain.append([j,w])
                for p in P[j]:
                    if p in z:z[p].discard(w)
    return None

def profile(b,cap=3):
    # Deterministic generic teaching trace. No completion argument.
    g=list(b)
    d={i:set(V)-{g[j] for j in P[i]} for i in I if not g[i]}
    easy=[i for i,x in d.items() if len(x)==1]
    trace=[]
    def place(i,v,kind,unit=None):
        trace.append([kind,i,v,unit])
        g[i]=v
        del d[i]
        for j in P[i]:
            if j in d:d[j].discard(v)
    def reduce():
        for u,unit in enumerate(U):
            cells=[i for i in unit if i in d]
            for v in sorted(V):
                support=[i for i in cells if v in d[i]]
                if len(support)<2:continue
                for w in (range(18,27) if u<18 else range(18)):
                    if all(i in U[w] for i in support):
                        cuts=[[i,v] for i in U[w] if i not in unit and i in d and v in d[i]]
                        if cuts:return ['claim' if u<18 else 'point',u,w,support,cuts]
        for k in (2,3):
            for u,unit in enumerate(U):
                cells=[i for i in unit if i in d]
                if len(cells)<=k:continue
                for group in it.combinations(cells,k):
                    ds=set.union(*(d[i] for i in group))
                    if len(ds)==k:
                        cuts=[[i,v] for i in cells if i not in group for v in sorted(ds & d[i])]
                        if cuts:return ['naked'+str(k),u,group,sorted(ds),cuts]
                for ds in it.combinations(sorted(set.union(*(d[i] for i in cells))),k):
                    group=[i for i in cells if d[i].intersection(ds)]
                    if len(group)==k:
                        cuts=[[i,v] for i in group for v in sorted(d[i].difference(ds))]
                        if cuts:return ['hidden'+str(k),u,group,ds,cuts]
        return advanced(d) if cap==3 else None
    tier=0
    while d:
        assert all(d.values())
        p=next((j for j in d if len(d[j])==1),None)
        if p is not None:
            place(p,min(d[p]),'single');continue
        if cap==0:return None
        hidden=None
        for u,unit in enumerate(U):
            loc=[[] for _ in range(10)]
            for i in unit:
                if i in d:
                    for v in d[i]:loc[v].append(i)
            hidden=next(((a[0],v,u) for v,a in enumerate(loc) if len(a)==1),None)
            if hidden:break
        if hidden:
            i,v,u=hidden;place(i,v,'position',u);tier=max(1,tier);continue
        if cap==1:return None
        x=reduce()
        if not x:return None
        trace.append(x);tier=max(tier,3 if x[0] in ('xwing','xywing','refute') else 2)
        for i,v in x[-1]:d[i].remove(v)
    assert all(set(g[i] for i in u)==V for u in U)
    return tier,easy,trace

def seal(data,recipient):
    # No plaintext file. Built-in Node crypto with a fresh per-envelope key.
    return subprocess.run(['node','seal.cjs',recipient],input=gzip.compress(json.dumps(data).encode()),
        check=True,capture_output=True,timeout=15).stdout


def check_trace(board,sol,trace):
    # Verify solution consistency and the elimination witness, independently of search order.
    a=list(board)
    d={i:V-{a[j] for j in P[i]} for i in I if not a[i]}
    for step in trace:
        op=step[0]
        if op in ('single','position'):
            _,i,v,u=step
            assert i in d and sol[i]==v and v in d[i]
            if op=='single':assert d[i]=={v} and u is None
            else:assert [j for j in U[u] if v in d.get(j,())]==[i]
            a[i]=v;del d[i]
            for j in P[i]:
                if j in d:d[j].discard(v)
            continue
        if op in ('claim','point'):
            _,u,w,cells,cuts=step
            v=cuts[0][1]
            assert u!=w and cells==[i for i in U[u] if v in d.get(i,())]
            assert len(cells)>=2 and set(cells)<=set(U[w])
            assert cuts==[[i,v] for i in U[w] if i not in U[u] and v in d.get(i,())]
        elif op in ('naked2','naked3','hidden2','hidden3'):
            _,u,cs,ds,cuts=step
            group=set(cs);digits=set(ds)
            assert len(group)==len(digits)==int(op[-1]) and group<=set(U[u])
            if op.startswith('naked'):
                assert set.union(*(d[i] for i in group))==digits
                assert cuts==[[i,v] for i in U[u] if i in d and i not in group for v in sorted(d[i]&digits)]
            else:
                assert group=={i for i in U[u] if i in d and d[i]&digits}
                assert cuts==[[i,v] for i in U[u] if i in group for v in sorted(d[i]-digits)]
        elif op=='xwing':
            _,axis,v,rs,cs,cuts=step
            assert axis in (0,9) and len(set(rs))==len(set(cs))==2
            for r in rs:assert [j for j,i in enumerate(U[axis+r]) if v in d.get(i,())]==cs
            assert cuts==[[U[axis+k][j],v] for j in cs for k in range(9) if k not in rs and v in d.get(U[axis+k][j],())]
        elif op=='xywing':
            _,i,j,k,v,cuts=step
            assert {j,k}<=P[i] and len(d[i])==len(d[j])==len(d[k])==2
            assert d[j]&d[k]=={v} and (d[j]|d[k])-{v}==d[i]
            assert cuts==[[p,v] for p in sorted(P[j]&P[k]) if v in d.get(p,())]
        else:
            assert op=='refute'
            _,i,v,chain,empty,cuts=step
            assert chain[0]==[i,v] and len(chain)<=24 and cuts==[[i,v]]
            z={j:x.copy() for j,x in d.items()};z[i]={v}
            for j,w in chain:
                assert z.pop(j)=={w}
                for p in P[j]:
                    if p in z:z[p].discard(w)
            assert not z[empty]
        assert cuts
        for j,w in cuts:
            assert w!=sol[j];d[j].remove(w)
    assert not d and tuple(a)==tuple(sol)

def smoke():
    g=tuple((3*r+r//3+c)%9+1 for r in range(9) for c in range(9))
    one=(0,)+g[1:];two=tuple(0 if v<=2 else v for v in g)
    bad=(g[1],)+g[1:]
    for b,n in ((one,1),(two,2),(bad,0)):assert mrv(b)==cover(b)==n
    t,_,tr=profile(one);assert t==0;check_trace(one,g,tr)
    assert family(g)==family(tuple(10-g[9*(i%9)+i//9] for i in I))
    assert advanced({0:{1,2},3:{1,3},9:{1,4},12:{1,5},18:{1,6}})[0]=='xwing'
    assert advanced({0:{1,2},1:{1,3},9:{2,3},10:{3,4}})[0]=='xywing'
    assert advanced({0:{1,2},1:{1,3},2:{1,3}})[0]=='refute'
    assert len(seal({'ok':1},'recipient.pem'))>412

def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

def run(seconds=1800,quota=144):
    rng=random.Random(int.from_bytes(os.urandom(32),'big'))
    counts=Counter();tiers=Counter();rules=Counter();picked=Counter()
    kept=[];seen=set();hist=Counter()
    begin=stamp();start=clock();tick=1
    def report(event):
        print(json.dumps(dict(event=event,checkpoint=tick-1,utc=stamp(),start=begin,
            elapsed_s=round(clock()-start,3),cpu_s=round(time.process_time(),3),
            counts=counts,provisional=tiers,techniques=rules,distinct_families=len(seen),
            engine='generic-nine-v1',selected=len(kept),selected_engine=picked)),flush=True)
    def live():
        nonlocal tick
        now=clock()-start
        while tick<=6 and now>=300*tick:
            tick+=1;report('progress')
        return now<seconds and len(kept)<4*quota
    report('start')
    while live():
        try:
            sol=mrv([0]*81,rng)
            assert sol and all({sol[i] for i in u}==V for u in U)
            key=family(sol)
            if key in seen:
                counts['invariant_collision']+=1;continue
            seen.add(key)
            order=list(I);rng.shuffle(order)
            g=list(sol);n=81;options={}
            aim=rng.randint(36,43)
            for i in order:
                if not live():break
                g[i]=0;counts['attempts']+=1
                num=mrv(g)
                if num==2:
                    counts['multiple']+=1;g[i]=sol[i];continue
                assert num==1
                counts['unique']+=1;n-=1
                if n>aim or (n>31 and n!=aim) or (n>27 and n%2):continue
                result=profile(g)
                if not result:
                    counts['stalled']+=1;continue
                t,easy,tr=result;tiers[t]+=1
                if picked[t]>=quota:continue
                freq=Counter(z[0] for z in tr)
                sig=(t,tuple(sorted(freq.items())))
                if hist[sig]>=24:continue
                merit=(bool(freq['xywing']+freq['xwing']),len(freq),-hist[sig],-len(easy))
                if t not in options or merit>options[t][0]:
                    options[t]=(merit,tuple(g),tr,freq,sig)
            if not options or not live():continue
            t=min(options,key=lambda k:(picked[k]/quota,-k))
            _,b,tr,freq,sig=options[t]
            assert cover(b)==1
            check_trace(b,sol,tr)
            assert all(profile(b,k) is None for k in range(t))
            assert all(v==0 or v==sol[i] for i,v in enumerate(b))
            kept.append(dict(family=len(seen),grid=b,solution=sol,tier=t,trace=tr,occurrences=freq,
                human=None,lower=['blocked']*t,unique=['MRV','exact-cover']))
            picked[t]+=1;rules.update(freq);hist[sig]+=1
        except Bound:
            counts['node_limit']+=1
    if kept:
        Path('sealed.bin').write_bytes(seal(dict(schema='classic-nine-v1',records=kept),'recipient.pem'))
    report('final')

if __name__=='__main__':
    try:
        assert __debug__
        smoke()
        run()
    except BaseException:
        print('{"event":"failed"}',flush=True)
        sys.exit(1)
