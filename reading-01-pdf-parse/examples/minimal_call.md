# Smallest working invocation

Assumes the task layout: `/input/case.json` + the PDF inside `/input`.

```bash
SKILL_DIR="${SKILL_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"

python3 "$SKILL_DIR/scripts/cli.py" all \
  --input /input \
  --work /app/work \
  --out /app/output

# status is a delivery status; quality says how clean the document itself is
python3 - <<'PY'
import json
d = json.load(open("/app/output/result.json", encoding="utf-8"))
print("status:", d["status"], "| quality.clean:", d["quality"]["clean"])
print("pages:", d["document"]["pages"], "title:", d["document"]["title"])
print("sections:", len(d["answer"]["sections"]),
      "tables:", len(d["tables"]),
      "equations:", len(d["formulas"]))
print("contract:", d["contract_completeness"]["filled"], "/",
      d["contract_completeness"]["total"], "missing:", d["contract_completeness"]["missing_fields"])
for e in d["rubric_evidence"]:
    print("-", e["criterion"], e["artifact"], e["locator"], "=", e["value"])
print("uncertainty:")
for line in d["uncertainty"]:
    print("  -", line)
PY
```

What you should see: `status: ok` (or `partial` when a page is unreadable), four
`rubric_evidence` lines whose `locator`s exist in the outputs, and one
`uncertainty` line per missing contract field. Then read
`/app/output/self_report.md` and `/app/output/document.md` (every paragraph ends
with a `[p<page> <block_id>]` anchor).

If nothing is found in `/input`, the same command still writes
`/app/output/result.json` + `/app/output/report.md` and exits 0; the report lists
the directories it searched. Set `SKILL_STRICT_EXIT=1` to keep the raw exit code 3.
