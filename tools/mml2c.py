#!/usr/bin/env python3
"""
mml2c.py - compile music/*.mml into src/music.h + src/music.c for the PSG driver

  python3 tools/mml2c.py music/*.mml -o src/music.h

Writes src/music.h, src/music.c (tables) and src/balkoban_s3_b1.c (all song
byte code, ROM segment 3). sound.c copies the song being started into RAM.

File format (one song per file, file name = song id, e.g. title.mml -> SONG_TITLE):
    #title PUZZLE 1     name shown in the music test (uppercase, <= 20 chars)
    #order 3            position in the song list / SONG_ id order
    #tempo 150          quarter notes per minute
    #loop  yes|no       loop forever (BGM) or play once (jingle)
    A  ...              channel A part (drums + harmony; yields to sound effects)
    B  ...              channel B part (melody)
    C  ...              channel C part (bass)
Lines for the same channel are concatenated. ';' starts a comment.

MML subset (close to MSX-BASIC PLAY):
    c d e f g a b   note, optional + # (sharp) or - (flat), optional length, dots
    r               rest            x  hi-hat    y  snare    k  kick   (any channel)
    o4  < >         octave set / down / up (o1..o8)
    l8              default length (1=whole, 4=quarter, 6=quarter triplet, 12, 16...)
    v12             volume 0-15
    @0..@3          envelope: 0 flat, 1 pluck (fast decay), 2 soft decay, 3 accent
    q6              gate 1-8: note sounds q/8 of its length (8 = legato)
    [ ... ]3        repeat block 3 times (nestable)
    L               loop point (where a looping song restarts; default = start)
Timing is tracked in exact frames (60 Hz) with rounding carried, so channels
never drift apart.

Byte code per channel:
    0x00-0x5F note (0 = C1) + length      0x60 rest + length
    0x61 hat + len  0x62 snare + len  0x63 kick + len
    0x70|v volume   0x80|i envelope   0xFD loop point   0xFE jump to loop   0xFF end
"""
import os, re, sys, argparse

NOTE_BASE = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}
PSG_CLOCK = 3579545 / 2   # MSX PSG clock 1.7897725 MHz
SEG = 3                   # ROM segment for the song data

def period_table():
    out = []
    for n in range(96):                      # C1 .. B8
        f = 440.0 * 2 ** ((n + 12 - 57) / 12)   # n=0 -> C1 (32.7 Hz)
        out.append(max(1, min(4095, round(PSG_CLOCK / (16 * f)))))
    return out

class Channel:
    def __init__(self, tempo):
        self.fpq = 3600.0 / tempo           # frames per quarter note
        self.oct, self.len, self.gate = 4, 4, 8
        self.time = 0.0                     # exact time in frames
        self.emitted = 0                    # integer frames emitted so far
        self.out = []
        self.loop_set = False

    def frames(self, length, dots):
        q = self.fpq * 4 / length
        total, add = q, q
        for _ in range(dots):
            add /= 2
            total += add
        self.time += total
        n = round(self.time) - self.emitted
        self.emitted += n
        return n

    def emit_len(self, code, n, is_note=False):
        if n <= 0:
            return
        if is_note and self.gate < 8:
            on = max(1, round(n * self.gate / 8))
            self._chunks(code, on)
            self._chunks(0x60, n - on)
        else:
            self._chunks(code, n)

    def _chunks(self, code, n):
        first = True
        while n > 0:
            k = min(n, 255)
            self.out += [code if first else 0x60, k]   # long notes: note then rests
            first = False
            n -= k

def tokenize(text):
    text = re.sub(r';[^\n]*', '', text)
    return re.findall(r'[a-gA-G][+#-]?\d*\.*|[rxykRXYK]\d*\.*|[olvqOLVQ@]\d+|[<>LT\[\]]\d*', text)

def expand(tokens):
    """Unroll [ ... ]n repeats."""
    out, stack = [], [[]]
    for t in tokens:
        if t == '[':
            stack.append([])
        elif t.startswith(']'):
            n = int(t[1:] or 2)
            body = stack.pop()
            stack[-1].extend(body * n)
        else:
            stack[-1].append(t)
    assert len(stack) == 1, 'unbalanced [ ]'
    return stack[0]

