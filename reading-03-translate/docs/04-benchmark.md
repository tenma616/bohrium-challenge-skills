# Measured evidence

Everything below is produced by `python tools/benchmark.py --work <work> --out demo/ab` and
can be reproduced offline on the checked-in demo (`demo/input/paper.md`, 9 units, 22
protected spans). No claim here depends on a model's self-report.

## 1. Guarantee coverage

| Metric | Value |
| --- | --- |
| Units with source anchors | 9 / 9 |
| Protected spans, each present exactly once after restoration | 22 / 22 |
| Units covered by the translation | 9 / 9 |

Meaning: the traceability and protection mechanisms are complete on this document — no
unit lacks an anchor, no protected span was lost or duplicated.

## 2. Verification recall on injected defects

The demo translation is taken as the reference; each defect below is the kind of slip a
plain model translation really makes. The question is whether the pipeline catches it.

| Defect | Detected | Check | Evidence |
| --- | --- | --- | --- |
| `2.3 dB` silently rounded to `2 dB` | yes | number audit | "number '2.3' occurs 1 time(s) in the source but fewer times in the translation" |
| citation `[12]` dropped | yes | number audit | "number '12' occurs 1 time(s) in the source but fewer times" |
| figure reference `(Fig. 1)` dropped | yes | number audit | "number '1' occurs 1 time(s) in the source but fewer times" |
| locked term replaced by a synonym | yes | glossary check | source term present in unit, expected rendering absent |
| placeholder `⟦N1⟧` removed | yes | restore accounting | "protected quantity '100 GHz' is absent from the translation" |

**5 / 5 caught.** A plain translation with no deterministic checks catches **0 / 5** by
construction — it has nothing to compare against.

## 3. Budget feasibility

| Metric | Value |
| --- | --- |
| Units / chunks | 9 / 2 |
| Model requests per pass (one retry allowed) | 4 |
| Inside the 64-request budget | yes |
| Deterministic stage time (protect + accounting) | < 0.01 s |

At the chunk cap (8 units / 900 tokens) a 22-page paper with 207 units needs 26 chunk
requests, still inside the budget, while the deterministic part stays in milliseconds.

## Reproduce

```bash
python3 scripts/cli.py prepare --input demo/input --work tmp/demo3 --target-lang zh
# ... translate chunks (or reuse demo/out), apply them ...
python3 scripts/cli.py check --work tmp/demo3
python3 tools/benchmark.py --work tmp/demo3 --out demo/ab
python3 -m pytest tests -q          # 25 tests, < 1 s, no network
```
