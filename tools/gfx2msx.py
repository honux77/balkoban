#!/usr/bin/env python3
"""
gfx2msx.py - PNG assets -> MSX2 SCREEN 4 (GRAPHIC3) data (src/gfx.h)

  * Builds a 16-colour MSX2 palette (3 bits per channel) from the selected
    tiles and player frames.
  * Converts 16x16 tiles to 4 8x8 patterns each, honouring the GRAPHIC3
    rule of 2 colours per 8-pixel line.
  * Converts 16x16 player frames to 3 overlaid mode-2 sprites
    (outline + up to 2 fill colours per line).

Usage: tools/.venv/bin/python3 tools/gfx2msx.py [-o src/gfx.h] [--preview out.png]
"""
import os, sys, argparse
from collections import Counter
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TILESET = os.path.join(ROOT, 'tiles', 'Sokoban - Free TIleset', 'tileset.png')
CHARSET = os.path.join(ROOT, 'tiles', '16x16-RPG-characters', 'sprites', 'old-style', '01-generic.png')

# Game tile id -> (row, col) in tileset, or None for solid black.
# Order must match TILE_xxx in main.c.
TILES = [
    ('EMPTY',    None),
    ('WALL',     (0, 0)),   # wall with front face (nothing solid below)
    ('BOX',      (4, 0)),
    ('GOAL',     (1, 3)),
    ('BOX_GOAL', (4, 0), 'lime'),   # same crate recoloured lime: unlike crate, goal button and grass
    ('FLOOR',    (1, 0), 'grass'),  # contrast boosted + colours pinned in the palette
    ('WALL_TOP', (0, 2)),   # wall with another wall below
]

# Player: character block 0 of the sheet. Sheet rows = down, left, right, up
# (3 walk frames per row). Game dir order: 0=right 1=left 2=up 3=down.
# Playable characters: (name, first column, first row) of a 3x4 block
CHARACTERS = [('BOY', 0, 0), ('GIRL', 6, 0)]
DIR_ROWS = [2, 1, 3, 0]
FRAMES = 3

FIXED = {1: (0, 0, 0), 15: (7, 7, 7)}   # black, white (font)

