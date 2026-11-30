# Self report — demo-latex-broken-project

Status `ok`. Every number below is copied from `diagnosis.json`, `changes.json` or `build_report.json` in the same output directory.

## 1. Defects found

15 findings across 8 rule families (high 9, medium 3, low 3).

| rule family | findings |
|---|---:|
| citations: \cite keys versus the .bib records | 3 |
| packages: declaration, load order, conflicts | 3 |
| structure: environment / brace / math delimiter balance | 3 |
| cross references: labels and \ref targets | 2 |
| floats: placement specifiers | 1 |
| graphics: figure file presence and path | 1 |
| style: deprecated TeX-2 switches | 1 |
| tables: column specification versus row cells | 1 |

## 2. What the tool fixed, and what it left to a human

| | kinds | count |
|---|---|---:|
| applied mechanically | close_brace, deprecate_switch, insert_packages, move_cleveref, rename_label | 5 |
| refused / needs a human | env_mismatch, graphics_missing, math_delimiter, table_columns, undefined_citation, undefined_reference | 6 |

Each applied edit carries `reason`, `before`/`after` (≤200 chars), `reversible: true` and one hunk of `diff.patch`. Each refusal names the reason the text alone cannot decide the edit.

## 3. Re-measured after the fixes

| | before | after |
|---|---:|---:|
| findings | 15 | 8 |
| high severity | 9 | 5 |
| medium severity | 3 | 1 |
| static score | 0.4526 | 0.5333 |
| diff replay matches src/ | — | True |

## 4. The four criteria, self-assessed

| criterion | self-assessment | evidence |
|---|---|---|
| 编译得通 build | **not verified** — no TeX engine on this machine; static audit only | `build_report.json`, `rubric_evidence[0]` |
| 改得对 correct | verified — 5 edits quoted and patch-replayed | `changes.json`, `diff.patch` |
| 交得可用 usable | verified — contract mapping + report + src/ | `result.json` |
| 复现得了 reproducible | verified — 0 model requests, fixed commands | `environment/resources.yaml` |

## 5. Unverified (未验证)

- compilation: no xelatex/lualatex/latexmk/tectonic on the build machine (compile_not_verified=true); run the recorded commands where TeX exists.
- PDF output: not produced, so page count, fonts and pagination are unobserved.
- main.tex:27:45 undefined_citation — left to a human.
- main.tex:30:12 undefined_reference — left to a human.
- main.tex:57:1 env_mismatch — left to a human.
- sections/intro_extra.tex:5:28 math_delimiter — left to a human.
- sections/intro_extra.tex:9:1 graphics_missing — left to a human.

## 6. Reproduce

```
python scripts/cli.py all --input fixtures/project --work work --out out
python -m pytest tests -q
```

Runtime 0.06s · 0 model requests · patch 771 bytes / 5 hunks.
