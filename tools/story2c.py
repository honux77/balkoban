#!/usr/bin/env python3
"""story2c.py - story script + illustrations -> ROM data

Reads story/script.txt (format described at the top of that file) and
writes:
  src/story.h            scene table, glyph widths, illustration table
  src/balkoban_s4_b1.c   segment 4: glyph bitmaps, scene byte code, palettes
  src/balkoban_sN_b1.c   segments 5..: illustrations, two per segment

Text: only the characters the script uses are taken from the Galmuri11
pixel font (story/font, SIL OFL 1.1). A glyph is 16 px wide x GLYPH_ROWS
rows, 2 bytes per row, top row = 11 px above the baseline.

Scene byte code (one stream per scene):
  F0 s      play song s (SONG_xxx)
  F1 i      show illustration i
  F2        start a page: speaker name glyphs follow, ended by FE
  FE        end of the name / end of a text line
  FF        end of page (wait for a button)
  FD        end of scene
  00..DF    glyph id
  E0..EF n  glyph id ((b & 0x0F) << 8) | n

Illustrations: story/ill/NAME.png, 256x128 (other sizes are scaled to the
width and cropped). Converted to SCREEN 4 / GRAPHIC3 with its own 16-colour
palette: every 8x1 pixel strip holds 2 colours. Missing PNGs become a
placeholder card naming the file to draw.
"""
import os, re, sys, argparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'story', 'script.txt')
FONT = os.path.join(ROOT, 'story', 'font', 'Galmuri11.bdf')
ILL_DIR = os.path.join(ROOT, 'story', 'ill')
MUSIC_H = os.path.join(ROOT, 'src', 'music.h')

STORY_SEG = 4
ILL_SEG0 = 5
ILL_W, ILL_H = 256, 128
ILL_BYTES = ILL_W * ILL_H // 8 * 2           # patterns + colours = 8 KB

ASCENT = 11          # glyph cell top = 11 px above the baseline
GLYPH_ROWS = 13      # 2 rows below the baseline (',' ';' descend 1-2 px)
LINE_PX = 224        # widest text line (box is 256 px, 12 px margins + prompt)
MAX_LINES = 3

# Story palette slots reserved for the text box (same numbers as the game)
COL_BG, COL_NAME, COL_TEXT = 1, 11, 15
FIXED = {COL_BG: (0, 0, 0), COL_NAME: (7, 6, 1), COL_TEXT: (7, 7, 7)}

SCENE_KEYS = [str(i) for i in range(12)] + ['END']


#=============================================================================
# Font
#=============================================================================

def load_bdf(path, wanted):
    """{char: (dwidth, [row bits as int, MSB = leftmost of 16])}"""
    glyphs = {}
    cur = None
    with open(path, encoding='utf-8', errors='replace') as f:
        lines = iter(f)
        for line in lines:
            if line.startswith('ENCODING '):
                code = int(line.split()[1])
                cur = {'ch': chr(code) if code >= 0 else None}
            elif cur is None:
                continue
            elif line.startswith('DWIDTH '):
                cur['dw'] = int(line.split()[1])
            elif line.startswith('BBX '):
                cur['bbx'] = tuple(int(v) for v in line.split()[1:5])
            elif line.startswith('BITMAP'):
                w, h, xo, yo = cur['bbx']
                rows = [int(next(lines).strip() or '0', 16) for _ in range(h)]
                if cur['ch'] in wanted:
                    nbytes = (w + 7) // 8
                    cell = [0] * GLYPH_ROWS
                    top = ASCENT - (yo + h)          # cell row of the first bitmap row
                    for r, bits in enumerate(rows):
                        y = top + r
                        if bits == 0:
                            continue
                        if not 0 <= y < GLYPH_ROWS:
                            sys.exit(f'story2c: glyph {cur["ch"]!r} does not fit the {GLYPH_ROWS}-row cell')
                        bits <<= (16 - nbytes * 8)   # left-align in 16 bits
                        bits >>= max(xo, 0)
                        if bits >> 16:
                            sys.exit(f'story2c: glyph {cur["ch"]!r} is wider than 16 px')
                        cell[y] = bits
                    glyphs[cur['ch']] = (cur['dw'], cell)
                cur = None
    missing = [c for c in wanted if c not in glyphs]
    if missing:
        sys.exit(f'story2c: font has no glyph for {"".join(missing)!r}')
    return glyphs


