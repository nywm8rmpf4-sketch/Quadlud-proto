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


def canonical(board):
    best = None
    for rr, cc in it.product(orders(2), orders(3)):
        labels = {0: 0}
        key = bytes(labels.setdefault(board[6*r+c], len(labels)) for r in rr for c in cc)
        if best is None or key < best:
            best = key
    return best


def profile(board):
    """Generic proxy: singles, hidden singles, intersection eliminations.
    A stall after intersection is ungraded. No reference completion here.
    """
    a = list(board)
    domains = {i: set(V) for i in I if not a[i]}
    levels = [0, 0, 0]
    depth = {i: 0 for i in I}
    while domains:
        for i, choices in domains.items():
            choices.difference_update(a[j] for j in P[i])
            assert choices
        move = next(((0, i, min(ds)) for i, ds in domains.items() if len(ds) == 1), None)
        if not move:
            for u, v in it.product(U, sorted(V)):
                support = [i for i in u if v in domains.get(i, ())]
                if len(support) == 1:
                    move = (1, support[0], v)
                    break
        if move:
            level, i, v = move
            levels[level] += 1
            del domains[i]
            a[i] = v
            for j in P[i]:
                if j in domains and v in domains[j]:
                    depth[j] = max(depth[j], depth[i]+1)
            continue
        for u, v in it.product(U, sorted(V)):
            support = {i for i in u if v in domains.get(i, ())}
            if len(support) < 2:
                continue
            targets = {j for w in U if support.issubset(w) for j in w
                       if j not in u and v in domains.get(j, ())}
            if targets:
                for j in targets:
                    domains[j].remove(v)
                    depth[j] = max(depth[j], 1 + max(depth[i] for i in u))
                levels[2] += 1
                break
        else:
            return None
    assert all({a[i] for i in u} == V for u in U)
    return (2 if levels[2] else int(bool(levels[1])), levels[2], levels[1], max(depth.values()))


def tally():
    return dict(single=0, hidden=0, intersection=0, stalled=0, multiple=0, duplicate=0)


def assess(solution, mask, cache, pool, counts):
    board = tuple(solution[i] if mask >> i & 1 else 0 for i in I)
    key = canonical(board)
    if key in cache:
        counts['duplicate'] += 1
        return
    cache.add(key)
    n = mrv(board)
    assert n == cover(board) and n in (1, 2)
    if n == 2:
        counts['multiple'] += 1
        return
    result = profile(board)
    if result is None:
        counts['stalled'] += 1
        return
    tier = result[0]
    counts[('single', 'hidden', 'intersection')[tier]] += 1
    easy = sum(len(V - {board[j] for j in P[i]}) == 1 for i in I if not board[i])
    pool[mask] = (tier, -easy, -mask.bit_count())


def select(pool):
    chosen = []
    rest = list(pool)
    while rest and len(chosen) < WIDTH:
        def order(m):
            separation = min(((m ^ other).bit_count() for other in chosen), default=36)
            return pool[m], separation
        top = max(rest, key=order)
        chosen.append(top)
        rest.remove(top)
    return chosen


def prepare():
    known, pairs, summary = set(), [], []
    for lineage in range(1, 4):
        rng = random.Random(os.urandom(32))
        fixed = fill(rng)
        tag = canonical(fixed)
        row = dict(lineage=lineage)
        summary.append(row)
        if tag in known:
            row.update(status='symmetry')
            continue
        known.add(tag)
        pool, cache, counts = {}, set(), tally()
        counts.update(prefix=0, reject=0)
        trunk = current = (1 << 36)-1
        rejected = False
        for t in range(32):
            size = current.bit_count()
            drop = 18 if size == 36 else (1 if rejected or size == 15 else 2)
            test = current ^ sum(1 << i for i in rng.sample([i for i in I if current >> i & 1], drop))
            if test.bit_count() == 14:
                assess(fixed, test, cache, pool, counts)
                current, rejected = trunk, False
            else:
                board = tuple(fixed[i] if test >> i & 1 else 0 for i in I)
                n = mrv(board)
                assert n == cover(board) and n in (1, 2)
                rejected = n != 1
                counts['reject' if rejected else 'prefix'] += 1
                if not rejected:
                    current = test
                    if size == 36:
                        trunk = test
            if len(pool) == WIDTH:
                break
        row.update(start=counts, charged=t+1)
        if len(pool) < WIDTH:
            row.update(status='indeterminate')
            continue
        row.update(status='paired', initial=max(pool.values())[0])
        pairs.append((lineage, fixed, cache, pool, t+1, rng.getrandbits(256)))
    return pairs, summary


def mutate(mask, rng, op):
    active = [i for i in I if mask >> i & 1]
    missing = [i for i in I if not mask >> i & 1]
    if op in (0, 2) and len(active) > 9:
        flips = rng.sample(active, 1)
    elif op == 4 and len(active) < 16:
        flips = rng.sample(missing, 1)
    else:
        k = 2 if op == 3 else 1
        flips = rng.sample(active, k) + rng.sample(missing, k)
    return mask ^ sum(1 << i for i in flips)


