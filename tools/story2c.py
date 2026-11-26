#!/usr/bin/env python3
"""story2c.py - story script + illustrations -> ROM data

Reads story/script.txt (format described at the top of that file) and
writes:
  src/story.h            scene table, glyph widths, illustration constants
  src/balkoban_s4_b1.c   segment 4: glyph bitmaps, scene byte code, palettes
  src/ill/segNN.bin      illustration bytes, one file per 16 KB ROM segment
  src/balkoban_sN_b1.s   segments 5..: .incbin of the matching .bin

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

Illustrations: story/ill/NAME.png, any size; cropped around the centre to
the 256:152 display shape and converted to SCREEN 7 (512x152, 4 bits per
pixel, pixels half as wide as tall) with its own 16-colour palette and
Floyd-Steinberg dithering. Images are stored back to back across segments
(38912 bytes each, a multiple of 256, so no 256-byte chunk crosses a
segment). Missing PNGs become a placeholder card naming the file to draw.
"""
import os, re, sys, glob, argparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'story', 'script.txt')
FONT = os.path.join(ROOT, 'story', 'font', 'Galmuri11.bdf')
ILL_DIR = os.path.join(ROOT, 'story', 'ill')
MUSIC_H = os.path.join(ROOT, 'src', 'music.h')

STORY_SEG = 4
ILL_SEG0 = 5
SEG_SIZE = 16384
ILL_W, ILL_H = 512, 152                      # SCREEN 7 pixels
DISP_W = 256                                 # display width in square pixels
ILL_BYTES = ILL_W * ILL_H // 2               # 38912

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
                        if bits & ((1 << (16 - cur['dw'])) - 1):
                            sys.exit(f'story2c: glyph {cur["ch"]!r} draws past its advance')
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
# Illustrations (SCREEN 7)
#=============================================================================

