from pathlib import Path
import urllib.request,itertools,random,os,subprocess,json,time,sys,tempfile,hashlib,gzip
from collections import Counter
rng=random.SystemRandom()
L=[x for x in itertools.product(range(2),repeat=6) if sum(x)==3 and all(len(set(x[j:j+3]))>1 for j in range(4))]
P={x[:j] for x in L for j in range(7)}
E=[(i,i+d) for i in range(36) for d in (1,6) if (i%6<5 if d==1 else i<30)]
def generate(rows=()):
    if len(rows)==6:
        yield sum(rows,())
        return
    for x in L:
        y=rows+(x,)
        if all(c in P for c in zip(*y)):yield from generate(y)
def family(b):
    a=[b[i:i+6] for i in range(0,36,6)]
    return min(tuple(v^c for row in g[::u] for v in row[::w]) for g in [a,list(zip(*a))] for c in [0,1] for u in [1,-1] for w in [1,-1])
def puzzle(b,keys):
    return dict(n=6,state=[[b[j] if j in keys else -1 for j in range(i,i+6)] for i in range(0,36,6)],
      edges=[[a//6,a%6,'r' if y==a+1 else 'd','=' if b[a]==b[y] else '×'] for k,(a,y) in enumerate(E,36) if k in keys])
def count(p):
    # Independent traversal, individual cells column-major; no pattern list.
    b=[-1]*36;rel={}
    for r,c,d,s in p['edges']:
        a=r*6+c;rel.setdefault(a+(1 if d=='r' else 6),[]).append((a,int(s!='=')))
    n=0
    def visit(k):
        nonlocal n
        if k==36:n+=1;return
        c,r=divmod(k,6);i=r*6+c
        for v in (0,1):
            if p['state'][r][c] not in (-1,v) or any(b[a]^v!=s for a,s in rel.get(i,())):continue
            if r>=2 and b[i-6]==b[i-12]==v or c>=2 and b[i-1]==b[i-2]==v:continue
            if b[r*6:i].count(v)>=3 or b[c:i:6].count(v)>=3:continue
            b[i]=v;visit(k+1);b[i]=-1
            if n>=2:return
    visit(0);return n
def rate(folder,p):
    return json.loads(subprocess.run(['node','rate.cjs',str(folder)],input=json.dumps(p).encode(),capture_output=True,check=True,timeout=7).stdout)
def index():
    pool=list(generate())
    assert len(pool)==len(set(pool))
    ones=[int(''.join(str(b[j]) for b in pool),2) for j in range(36)]
    return pool,ones+[ones[i]^ones[j] for i,j in E]
def mask(b,k):
    return b[k] if k<36 else b[E[k-36][0]]^b[E[k-36][1]]
def unique(b,keys,t):
    match=-1
    for k in keys:match &= t[k] if mask(b,k) else ~t[k]
    return match>0 and match.bit_count()==1
def smoke(folder):
    b=next(generate());p=puzzle(b,set(range(35)))
    assert count(p)==1 and rate(folder,p)['status']=='lower'
    assert count(puzzle(b,set()))==2
    p['state'][0]=[1]*6
    assert count(p)==0 and rate(folder,p)['status']=='contradictory'
def verify(b,res):
    assert [r['status'] for r in res['runs']]==['blocked']*3+['solved']
    for r in res['runs']:
        for x in r['trace']:
            for a in x['conclusions']:
                def get(z):return b[z[0]*6+z[1]]
                if a['type']=='VALUE':assert get(a['cell'])==a['value']
                else:assert a['type']=='RELATION' and get(a['a'])^get(a['b'])==a['parity']
def seal(data,recipient):
    # No plaintext file. Built-in Node crypto with a fresh per-envelope key.
    return subprocess.run(['node','seal.cjs',recipient],input=gzip.compress(json.dumps(data).encode()),
        check=True,capture_output=True,timeout=15).stdout
import resource
def run(folder,seconds=1500,quota=56):
    start=time.monotonic();stamp=time.time();counts=Counter();rules=Counter();seen=set();hist=Counter();kept=[];check=0
    def report(event):
        u=resource.getrusage(resource.RUSAGE_CHILDREN)
        print(json.dumps(dict(event=event,checkpoint=check,utc=time.time(),start=stamp,elapsed_s=time.monotonic()-start,
            cpu_s=time.process_time()+u.ru_utime+u.ru_stime,counts=counts,techniques=rules,distinct_families=len(seen),
            engine='pinned-sun-moon-v2',selected=len(kept),selected_engine={'expert':len(kept)})),flush=True)
    report('start')
    pool,t=index()
    assert len(pool)==11222
    while len(kept)<quota:
        elapsed=time.monotonic()-start
        if elapsed>=300*(check+1):check+=1;report('progress')
        if elapsed>=seconds:break
        b=rng.choice(pool);f=family(b)
        if f in seen:continue
        counts['attempts']+=1
        # Vary both types of clues, then remove redundancies under exact count.
        bag=rng.sample(range(36),rng.randint(3,8))+rng.sample(range(36,96),60)
        keys=set();left=-1
        for k in bag:
            keys.add(k);left &= t[k] if mask(b,k) else ~t[k]
            if left>0 and left.bit_count()==1:break
        if not unique(b,keys,t):continue
        for k in rng.sample(sorted(keys),len(keys)):
            if unique(b,keys-{k},t):keys.remove(k)
        assert unique(b,keys,t)
        p=puzzle(b,keys)
        if len(p['edges'])<3:counts['sparse_edges']+=1;continue
        assert count(p)==1
        counts['unique']+=1
        if time.monotonic()-start>=seconds-0.1:break
        try:res=rate(folder,p)
        except subprocess.TimeoutExpired:counts['timeout']+=1;continue
        status=res['status'];counts[status]+=1
        if status!='expert':continue
        verify(b,res)
        freq=Counter(x['rule'] for x in res['runs'][3]['trace'])
        sig=tuple(sorted(freq.items()))
        if hist[sig]>=3:counts['profile_cap']+=1;continue
        hist[sig]+=1;rules.update(freq);seen.add(f)
        kept.append(dict(grid=p,solution=b,tier=3,human=None,unique=['full-domain','cell-dfs'],occurrences=freq,**res))
    if kept:Path('sealed.bin').write_bytes(seal(dict(schema='sun-moon-6-v1',records=kept),'recipient.pem'))
    report('final')
if __name__=='__main__':
    try:
        assert __debug__
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            for line in Path('modules.sha256').read_text().splitlines():
                h,name=line.split()
                url='https://raw.githubusercontent.com/nywm8rmpf4-sketch/Quadlud-web/fae1feab0193a4ba03157a29379e65e10377d9aa/'+name
                with urllib.request.urlopen(url,timeout=8) as r:
                    data=r.read(2000000)
                    assert r.geturl()==url and hashlib.sha256(data).hexdigest()==h
                (folder/name).write_bytes(data)
            smoke(folder)
            assert len(seal({'test':True},'recipient.pem'))>412
            run(folder)
    except BaseException:
        print('{"event":"failed"}',flush=True);sys.exit(1)
