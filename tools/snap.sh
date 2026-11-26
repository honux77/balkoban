#!/bin/bash
# snap.sh - boot the ROM in openMSX (C-BIOS MSX2), optionally type keys, save a screenshot.
# Usage: [SNAP_AFTER=sec] tools/snap.sh out.png [seconds] [keys...]
#   keys: openMSX keymatrix names via 'type' are unreliable for arrows, so use
#         RIGHT LEFT UP DOWN SPACE ESC (each pressed for 4 frames).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$1"; SECS="${2:-6}"; shift 2 || true
OPENMSX=/Applications/openMSX.app/Contents/MacOS/openmsx
TCL="$(mktemp -t balkoban_snap).tcl"
{
  t=$SECS
  for k in "$@"; do
    case $k in
      RIGHT) r=8; b=7;; LEFT) r=8; b=4;; UP) r=8; b=5;; DOWN) r=8; b=6;;
      SPACE) r=8; b=0;; ESC) r=7; b=2;; *) echo "unknown key $k" >&2; exit 1;;
    esac
    echo "after time $t { keymatrixdown $r [expr {1<<$b}] }"
    t=$(echo "$t + 0.08" | bc)
    echo "after time $t { keymatrixup $r [expr {1<<$b}] }"
    t=$(echo "$t + 0.12" | bc)
  done
  t=$(echo "$t + ${SNAP_AFTER:-1.5}" | bc)
  echo "after time $t { screenshot -raw $OUT; exit }"
} > "$TCL"
"$OPENMSX" -machine C-BIOS_MSX2 -cart "$ROOT/out/balkoban.rom" -romtype ASCII16 -script "$TCL" >/dev/null 2>&1 &
P=$!
for i in $(seq 1 60); do kill -0 $P 2>/dev/null || break; sleep 1; done
kill $P 2>/dev/null || true
rm -f "$TCL"
[ -f "$OUT" ] && echo "saved $OUT"
