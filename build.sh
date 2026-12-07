#!/bin/bash
# balkoban build script
# Generates levels.h then builds ROM via MSXgl

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MSXGL="${MSXGL:-$HOME/Hobby/MSXgl}"

# 'run' is handled here (openMSX launch), not passed to the MSXgl build tool
RUN=0
ARGS=()
for a in "$@"; do
    if [ "$a" = "run" ]; then RUN=1; else ARGS+=("$a"); fi
done

# Step 1: generate level data
echo "=== Generating level data ==="
python3 "$SCRIPT_DIR/tools/map2c.py" "$SCRIPT_DIR"/maps/*.txt \
    --layout "$SCRIPT_DIR/maps/layout.txt" \
    --unlock-ratio 0.5 \
    -o "$SCRIPT_DIR/src/levels.h"

# Step 1a: auto-solve data (tools/solutions.txt -> ROM segment 2)
echo "=== Generating solution data ==="
python3 "$SCRIPT_DIR/tools/sol2c.py" -o "$SCRIPT_DIR/src/solutions.h"

# Step 1a2: compile music (MML -> src/music.h/.c)
echo "=== Generating music data ==="
python3 "$SCRIPT_DIR/tools/mml2c.py" "$SCRIPT_DIR"/music/*.mml -o "$SCRIPT_DIR/src/music.h"

# Step 1b: convert PNG graphics (needs Pillow in tools/.venv; gfx.h is committed)
VENV_PY="$SCRIPT_DIR/tools/.venv/bin/python3"
TILESET="$SCRIPT_DIR/tiles/Sokoban - Free TIleset/tileset.png"   # not in git: tools/assets.sh pull
if [ -x "$VENV_PY" ] && [ -f "$TILESET" ]; then
    echo "=== Generating graphics data ==="
    "$VENV_PY" "$SCRIPT_DIR/tools/gfx2msx.py" -o "$SCRIPT_DIR/src/gfx.h"
fi

# Step 1c: story script + illustrations (story/ -> src/story.h, segments 4+)
if [ -x "$VENV_PY" ]; then
    echo "=== Generating story data ==="
    "$VENV_PY" "$SCRIPT_DIR/tools/story2c.py"
fi

# Step 2: compile & link via MSXgl
echo "=== Building ROM ==="
cd "$SCRIPT_DIR"
if type -P node; then
    node "$MSXGL/engine/script/js/build.js" projname=balkoban ${ARGS[@]+"${ARGS[@]}"}
else
    "$MSXGL/tools/build/Node/node" "$MSXGL/engine/script/js/build.js" projname=balkoban ${ARGS[@]+"${ARGS[@]}"}
fi

# Step 3: convert IHX → ROM (MSXhex is Linux-only, use Python instead)
IHX="$SCRIPT_DIR/out/balkoban.ihx"
ROM="$SCRIPT_DIR/out/balkoban.rom"
if [ -f "$IHX" ]; then
    echo "=== Converting IHX → ROM ==="
    python3 "$SCRIPT_DIR/tools/ihx2rom.py" "$IHX" -o "$ROM" -s 0x4000 -l 1048576 --mapper
    echo "ROM: $ROM"
else
    echo "IHX not found, build may have failed"
    exit 1
fi

# Optional: launch openMSX (pass 'run' as argument)
if [ "$RUN" = 1 ]; then
    echo "=== Launching openMSX ==="
    /Applications/openMSX.app/Contents/MacOS/openmsx -machine MSX2 -cart "$ROM" -romtype ASCII16 &
fi
