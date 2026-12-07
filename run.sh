#!/bin/bash
# balkoban - launch the last built ROM in openMSX without building
#   ./run.sh            out/balkoban.rom (falls back to release/balkoban.rom)
#   ./run.sh some.rom   any other ROM file
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OPENMSX=/Applications/openMSX.app/Contents/MacOS/openmsx

ROM="${1:-$SCRIPT_DIR/out/balkoban.rom}"
if [ -z "$1" ] && [ ! -f "$ROM" ]; then
    ROM="$SCRIPT_DIR/release/balkoban.rom"
fi
if [ ! -f "$ROM" ]; then
    echo "ROM not found: $ROM (run ./build.sh first)" >&2
    exit 1
fi

echo "=== Launching openMSX: $ROM ==="
"$OPENMSX" -machine MSX2 -cart "$ROM" -romtype ASCII16 &
