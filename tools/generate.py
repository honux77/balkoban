#!/usr/bin/env python3
"""
generate.py - make Sokoban levels by reverse play, keep the interesting ones

  python3 tools/generate.py [-n 40] [--boxes 4,5] [--seed 1] [-o out.txt]

Method:
  1. random room (walls around, scattered wall blocks, floor connected)
  2. put the boxes on goals, then search *pull* moves backwards (BFS over
     box configurations); the configurations farthest from the solved state
     become candidate starts
  3. solve each candidate forwards with the A* solver (optimal pushes,
     states explored), fill floor the solution never touches with walls,
     solve again, and keep it if it is hard enough
Output: SokobanYASC text with stats as metadata, best first.
"""
import os, sys, random, argparse, time
from collections import deque
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from solve import Level, solve_astar, verify, DIRS

def random_room(rng, w, h, density):
    g = [['#'] * w for _ in range(h)]
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            g[y][x] = ' '
    # wall blocks: singles and short bars
    cells = [(x, y) for y in range(1, h - 1) for x in range(1, w - 1)]
    for _ in range(int(len(cells) * density)):
        x, y = rng.choice(cells)
        g[y][x] = '#'
        if rng.random() < 0.4:
            dx, dy = rng.choice([(1, 0), (0, 1)])
            if 0 < x + dx < w - 1 and 0 < y + dy < h - 1:
                g[y + dy][x + dx] = '#'
    # keep the largest connected floor area
    floor = {(x, y) for y in range(h) for x in range(w) if g[y][x] == ' '}
    best = set()
    seen = set()
    for c in floor:
        if c in seen:
            continue
        comp, q = {c}, deque([c])
        while q:
            x, y = q.popleft()
            for dx, dy in DIRS.values():
                n = (x + dx, y + dy)
                if n in floor and n not in comp:
                    comp.add(n); q.append(n)
        seen |= comp
        if len(comp) > len(best):
            best = comp
    for (x, y) in floor - best:
        g[y][x] = '#'
    return g, best

def pull_search(floor, goals, max_states):
    """BFS of pull moves from the solved position. Returns states at the
    largest depths as (depth, player, boxes)."""
    def reach(start, boxes):
        seen, q = {start}, deque([start])
        while q:
            x, y = q.popleft()
            for dx, dy in DIRS.values():
                n = (x + dx, y + dy)
                if n in floor and n not in boxes and n not in seen:
                    seen.add(n); q.append(n)
        return seen
    boxes0 = frozenset(goals)
    starts, covered = [], set()
    for c in floor - boxes0:                         # every player region
        if c in covered:
            continue
        r = reach(c, boxes0)
        covered |= r
        starts.append((min(r), c))
    depth = {}
    q = deque()
    for key_p, p in starts:
        k = (key_p, boxes0)
        depth[k] = 0
        q.append((p, boxes0, k))
    deepest = []
    while q and len(depth) < max_states:
        p, boxes, k = q.popleft()
        d = depth[k]
        r = reach(p, boxes)
        for b in boxes:
            for dx, dy in DIRS.values():
                stand = (b[0] + dx, b[1] + dy)       # player next to the box...
                back = (b[0] + 2 * dx, b[1] + 2 * dy)  # ...steps back, pulling it
                if stand in r and back in floor and back not in boxes:
                    nb = (boxes - {b}) | {stand}
                    nr = reach(back, nb)
                    nk = (min(nr), nb)
                    if nk not in depth:
                        depth[nk] = d + 1
                        q.append((back, nb, nk))
                        deepest.append((d + 1, back, nb))
    deepest.sort(key=lambda t: -t[0])
    return deepest[:30]

def to_rows(g, goals, boxes, player):
    rows = []
    for y, row in enumerate(g):
        s = ''
        for x, c in enumerate(row):
            p, b, t = (x, y) == player, (x, y) in boxes, (x, y) in goals
            s += '#' if c == '#' else '*' if b and t else '$' if b else \
                 '+' if p and t else '@' if p else '.' if t else ' '
        rows.append(s.rstrip())
    return rows

