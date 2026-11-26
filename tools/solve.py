#!/usr/bin/env python3
"""
solve.py - push-optimal Sokoban solver (BFS over box configurations)

Library:  load_levels(path) -> [Level],  solve(level) -> Result
CLI:      python3 tools/solve.py maps/x.txt [N ...]      solve level N (1-based)
          python3 tools/solve.py maps/x.txt --all        solve every level

Result: pushes (optimal), moves (of the found solution, not move-optimal),
        explored (box configurations expanded = rough difficulty), lurd string.
"""
import sys, time, re
from collections import deque

DIRS = {'u': (0, -1), 'd': (0, 1), 'l': (-1, 0), 'r': (1, 0)}

class Level:
    def __init__(self, rows, meta=None):
        self.rows = rows
        self.meta = meta or {}
        self.h = len(rows)
        self.w = max(len(r) for r in rows)
        self.walls, self.goals, boxes = set(), set(), set()
        self.player = None
        for y, r in enumerate(rows):
            for x, c in enumerate(r):
                if c == '#': self.walls.add((x, y))
                if c in '.+*': self.goals.add((x, y))
                if c in '$*': boxes.add((x, y))
                if c in '@+': self.player = (x, y)
        self.boxes = frozenset(boxes)
        self.floor = self._reachable_floor()
        self.dead = self._dead_squares()

    def title(self):
        return self.meta.get('Title', '')

    def _reachable_floor(self):
        seen, q = {self.player}, deque([self.player])
        while q:
            x, y = q.popleft()
            for dx, dy in DIRS.values():
                n = (x + dx, y + dy)
                if n not in self.walls and n not in seen and 0 <= n[0] < self.w and 0 <= n[1] < self.h:
                    seen.add(n); q.append(n)
        return seen

    def _dead_squares(self):
        """Cells from which a box can never reach a goal (reverse pull search)."""
        live, q = set(self.goals), deque(self.goals)
        while q:
            x, y = q.popleft()
            for dx, dy in DIRS.values():
                b = (x + dx, y + dy)          # box came from here...
                p = (x + 2 * dx, y + 2 * dy)  # ...pushed by player standing here
                if b in self.floor and p in self.floor and b not in live:
                    live.add(b); q.append(b)
        return self.floor - live

class Result:
    def __init__(self, pushes, moves, explored, lurd, seconds):
        self.pushes, self.moves, self.explored = pushes, moves, explored
        self.lurd, self.seconds = lurd, seconds

def _reach(level, start, boxes):
    """Cells the player can reach without pushing; returns parent map."""
    par = {start: None}
    q = deque([start])
    while q:
        c = q.popleft()
        for d, (dx, dy) in DIRS.items():
            n = (c[0] + dx, c[1] + dy)
            if n in level.floor and n not in boxes and n not in par:
                par[n] = (c, d); q.append(n)
    return par

def _path(par, target):
    out = []
    while par[target] is not None:
        target, d = par[target]
        out.append(d)
    return ''.join(reversed(out))

def solve(level, max_states=2_000_000):
    t0 = time.time()
    goals = level.goals
    start_reach = _reach(level, level.player, level.boxes)
    key0 = (min(start_reach), level.boxes)
    if level.boxes <= goals:
        return Result(0, 0, 0, '', 0.0)
    # parent: state -> (prev_state, player_pos_before_push, push_dir)
    parent = {key0: None}
    q = deque([(level.player, level.boxes, key0)])
    explored = 0
    while q:
        player, boxes, key = q.popleft()
        explored += 1
        if explored > max_states:
            return None
        par = _reach(level, player, boxes)
        for b in boxes:
            for d, (dx, dy) in DIRS.items():
                stand = (b[0] - dx, b[1] - dy)
                dest = (b[0] + dx, b[1] + dy)
                if stand not in par or dest not in level.floor or dest in boxes or dest in level.dead:
                    continue
                nb = (boxes - {b}) | {dest}
                nreach = _reach(level, b, nb)
                nkey = (min(nreach), nb)
                if nkey in parent:
                    continue
                parent[nkey] = (key, player, stand, d)
                if nb <= goals:
                    return _finish(level, parent, nkey, explored, t0)
                q.append((b, nb, nkey))
    return None   # unsolvable

def _finish(level, parent, key, explored, t0):
    # Walk back through pushes, then rebuild the full move string forwards
    pushes = []
    while parent[key] is not None:
        prev, player_before, stand, d = parent[key]
        pushes.append((prev, player_before, stand, d))
        key = prev
    pushes.reverse()
    lurd = []
    player, boxes = level.player, set(level.boxes)
    for _, _, stand, d in pushes:
        lurd.append(_path(_reach(level, player, boxes), stand))
        dx, dy = DIRS[d]
        b = (stand[0] + dx, stand[1] + dy)
        boxes.remove(b); boxes.add((b[0] + dx, b[1] + dy))
        player = b
        lurd.append(d.upper())
    s = ''.join(lurd)
    return Result(len(pushes), len(s), explored, s, time.time() - t0)

def load_levels(path):
    levels, cur, meta = [], [], {}
    chars = set('# @+$*.')
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.rstrip('\n\r')
            if line and all(c in chars for c in line):
                if not cur and levels and meta is levels[-1].meta:
                    meta = {}
                cur.append(line)
                continue
            if cur:
                levels.append(Level(cur, {})); cur = []
                meta = levels[-1].meta
            m = re.match(r'(\w+): (.*)', line)
            if m and levels:
                levels[-1].meta[m.group(1)] = m.group(2)
    if cur:
        levels.append(Level(cur, {}))
    return levels

def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__); return
    levels = load_levels(args[0])
    picks = range(1, len(levels) + 1) if '--all' in args else [int(a) for a in args[1:]]
    for n in picks:
        lv = levels[n - 1]
        r = solve(lv)
        if r is None:
            print(f'{n:3}  unsolved')
            continue
        print(f'{n:3}  {lv.w:2}x{lv.h:<2} boxes={len(lv.boxes)} pushes={r.pushes:3} '
              f'moves={r.moves:4} limit={lv.meta.get("Limit", "-"):>4} '
              f'explored={r.explored:7} {r.seconds:5.1f}s  {r.lurd if "--all" not in args else ""}')

if __name__ == '__main__':
    main()
