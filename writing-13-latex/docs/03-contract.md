# Output contract

`result.json` top level:

| key | meaning |
|---|---|
| `case_id` | from `case.json`, else `unknown-case` |
| `status` | `ok` (compiled, clean, no high) · `partial` (sources ready, compilation not verified, or high findings left) · `failed` (engine ran, no PDF) |
| `document` | main file, file count, line count |
| `diagnosis` | `summary` and `findings` before the fixes, plus `after_summary` |
| `fixes` | `changes` (each with file, line, kind, `reason`, `before`/`after` ≤200 chars, `reversible: true`, `hunk`), `refused` (each with a reason and `needs_human`), `counts` |
| `template` | class, whether the class file ships with the project, missing required markers |
| `bibliography` | entries, unused entries, duplicate groups with the rule that found them |
| `build` | engine, commands, rounds (exit code, seconds, log errors), pdf bytes/pages, `converged`, `compile_not_verified` |
| `artifacts` | every file written (`report.md`, `self_report.md`, `diff.patch`, `evidence_index.md`, JSON ledgers, SVGs, `src/`) |
| `verification` | `patch_verified` (the unified diff replays onto `src/`), `patch_hunks`, `patch_location`, `problems` |
| `rubric_evidence` | four groups — compiles / correct / usable / reproducible — each exactly `{criterion, claim, artifact, locator, value}`; `locator` is a `file:line:col` that exists in `diagnosis.json` |
| `contract_fields` | contract names that collided with structural keys |
| `uncertainty` | every high finding left, plus the compilation caveat |

Contract field mapping (regex, case-insensitive): `diagnos|error|issue|check` → diagnosis,
`fix|change|patch|repair` → fixes, `build|compile|log` → build, `template|class|format` → template,
`bib|refer` → bibliography, `source|src|code` → `src/`, `report|markdown` → `report.md`,
`status` → status, `uncertain` → uncertainty, `evidence` → evidence_index.md.
Unmatched fields are `null` and named in `uncertainty`.

Every finding has: `kind`, `severity` (`high`/`medium`/`low`), `file`, `line`, `col`, `locator`
(`file:line:col`), `message`, `detail`, `snippet` (≤160 chars of the offending line), `rule`,
`rule_family` (+ label), `suggestion` (the shape of the edit), `fix_status` (`applied` / `fixable` /
`refused` / `manual-review`), and `not_auto_fixable_reason` when it is refused. Some also carry `package`,
`key`, `env`, `opener_line`.
