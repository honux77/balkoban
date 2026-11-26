#!/usr/bin/env python3
"""ihx2rom.py - Intel HEX to MSX ROM binary converter

Plain ROM : bytes at address A go to A - start.
--mapper  : 16 KB segment mapper (ASCII16). The linker places extra segments
            at 24-bit addresses SSAAAA (SS = segment, AAAA = bank address), so
            segment 0/1 (main program, 4000h-BFFFh) map to ROM 0..32K and
            segment S >= 2 maps to S * 16K + (AAAA & 3FFFh).
"""
import sys, argparse

SEG = 0x4000

def ihx_to_binary(ihx_path, start, length, mapper):
    rom = bytearray(b'\xff' * length)
    upper = 0
    with open(ihx_path) as f:
        for line in f:
            line = line.strip()
            if not line.startswith(':'):
                continue
            data_len = int(line[1:3], 16)
            addr     = int(line[3:7], 16)
            rec_type = int(line[7:9], 16)
            data = bytes.fromhex(line[9:9 + data_len * 2])
            if rec_type == 0x01:          # EOF
                break
            if rec_type == 0x04:          # extended linear address
                upper = int.from_bytes(data[:2], 'big') << 16
                continue
            if rec_type == 0x02:          # extended segment address
                upper = int.from_bytes(data[:2], 'big') << 4
                continue
            if rec_type != 0x00:
                continue
            full = upper + addr
            seg, low = full >> 16, full & 0xFFFF
            if not mapper or seg == 0:
                offset = low - start
            else:
                offset = seg * SEG + (low & (SEG - 1))
            for i, b in enumerate(data):
                if 0 <= offset + i < length:
                    rom[offset + i] = b
                else:
                    sys.exit(f'ihx2rom: byte at {full + i:06X} outside the ROM image')
    return bytes(rom)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('input')
    ap.add_argument('-o', '--output')
    ap.add_argument('-s', '--start', default='0x4000')
    ap.add_argument('-l', '--length', default='32768', type=int)
    ap.add_argument('--mapper', action='store_true', help='ASCII16 segment layout')
    args = ap.parse_args()

    start = int(args.start, 16) if args.start.startswith('0x') else int(args.start)
    rom = ihx_to_binary(args.input, start, args.length, args.mapper)

    out = args.output or args.input.replace('.ihx', '.rom')
    with open(out, 'wb') as f:
        f.write(rom)
    print(f"Written {out}: {len(rom)} bytes")

if __name__ == '__main__':
    main()
