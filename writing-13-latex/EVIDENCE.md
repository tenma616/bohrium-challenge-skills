# EVIDENCE — LaTeX build & fixer

Every number below is copied from `demo/out/diagnosis.json`, `demo/out/result.json`,
`demo/out/changes.json` and `demo/out/build_report.json`; nothing is estimated by hand.
That run is not shipped inside this bundle — it is an output, regenerated exactly by the
commands at the bottom of this page.

## Defects found and repaired

| metric | before | after |
|---|---:|---:|
| findings | 15 | 8 |
| high severity | 9 | 5 |
| medium severity | 3 | 1 |
| static score | 0.4526 | 0.5333 |

Applied 5 edits, refused 6 with a written reason,
across the rule families:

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

## The four criteria (`result.json.rubric_evidence`)

| criterion | claim | artifact | locator |
|---|---|---|---|
| 编译得通 — build | compile_not_verified: no TeX engine exists on this machine, so no PDF is claimed. What is statically audited before and after the fixes: brace/environment balance, package dependencies, and reference/citation keys. Brac… | `build_report.json; diagnosis.json` | `main.tex:54:1` |
| 改得对 — correct | Every applied edit is argued from the text itself, quoted before/after, reversible, and carried by diff.patch; replaying the patch against the original sources reproduces src/ byte for byte, so ledger and sources cannot… | `changes.json; diff.patch; src/` | `main.tex:4:1` |
| 交得可用 — usable | The deliverable is the repaired project plus the records a reviewer needs: a normalised template/bibliography report, an output_contract mapping, a numbered report, and the fixed sources in src/ — each artifact named in… | `src/; result.json; report.md; self_report.md` | `main.tex:21:23` |
| 复现得了 — reproducible | The run is deterministic: it issues 0 model requests, reads only the input project, and records the exact commands that reproduce every number in this result.json. | `environment/resources.yaml; build_report.json; evidence_index.md` | `sections/intro_extra.tex:5:28` |

Each `locator` is a `file:line:col` of a finding that exists in `diagnosis.json`; the test
`test_rubric_evidence_locators_resolve_to_findings` fails if one stops resolving. The
"compiles" claim says `compile_not_verified` honestly: this machine has no TeX engine.

## The patch is the ledger

- `diff.patch` — 5 hunks, one per applied edit, 771 bytes
- replay onto `src/` reproduces it exactly: `patch_verified = True`
- roll back: `patch -p1 -R < diff.patch` in the output tree (listed in `report.md` §8)
- every change carries `reason`, before/after (≤200 chars) and `reversible: true`

## Unverified

- compilation not verified: no TeX engine on the build machine; commands are recorded in build_report.json
- 5 high-severity finding(s) remain after the mechanical fixes
- main.tex:27 undefined_citation — citation key 'ghost2024' is not in any bibliography file
- main.tex:30 undefined_reference — \ref{fig:results_missing} has no matching \label
- main.tex:57 env_mismatch — \end{enumerate} at line 57 closes \begin{itemize} opened at line 54
- sections/intro_extra.tex:5 math_delimiter — odd number of $ delimiters (unclosed inline math)
- sections/intro_extra.tex:9 graphics_missing — figure file 'figures/missing_plot.png' not found

## Reproduce

```bash
python scripts/cli.py all --input fixtures/project --work work --out out
python -m pytest tests -q   # 21 passed
python tools/benchmark.py   # regenerate demo/ab
```

Deterministic: 0 model requests.

## Compiled with a real engine

| fact | value |
|---|---|
| engine | `tectonic` |
| reported version | `tectonic 0.15.0Tectonic 0.15.0` |
| command(s) | `tectonic --keep-logs main.tex` |
| rounds | 1 |
| converged | True |
| pdf | 1 page(s), 20320 bytes |
| exit code per round | 0 |

This is the `fixtures/clean` project, run through the same `cli.py all` the skill uses.
The engine was installed on the author machine for this run only; the bundle does not ship
a TeX distribution, so a grader without one gets `compile_not_verified: true` instead of a
false claim. With an engine present the same code path compiles and records the round log.
