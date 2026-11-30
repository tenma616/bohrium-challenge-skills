# Minimal end-to-end call

Demonstrates the interface; the output below is an example, not a result of the platform's fixed
cases.

```bash
#!/usr/bin/env bash
set -euo pipefail
SKILL_DIR="${SKILL_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"

python3 "$SKILL_DIR/scripts/cli.py" prepare --input ./example_input --work ./work --out ./out
python3 "$SKILL_DIR/scripts/cli.py" next    --work ./work            # send this prompt to a model
# ... model answers, saved as ./work/answers/c001.json ...
python3 "$SKILL_DIR/scripts/cli.py" apply   --work ./work --chunk c001 --file ./work/answers/c001.json
python3 "$SKILL_DIR/scripts/cli.py" export  --work ./work --out ./out
echo "artefacts in ./out"
```

Shape of `out/result.json` (abridged; every locator inside `rubric_evidence` resolves in `out/`):

```json
{
  "case_id": "example-case",
  "status": "ok",
  "status_reason": "delivered what it promised: 1 claim(s) with verbatim evidence, …",
  "claims": [{"claim_id": "a0001", "claim": "…", "relation": "decreases",
              "evidence": {"quote": "…", "unit_id": "u0005", "char_start": 0, "char_end": 103,
                           "verbatim": true},
              "provenance": {"locator": {"page": 1, "block_id": "p0001_b006#f4"}}}],
  "qa": {"score": 0.982, "evidence_verbatim_rate": 1.0, "passed": true},
  "nanopublications": {"roundtrip_ok": true, "graphs_per_nanopub": 4},
  "rubric_evidence": [{"criterion": "任务完成度", "claim": "…", "artifact": "result.json",
                       "locator": "result.json:counts", "value": {"claims": 1}}],
  "contract_completeness": {"mode": "fields", "present": 5, "total": 5, "complete": true,
                            "fields": [], "unmapped": []},
  "decisions": [{"decision_id": "bind-a0001", "kind": "evidence_binding", "why": "…",
                 "accepted": true, "evidence": {"unit_id": "u0005", "char_start": 0}}],
  "quality": {"unresolved": [], "requires_attention": false,
              "checks": {"every_claim_has_verbatim_evidence": true}}
}
```