def q3(rgb):
    return tuple(min(7, (c * 7 + 127) // 255) for c in rgb)

def to_rgb(c3):
    return tuple(v * 255 // 7 for v in c3)

def dist(a, b):
    # weighted RGB distance in 3-bit space (green most visible)
    return 3 * (a[0] - b[0]) ** 2 + 4 * (a[1] - b[1]) ** 2 + 2 * (a[2] - b[2]) ** 2

def crop16(im, r, c):
    return im.crop((c * 16, r * 16, c * 16 + 16, r * 16 + 16))

def pixels(img):
    """16x16 list of 3-bit colours or None for transparent."""
    out = []
    for y in range(16):
        row = []
        for x in range(16):
            p = img.getpixel((x, y))
            c = q3(p[:3])
            if max(c) <= 1:
                c = (0, 0, 0)   # near-black outlines: use black, free a palette slot
            row.append(c if p[3] >= 128 else None)
        out.append(row)
    return out

# Grass shades after the 'grass' transform, in 3-bit RGB. The source greens
# are only one 3-bit step apart, so they would merge into one flat colour;
# these are pushed apart and reserved so the floor keeps its texture.
GRASS = [(1, 3, 1), (2, 4, 1), (4, 5, 1)]   # shadow, base, highlight

# Floor colour themes, cycled per chapter: the three GRASS slots are rewritten
# at run time. Chosen to stay distinct from crate (brown), done crate (lime)
# and goal (orange).
FLOOR_THEMES = [
    ('MEADOW', GRASS),
    ('NIGHT',  [(0, 1, 3), (1, 2, 4), (2, 4, 5)]),
    ('SNOW',   [(4, 4, 5), (5, 6, 6), (7, 7, 7)]),
    ('MOSS',   [(0, 2, 2), (1, 3, 2), (2, 5, 3)]),
    ('DUSK',   [(2, 1, 3), (3, 2, 4), (5, 3, 5)]),
    ('SAND',   [(5, 4, 2), (6, 5, 3), (7, 6, 4)]),
]

def grass_shade(c):
    """Map a source grass pixel (3-bit) to one of the GRASS shades by brightness."""
    lum = c[0] + c[1] + c[2]
    return GRASS[0] if lum <= 6 else GRASS[2] if lum >= 8 else GRASS[1]

def build_palette(weighted, pinned=()):
    """Greedy merge of 3-bit colours down to the free palette slots.
    'pinned' colours always get their own slot."""
    fixed = dict(FIXED)
    free_slots = [i for i in range(2, 16) if i not in FIXED]
    for c in pinned:
        fixed[free_slots.pop()] = c
    free = free_slots
    clusters = [[c, w] for c, w in weighted.items()
                if all(dist(c, f) > 0 for f in fixed.values())]
    # absorb colours that already match a fixed entry
    while len(clusters) > len(free):
        best = None
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                (a, wa), (b, wb) = clusters[i], clusters[j]
                cost = dist(a, b) * min(wa, wb)
                if best is None or cost < best[0]:
                    best = (cost, i, j)
        _, i, j = best
        (a, wa), (b, wb) = clusters[i], clusters[j]
        w = wa + wb
        m = tuple(round((a[k] * wa + b[k] * wb) / w) for k in range(3))
        clusters[j] = [m, w]
        del clusters[i]
    pal = [(0, 0, 0)] * 16
    for i, c in fixed.items():
        pal[i] = c
    clusters.sort(key=lambda cw: sum(cw[0]))
    for slot, (c, _) in zip(free, clusters):
        pal[slot] = c
    return pal

def nearest(pal, c, allowed=range(1, 16)):
    return min(allowed, key=lambda i: dist(pal[i], c))

def convert_tile(pal, px):
    """Return (patterns[4][8], colors[4][8]) quadrant order TL, TR, BL, BR."""
    pats, cols = [], []
    for qy, qx in ((0, 0), (0, 8), (8, 0), (8, 8)):
        pq, cq = [], []
        for y in range(8):
            seg = [px[qy + y][qx + x] or (0, 0, 0) for x in range(8)]
            best = None
            for fg in range(1, 16):
                for bg in range(fg, 16):
                    err = sum(min(dist(pal[fg], c), dist(pal[bg], c)) for c in seg)
                    if best is None or err < best[0]:
                        best = (err, fg, bg)
            _, fg, bg = best
            bits = 0
            for x, c in enumerate(seg):
                if dist(pal[fg], c) < dist(pal[bg], c):
                    bits |= 0x80 >> x
            if bits == 0:
                fg = bg          # keep colour byte tidy
            pq.append(bits)
            cq.append((fg << 4) | bg)
        pats.append(pq)
        cols.append(cq)
    return pats, cols

def convert_sprite(pal, px):
    """3 layers: [pattern 32 bytes (TL,BL,TR,BR), colours 16 bytes] each."""
    idx = [[None if c is None else nearest(pal, c) for c in row] for row in px]
    layers = [[[0] * 16, [0] * 16] for _ in range(3)]   # [rows bits(16b), color]
    for y in range(16):
        row = idx[y]
        dark = [i for i in row if i is not None and sum(pal[i]) <= 3]
        rest = Counter(i for i in row if i is not None and sum(pal[i]) > 3)
        top = [i for i, _ in rest.most_common(2)]
        line_cols = [1] + top              # layer0 = outline (black)
        for l, c in enumerate(line_cols):
            layers[l][1][y] = c
        for x, i in enumerate(row):
            if i is None:
                continue
            if sum(pal[i]) <= 3:
                l = 0
            else:
                l = min(range(len(line_cols)),
                        key=lambda k: dist(pal[line_cols[k]], pal[i]) if k else 10 ** 6)
            layers[l][0][y] |= 0x8000 >> x
    out = []
    for bits, col in layers:
        pat = ([(b >> 8) & 0xFF for b in bits[:8]] + [(b >> 8) & 0xFF for b in bits[8:]] +
               [b & 0xFF for b in bits[:8]] + [b & 0xFF for b in bits[8:]])
        out.append((pat, col))
    return out

def render_tile(pal, pats, cols):
    img = Image.new('RGB', (16, 16))
    for q, (oy, ox) in enumerate(((0, 0), (0, 8), (8, 0), (8, 8))):
        for y in range(8):
            fg, bg = cols[q][y] >> 4, cols[q][y] & 15
            for x in range(8):
                on = pats[q][y] & (0x80 >> x)
                img.putpixel((ox + x, oy + y), to_rgb(pal[fg if on else bg]))
    return img

def render_sprite(pal, layers, bg):
    img = Image.new('RGB', (16, 16), bg)
    for pat, col in reversed(layers):
        for y in range(16):
            bits = pat[y] << 8 | pat[16 + y]   # left half 0-15, right half 16-31
            for x in range(16):
                if bits & (0x8000 >> x) and col[y]:
                    img.putpixel((x, y), to_rgb(pal[col[y]]))
    return img

def c_array(name, data, per_line=16, ctype='u8'):
    lines = [f'const {ctype} {name}[{len(data)}] = {{']
    for i in range(0, len(data), per_line):
        lines.append('    ' + ', '.join(f'0x{b:02X}' for b in data[i:i + per_line]) + ',')
    lines.append('};')
    return '\n'.join(lines)

def c_array2(name, rows, per_line=16):
    lines = [f'const u8 {name}[{len(rows)}][{len(rows[0])}] = {{']
    for data in rows:
        lines.append('    {')
        for i in range(0, len(data), per_line):
            lines.append('        ' + ', '.join(f'0x{b:02X}' for b in data[i:i + per_line]) + ',')
        lines.append('    },')
    lines.append('};')
    return '\n'.join(lines)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-o', '--output', default=os.path.join(ROOT, 'src', 'gfx.h'))
    ap.add_argument('--preview')
    args = ap.parse_args()

    ts = Image.open(TILESET).convert('RGBA')
    cs = Image.open(CHARSET).convert('RGBA')

    def tile_pixels(entry):
        rc = entry[1]
        if not rc:
            return [[(0, 0, 0)] * 16 for _ in range(16)]
        img = crop16(ts, *rc)
        if 'grass' in entry[2:]:
            px = pixels(img)
            return [[grass_shade(c) if c else c for c in row] for row in px]
        if 'lime' in entry[2:]:
            img = img.copy()
            for y in range(16):
                for x in range(16):
                    r, g, b, a = img.getpixel((x, y))
                    if r > 60:   # keep the dark outline, recolour the wood
                        img.putpixel((x, y), (r * 3 // 4, min(255, r + 60), b // 3, a))
        return pixels(img)
    tile_px = [tile_pixels(t) for t in TILES]
    chars_px = [[[pixels(crop16(cs, row0 + DIR_ROWS[d], col0 + f)) for f in range(FRAMES)]
                 for d in range(4)] for _, col0, row0 in CHARACTERS]

    weighted = Counter()
    for px in tile_px:
        for row in px:
            weighted.update(c for c in row if c)
    for spr_px in chars_px:
        for frames in spr_px:
            for px in frames:
                for row in px:
                    weighted.update({c: 4 for c in row if c})   # sprites matter more
    GOAL_HILITE = (7, 5, 2)   # ring highlight of the goal button
    CRATE_DARK = (3, 2, 1)    # crate planks: keep the wood readable
    pal = build_palette(weighted, pinned=GRASS + [GOAL_HILITE, CRATE_DARK])

    tiles = [convert_tile(pal, px) for px in tile_px]
    grass_idx = [pal.index(c) for c in GRASS]
    # crate as a 3-layer sprite, drawn while it slides
    box_spr = convert_sprite(pal, tile_px[[t[0] for t in TILES].index('BOX')])
    box_spr_pat = [b for pat, _ in box_spr for b in pat]
    box_spr_col = [b for _, col in box_spr for b in col]
    # lime body colour of the done crate (most common non-black colour)
    from collections import Counter as _C
    lime_px = tile_px[[t[0] for t in TILES].index('BOX_GOAL')]
    col_lime = _C(nearest(pal, c) for row in lime_px for c in row if c and sum(c) > 2).most_common(1)[0][0]
    theme_words = []
    for _, shades in FLOOR_THEMES:
        for r, g, b in shades:
            theme_words.append((g << 8) | (r << 4) | b)
    chars = [[[convert_sprite(pal, px) for px in frames] for frames in spr_px] for spr_px in chars_px]

    pal_bytes = []
    for r, g, b in pal:
        pal_bytes += [(r << 4) | b, g]
    tile_pat = [b for pats, _ in tiles for q in pats for b in q]
    tile_col = [b for _, cols in tiles for q in cols for b in q]
    chr_pat, chr_col = [], []
    for sprites in chars:
        spr_pat, spr_col = [], []
        for frames in sprites:
            for layers in frames:
                for pat, col in layers:
                    spr_pat += pat
                    spr_col += col
        chr_pat.append(spr_pat); chr_col.append(spr_col)
    spr_pat, spr_col = chr_pat[0], chr_col[0]   # sizes for the header

    credit = ['// Tiles: "Sokoban - Free Tileset" by DANI MACCARI',
              '// Player: "16x16 RPG characters" by @route1rodent (CC BY-SA 3.0)']
    hdr = ['// Auto-generated by tools/gfx2msx.py - do not edit'] + credit + [
           '#pragma once', '',
           f'#define GFX_TILE_COUNT   {len(TILES)}',
           '#define GFX_SPR_LAYERS   3',
           f'#define GFX_SPR_FRAMES   {FRAMES}', '',
           '// Palette indices for UI text',
           '#define COL_BLACK        1',
           '#define COL_WHITE        15',
           f'#define COL_YELLOW       {nearest(pal, (7, 6, 1))}',
           f'#define COL_ORANGE       {nearest(pal, (7, 3, 0))}',
           f'#define COL_GRAY         {nearest(pal, (5, 5, 5))}',
           f'#define COL_LIME         {col_lime}   // done-crate body (flashed on clear)', '',
           '// Floor themes: palette slots of the 3 grass shades, rewritten per chapter',
           f'#define PAL_FLOOR0       {grass_idx[0]}',
           f'#define PAL_FLOOR1       {grass_idx[1]}',
           f'#define PAL_FLOOR2       {grass_idx[2]}',
           f'#define FLOOR_THEMES     {len(FLOOR_THEMES)}',
           'extern const u16 g_floor_theme[FLOOR_THEMES][3];   // RGB16 for VDP_SetPaletteEntry', '',
           '// Crate sprite (3 layers) for sliding boxes',
           f'extern const u8 g_box_spr_pat[{len(box_spr_pat)}];',
           f'extern const u8 g_box_spr_col[{len(box_spr_col)}];', '',
           '// MSX2 palette, 16 entries x [0RRR0BBB, 00000GGG]',
           f'extern const u8 g_palette[{len(pal_bytes)}];',
           '// Tile patterns/colours: tile*32 + quadrant(TL,TR,BL,BR)*8 + line',
           f'extern const u8 g_tile_pat[{len(tile_pat)}];',
           f'extern const u8 g_tile_col[{len(tile_col)}];',
           '// Sprite patterns: ((dir*FRAMES + frame)*LAYERS + layer)*32',
           f'#define GFX_CHARS        {len(CHARACTERS)}   // ' + ', '.join(n for n, _, _ in CHARACTERS),
           f'extern const u8 g_spr_pat[GFX_CHARS][{len(spr_pat)}];',
           '// Sprite line colours: ((dir*FRAMES + frame)*LAYERS + layer)*16',
           f'extern const u8 g_spr_col[GFX_CHARS][{len(spr_col)}];', '']
    src = ['// Auto-generated by tools/gfx2msx.py - do not edit'] + credit + [
           '#include "msxgl.h"', '#include "gfx.h"', '',
           c_array('g_palette', pal_bytes), '',
           c_array('g_tile_pat', tile_pat), '',
           c_array('g_tile_col', tile_col), '',
           c_array2('g_spr_pat', chr_pat), '',
           c_array2('g_spr_col', chr_col), '',
           c_array('g_box_spr_pat', box_spr_pat), '',
           c_array('g_box_spr_col', box_spr_col), '',
           'const u16 g_floor_theme[FLOOR_THEMES][3] = {'] + [
           f'    {{ 0x{theme_words[i*3]:03X}, 0x{theme_words[i*3+1]:03X}, 0x{theme_words[i*3+2]:03X} }},  // {FLOOR_THEMES[i][0]}'
           for i in range(len(FLOOR_THEMES))] + ['};', '']
    out_c = os.path.splitext(args.output)[0] + '.c'
    with open(args.output, 'w') as f:
        f.write('\n'.join(hdr))
    with open(out_c, 'w') as f:
        f.write('\n'.join(src))
    print(f'Written {args.output} + {out_c}: palette 32B, tiles {len(tile_pat)}+{len(tile_col)}B, '
          f'sprites {len(spr_pat)}+{len(spr_col)}B', file=sys.stderr)

    if args.preview:
        Z = 6
        W = max(len(TILES), FRAMES * 4) * 18
        prev = Image.new('RGB', (W, 18 * 5 + 12), (40, 40, 40))
        for i, px in enumerate(tile_px):
            src = Image.new('RGB', (16, 16))
            for y in range(16):
                for x in range(16):
                    src.putpixel((x, y), to_rgb(px[y][x] or (0, 0, 0)))
            prev.paste(src, (i * 18, 0))
            prev.paste(render_tile(pal, *tiles[i]), (i * 18, 18))
        for ci, sprites in enumerate(chars):
            for d in range(4):
                for fr in range(FRAMES):
                    prev.paste(render_sprite(pal, sprites[d][fr], to_rgb((2, 4, 1))),
                               ((d * FRAMES + fr) * 18, 40 + ci * 18))
        for i, c in enumerate(pal):
            for y in range(8):
                for x in range(8):
                    prev.putpixel((i * 9 + x, 80 + y), to_rgb(c))
        prev.resize((prev.width * Z, prev.height * Z), Image.NEAREST).save(args.preview)

if __name__ == '__main__':
    main()
