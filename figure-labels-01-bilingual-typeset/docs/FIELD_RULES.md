# Field Rules — label_plan.json, label_verification_table.json, result.json

Always follow `output_contract` names from the real `/input/case.json`; these are the
Skill's recommended shapes.

## label_plan.json
| Field | Required | Meaning |
|---|---|---|
| `case_id` | yes | copied from case.json |
| `languages` | yes | requested language version codes (e.g. `["en"]`, `["zh"]`, `["en","zh"]`) |
| `versions` | yes | `[{version_id, label, output_file, bilingual}]` — one per requested version |
| `fonts` | recommended | `{family, cjk_family, min_pt, max_pt, default_pt, weight, line_height_ratio, fallback}` from case |
| `figure_size_px` | recommended | `[W, H]` source figure size |
| `labels[].label_id` | yes | unique id from case (keep the case's ids) |
| `labels[].object_id` / `object_desc` | recommended | the object/position the label belongs to |
| `labels[].position` | recommended | `{x,y,w,h}` pixel box; otherwise null + `position_text` |
| `labels[].original_text` | yes (when correcting) | current (possibly wrong) text |
| `labels[].replacement` | per language | `{lang: exact replacement text}`; null/absent means no supplied text |
| `labels[].bilingual` | when table given | `{lang: exact text}` from the bilingual table |
| `labels[].issue` | recommended | typo / missing_symbol / missing_unit / unit_normalization / wrapping / bilingual_crowding / font_size / spacing / other (or case wording) |
| `labels[].needs_confirmation` | when applicable | true if a requested language has no supplied text (do not translate) |
| `labels[].font_size_pt` | optional | chosen size within `[min_pt,max_pt]` |
| `labels[].max_width` | optional | wrap width if narrower than the box |

## label_verification_table.json
| Field | Required | Meaning |
|---|---|---|
| `schema_version` | recommended | `"1.0"` |
| `case_id` | yes | from case |
| `columns` | recommended | header list |
| `rows[]` | yes | one per label × requested language version |
| `rows[].label_id` | yes | same as plan |
| `rows[].language_version` | yes (or `language`) | version code |
| `rows[].original_text` | yes | before |
| `rows[].replacement_text` | yes | supplied exact text |
| `rows[].applied` | yes | true only if actually rendered |
| `rows[].rendered_text` | when applied | text as rendered |
| `rows[].object` / `position` | recommended | mapping to object |
| `rows[].issue` | recommended | issue category |
| `rows[].font`, `font_size_pt`, `wrap_lines` | recommended | typesetting actually used |
| `rows[].verified` | yes | true only after a real check |
| `rows[].verified_by` | yes | `svg-text` / `ocr` / `visual` / `unverified` |
| `rows[].note` | optional | deviations, limitations |
| `summary` | recommended | `{total, applied, verified, needs_confirmation}` |

CSV/Markdown variant: same columns; one row per label × version; UTF-8.

## result.json
Top level: `case_id`, **every** `output_contract` field (exact names; e.g. `updated_images`,
`label_verification_table`, `label_correction_report`, `bilingual_figure`…), and:
| Field | Meaning |
|---|---|
| `status` | `ok` / `partial` / `failed` — honest |
| `status_reason` | one sentence why |
| `requested_languages` | list from case |
| `languages_produced` | list actually produced |
| `sources` | case path+sha256, source figure path(s)+sha256, text source (`case`/`bilingual_table`) |
| `uncertainty` | list of strings: missing language text, font substitution, OCR absent / visual-only, unlocated labels, PIL texture limitations, generative edit side effects |
| `evidence` | paths: `case_map.json`, `label_plan.json`, `layout_report.json`, verification table, `env.json`, prompts |
| `change_record` | per label per version: original, new text, method, issue, box before/after, font, wrap lines |
| `prompts` | path to image-edit prompts when image-edit was used/intended |
| `env` | tool availability probe summary |

Rules:
- If `status == "ok"` then `uncertainty` must still list anything residual (font substitution,
  approximate layout measurement); if material uncertainty exists, prefer `partial`.
- Never put a fake image path: absent outputs are `"not_generated"` and listed in uncertainty.
- `languages_produced` must not contain versions the case did not request.

## Error / status conventions in scripts
- `verify_outputs.py`: prints JSON report, writes `verify_report.json`; `--strict` exits 1 if
  fails exist, else 0. Findings → data, not crashes.
- `layout_check.py`: writes `layout_report.json` with `ok`; always exits 0 unless arguments
  are invalid.
- `label_plan.py`: `validate` findings are data; exit 0.