#=============================================================================
# Script
#=============================================================================

def song_ids():
    ids = {}
    for line in open(MUSIC_H):
        m = re.match(r'#define SONG_(\w+)\s+(\d+)', line)
        if m and m.group(1) != 'COUNT':
            ids[m.group(1).lower()] = int(m.group(2))
    return ids

def parse_script(path):
    """[(key, title, [items])], item = ('bgm', name) | ('ill', name) | ('page', speaker, [lines])"""
    scenes = []
    page = None
    def flush():
        nonlocal page
        if page and page[2]:
            scenes[-1][2].append(page)
        page = None
    for n, raw in enumerate(open(path, encoding='utf-8'), 1):
        line = raw.rstrip('\n').rstrip()
        where = f'{os.path.basename(path)}:{n}'
        if line.startswith('#'):
            continue
        if line.startswith('=='):
            flush()
            m = re.match(r'==\s+(\S+)\s+(.*)', line)
            if not m or m.group(1) not in SCENE_KEYS:
                sys.exit(f'{where}: bad scene header')
            scenes.append((m.group(1), m.group(2).strip(), []))
            continue
        if not scenes:
            if line.strip():
                sys.exit(f'{where}: text before the first scene')
            continue
        if line.startswith('@'):
            flush()
            cmd, _, arg = line[1:].partition(' ')
            if cmd not in ('bgm', 'ill') or not arg.strip():
                sys.exit(f'{where}: unknown command {line!r}')
            scenes[-1][2].append((cmd, arg.strip()))
            continue
        if not line.strip():
            flush()
            continue
        if page is None:
            page = ['page', '', []]
            if line.endswith(':') and len(line) < 12:
                page[1] = line[:-1].strip()
                continue
        page[2].append(line)
        if len(page[2]) > MAX_LINES:
            sys.exit(f'{where}: more than {MAX_LINES} lines on one page')
    flush()
    keys = [s[0] for s in scenes]
    if sorted(keys, key=SCENE_KEYS.index) != keys or len(set(keys)) != len(keys):
        sys.exit('story2c: scenes must appear once each, in order')
    return scenes


#=============================================================================
# Illustrations
#=============================================================================

