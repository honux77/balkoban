#!/bin/bash
# assets.sh - original assets that are not in git, kept in S3.
#
#   tools/assets.sh push    upload local files to S3
#   tools/assets.sh pull    download them back into the working tree
#   tools/assets.sh list    show what is in S3
#
# Rule: a file at <repo path> is stored at s3://honux/balkoban/<repo path>.
# Only the patterns below are synced; secrets (.env) and anything that can be
# rebuilt (out/, tools/.venv) never are. Objects stay private (no ACL).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${BALKOBAN_S3:-s3://honux/balkoban}"
PATTERNS=(
    "tiles/Sokoban - Free TIleset/*.png"   # DANI MACCARI tileset (no redistribution)
    "story/ill/*.png"                      # illustration originals
    "tmp/imagegen/*"                       # prompts used to generate the illustrations
)
FILTER=(--exclude "*")
for p in "${PATTERNS[@]}"; do FILTER+=(--include "$p"); done

case "$1" in
    push) aws s3 sync "$ROOT" "$DEST" "${FILTER[@]}" ;;
    pull) aws s3 sync "$DEST" "$ROOT" "${FILTER[@]}" ;;
    list) aws s3 ls --recursive "$DEST/" ;;
    *) echo "usage: $0 push|pull|list" >&2; exit 1 ;;
esac