def compile_channel(text, tempo, name):
    ch = Channel(tempo)
    for t in expand(tokenize(text)):
        c = t[0].lower()
        if t == 'L':
            ch.out.append(0xFD)
            ch.loop_set = True
            continue
        if c in NOTE_BASE or c in 'rxyk':
            m = re.match(r'([a-gA-GrRxXyYkK])([+#-]?)(\d*)(\.*)', t)
            _, acc, ln, dots = m.groups()
            n = ch.frames(int(ln) if ln else ch.len, len(dots))
            if c == 'r':
                ch.emit_len(0x60, n)
            elif c in 'xyk':
                ch.emit_len({'x': 0x61, 'y': 0x62, 'k': 0x63}[c], n)
            else:
                semi = NOTE_BASE[c] + (1 if acc in '+#' and acc else -1 if acc == '-' else 0)
                idx = (ch.oct - 1) * 12 + semi
                assert 0 <= idx < 96, f'{name}: note out of range in {t}'
                ch.emit_len(idx, n, is_note=True)
        elif c == 'o':
            ch.oct = int(t[1:])
        elif t == '<':
            ch.oct -= 1
        elif t == '>':
            ch.oct += 1
        elif c == 'l':
            ch.len = int(t[1:])
        elif c == 'v':
            ch.out.append(0x70 | min(15, int(t[1:])))
        elif c == '@':
            ch.out.append(0x80 | int(t[1:]))
        elif c == 'q':
            ch.gate = max(1, min(8, int(t[1:])))
    return ch

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('inputs', nargs='+')
    ap.add_argument('-o', '--output', default='src/music.h')
    args = ap.parse_args()

    songs = []
    for path in sorted(args.inputs):
        sid = os.path.splitext(os.path.basename(path))[0].upper()
        tempo, loop, parts = 120, True, {'A': '', 'B': '', 'C': ''}
        title, order = sid, 999
        for line in open(path, encoding='utf-8'):
            s = line.strip()
            if s.startswith('#title'):
                title = s.split(None, 1)[1].upper()
                assert len(title) <= 20 and all(32 <= ord(c) < 96 for c in title), title
            elif s.startswith('#order'):
                order = int(s.split()[1])
            elif s.startswith('#tempo'):
                tempo = float(s.split()[1])
            elif s.startswith('#loop'):
                loop = s.split()[1].lower() in ('yes', 'true', '1')
            elif s[:2] in ('A ', 'B ', 'C '):
                parts[s[0]] += ' ' + s[2:]
        chans = {}
        lengths = {}
        for k in 'ABC':
            ch = compile_channel(parts[k], tempo, f'{sid}.{k}')
            data = ch.out
            if not ch.loop_set:
                data = [0xFD] + data
            data.append(0xFE if loop else 0xFF)
            chans[k] = data
            lengths[k] = ch.emitted
        used = [v for k, v in lengths.items() if parts[k].strip()]
        if len(set(used)) > 1:
            print(f'  warning: {sid} channel lengths differ (frames): {lengths}', file=sys.stderr)
        songs.append((order, sid, chans, title))
        print(f'  {sid}: tempo {tempo}, {max(used) if used else 0} frames, '
              f'{sum(len(v) for v in chans.values())} bytes', file=sys.stderr)

    songs.sort()
    songs = [(sid, chans, title) for _, sid, chans, title in songs]
    periods = period_table()

    # one blob per song: channel A, B, C byte code back to back
    blob, offsets, sizes, chan_off = [], [], [], []
    for sid, chans, _ in songs:
        offsets.append(len(blob))
        co, size = [], 0
        for k in 'ABC':
            co.append(size)
            size += len(chans[k])
        for k in 'ABC':
            blob += chans[k]
        sizes.append(size)
        chan_off.append(co)
    max_bytes = max(sizes)
    assert len(blob) <= 16384, f'music needs {len(blob)} bytes, more than one segment'

    hdr = ['// Auto-generated by tools/mml2c.py from music/*.mml - do not edit',
           '#pragma once', '']
    for i, (sid, _, _) in enumerate(songs):
        hdr.append(f'#define SONG_{sid:<10} {i}')
    hdr += [f'#define SONG_COUNT     {len(songs)}', '',
            f'#define MUSIC_SEG       {SEG}      // ROM segment holding the song data',
            f'#define MUSIC_MAX_BYTES {max_bytes}   // biggest song (RAM play buffer)', '',
            'extern const u16 g_note_period[96];',
            'extern const u16 g_song_offset[SONG_COUNT];    // song start in g_music_data',
            'extern const u16 g_song_size[SONG_COUNT];',
            'extern const u16 g_song_chan[SONG_COUNT][3];   // channel A, B, C start in the song',
            'extern const c8* const g_song_name[SONG_COUNT];',
            '// In segment MUSIC_SEG: only valid while that segment is switched in',
            'extern const u8 g_music_data[];', '']
    src = ['// Auto-generated by tools/mml2c.py from music/*.mml - do not edit',
           '#include "msxgl.h"', '#include "music.h"', '',
           'const u16 g_note_period[96] = {']
    for j in range(0, 96, 12):
        src.append('    ' + ', '.join(str(p) for p in periods[j:j + 12]) + ',')
    src += ['};', '',
            'const u16 g_song_offset[SONG_COUNT] = { ' + ', '.join(map(str, offsets)) + ' };',
            'const u16 g_song_size[SONG_COUNT] = { ' + ', '.join(map(str, sizes)) + ' };',
            'const u16 g_song_chan[SONG_COUNT][3] = {']
    for co in chan_off:
        src.append('    { ' + ', '.join(map(str, co)) + ' },')
    src += ['};', '', 'const c8* const g_song_name[SONG_COUNT] = {']
    for _, _, title in songs:
        src.append(f'    "{title}",')
    src += ['};', '']
    seg = ['// Auto-generated by tools/mml2c.py from music/*.mml - do not edit',
           f'// ROM segment {SEG}, mapped at 8000h (bank 1) only while a song is copied to RAM',
           '#include "msxgl.h"', '#include "music.h"', '',
           f'const u8 g_music_data[{len(blob)}] = {{']
    for j in range(0, len(blob), 20):
        seg.append('    ' + ', '.join(f'0x{b:02X}' for b in blob[j:j + 20]) + ',')
    seg += ['};', '']
    out_c = os.path.splitext(args.output)[0] + '.c'
    seg_c = os.path.join(os.path.dirname(args.output), f'balkoban_s{SEG}_b1.c')
    open(args.output, 'w').write('\n'.join(hdr))
    open(out_c, 'w').write('\n'.join(src))
    open(seg_c, 'w').write('\n'.join(seg))
    print(f'Written {args.output} + {out_c} + {seg_c}: {len(songs)} songs, '
          f'{len(blob)} bytes (largest {max_bytes})', file=sys.stderr)

if __name__ == '__main__':
    main()
