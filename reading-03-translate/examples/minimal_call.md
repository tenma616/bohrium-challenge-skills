# Minimal call

The same flow as a shell script (translation steps marked where the model must act).

`ash
#!/usr/bin/env bash
# Minimal end-to-end call. Assumes a translation already exists for every chunk
# (see demo/ for a worked example with real answers).
set -euo pipefail
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

INPUT="${1:-/input}"
WORK="${2:-/app/work}"
OUT="${3:-/app/output}"

python3 "$SKILL_DIR/scripts/cli.py" prepare  --input "$INPUT" --work "$WORK" --target-lang zh
python3 "$SKILL_DIR/scripts/cli.py" next     --work "$WORK" --show-prompt   # chunk c001
python3 "$SKILL_DIR/scripts/cli.py" apply    --work "$WORK" --chunk c001 --file answer-c001.md
python3 "$SKILL_DIR/scripts/cli.py" check    --work "$WORK" --threshold 0.8
python3 "$SKILL_DIR/scripts/cli.py" finalize --work "$WORK" --out "$OUT"
`
