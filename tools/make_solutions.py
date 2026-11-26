#!/usr/bin/env python3
"""
make_solutions.py - fill tools/solutions.txt with a verified solution for
every level used in maps/layout.txt.

  python3 tools/make_solutions.py [--max-states N]

tools/solutions.txt holds one "id LURD" line per level and is the cache used
by tools/sol2c.py (auto-solve data in the ROM). Levels already in the cache
are skipped. Missing ones are solved with the A* solver; levels it cannot
crack must be imported from YASS with tools/import_solutions.py.
"""
import os, sys, glob, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from solve import load_levels, solve_astar, verify

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CACHE = os.path.join(HERE, 'solutions.txt')

def load_cache(path=CACHE):
    sols = {}
    if os.path.exists(path):
        for line in open(path):
            parts = line.split()
            if len(parts) == 2 and not line.startswith('#'):
                sols[parts[0]] = parts[1]
    return sols

def save_cache(sols, path=CACHE):
    def key(i):
        tag, n = i.split('#')
        return (tag, int(n))
    with open(path, 'w') as f:
        f.write('# level-id solution (LURD, uppercase = push) - see tools/make_solutions.py\n')
        for i in sorted(sols, key=key):
            f.write(f'{i} {sols[i]}\n')

def all_levels():
    out = {}
    for path in glob.glob(os.path.join(ROOT, 'maps', '*.txt')):
        if os.path.basename(path) == 'layout.txt':
            continue
        tag = os.path.basename(path).split(' ')[0]
        for n, lv in enumerate(load_levels(path), 1):
            out[f'{tag}#{n}'] = lv
    return out

def layout_ids():
    ids = []
    for line in open(os.path.join(ROOT, 'maps', 'layout.txt')):
        s = line.strip()
        if s and not s.startswith(('#', '=')):
            ids.append(s.split()[0])
    return ids

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--max-states', type=int, default=3_000_000)
    args = ap.parse_args()
    sols, levels = load_cache(), all_levels()
    missing = []
    for lid in layout_ids():
        if lid in sols:
            if not verify(levels[lid], sols[lid]):
                sys.exit(f'{lid}: cached solution does not verify')
            continue
        r = solve_astar(levels[lid], max_states=args.max_states)
        if r is None:
            print(f'{lid}: not solved - import it from YASS', file=sys.stderr, flush=True)
            missing.append(lid)
            continue
        assert verify(levels[lid], r.lurd)
        sols[lid] = r.lurd
        save_cache(sols)                       # keep progress if interrupted
        print(f'{lid}: {r.moves} moves {r.pushes} pushes ({r.seconds:.0f}s)', file=sys.stderr, flush=True)
    save_cache(sols)
    print(f'{len(sols)} solutions cached, missing: {missing or "none"}', file=sys.stderr)

if __name__ == '__main__':
    main()