def q3(c):
    return tuple(min(7, (v * 7 + 127) // 255) for v in c[:3])

def placeholder(name, title, glyphs_all):
    """A card telling which PNG to draw, rendered with the same pixel font."""
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (ILL_W, ILL_H))
    d = ImageDraw.Draw(im)
    for y in range(ILL_H):   # night-blue gradient
        d.line([(0, y), (ILL_W, y)], fill=(20, 24 + y // 4, 60 + y // 2))
    d.rectangle([6, 6, ILL_W - 7, ILL_H - 7], outline=(150, 150, 180))
    def text(s, y, scale, col):
        w = sum(glyphs_all[c][0] for c in s) * scale
        x0 = (ILL_W - w) // 2
        for c in s:
            dw, rows = glyphs_all[c]
            for r, bits in enumerate(rows):
                for b in range(16):
                    if bits & (0x8000 >> b):
                        d.rectangle([x0 + b * scale, y + r * scale,
                                     x0 + b * scale + scale - 1, y + r * scale + scale - 1], fill=col)
            x0 += dw * scale
    text(title, 26, 2, (255, 230, 90))
    text('illustration', 66, 1, (200, 200, 220))
    text(f'story/ill/{name}.png', 82, 1, (255, 255, 255))
    text('256 x 128', 98, 1, (160, 160, 190))
    return im

def load_ill(path):
    from PIL import Image
    im = Image.open(path).convert('RGB')
    if im.size != (ILL_W, ILL_H):
        h = round(im.height * ILL_W / im.width)
        im = im.resize((ILL_W, h), Image.LANCZOS)
        top = max(0, (h - ILL_H) // 2)
        im = im.crop((0, top, ILL_W, top + ILL_H))
    return im

def build_palette(px):
    """px: (N,3) array of 3-bit colours -> {slot: (r,g,b)} with FIXED slots kept."""
    import numpy as np
    free = [i for i in range(2, 16) if i not in FIXED]
    cols, counts = np.unique(px, axis=0, return_counts=True)
    fixed = np.array(list(FIXED.values()), float)
    # colours already close to a fixed slot need no slot of their own
    dfix = ((cols[:, None, :] - fixed[None]) ** 2).sum(2).min(1)
    keep = dfix > 0
    cols, counts = cols[keep], counts[keep]
    if len(cols) <= len(free):
        centres = cols.astype(float)
    else:   # weighted k-means seeded with the most frequent colours
        order = np.argsort(-counts)
        centres = cols[order[:len(free)]].astype(float)
        for _ in range(20):
            lab = ((cols[:, None, :] - centres[None]) ** 2).sum(2).argmin(1)
            for k in range(len(centres)):
                m = lab == k
                if m.any():
                    centres[k] = (cols[m] * counts[m, None]).sum(0) / counts[m].sum()
    pal = dict(FIXED)
    for slot, c in zip(free, centres):
        pal[slot] = tuple(int(round(v)) for v in c)
    for slot in free:
        pal.setdefault(slot, (0, 0, 0))
    return pal

def convert_ill(im):
    """-> (pattern bytes 4096, colour bytes 4096, palette 32 bytes)"""
    import numpy as np
    a = np.array(im, dtype=np.int32)
    px3 = (a * 7 + 127) // 255
    pal = build_palette(px3.reshape(-1, 3))
    slots = sorted(s for s in pal if s >= 1)
    P = np.array([pal[s] for s in slots], float)
    strips = px3.reshape(ILL_H, 32, 8, 3).astype(float)                 # y, cx, px, rgb
    d = ((strips[..., None, :] - P[None, None, None]) ** 2).sum(-1)      # y, cx, px, slot
    n = len(slots)
    pairs = [(i, j) for i in range(n) for j in range(i, n)]
    best_err = None
    for i, j in pairs:
        err = np.minimum(d[..., i], d[..., j]).sum(-1)
        if best_err is None:
            best_err, best_i, best_j = err, np.full(err.shape, i), np.full(err.shape, j)
        else:
            m = err < best_err
            best_err = np.where(m, err, best_err)
            best_i = np.where(m, i, best_i)
            best_j = np.where(m, j, best_j)
    pat = bytearray(ILL_BYTES // 2)
    col = bytearray(ILL_BYTES // 2)
    for y in range(ILL_H):
        for cx in range(32):
            i, j = best_i[y, cx], best_j[y, cx]
            bits = 0
            for x in range(8):
                if d[y, cx, x, j] < d[y, cx, x, i]:
                    bits |= 0x80 >> x
            fg, bg = slots[j], slots[i]
            if bits == 0:
                fg = bg
            off = ((y >> 3) & 7) * 256 + cx * 8 + (y & 7) + (y >> 6) * 2048
            pat[off] = bits
            col[off] = (fg << 4) | bg
    palb = bytearray(32)
    for s, (r, g, b) in pal.items():
        palb[s * 2] = (r << 4) | b
        palb[s * 2 + 1] = g
    return bytes(pat), bytes(col), bytes(palb)


#=============================================================================
# Output
#=============================================================================

def c_bytes(name, data, per_line=24, static=False):
    out = [f'{"static " if static else ""}const u8 {name}[{len(data)}] = {{']
    for i in range(0, len(data), per_line):
        out.append('    ' + ','.join(f'0x{b:02X}' for b in data[i:i + per_line]) + ',')
    out.append('};')
    return '\n'.join(out)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=os.path.join(ROOT, 'src'))
    ap.add_argument('--preview', help='write a PNG contact sheet of the converted illustrations')
    args = ap.parse_args()

    scenes = parse_script(SCRIPT)
    songs = song_ids()

    # glyph set, most frequent first (so they get 1-byte codes)
    from collections import Counter
    freq = Counter()
    for _, _, items in scenes:
        for it in items:
            if it[0] == 'page':
                freq.update(it[1])
                for l in it[2]:
                    freq.update(l)
    chars = [c for c, _ in freq.most_common()]
    # extra characters for the placeholder cards (not stored in ROM)
    card_text = 'illustration story/ill/.png 256x128' + ''.join(s[1] for s in scenes)
    glyphs_all = load_bdf(FONT, set(chars) | set(card_text) | set('0123456789abcdefghijklmnopqrstuvwxyz_-'))
    gid = {c: i for i, c in enumerate(chars)}

    def enc_text(s):
        out = bytearray()
        for c in s:
            g = gid[c]
            if g < 0xE0:
                out.append(g)
            else:
                out += bytes((0xE0 | (g >> 8), g & 0xFF))
        return out

    def width(s):
        return sum(glyphs_all[c][0] for c in s)

    ill_names = []
    scene_code = []
    for key, title, items in scenes:
        code = bytearray()
        for it in items:
            if it[0] == 'bgm':
                if it[1] not in songs:
                    sys.exit(f'story2c: scene {key}: no song "{it[1]}" in music/')
                code += bytes((0xF0, songs[it[1]]))
            elif it[0] == 'ill':
                if it[1] not in ill_names:
                    ill_names.append(it[1])
                code += bytes((0xF1, ill_names.index(it[1])))
            else:
                _, speaker, lines = it
                code.append(0xF2)
                code += enc_text(speaker)
                code.append(0xFE)
                for l in lines:
                    if width(l) > LINE_PX:
                        sys.exit(f'story2c: scene {key}: line too wide ({width(l)} > {LINE_PX} px): {l}')
                    code += enc_text(l)
                    code.append(0xFE)
                code.append(0xFF)
        code.append(0xFD)
        scene_code.append((key, title, code))

    # --- segment 4: glyphs, scene code, illustration palettes
    glyph_bits = bytearray()
    for c in chars:
        for row in glyphs_all[c][1]:
            glyph_bits += bytes((row >> 8, row & 0xFF))
    all_code = bytearray()
    offsets = []
    for _, _, code in scene_code:
        offsets.append(len(all_code))
        all_code += code

    ills = []
    for i, name in enumerate(ill_names):
        path = os.path.join(ILL_DIR, name + '.png')
        if os.path.exists(path):
            im = load_ill(path)
            src = 'png'
        else:
            title = next(s[1] for s in scenes for it in s[2] if it == ('ill', name))
            im = placeholder(name, title, glyphs_all)
            src = 'placeholder'
        pat, col, palb = convert_ill(im)
        ills.append((name, src, pat, col, palb))
        print(f'  ill {i:2d} {name:10s} {src}')

    pal_all = b''.join(x[4] for x in ills)
    seg4 = len(glyph_bits) + len(all_code) + len(pal_all)
    if seg4 > 16384:
        sys.exit(f'story2c: segment {STORY_SEG} overflow ({seg4} bytes)')
    hdr = '// Auto-generated by tools/story2c.py from story/ - do not edit\n'
    with open(os.path.join(args.src, f'balkoban_s{STORY_SEG}_b1.c'), 'w') as f:
        f.write(hdr + f'// ROM segment {STORY_SEG}, mapped at 8000h (bank 1) only while copied to RAM\n'
                '// Glyphs: Galmuri11 by Lee Minseo (SIL Open Font License 1.1)\n'
                '#include "msxgl.h"\n#include "story.h"\n\n')
        f.write(c_bytes('g_glyph_bits', glyph_bits) + '\n\n')
        f.write(c_bytes('g_scene_code', all_code) + '\n\n')
        f.write(c_bytes('g_ill_pal', pal_all) + '\n')

    # --- illustration segments
    last_seg = ILL_SEG0 + (len(ills) + 1) // 2 - 1
    for s in range(ILL_SEG0, 64):
        p = os.path.join(args.src, f'balkoban_s{s}_b1.c')
        if s > last_seg and os.path.exists(p):
            os.remove(p)
    for k in range(0, len(ills), 2):
        seg = ILL_SEG0 + k // 2
        with open(os.path.join(args.src, f'balkoban_s{seg}_b1.c'), 'w') as f:
            f.write(hdr + f'// ROM segment {seg}: illustrations, patterns then colours (banks 0-1)\n'
                    '#include "msxgl.h"\n#include "story.h"\n\n')
            for i in (k, k + 1):
                if i < len(ills):
                    name, src, pat, col, _ = ills[i]
                    f.write(f'// {name} ({src})\n' + c_bytes(f'g_ill_{i:02d}', pat + col, 32) + '\n\n')

    # --- header (main ROM)
    widths = [glyphs_all[c][0] for c in chars]
    rom_kb = 16 * (1 << (last_seg).bit_length())
    with open(os.path.join(args.src, 'story.h'), 'w') as f:
        f.write(hdr + '#pragma once\n\n')
        f.write(f'#define STORY_SEG        {STORY_SEG}\n')
        f.write(f'#define SCENE_PROLOGUE   0\n#define SCENE_ENDING     {len(SCENE_KEYS) - 1}\n')
        f.write(f'#define SCENE_COUNT      {len(SCENE_KEYS)}\n')
        f.write(f'#define SCENE_MAX_BYTES  {max(len(c) for _, _, c in scene_code)}\n')
        f.write(f'#define GLYPH_COUNT      {len(chars)}\n#define GLYPH_ROWS       {GLYPH_ROWS}\n')
        f.write(f'#define ILL_COUNT        {len(ills)}\n#define ILL_SEG0         {ILL_SEG0}\n')
        f.write(f'#define ILL_BYTES        {ILL_BYTES}\n')
        f.write(f'#define STORY_COL_BG     {COL_BG}\n#define STORY_COL_NAME   {COL_NAME}\n'
                f'#define STORY_COL_TEXT   {COL_TEXT}\n')
        f.write(f'// ROM image needs {rom_kb} KB (segments 0..{last_seg})\n\n')
        f.write('// In segment STORY_SEG\nextern const u8 g_glyph_bits[];   // GLYPH_ROWS x 2 bytes per glyph\n'
                'extern const u8 g_scene_code[];\nextern const u8 g_ill_pal[];      // 32 bytes per illustration\n')
        f.write('// In segment ILL_SEG0 + i/2 (8000h or A000h)\n')
        for i in range(len(ills)):
            f.write(f'extern const u8 g_ill_{i:02d}[];\n')
        f.write('\n#ifdef STORY_TABLES\n')
        f.write('static const u16 g_scene_offset[SCENE_COUNT] = { ' +
                ', '.join(str(o) for o in offsets) + ' };\n')
        f.write('static const u16 g_scene_size[SCENE_COUNT] = { ' +
                ', '.join(str(len(c)) for _, _, c in scene_code) + ' };\n')
        f.write('static const u8* const g_ill_data[ILL_COUNT] = { ' +
                ', '.join(f'g_ill_{i:02d}' for i in range(len(ills))) + ' };\n')
        f.write('static const u8 g_glyph_width[GLYPH_COUNT] = {\n')
        for i in range(0, len(widths), 32):
            f.write('    ' + ', '.join(str(w) for w in widths[i:i + 32]) + ',\n')
        f.write('};\n#endif\n')

    print(f'story: {len(scenes)} scenes, {sum(len(c) for _,_,c in scene_code)} bytes of script, '
          f'{len(chars)} glyphs ({len(glyph_bits)} bytes), {len(ills)} illustrations, '
          f'segment {STORY_SEG} {seg4}/16384, ROM {rom_kb} KB')

    if args.preview:
        from PIL import Image
        sheet = Image.new('RGB', (ILL_W * 2 + 8, (ILL_H + 8) * ((len(ills) + 1) // 2)))
        for i, (_, _, pat, col, palb) in enumerate(ills):
            pal = {s: (palb[s * 2] >> 4, palb[s * 2 + 1], palb[s * 2] & 7) for s in range(16)}
            im = Image.new('RGB', (ILL_W, ILL_H))
            for y in range(ILL_H):
                for cx in range(32):
                    off = ((y >> 3) & 7) * 256 + cx * 8 + (y & 7) + (y >> 6) * 2048
                    for x in range(8):
                        c = col[off] >> 4 if pat[off] & (0x80 >> x) else col[off] & 15
                        im.putpixel((cx * 8 + x, y), tuple(v * 255 // 7 for v in pal[c]))
            sheet.paste(im, ((i % 2) * (ILL_W + 8), (i // 2) * (ILL_H + 8)))
        sheet.save(args.preview)

if __name__ == '__main__':
    main()
