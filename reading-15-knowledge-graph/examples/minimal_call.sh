#!/usr/bin/env bash
# Minimal call: one corpus in, one contract-compliant result out.
#
#   bash examples/minimal_call.sh            # uses ./fixtures
#   bash examples/minimal_call.sh /input /app/work /app/output
set -euo pipefail

INPUT="${1:-fixtures}"
WORK="${2:-tmp/minimal_work}"
OUT="${3:-tmp/minimal_out}"
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# 1. what is in the corpus, and what does the case ask for?
python3 "$SKILL_DIR/scripts/cli.py" probe --input "$INPUT" --work "$WORK" --out "$OUT"

# 2. write the prompts the model would answer
python3 "$SKILL_DIR/scripts/cli.py" prepare --input "$INPUT" --work "$WORK" --out "$OUT"

# 3. (a real run would send prompts/*.md to a model and save the replies here;
#     this example uses the checked-in demo answers so the command is runnable)
echo "answers must exist under $WORK/answers/ent/ and $WORK/answers/rel/"

# 4. build, answer, check, export
python3 "$SKILL_DIR/scripts/cli.py" all --input "$INPUT" --work "$WORK" --out "$OUT"

echo "--- result.json ---"
python3 - "$OUT/result.json" <<'PY'
import json, sys
payload = json.load(open(sys.argv[1], encoding="utf-8"))
print("case_id:", payload["case_id"])
print("status :", payload["status"])
print("nodes  :", payload["stats"]["nodes"], "edges:", payload["stats"]["edges"])
print("qa     :", payload["stats"]["qa_score"])
print("queries:", payload["queries"]["stats"])
PY
