#!/usr/bin/env python3
"""
analyze.py - difficulty table for every level in the given SokobanYASC files

  python3 tools/analyze.py maps/*.txt [-o tools/analysis.csv] [--max-states N]

Columns: id (file#index), w, h, boxes, fits (16x11 metatile screen),
pushes (optimal), moves (of that solution), limit (from file, move-optimal),
explored (box configurations searched), score (rough difficulty), title.

The score is a heuristic for ordering, not a truth:
  log2(explored) dominates (how much search the puzzle forces),
  plus pushes/4 and boxes (length and juggling).
"""
import sys, os, csv, math, argparse, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from solve import load_levels, solve, solve_astar, verify

MAX_W, MAX_H = 16, 11

def score(r, boxes):
    return round(math.log2(max(r.explored, 1)) + r.pushes / 4 + boxes, 1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('inputs', nargs='+')
    ap.add_argument('-o', '--output', default='tools/analysis.csv')
    ap.add_argument('--max-states', type=int, default=400_000)
    ap.add_argument('--fit-only', action='store_true', help='skip levels larger than 16x11')
    ap.add_argument('--ids', help='comma-separated level ids to analyse (implies --merge)')
    ap.add_argument('--astar', action='store_true',
                    help='use the A* solver (finds hard levels; explored/score not comparable)')
    ap.add_argument('--weight', type=float, default=1,
                    help='A* heuristic weight; >1 trades optimality for speed (PAR only)')
    ap.add_argument('--merge', action='store_true',
                    help='update matching ids in an existing output instead of overwriting it')
    args = ap.parse_args()
    ids = set(args.ids.split(',')) if args.ids else None
    if ids:
        args.merge = True

    rows = []
    t0 = time.time()
    for path in args.inputs:
        tag = os.path.basename(path).split(' ')[0]   # "1", "2", ...
        for n, lv in enumerate(load_levels(path), 1):
            fits = lv.w <= MAX_W and lv.h <= MAX_H
            if args.fit_only and not fits:
                continue
            if ids is not None and f'{tag}#{n}' not in ids:
                continue
            if args.astar:
                r = solve_astar(lv, max_states=args.max_states, weight=args.weight)
            else:
                r = solve(lv, max_states=args.max_states)
            assert r is None or verify(lv, r.lurd), f'{tag}#{n}: invalid solution'
            row = dict(id=f'{tag}#{n}', w=lv.w, h=lv.h, boxes=len(lv.boxes), fits=int(fits),
                       pushes=r.pushes if r else '', moves=r.moves if r else '',
                       limit=lv.meta.get('Limit', ''), explored=r.explored if r else '',
                       score=score(r, len(lv.boxes)) if r else '', title=lv.title())
            rows.append(row)
            print(f"{row['id']:6} {lv.w:2}x{lv.h:<2} b={row['boxes']:2} "
                  f"p={str(row['pushes']):>4} m={str(row['moves']):>4} lim={row['limit']:>4} "
                  f"ex={str(row['explored']):>7} sc={str(row['score']):>5} "
                  f"{'%.0fs' % r.seconds if r else 'UNSOLVED'}", file=sys.stderr, flush=True)

    if args.merge and os.path.exists(args.output):
        new = {r['id']: r for r in rows}
        old = list(csv.DictReader(open(args.output)))
        rows = [new.pop(r['id'], r) for r in old] + list(new.values())
        rows.sort(key=lambda r: (r['id'].split('#')[0], int(r['id'].split('#')[1])))
    with open(args.output, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f'Wrote {args.output}: {len(rows)} levels in {time.time() - t0:.0f}s', file=sys.stderr)

if __name__ == '__main__':
    main()
