#!/usr/bin/env python3
"""
map2c.py - SokobanYASC .txt → C header (levels.h)
Usage: python3 tools/map2c.py maps/*.txt -o src/levels.h
"""

import sys
import os
from collections import deque

# ---- tile values (must match main.c) ----
TILE_EMPTY    = 0   # outside boundary
TILE_WALL     = 1
TILE_BOX      = 2
TILE_GOAL     = 3
TILE_BOX_GOAL = 4
TILE_FLOOR    = 5
TILE_WALL_TOP = 6   # wall drawn as top surface (another wall below it)

# 16x16 metatiles on a 32x24 screen, bottom 2 rows reserved for status
MAX_W = 16
MAX_H = 11

SOKOBAN_CHARS = set('# @+$*.')

def is_map_line(line):
    """A line is a map row if it only contains sokoban characters."""
    stripped = line.rstrip('\n\r')
    if not stripped:
        return False
    return all(c in SOKOBAN_CHARS for c in stripped)

def parse_levels(filepath):
    """Parse all levels from a SokobanYASC file. Returns list of grid strings."""
    levels = []
    current = []

    with open(filepath, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.rstrip('\n\r')
            if is_map_line(line):
                current.append(line)
            else:
                if current:
                    levels.append(current)
                    current = []
    if current:
        levels.append(current)
    return levels

def convert_grid(rows):
    """
    Convert list of string rows to a 2D tile array.
    Returns (w, h, px, py, boxes, grid) or None if invalid/oversized.
    """
    h = len(rows)
    w = max(len(r) for r in rows) if rows else 0
    if h == 0 or w == 0 or w > MAX_W or h > MAX_H:
        return None

    # Pad rows to width w
    padded = [r.ljust(w) for r in rows]

    grid = [[TILE_FLOOR] * w for _ in range(h)]
    px = py = -1
    boxes = 0

    for y, row in enumerate(padded):
        for x, ch in enumerate(row):
            if ch == '#':
                grid[y][x] = TILE_WALL
            elif ch == '$':
                grid[y][x] = TILE_BOX
                boxes += 1
            elif ch == '.':
                grid[y][x] = TILE_GOAL
            elif ch == '*':
                grid[y][x] = TILE_BOX_GOAL
                # boxes on goals don't count toward g_boxes (they're already done)
            elif ch == '@':
                px, py = x, y
                grid[y][x] = TILE_FLOOR
            elif ch == '+':
                px, py = x, y
                grid[y][x] = TILE_GOAL
            else:  # space
                grid[y][x] = TILE_FLOOR  # assume floor; flood-fill will fix outside

    if px < 0 or py < 0:
        return None  # no player
    # Need at least 1 box and 1 goal
    goals = sum(1 for row in grid for t in row if t in (TILE_GOAL, TILE_BOX_GOAL))
    if boxes == 0 or goals == 0:
        return None

    # Flood-fill from border to mark outside as TILE_EMPTY
    visited = [[False]*w for _ in range(h)]
    q = deque()
    for x in range(w):
        if grid[0][x] == TILE_FLOOR:
            q.append((x, 0)); visited[0][x] = True
        if grid[h-1][x] == TILE_FLOOR:
            q.append((x, h-1)); visited[h-1][x] = True
    for y in range(h):
        if grid[y][0] == TILE_FLOOR:
            q.append((0, y)); visited[y][0] = True
        if grid[y][w-1] == TILE_FLOOR:
            q.append((w-1, y)); visited[y][w-1] = True

    while q:
        cx, cy = q.popleft()
        grid[cy][cx] = TILE_EMPTY
        for dx, dy in ((-1,0),(1,0),(0,-1),(0,1)):
            nx, ny = cx+dx, cy+dy
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx] and grid[ny][nx] == TILE_FLOOR:
                visited[ny][nx] = True
                q.append((nx, ny))

    # Wall autotiling: a wall with another wall directly below shows its top
    for y in range(h - 1):
        for x in range(w):
            if grid[y][x] == TILE_WALL and grid[y + 1][x] == TILE_WALL:
                grid[y][x] = TILE_WALL_TOP

    return (w, h, px, py, boxes, grid)

def pack_nibbles(w, h, grid):
    """Pack tile values (0-15) as 2 nibbles per byte."""
    flat = [grid[y][x] for y in range(h) for x in range(w)]
    result = []
    for i in range(0, len(flat), 2):
        lo = flat[i] & 0xF
        hi = (flat[i+1] & 0xF) if i+1 < len(flat) else 0
        result.append(lo | (hi << 4))
    return result

PW_ALPHABET = 'BCDFGHJKLMNPQRSTVWXZ'   # no vowels -> no accidental words

def chapter_password(c):
    import hashlib
    h = hashlib.sha1(f'balkoban-chapter-{c}'.encode()).digest()
    return ''.join(PW_ALPHABET[b % len(PW_ALPHABET)] for b in h[:4])

