# LaTeX build report — demo-latex-broken-project

**Status: `ok`** — Static audit, repair and evidence completed; no TeX engine exists on this machine, so compilation is explicitly not verified (compile_not_verified: true).

## 1. What changed, in numbers

| | before | after |
|---|---:|---:|
| findings (all severities) | 15 | 8 |
| high severity | 9 | 5 |
| mechanically fixed | 0 | 5 |
| left to a human | 0 | 6 |
| TeX engine on this machine | no | no |
| PDF produced | — | no |

## 2. Where the problem is

![include tree](include_tree.svg)

![error map](error_map.svg)

## 3. Fixes applied, and fixes refused

![fix ledger](fix_ledger.svg)

| file:line | change | basis |
|---|---|---|
| `main.tex:4` | move_cleveref → `\usepackage{cleveref} (moved after hyperref)` | cleveref patches hyperref's reference format; loading it first makes \cref print raw labe… |
| `main.tex:7` | insert_packages → `\usepackage{booktabs} \usepackage{float} \usepack…` | The document uses commands provided by booktabs, float, comment, but the packages are not… |
| `sections/methods.tex:3` | deprecate_switch → `\bfseries` | \bf is a TeX-2 switch; the modern class-agnostic spelling is \bfseries. |
| `main.tex:30` | rename_label → `\label{sec:intro:dup}` | Two definitions of the same label means the later one silently wins; renaming the later d… |
| `main.tex:53` | close_brace → `inserted '}' just before \end{document}` | A single net-unclosed brace cannot be closed at the opening line without cutting the argu… |

Refused on purpose (each needs an author decision):

| file:line | kind | why it is not mechanical |
|---|---|---|
| `main.tex:24` | undefined_citation | The bibliography entry must be added with real metadata, not a stub. |
| `main.tex:27` | undefined_reference | The target label does not exist yet; inventing one would hide a real missing figure. |
| `main.tex:54` | env_mismatch | Which side is wrong (the \begin or the \end) cannot be inferred safely. |
| `sections/intro_extra.tex:5` | math_delimiter | A missing $ changes where math begins; only the author can say which side is math. |
| `sections/intro_extra.tex:9` | graphics_missing | The figure file is absent; a placeholder would compile but be wrong. |
| `main.tex:38` | table_columns | The extra '&' may be a real missing column or a typo; decided by the author. |

## 4. Compilation

**No TeX engine was found on this machine**, so no PDF was produced and none is claimed. The sources are statically verified and ready to compile; run, in order:

1. `xelatex -interaction=nonstopmode -file-line-error main.tex`
2. `bibtex main`
3. `xelatex -interaction=nonstopmode -file-line-error main.tex`
4. `xelatex -interaction=nonstopmode -file-line-error main.tex`

![compilation rounds](build_timeline.svg)

## 5. Template compliance

Class `article` · class file in project: False · bibliography declared: True · required markers missing: 0

## 6. Bibliography

4 entries · 3 keys cited · 1 cited but missing · 2 never cited · 1 duplicate group(s)

| keys | reason | keep | drop |
|---|---|---|---|
| `smith2019thermal`, `smith2019dup` | same DOI 10.1007/s10291-019-0871-2 | `smith2019thermal` | `smith2019dup` |

## 7. How to check this yourself

```
python3 scripts/cli.py all --input /input --work /app/work --out /app/output
python -m pytest tests -q          # 规则、修复可逆性、bib 对账与降级路径
python tools/benchmark.py          # 与本 Skill 之外的一次性做法的对照
```

Falsifiers: (a) every applied edit is quoted verbatim in `changes.json`, compare it with `src/`; (b) every refused item names the reason and the location; (c) if a TeX engine exists, `build_report.json` holds the exact commands, exit codes and the log excerpt; (d) the four figures are generated from `diagnosis.json` and `changes.json`, not hand-drawn.

## 8. How to roll this back

`diff.patch` is a plain unified diff against the *input* project: one hunk per applied edit, with the old side in original-file line numbers.

```
cd /app/work/fixed && patch -p1 -R < /app/output/diff.patch   # undo every edit
git apply -R /app/output/diff.patch                                # same, when git is available
diff -ruN /input /app/output/src                                    # inspect what changed
```

If a hunk fails to apply, the matching `changes.json` entry has the exact `before`/`after` excerpts; restore that fragment from `/input` and re-run `diff -ruN` to confirm the tree is back to the original.
