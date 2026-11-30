#!/usr/bin/env bash
# Minimal end-to-end call, assuming the model is driven by the caller.
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IN="${1:-/input}"
WORK="${2:-/app/work}"
OUT="${3:-/app/output}"

python3 "$SKILL_DIR/scripts/cli.py" prepare --input "$IN" --work "$WORK" --out "$OUT"

# For every prompt the CLI prints, send it to the model, save the JSON reply,
# and feed it back with the section/chunk ids the CLI asked for:
python3 "$SKILL_DIR/scripts/cli.py" next --work "$WORK" --out-prompt "$WORK/prompt.md"
#   -> model(prompt.md) -> "$WORK/answer.json"
python3 "$SKILL_DIR/scripts/cli.py" apply --work "$WORK" \
    --section s01 --chunk s01c1 --file "$WORK/answer.json"

# The paper card is one more model call.
python3 "$SKILL_DIR/scripts/cli.py" card --work "$WORK" --file "$WORK/card.json"

# Gate and finish.
python3 "$SKILL_DIR/scripts/cli.py" check    --work "$WORK" || echo "QA below threshold (status will be partial)"
python3 "$SKILL_DIR/scripts/cli.py" finalize --input "$IN" --work "$WORK" --out "$OUT"

echo "wrote $OUT/result.json and $OUT/notes.md"