def trim_unused(rows, lurd):
    """Turn floor the solution never visits (player or box) into wall."""
    lv = Level(rows)
    used = {lv.player} | set(lv.boxes) | set(lv.goals)
    p, boxes = lv.player, set(lv.boxes)
    for c in lurd:
        dx, dy = DIRS[c.lower()]
        p = (p[0] + dx, p[1] + dy)
        used.add(p)
        if p in boxes:
            nb = (p[0] + dx, p[1] + dy)
            boxes.remove(p); boxes.add(nb); used.add(nb)
    g = [list(r.ljust(lv.w)) for r in rows]
    for y in range(lv.h):
        for x in range(lv.w):
            if g[y][x] == ' ' and (x, y) not in used:
                g[y][x] = '#'
    # drop rows/columns made only of wall (keep one wall border)
    out = [''.join(r).rstrip() for r in g]
    return out

def crop(rows):
    h, w = len(rows), max(map(len, rows))
    grid = [r.ljust(w, '#') for r in rows]
    inner = [(x, y) for y in range(h) for x in range(w) if grid[y][x] != '#']
    x0 = min(x for x, _ in inner) - 1; x1 = max(x for x, _ in inner) + 1
    y0 = min(y for _, y in inner) - 1; y1 = max(y for _, y in inner) + 1
    out = [grid[y][x0:x1 + 1] for y in range(y0, y1 + 1)]
    # outside walls that touch no floor become blank (looks like the originals)
    hh, ww = len(out), len(out[0])
    def near_floor(x, y):
        return any(0 <= x + i < ww and 0 <= y + j < hh and out[y + j][x + i] != '#'
                   for i in (-1, 0, 1) for j in (-1, 0, 1))
    return [''.join(c if c != '#' or near_floor(x, y) else ' ' for x, c in enumerate(r)).rstrip()
            for y, r in enumerate(out)]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-n', type=int, default=40, help='rooms to try')
    ap.add_argument('--boxes', default='4,5')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--min-pushes', type=int, default=35)
    ap.add_argument('--max-moves', type=int, default=350)
    ap.add_argument('--pull-states', type=int, default=150_000)
    ap.add_argument('-o', '--output', default='tools/generated.txt')
    args = ap.parse_args()
    rng = random.Random(args.seed)
    box_counts = [int(b) for b in args.boxes.split(',')]
    found = []
    t0 = time.time()
    for attempt in range(args.n):
        w, h = rng.randint(10, 14), rng.randint(8, 10)
        g, floor = random_room(rng, w, h, rng.uniform(0.10, 0.18))
        nb = rng.choice(box_counts)
        if len(floor) < nb * 4 + 6:
            continue
        goals = set(rng.sample(sorted(floor), nb))
        for depth, player, boxes in pull_search(floor, goals, args.pull_states)[:4]:
            if len(boxes & goals) > 1:
                continue
            rows = to_rows(g, goals, boxes, player)
            r = solve_astar(Level(rows), max_states=300_000)
            if r is None or r.pushes < args.min_pushes:
                continue
            rows2 = crop(trim_unused(rows, r.lurd))
            lv2 = Level(rows2)
            if lv2.w > 16 or lv2.h > 11:
                continue
            r2 = solve_astar(lv2, max_states=300_000)
            if r2 is None or r2.pushes < args.min_pushes or r2.moves > args.max_moves:
                continue
            assert verify(lv2, r2.lurd)
            found.append((r2.explored, r2.pushes, r2.moves, nb, rows2))
            print(f'  #{attempt}: {lv2.w}x{lv2.h} boxes {nb} pushes {r2.pushes} '
                  f'moves {r2.moves} explored {r2.explored}', file=sys.stderr, flush=True)
            break
    found.sort(key=lambda t: -t[0])
    with open(args.output, 'w') as f:
        f.write(f'Generated by tools/generate.py (seed {args.seed})\n\n')
        for i, (ex, p, m, nb, rows) in enumerate(found, 1):
            f.write('\n'.join(rows) + f'\nTitle: G{i}\nNote: pushes {p} moves {m} explored {ex}\n\n')
    print(f'{len(found)} levels in {time.time() - t0:.0f}s -> {args.output}', file=sys.stderr)

if __name__ == '__main__':
    main()
