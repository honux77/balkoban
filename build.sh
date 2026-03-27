#!/bin/bash
# balkoban build script
# Generates levels.h then builds ROM via MSXgl

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MSXGL="$HOME/HobbyProjects/MSXgl"

# Step 1: generate level data
echo "=== Generating level data ==="
python3 "$SCRIPT_DIR/tools/map2c.py" \
    "$SCRIPT_DIR/maps/1 First steps - Beginner.txt" \
    "$SCRIPT_DIR/maps/2 First steps - Advanced.txt" \
    -o "$SCRIPT_DIR/src/levels.h"

# Step 2: compile & link via MSXgl
echo "=== Building ROM ==="
cd "$SCRIPT_DIR"
if type -P node; then
    node "$MSXGL/engine/script/js/build.js" projname=balkoban "$@"
else
    "$MSXGL/tools/build/Node/node" "$MSXGL/engine/script/js/build.js" projname=balkoban "$@"
fi

# Step 3: convert IHX → ROM (MSXhex is Linux-only, use Python instead)
IHX="$SCRIPT_DIR/out/balkoban.ihx"
ROM="$SCRIPT_DIR/out/balkoban.rom"
if [ -f "$IHX" ]; then
    echo "=== Converting IHX → ROM ==="
    python3 "$SCRIPT_DIR/tools/ihx2rom.py" "$IHX" -o "$ROM" -s 0x4000 -l 32768
    echo "ROM: $ROM"
else
    echo "IHX not found, build may have failed"
    exit 1
fi

# Optional: launch openMSX (pass 'run' as argument)
if [ "$1" = "run" ]; then
    echo "=== Launching openMSX ==="
    /Applications/openMSX.app/Contents/MacOS/openmsx -machine MSX2 -cart "$ROM" &
fi
