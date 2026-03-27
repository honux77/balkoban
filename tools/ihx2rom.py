#!/usr/bin/env python3
"""ihx2rom.py - Intel HEX to MSX ROM binary converter"""
import sys, argparse

def ihx_to_binary(ihx_path, start, length):
    rom = bytearray(b'\xff' * length)
    with open(ihx_path) as f:
        for line in f:
            line = line.strip()
            if not line.startswith(':'):
                continue
            data_len = int(line[1:3], 16)
            addr     = int(line[3:7], 16)
            rec_type = int(line[7:9], 16)
            if rec_type == 0x01:  # EOF
                break
            if rec_type != 0x00:
                continue
            data = bytes.fromhex(line[9:9 + data_len * 2])
            offset = addr - start
            for i, b in enumerate(data):
                if 0 <= offset + i < length:
                    rom[offset + i] = b
    return bytes(rom)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('input')
    ap.add_argument('-o', '--output')
    ap.add_argument('-s', '--start', default='0x4000')
    ap.add_argument('-l', '--length', default='32768', type=int)
    args = ap.parse_args()

    start = int(args.start, 16) if args.start.startswith('0x') else int(args.start)
    rom = ihx_to_binary(args.input, start, args.length)

    out = args.output or args.input.replace('.ihx', '.rom')
    with open(out, 'wb') as f:
        f.write(rom)
    print(f"Written {out}: {len(rom)} bytes")

if __name__ == '__main__':
    main()
