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
SLOTS, WIDTH, CPU = 24, 4, 30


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


def mutate(mask, rng, op):
    active = [i for i in I if mask >> i & 1]
    missing = [i for i in I if not mask >> i & 1]
    if op == 0 and len(active) > 10:
        flips = rng.sample(active, 1)
    elif op == 1 and len(active) < 22:
        flips = rng.sample(missing, 1)
    else:
        flips = rng.sample(active, 2) + rng.sample(missing, 2)
    return mask ^ sum(1 << i for i in flips)


def arm(solution, seed, combine):
    rng = random.Random(seed)
    common = [sum(1 << i for i in rng.sample(I, n)) for n in (19, 18, 19, 18)]
    cache, pool, previous = {}, {}, set()
    counts = dict(single=0, hidden=0, intersection=0, stalled=0, multiple=0, duplicate=0)
    start = time.process_time()
    cross = 0
    for t in range(SLOTS):
        if t == WIDTH:
            baseline = max((q[0] for q in pool.values()), default=None)
        if t < WIDTH:
            mask = common[t]
        else:
            parents = sorted(pool, key=lambda m: pool[m], reverse=True)[:WIDTH] or common
            for retry in range(16):
                mask = rng.choice(parents)
                do_cross = combine and t % 2 == 0 and len(parents) > 1
                if do_cross:
                    mate = rng.choice([m for m in parents if m != mask])
                    mix = rng.getrandbits(36)
                    child = (mask & mix) | (mate & ~mix)
                    if 10 <= child.bit_count() <= 22:
                        mask = child
                    else:
                        do_cross = False
                mask = mutate(mask, rng, (t-WIDTH) % 4)
                if mask not in previous:
                    break
            cross += int(do_cross)
        previous.add(mask)
        board = tuple(solution[i] if mask >> i & 1 else 0 for i in I)
        key = canonical(board)
        if key in cache:
            counts['duplicate'] += 1
            continue
        n = mrv(board)
        assert n == cover(board) and n in (1, 2)
        result = profile(board) if n == 1 else None
        cache[key] = (n, result)
        if n == 2:
            counts['multiple'] += 1
        elif result is None:
            counts['stalled'] += 1
        else:
            counts[('single', 'hidden', 'intersection')[result[0]]] += 1
            separation = min(((mask ^ old).bit_count() for old in pool), default=36)
            pool[mask] = (*result, separation)
    elapsed = time.process_time() - start
    assert sum(counts.values()) == SLOTS and elapsed <= CPU
    best = max((q[0] for q in pool.values()), default=None)
    return dict(counts=counts, initial=baseline, best=best, crossover=cross,
                raised=best > baseline if baseline is not None else None,
                cpu_ms=round(elapsed*1000), rss_kib=resource.getrusage(0).ru_maxrss)


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.alarm(105)
    # Fork from a single ephemeral parent. Each child has an independent CPU limit.
    rng = random.Random(os.urandom(32))
    fixed = fill(rng)
    seed = rng.getrandbits(256)
    report = dict(lineages=1, newFamiliesCredited=0, slotsEach=SLOTS, cpuLimitEach=CPU)
    for name in ('mutation', 'evolution'):
        read, write = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(read)
            try:
                resource.setrlimit(resource.RLIMIT_CPU, (CPU, CPU))
                signal.alarm(45)
                data = json.dumps(arm(fixed, seed, name == 'evolution')).encode()
                os.write(write, data)
                os._exit(0)
            except BaseException:
                os._exit(1)
        os.close(write)
        _, status = os.waitpid(pid, 0)
        if status:
            sys.exit('Incomplete trial. No comparison.')
        report[name] = json.loads(os.read(read, 4096))
        os.close(read)
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    if not __debug__ or os.getenv('GITHUB_ACTIONS') != 'true':
        sys.exit('Requires Actions with assertions enabled.')
    main()
