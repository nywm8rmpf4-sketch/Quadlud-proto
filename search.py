"""One ephemeral 6x6 lineage. Standard library only. No board output."""
import itertools as it
import json
import os
import random
import resource
import signal
import sys
import time

N = range(6)
I = range(36)
V = frozenset(range(1, 7))
U = ([tuple(i for i in I if i // 6 == r) for r in N] +
     [tuple(i for i in I if i % 6 == c) for c in N] +
     [tuple(i for i in I if i // 12 * 2 + i % 6 // 3 == b) for b in N])
P = [set().union(*(u for u in U if i in u)) - {i} for i in I]
SLOTS, WIDTH = 96, 4


def fill(rng):
    grid = [0] * 36

    def place(i):
        if i == 36:
            return True
        values = sorted(V - {grid[j] for j in P[i]})
        rng.shuffle(values)
        for v in values:
            grid[i] = v
            if place(i + 1):
                return True
        grid[i] = 0
        return False

    assert place(0)
    return tuple(grid)


def mrv(board):
    g = list(board)
    if any(v and any(g[j] == v for j in P[i]) for i, v in enumerate(g)):
        return 0

    def visit():
        choices = [(V - {g[j] for j in P[i]}, i) for i in I if not g[i]]
        if not choices:
            return 1
        values, i = min(choices, key=lambda x: len(x[0]))
        count = 0
        for v in sorted(values):
            g[i] = v
            count += visit()
            g[i] = 0
            if count >= 2:
                return 2
        return count

    return visit()


def cover(board):
    # Independent exact-cover constraints, with 3 bands of two rows.
    columns = [set() for _ in range(144)]
    rows = {}
    for r, c, d in it.product(N, repeat=3):
        p = 6 * r + c
        if board[p] not in (0, d + 1):
            continue
        key = p * 6 + d
        box = 2 * (r // 2) + c // 3
        rows[key] = (p, 36 + 6*r+d, 72 + 6*c+d, 108 + 6*box+d)
        for x in rows[key]:
            columns[x].add(key)

    def search(left, active):
        if not left:
            return 1
        best = min((columns[x] & active for x in sorted(left)), key=len)
        n = 0
        for k in sorted(best):
            ids = rows[k]
            n += search(left.difference(ids), active.difference(*(columns[x] for x in ids)))
            if n >= 2:
                return 2
        return n

    return search(set(range(144)), set(rows))


def orders(width):
    for blocks in it.permutations(range(6 // width)):
        for groups in it.product(*(it.permutations(range(b*width, (b+1)*width)) for b in blocks)):
            yield tuple(it.chain.from_iterable(groups))


import hashlib, tempfile, pathlib, subprocess, urllib.request, gzip
import collections, datetime, threading, queue, base64
from pathlib import Path
from time import monotonic as clock
C = collections.Counter
def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
def canonical_maps(g):
    best, maps = None, []
    for rr,cc in it.product(orders(2),orders(3)):
        seq = tuple(6*r+c for r in rr for c in cc)
        # First row is a permutation of all digits.
        a = {g[i]:j for j,i in enumerate(seq[:6])}
        k = bytes(a[g[i]] for i in seq)
        if best is None or k < best:
            best,maps = k,[seq]
        elif best == k:
            maps.append(seq)
    return best,maps

def profile(b):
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
                for w in (range(12,18) if u<12 else range(12)):
                    if all(i in U[w] for i in support):
                        cuts=[[i,v] for i in U[w] if i not in unit and i in d and v in d[i]]
                        if cuts:return ['claim' if u<12 else 'point',u,w,support,cuts]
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
        # Trial on one branch. Only direct consequences, a witnessed contradiction required.
        for i in sorted(d,key=lambda j:len(d[j])):
            for v in sorted(d[i]):
                z={j:x.copy() for j,x in d.items()}
                z[i]={v}
                chain=[]
                while z:
                    p=next((j for j in z if not z[j]),None)
                    if p is not None:return ['refute',i,v,chain,p,[[i,v]]]
                    p=next((j for j in z if len(z[j])==1),None)
                    if p is None:break
                    w=min(z.pop(p));chain.append([p,w])
                    for j in P[p]:
                        if j in z:z[j].discard(w)
        return None
    tier=0
    while d:
        assert all(d.values())
        p=next((j for j in d if len(d[j])==1),None)
        if p is not None:
            place(p,min(d[p]),'single');continue
        hidden=None
        for u,unit in enumerate(U):
            loc=[[] for _ in range(7)]
            for i in unit:
                if i in d:
                    for v in d[i]:loc[v].append(i)
            hidden=next(((a[0],v,u) for v,a in enumerate(loc) if len(a)==1),None)
            if hidden:break
        if hidden:
            i,v,u=hidden;place(i,v,'position',u);tier=max(1,tier);continue
        x=reduce()
        if not x:return None
        trace.append(x);tier=max(tier,3 if x[0]=='refute' else 2)
        for i,v in x[-1]:d[i].remove(v)
    assert all(set(g[i] for i in u)==V for u in U)
    return tier,easy,trace

def seal(data,recipient):
    # No plaintext file. Built-in Node crypto with a fresh per-envelope key.
    return subprocess.run(['node','seal.cjs',recipient],input=gzip.compress(json.dumps(data).encode()),
        check=True,capture_output=True,timeout=15).stdout

def rate_one(folder,b):
    raw=subprocess.run(['node','--max-old-space-size=768','rate.cjs',str(folder)],
        input=json.dumps([b]).encode(),capture_output=True,timeout=20,check=True)
    return json.loads(raw.stdout)[0]

def engine(folder):
    base='https://raw.githubusercontent.com/nywm8rmpf4-sketch/Quadlud-web/fae1feab0193a4ba03157a29379e65e10377d9aa/'
    stage='fetch'
    try:
        for line in Path('pins.txt').read_text().splitlines():
            h,name=line.split()
            with urllib.request.urlopen(base+name,timeout=4) as f:
                data=f.read(2000000)
                if f.geturl()!=base+name or hashlib.sha256(data).hexdigest()!=h:return 'pin_error'
            (folder/name).write_bytes(data)
        stage='interface'
        a=rate_one(folder,[0]+[(i//6*3+i//12+i%6)%6+1 for i in range(1,36)])
        return 'ready' if a['tier']==0 and len(a['trace'])==1 else 'interface_error'
    except Exception:return stage+'_error'

def run(folder):
    rng=random.Random(int.from_bytes(os.urandom(32),'big'))
    status=engine(folder)
    assert len(seal({'test':True},'recipient.pem'))>412
    counts,tiers,rules,official=C(),C(),C(),C()
    work=queue.Queue(8);out=queue.Queue()
    def worker():
        while True:
            item=work.get()
            if item is None:return
            try:
                a=rate_one(folder,item['grid'])
                out.put((item,a,'verified' if a else 'incomplete'))
            except subprocess.TimeoutExpired:out.put((item,None,'timeout'))
            except Exception:out.put((item,None,'engine_error'))
    th=threading.Thread(target=worker,daemon=True)
    th.start()
    top={};tested={};sent=set()
    def save(pool,x,k):
        group=(x['family'],k)
        bucket=pool.setdefault(group,[])
        if any(y['grid']==x['grid'] for y in bucket):return
        bucket.append(x)
        bucket.sort(key=lambda y:y['score'],reverse=True)
        del bucket[6:]
    def drain():
        while not out.empty():
            x,a,s=out.get()
            official[s]+=1
            if a is not None:
                a['occurrences']=C(z['rule'] for z in a['trace'])
                x['engine']=a
                official['tier'+str(a['tier'])]+=1
                save(tested,x,a['tier'])
    def shortlist():
        if status!='ready' or work.qsize()>=2:return
        options=[x for (family,t),bucket in top.items() if t>=1 for x in bucket if x['grid'] not in sent]
        if not options:return
        x=max(options,key=lambda x:(x['tier'],-len(tested.get((x['family'],3),[])),x['score']))
        work.put_nowait(x);sent.add(x['grid']);official['submitted']+=1
    families={};line=None
    def fresh():
        fixed=fill(rng);canonical,maps=canonical_maps(fixed)
        if canonical in families:
            counts['lineage_reuse']+=1
            return min(families.values(),key=lambda a:a['rounds'])
        f={'id':len(families)+1,'fixed':fixed,'maps':maps,'seen':set(),'pool':{},'rounds':0}
        families[canonical]=f
        return f
    def mutate(f):
        pool=f['pool'];fixed=f['fixed']
        if not pool or rng.random()<.09:
            mask=sum(1<<i for i in rng.sample(I,rng.randint(11,16)))
        else:
            parent=max(rng.choices(list(pool),k=3),key=lambda m:pool[m][0])
            score,weak=pool[parent]
            givens=[i for i in I if parent>>i&1]
            holes=[i for i in I if not parent>>i&1]
            if not holes or len(givens)<7:return
            # Remove sole support for a visible elimination first when available.
            cut=rng.choice(weak if weak and rng.random()<.7 else givens)
            mask=parent^(1<<cut)
            q=rng.random()
            if q<.12:
                mask=parent|(1<<rng.choice(holes))
            elif q<.82:
                n=1 if q<.65 else 2
                if n==2:mask&=~(1<<rng.choice([j for j in givens if j!=cut]))
                for j in rng.sample(holes,min(n,len(holes))):mask|=1<<j
        counts['attempts']+=1
        code=min(sum(((mask>>j)&1)<<i for i,j in enumerate(p)) for p in f['maps'])
        if code in f['seen']:
            counts['duplicate']+=1;return
        f['seen'].add(code)
        b=tuple(fixed[i] if mask>>i&1 else 0 for i in I)
        n=mrv(b)
        if n==2:
            counts['multiple']+=1;return
        assert n==1
        counts['unique']+=1
        result=profile(b)
        if result is None:
            counts['stalled']+=1;return
        t,easy,tr=result
        freq=C(z[0] for z in tr);rules.update(freq);tiers['tier'+str(t)]+=1
        score=(t,len(freq),sum(v for k,v in freq.items() if k not in ('single','position')),-len(easy),-sum(bool(v) for v in b),len(tr))
        weak=set()
        for i in easy:
            for d in V:
                support=[j for j in P[i] if b[j]==d]
                if len(support)==1:weak.add(support[0])
        pool[mask]=(score,sorted(weak))
        if len(pool)>22:
            ranked=sorted(pool,key=lambda m:pool[m][0],reverse=True)
            keep=[]
            for m in ranked:
                if all((m^p).bit_count()>=3 for p in keep):keep.append(m)
                if len(keep)==16:break
            keep.extend(rng.sample([m for m in ranked if m not in keep],4))
            f['pool']={m:pool[m] for m in keep}
        save(top,dict(family=f['id'],grid=b,solution=fixed,score=score,tier=t,trace=tr,occurrences=freq),t)

    begin=stamp();start=clock();tick=1
    def report(event,**extra):
        u=os.times()
        print(json.dumps(dict(event=event,checkpoint=0 if event=='start' else min(tick,12),utc=stamp(),start=begin,
            elapsed_s=round(clock()-start,3),cpu_s=round(u.user+u.system+u.children_user+u.children_system,3),
            counts=counts,provisional=tiers,techniques=rules,distinct_families=len(families),
            engine=status,engine_results=official,**extra)),flush=True)
    report('start',phase='search')
    while tick<=12:
        if clock()-start>=300*tick:
            drain();report('progress');tick+=1
            continue
        if line is None or line['rounds']%1000==0:
            line=fresh()
        mutate(line);line['rounds']+=1
        if line['rounds']%20==0:
            drain();shortlist()
    work.put(None);th.join(timeout=75);drain()
    selected=[];used=set()
    def collect(pool):
        for t in (3,2,1,0):
            groups=[v for (family,k),v in pool.items() if k==t]
            for batch in it.zip_longest(*groups):
                for x in sorted((a for a in batch if a),key=lambda a:a['score'],reverse=True):
                    if len(selected)>=128 or x['grid'] in used:continue
                    if pool is top and 'engine' in x:continue
                    assert cover(x['grid'])==1
                    assert profile(x['grid'])[2]==x['trace']
                    used.add(x['grid']);selected.append(x)
    collect(tested);collect(top)
    if selected:
        result={'schema':1,'engine_commit':'fae1feab0193a4ba03157a29379e65e10377d9aa','unique':'MRV and exact-cover capped at 2','tier':'generic provisional 0..3; engine only where recorded','records':selected}
        Path('sealed.bin').write_bytes(seal(result,'recipient.pem'))
    report('final',selected=len(selected),selected_engine=C(str(x['engine']['tier']) for x in selected if 'engine' in x))

if __name__=='__main__':
    try:
        with tempfile.TemporaryDirectory() as d:run(Path(d))
    except BaseException:
        print('{"event":"failed"}',flush=True)
        sys.exit(1)