def placeholder(name, title, glyphs_all):
    """A card telling which PNG to draw, rendered with the same pixel font
    at display size (256x152 square pixels)."""
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (DISP_W, ILL_H))
    d = ImageDraw.Draw(im)
    for y in range(ILL_H):   # night-blue gradient
        d.line([(0, y), (DISP_W, y)], fill=(20, 24 + y // 4, 60 + y // 2))
    d.rectangle([6, 6, DISP_W - 7, ILL_H - 7], outline=(150, 150, 180))
    def text(s, y, scale, col):
        w = sum(glyphs_all[c][0] for c in s) * scale
        x0 = (DISP_W - w) // 2
        for c in s:
            dw, rows = glyphs_all[c]
            for r, bits in enumerate(rows):
                for b in range(16):
                    if bits & (0x8000 >> b):
                        d.rectangle([x0 + b * scale, y + r * scale,
                                     x0 + b * scale + scale - 1, y + r * scale + scale - 1], fill=col)
            x0 += dw * scale
    text(title, 30, 2, (255, 230, 90))
    text('illustration', 78, 1, (200, 200, 220))
    text(f'story/ill/{name}.png', 94, 1, (255, 255, 255))
    text('16:9.5  (2048 x 1216)', 110, 1, (160, 160, 190))
    return im

def fit(im):
    """Centre-crop to the display shape, then scale to 512x152 SCREEN 7 pixels."""
    from PIL import Image
    im = im.convert('RGB')
    ar = DISP_W / ILL_H
    if im.width / im.height > ar:
        w = round(im.height * ar)
        x = (im.width - w) // 2
        im = im.crop((x, 0, x + w, im.height))
    else:
        h = round(im.width / ar)
        y = (im.height - h) // 2
        im = im.crop((0, y, im.width, y + h))
    return im.resize((ILL_W, ILL_H), Image.LANCZOS)

def build_palette(im):
    """{slot: (r,g,b) 0..7} - FIXED slots plus k-means colours for the rest."""
    import numpy as np
    free = [i for i in range(2, 16) if i not in FIXED]
    px = np.array(im, float).reshape(-1, 3)[::3]          # subsample for speed
    fixed = np.array([[v * 255 / 7 for v in c] for c in FIXED.values()])
    # seed with spread-out picks from the most frequent coarse colours
    q = (px // 32).astype(int)
    keys, inv, counts = np.unique(q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2], return_inverse=True, return_counts=True)
    order = np.argsort(-counts)
    centres = []
    for k in order:
        c = px[inv == k].mean(0)
        if all(((c - e) ** 2).sum() > 40 ** 2 for e in list(fixed) + centres):
            centres.append(c)
        if len(centres) == len(free):
            break
    while len(centres) < len(free):
        centres.append(px[np.random.default_rng(len(centres)).integers(len(px))])
    centres = np.array(centres)
    for _ in range(12):   # k-means; the fixed colours also attract pixels
        allc = np.vstack([fixed, centres])
        lab = ((px[:, None, :] - allc[None]) ** 2).sum(2).argmin(1) - len(fixed)
        for k in range(len(centres)):
            m = lab == k
            if m.any():
                centres[k] = px[m].mean(0)
    pal = dict(FIXED)
    for slot, c in zip(free, centres):
        pal[slot] = tuple(int(min(7, max(0, round(v * 7 / 255)))) for v in c)
    return pal

def convert_ill(im):
    """-> (SCREEN 7 bytes, palette 32 bytes, preview image)"""
    from PIL import Image
    pal = build_palette(im)
    slots = list(range(1, 16))
    flat = []
    for s in slots:
        flat += [v * 255 // 7 for v in pal[s]]
    flat += flat[:3] * (256 - len(slots))         # pad with black, never 0
    pimg = Image.new('P', (1, 1))
    pimg.putpalette(flat)
    q = im.quantize(palette=pimg, dither=Image.Dither.FLOYDSTEINBERG)
    import numpy as np
    idx = [slots[i] if i < len(slots) else COL_BG for i in np.asarray(q).reshape(-1).tolist()]
    data = bytearray(ILL_BYTES)
    for i in range(0, len(idx), 2):
        data[i // 2] = (idx[i] << 4) | idx[i + 1]
    palb = bytearray(32)
    for s, (r, g, b) in pal.items():
        palb[s * 2] = (r << 4) | b
        palb[s * 2 + 1] = g
    prev = Image.new('RGB', (ILL_W, ILL_H))
    prev.putdata([tuple(v * 255 // 7 for v in pal[c]) for c in idx])
    return bytes(data), bytes(palb), prev


#=============================================================================
# Output
#=============================================================================

def load_ill_cache(bindir):
    """{name: (data, palette)} from a previous run's src/ill output."""
    try:
        names = [l.strip() for l in open(os.path.join(bindir, 'index.txt'))
                 if l.strip() and not l.startswith('#')]
        pal = open(os.path.join(bindir, 'palettes.bin'), 'rb').read()
        blob = b''.join(open(p, 'rb').read() for p in sorted(glob.glob(os.path.join(bindir, 'seg*.bin'))))
    except OSError:
        return {}
    if len(pal) != 32 * len(names) or len(blob) < ILL_BYTES * len(names):
        return {}
    return {n: (blob[i * ILL_BYTES:(i + 1) * ILL_BYTES], pal[i * 32:(i + 1) * 32])
            for i, n in enumerate(names)}

def preview_from(data, palb):
    from PIL import Image
    pal = {s: (palb[s * 2] >> 4, palb[s * 2 + 1], palb[s * 2] & 7) for s in range(16)}
    idx = []
    for b in data:
        idx += [b >> 4, b & 15]
    im = Image.new('RGB', (ILL_W, ILL_H))
    im.putdata([tuple(v * 255 // 7 for v in pal[c]) for c in idx])
    return im

def c_bytes(name, data, per_line=24):
    out = [f'const u8 {name}[{len(data)}] = {{']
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
    card_text = 'illustration story/ill/.png 16:9.5 (2048 x 1216)' + ''.join(s[1] for s in scenes)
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

    # --- illustrations
    # The PNGs are not in git (see tools/assets.sh). When one is missing, the
    # data converted earlier (src/ill: index.txt + palettes.bin + segNN.bin)
    # is reused, so a checkout without the originals still builds the real art.
    cache = load_ill_cache(os.path.join(args.src, 'ill'))
    ills = []
    for i, name in enumerate(ill_names):
        path = os.path.join(ILL_DIR, name + '.png')
        if os.path.exists(path):
            from PIL import Image
            data, palb, prev = convert_ill(fit(Image.open(path)))
            src = 'png'
        elif name in cache:
            data, palb = cache[name]
            prev = preview_from(data, palb)
            src = 'kept (no png)'
        else:
            title = next(s[1] for s in scenes for it in s[2] if it == ('ill', name))
            data, palb, prev = convert_ill(fit(placeholder(name, title, glyphs_all)))
            src = 'placeholder'
        ills.append((name, src, data, palb, prev))
        print(f'  ill {i:2d} {name:10s} {src}')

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
    pal_all = b''.join(x[3] for x in ills)
    seg4 = len(glyph_bits) + len(all_code) + len(pal_all)
    if seg4 > SEG_SIZE:
        sys.exit(f'story2c: segment {STORY_SEG} overflow ({seg4} bytes)')
    hdr = '// Auto-generated by tools/story2c.py from story/ - do not edit\n'
    with open(os.path.join(args.src, f'balkoban_s{STORY_SEG}_b1.c'), 'w') as f:
        f.write(hdr + f'// ROM segment {STORY_SEG}, mapped at 8000h (bank 1) only while copied to RAM\n'
                '// Glyphs: Galmuri11 by Lee Minseo (SIL Open Font License 1.1)\n'
                '#include "msxgl.h"\n#include "story.h"\n\n')
        f.write(c_bytes('g_glyph_bits', glyph_bits) + '\n\n')
        f.write(c_bytes('g_scene_code', all_code) + '\n\n')
        f.write(c_bytes('g_ill_pal', pal_all) + '\n')

    # --- illustration segments: raw bytes back to back, one .bin + .s per segment
    blob = b''.join(x[2] for x in ills)
    os.makedirs(os.path.join(args.src, 'ill'), exist_ok=True)
    with open(os.path.join(args.src, 'ill', 'index.txt'), 'w') as f:
        f.write('# illustration order in segN.bin / palettes.bin (written by story2c.py)\n')
        f.write(''.join(x[0] + '\n' for x in ills))
    with open(os.path.join(args.src, 'ill', 'palettes.bin'), 'wb') as f:
        f.write(pal_all)
    nseg = (len(blob) + SEG_SIZE - 1) // SEG_SIZE
    last_seg = ILL_SEG0 + nseg - 1
    bindir = os.path.join(args.src, 'ill')
    os.makedirs(bindir, exist_ok=True)
    for p in glob.glob(os.path.join(args.src, 'balkoban_s*_b1.*')) + glob.glob(os.path.join(bindir, 'seg*.bin')):
        m = re.search(r'(?:_s|seg)(\d+)', os.path.basename(p))
        if m and int(m.group(1)) >= ILL_SEG0:
            os.remove(p)
    for k in range(nseg):
        seg = ILL_SEG0 + k
        with open(os.path.join(bindir, f'seg{seg:02d}.bin'), 'wb') as f:
            f.write(blob[k * SEG_SIZE:(k + 1) * SEG_SIZE])
        with open(os.path.join(args.src, f'balkoban_s{seg}_b1.s'), 'w') as f:
            f.write(f'; Auto-generated by tools/story2c.py - do not edit\n'
                    f'; ROM segment {seg}: illustration bytes (SCREEN 7)\n'
                    f'\t.area _SEG{seg}\n\t.incbin "src/ill/seg{seg:02d}.bin"\n')

    # --- header (main ROM)
    widths = [glyphs_all[c][0] for c in chars]
    rom_kb = 16 * (1 << last_seg.bit_length())
    with open(os.path.join(args.src, 'story.h'), 'w') as f:
        f.write(hdr + '#pragma once\n\n')
        f.write(f'#define STORY_SEG        {STORY_SEG}\n')
        f.write(f'#define SCENE_PROLOGUE   0\n#define SCENE_ENDING     {len(SCENE_KEYS) - 1}\n')
        f.write(f'#define SCENE_COUNT      {len(SCENE_KEYS)}\n')
        f.write(f'#define SCENE_MAX_BYTES  {max(len(c) for _, _, c in scene_code)}\n')
        f.write(f'#define GLYPH_COUNT      {len(chars)}\n#define GLYPH_ROWS       {GLYPH_ROWS}\n')
        f.write(f'#define ILL_COUNT        {len(ills)}\n#define ILL_SEG0         {ILL_SEG0}\n')
        f.write(f'#define ILL_LINES        {ILL_H}      // SCREEN 7 lines (512 px, 256 bytes each)\n')
        f.write(f'#define ILL_BYTES        {ILL_BYTES}u   // image i starts at i*ILL_BYTES from segment ILL_SEG0\n')
        f.write(f'#define STORY_COL_BG     {COL_BG}\n#define STORY_COL_NAME   {COL_NAME}\n'
                f'#define STORY_COL_TEXT   {COL_TEXT}\n')
        f.write(f'// ROM image needs {rom_kb} KB (segments 0..{last_seg})\n\n')
        f.write('// In segment STORY_SEG\nextern const u8 g_glyph_bits[];   // GLYPH_ROWS x 2 bytes per glyph\n'
                'extern const u8 g_scene_code[];\nextern const u8 g_ill_pal[];      // 32 bytes per illustration\n')
        f.write('\n#ifdef STORY_TABLES\n')
        f.write('static const u16 g_scene_offset[SCENE_COUNT] = { ' +
                ', '.join(str(o) for o in offsets) + ' };\n')
        f.write('static const u16 g_scene_size[SCENE_COUNT] = { ' +
                ', '.join(str(len(c)) for _, _, c in scene_code) + ' };\n')
        f.write('static const u8 g_glyph_width[GLYPH_COUNT] = {\n')
        for i in range(0, len(widths), 32):
            f.write('    ' + ', '.join(str(w) for w in widths[i:i + 32]) + ',\n')
        f.write('};\n#endif\n')

    print(f'story: {len(scenes)} scenes, {sum(len(c) for _,_,c in scene_code)} bytes of script, '
          f'{len(chars)} glyphs ({len(glyph_bits)} bytes), {len(ills)} illustrations '
          f'({len(blob)} bytes, segments {ILL_SEG0}-{last_seg}), segment {STORY_SEG} {seg4}/{SEG_SIZE}, '
          f'ROM {rom_kb} KB')

    if args.preview:   # at display aspect: each SCREEN 7 pixel 1 wide x 2 tall
        from PIL import Image
        W, H = ILL_W, ILL_H * 2
        sheet = Image.new('RGB', (W * 2 + 8, (H + 8) * ((len(ills) + 1) // 2)))
        for i, x in enumerate(ills):
            sheet.paste(x[4].resize((W, H), Image.NEAREST), ((i % 2) * (W + 8), (i // 2) * (H + 8)))
        sheet.save(args.preview)

if __name__ == '__main__':
    main()
