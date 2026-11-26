#!/usr/bin/env python3
"""
curate.py - draft maps/layout.txt from tools/analysis.csv

  python3 tools/curate.py [--analysis tools/analysis.csv] [-o maps/layout.txt]

Rules (edit the output by hand afterwards if you like - map2c only reads it):
  * Chapter 1 = the original tutorials (file tag 0) + the easiest others.
  * Remaining levels sorted by difficulty score, cut into chapters of 10,
    so difficulty rises chapter by chapter.
  * Inside a chapter the order is a saw-tooth (easy, easy, medium, easy,
    hard, ...) instead of a straight ramp, so there is a breather after
    each hard level and the chapter ends on its hardest puzzles.
  * Levels the solver could not finish within its state budget are put in
    the last chapter (they are the toughest).
"""
import csv, os, argparse

CHAPTER = 10
FIRST_EXTRA = 5     # easiest regular levels added after the tutorials
NAMES = ['FIRST STEPS', 'LOADING DOCK', 'BACK ALLEY', 'STOREROOM', 'THE CELLAR',
         'CRATE YARD', 'NARROW HALLS', 'IRON GATES', 'BIG DEPOT', 'PUZZLE BOX',
         'MAZE OF CRATES', 'MASTER WORKS', 'FINAL PUSH', 'EXTRA']
# rank inside a chapter (0 = easiest) -> play position
SAW = [0, 1, 3, 2, 5, 4, 6, 8, 7, 9]

def saw_order(levels):
    ranked = sorted(levels, key=lambda r: r['score'])
    if len(ranked) != len(SAW):
        return ranked
    out = [None] * len(SAW)
    for pos, rank in enumerate(SAW):
        out[pos] = ranked[rank]
    return out

def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument('--analysis', default=os.path.join(here, 'analysis.csv'))
    ap.add_argument('-o', '--output', default=os.path.join(os.path.dirname(here), 'maps', 'layout.txt'))
    args = ap.parse_args()

    rows = [r for r in csv.DictReader(open(args.analysis)) if r['fits'] == '1']
    for r in rows:
        r['score'] = float(r['score']) if r['score'] else 1e9
    tutorials = [r for r in rows if r['id'].startswith('0#')]
    tutorials.sort(key=lambda r: (r['score'], int(r['id'].split('#')[1])))
    rest = sorted([r for r in rows if not r['id'].startswith('0#')], key=lambda r: r['score'])

    chapters = [tutorials + rest[:FIRST_EXTRA]]
    rest = rest[FIRST_EXTRA:]
    for i in range(0, len(rest), CHAPTER):
        chapters.append(rest[i:i + CHAPTER])
    if len(chapters) > 2 and len(chapters[-1]) < CHAPTER // 2:   # fold a tiny tail
        chapters[-2] += chapters.pop()

    lines = ['# balkoban chapter layout - drafted by tools/curate.py, safe to edit by hand',
             '# "= NAME" starts a chapter; level ids are <file tag>#<index in file>',
             '# columns after "#": boxes, optimal pushes, PAR moves, difficulty score', '']
    for c, levels in enumerate(chapters):
        ordered = levels if c == 0 else saw_order(levels)
        lines.append(f'= {NAMES[c] if c < len(NAMES) else f"CHAPTER {c + 1}"}')
        for r in ordered:
            par = r['limit'] or r['moves'] or '-'
            sc = '?' if r['score'] >= 1e9 else r['score']
            lines.append(f"{r['id']:<6} # b{r['boxes']} p{r['pushes'] or '?'} par{par} s{sc}  {r['title']}")
        lines.append('')
    with open(args.output, 'w') as f:
        f.write('\n'.join(lines))
    print(f'Wrote {args.output}: {sum(map(len, chapters))} levels in {len(chapters)} chapters')

if __name__ == '__main__':
    main()