def arm(pair, combine):
    start = time.process_time()
    lineage, fixed, cache, pool, charged, seed = pair
    starts = set(pool)
    initial = max(pool.values())[0]
    counts, crossed = tally(), 0
    for turn in range(SLOTS - charged):
        rng = random.Random(seed + turn)
        first, second = rng.sample(select(pool), 2)
        bits = rng.getrandbits(36)
        child = (first & bits) | (second & ~bits)
        if combine and turn % 2 == 0 and 9 <= child.bit_count() <= 16 and child not in (first, second):
            first = child
            crossed += 1
        mask = mutate(first, rng, turn % 6)
        assert 9 <= mask.bit_count() <= 16
        assess(fixed, mask, cache, pool, counts)
    assert sum(counts.values()) + charged == SLOTS
    best = max(pool.values())[0]
    shortlist = select({m:q for m,q in pool.items() if m not in starts})[:2]
    return dict(shortlist=shortlist, lineage=lineage, post=counts, crossover=crossed, best=best,
                raised=best > initial, cpu_ms=round(1000*(time.process_time()-start)))


import hashlib
import pathlib
import subprocess
import tempfile
import urllib.request


def rate(boards):
    if not boards:
        return [], 0
    base = 'https://raw.githubusercontent.com/nywm8rmpf4-sketch/Quadlud-web/fae1feab0193a4ba03157a29379e65e10377d9aa/'
    with tempfile.TemporaryDirectory() as folder:
        for line in pathlib.Path('pins.txt').read_text().splitlines():
            digest, name = line.split()
            with urllib.request.urlopen(base+name, timeout=4) as src:
                data = src.read(2000000)
                assert src.geturl() == base+name and hashlib.sha256(data).hexdigest() == digest
            pathlib.Path(folder, name).write_bytes(data)
        def limit():
            resource.setrlimit(resource.RLIMIT_CPU, (22, 22))
        before = os.times()
        raw = subprocess.run(['node', 'rate.cjs', folder], input=json.dumps(boards).encode(),
                             capture_output=True, timeout=32, check=True, preexec_fn=limit)
        after = os.times()
        cpu = after.children_user + after.children_system - before.children_user - before.children_system
        values = json.loads(raw.stdout)
        assert len(values) == len(boards) and all(v in [None, 0, 1, 2, 3] for v in values)
        return values, round(cpu*1000)


def compress_report(pairs, report):
    boards, indices = [], []
    for i, (lineage, fixed, cache, pool, charged, seed) in enumerate(pairs):
        groups = [list(pool)]
        for mode in ('mutation','evolution'):
            row = report[mode]['rows'][i]
            assert row['lineage'] == lineage
            groups.append(row.pop('shortlist'))
        links = []
        for masks in groups:
            links.append([])
            for mask in masks:
                board = [fixed[j] if mask >> j & 1 else 0 for j in I]
                assert 9 <= sum(map(bool,board)) <= 16
                links[-1].append(len(boards))
                boards.append(board)
        indices.append((lineage, links))
    report['sealed'] = 0
    if not boards:
        return
    try:
        scores, elapsed = rate(boards)
    except Exception:
        report['engine'] = 'NOT_RUN_OR_INCOMPLETE'
        return
    report.update(engine_cpu_ms=elapsed, engine=[])
    take = bytearray()
    for lineage, links in indices:
        groups = [[scores[j] for j in group] for group in links]
        summary = dict(lineage=lineage)
        for key, group in zip(('initial','mutation','evolution'), groups):
            summary[key] = [group.count(k) for k in (0,1,2,3,None)]
        report['engine'].append(summary)
        if None in groups[0]:
            continue
        better = [j for g in links[1:] for j in g if scores[j] is not None and scores[j] > max(groups[0])]
        if better:
            take.extend(boards[max(better, key=lambda j: scores[j])])
    if take:
        assert len(take) in (36,72,108)
        cipher = subprocess.run(['openssl','pkeyutl','-encrypt','-pubin','-inkey','recipient.pem',
                                 '-pkeyopt','rsa_padding_mode:oaep','-pkeyopt','rsa_oaep_md:sha256',
                                 '-pkeyopt','rsa_mgf1_md:sha256'],input=take,capture_output=True,check=True).stdout
        assert len(cipher)==384
        pathlib.Path('sealed.bin').write_bytes(cipher)
        report['sealed'] = len(take)//36
        report['cipher_sha256'] = hashlib.sha256(cipher).hexdigest()


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.alarm(120)
    # The parent pays for shared preparation and stops at 5 s via SIGXCPU.
    # Children inherit the prepared population via fork, with a fresh CPU clock.
    resource.setrlimit(resource.RLIMIT_CPU, (5, 22))
    pairs, starts = prepare()
    report = dict(starts=starts, newFamiliesCredited=0, slotsEach=SLOTS, cpuLimitEach=45,
                  shared_cpu_ms=round(time.process_time()*1000))
    for name in ('mutation', 'evolution'):
        read, write = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(read)
            try:
                resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
                signal.alarm(45)
                rows = [arm(pair, name == 'evolution') for pair in pairs]
                data = json.dumps(dict(rows=rows, cpu_ms=round(time.process_time()*1000),
                                       rss_kib=resource.getrusage(0).ru_maxrss)).encode()
                assert len(data) < 4096
                assert os.write(write, data) == len(data)
                os._exit(0)
            except BaseException:
                os._exit(1)
        os.close(write)
        _, status = os.waitpid(pid, 0)
        if status:
            sys.exit('Incomplete trial. No comparison.')
        report[name] = json.loads(os.read(read, 4096))
        os.close(read)
    assert time.process_time() < 5
    compress_report(pairs, report)
    assert all("shortlist" not in row for name in ("mutation","evolution") for row in report[name]["rows"])
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    if not __debug__ or os.getenv('GITHUB_ACTIONS') != 'true':
        sys.exit('Requires Actions with assertions enabled.')
    main()