def main():
    import argparse, math
    ap = argparse.ArgumentParser()
    ap.add_argument('inputs', nargs='+')
    ap.add_argument('-o', '--output', default='src/levels.h',
                    help='header path; data goes to the matching .c file')
    ap.add_argument('--chapter-size', type=int, default=10)
    ap.add_argument('--unlock-ratio', type=float, default=0.7,
                    help='fraction of a chapter to clear to open the next one')
    args = ap.parse_args()

    all_levels = []
    skipped = []
    for path in args.inputs:
        raw = parse_levels(path)
        name = os.path.basename(path)
        for n, rows in enumerate(raw, 1):
            result = convert_grid(rows)
            if result:
                all_levels.append(result)
            else:
                w = max(len(r) for r in rows)
                skipped.append(f"{name} #{n} ({w}x{len(rows)})")

    print(f"Converted {len(all_levels)} levels, skipped {len(skipped)}", file=sys.stderr)
    for s in skipped:
        print(f"  skipped: {s}", file=sys.stderr)

    # Chapters: consecutive groups of --chapter-size levels
    n = len(all_levels)
    chapters = [(i, min(args.chapter_size, n - i)) for i in range(0, n, args.chapter_size)]
    if len(chapters) > 1 and chapters[-1][1] < args.chapter_size // 2:
        s0, n0 = chapters[-2]                      # fold a tiny tail into previous
        chapters[-2:] = [(s0, n0 + chapters[-1][1])]
    max_size = max(sz for _, sz in chapters)
    pws = [chapter_password(c) for c in range(len(chapters))]
    assert len(set(pws)) == len(pws), 'password collision'

    offsets, data_parts, offset = [], [], 0
    for i, (w, h, px, py, boxes, grid) in enumerate(all_levels):
        entry = [w, h, px, py, boxes] + pack_nibbles(w, h, grid)
        offsets.append(offset)
        offset += len(entry)
        data_parts.append((i, entry))

    hdr = ["// Auto-generated by tools/map2c.py - do not edit",
           "#pragma once", "",
           f"#define LEVEL_COUNT    {n}",
           f"#define CHAPTER_COUNT  {len(chapters)}",
           f"#define CHAPTER_MAX    {max_size}   // most levels in one chapter", "",
           "// Level record: w, h, px, py, boxes, then w*h nibbles (low nibble first)",
           "extern const u8  g_level_data[];",
           "extern const u16 g_level_offsets[LEVEL_COUNT];",
           "extern const u8  g_chapter_start[CHAPTER_COUNT];",
           "extern const u8  g_chapter_size[CHAPTER_COUNT];",
           "extern const u8  g_chapter_need[CHAPTER_COUNT];   // clears to open next",
           "extern const u8  g_chapter_pw[CHAPTER_COUNT][4];", ""]

    src = ["// Auto-generated by tools/map2c.py - do not edit",
           '#include "msxgl.h"', '#include "levels.h"', "",
           "const u8 g_level_data[] = {"]
    for i, entry in data_parts:
        w, h = all_levels[i][0], all_levels[i][1]
        src.append(f"    /* Level {i+1}: {w}x{h} */ " + ', '.join(f'0x{b:02X}' for b in entry) + ",")
    src += ["};", "", "const u16 g_level_offsets[LEVEL_COUNT] = {"]
    for j in range(0, n, 8):
        src.append("    " + ", ".join(str(o) for o in offsets[j:j+8]) + ",")
    src += ["};", ""]
    src.append("const u8 g_chapter_start[CHAPTER_COUNT] = { " +
               ", ".join(str(st) for st, _ in chapters) + " };")
    src.append("const u8 g_chapter_size[CHAPTER_COUNT] = { " +
               ", ".join(str(sz) for _, sz in chapters) + " };")
    src.append("const u8 g_chapter_need[CHAPTER_COUNT] = { " +
               ", ".join(str(math.ceil(sz * args.unlock_ratio)) for _, sz in chapters) + " };")
    src.append("const u8 g_chapter_pw[CHAPTER_COUNT][4] = {")
    for c, pw in enumerate(pws):
        src.append(f"    {{ '{pw[0]}', '{pw[1]}', '{pw[2]}', '{pw[3]}' }},  // chapter {c+1}")
    src += ["};", ""]

    out_h = args.output
    out_c = os.path.splitext(out_h)[0] + '.c'
    os.makedirs(os.path.dirname(out_h) or '.', exist_ok=True)
    with open(out_h, 'w') as f:
        f.write('\n'.join(hdr) + '\n')
    with open(out_c, 'w') as f:
        f.write('\n'.join(src) + '\n')

    print(f"Written {out_h} + {out_c}: {n} levels, {len(chapters)} chapters, "
          f"{offset} bytes", file=sys.stderr)

if __name__ == '__main__':
    main()
