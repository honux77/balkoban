#!/usr/bin/env python3
"""
import_solutions.py - take solutions found by an external solver (e.g. YASS)
and record them as PAR data in tools/analysis.csv.

  python3 tools/import_solutions.py SOLUTION_FILE [--analysis tools/analysis.csv]

The solution file may be any text file in SokobanYASC style: a level map
followed somewhere below by a line of LURD moves (optionally after a
"Solution" header). Each map is matched against maps/*.txt by its exact
layout, every solution is replayed with solve.verify(), and only verified
solutions are written (moves, pushes). Shorter existing solutions are kept.

YASS on macOS (used for 2#21 and 2#31, which tools/solve.py cannot crack):
  brew install fpc
  download YASS_2_153.zip from sourceforge.net/projects/sokobanyasc (GPL-3.0)
  use YASS64/YASS.pas; under {$ELSE} of the WINDOWS uses-block, add
  "uses SysUtils;" unconditionally (GetTickCount64), then: fpc -O3 YASS.pas
  ./YASS levels.txt -maxtime 300 < /dev/null
  -> "levels, YASS 2.153 (64-bit) Solutions.sok" is the input for this tool
"""
import sys, os, re, csv, glob, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from solve import load_levels, verify, Level
from make_solutions import load_cache, save_cache

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP_CHARS = set('# @+$*.')
LURD = re.compile(r'^[lurdLURD]+$')

def norm(rows):
    return tuple(r.rstrip() for r in rows)

def parse(path):
    """Yield (rows, lurd) pairs: each map with the first LURD block after it."""
    rows, sol, out = [], [], []
    def flush():
        if rows and sol:
            out.append((list(rows), ''.join(sol)))
    for line in open(path, encoding='utf-8', errors='replace'):
        line = line.rstrip('\n\r')
        if line and all(c in MAP_CHARS for c in line) and '#' in line:
            if sol:
                flush(); rows.clear(); sol.clear()
            if not rows or not sol:
                rows.append(line)
            continue
        s = line.strip()
        if rows and LURD.match(s):
            sol.append(s)
        elif sol and s:                       # end of a solution block
            flush(); rows.clear(); sol.clear()
    flush()
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('solutions')
    ap.add_argument('--analysis', default=os.path.join(ROOT, 'tools', 'analysis.csv'))
    args = ap.parse_args()

    index = {}
    for path in glob.glob(os.path.join(ROOT, 'maps', '*.txt')):
        tag = os.path.basename(path).split(' ')[0]
        for n, lv in enumerate(load_levels(path), 1):
            index[norm(lv.rows)] = (f'{tag}#{n}', lv)

    cache = load_cache()
    rows = list(csv.DictReader(open(args.analysis)))
    by_id = {r['id']: r for r in rows}
    changed = 0
    for maprows, lurd in parse(args.solutions):
        hit = index.get(norm(maprows))
        if not hit:
            print('  map not found in maps/*.txt, skipped', file=sys.stderr)
            continue
        lid, lv = hit
        if not verify(lv, lurd):
            print(f'  {lid}: solution does NOT verify, skipped', file=sys.stderr)
            continue
        moves, pushes = len(lurd), sum(c.isupper() for c in lurd)
        if lid not in cache or len(cache[lid]) > moves:
            cache[lid] = lurd                 # auto-solve data (tools/solutions.txt)
        r = by_id.get(lid)
        if r is None:
            print(f'  {lid}: not in {args.analysis}, run analyze.py first', file=sys.stderr)
            continue
        if r['moves'] and int(r['moves']) <= moves:
            print(f'  {lid}: existing {r["moves"]} moves is not worse, kept', file=sys.stderr)
            continue
        r['moves'], r['pushes'] = str(moves), str(pushes)
        changed += 1
        print(f'  {lid}: {moves} moves / {pushes} pushes imported', file=sys.stderr)

    save_cache(cache)
    with open(args.analysis, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f'{changed} level(s) updated in {args.analysis}', file=sys.stderr)

if __name__ == '__main__':
    main()
