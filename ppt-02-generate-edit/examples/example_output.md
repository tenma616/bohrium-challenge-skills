# example_output.md — 示意输出（示例，非官方结果）

> **示例说明**：以下内容全部为合成示例，用于展示 `result.json` / `change_log` / 逐页 diff 的写法，**不是**任何官方固定案例的运行结果或评分。

## 1. 编辑记录（`change_log` 示例片段）

```json
[
  {"version": "v2", "slide": 2, "instruction": "压缩第 2 页为导师可看的要点", "op": "set_bullets",
   "old": ["Existing methods suffer from high false-positive rates on long windows, which is a serious problem in real deployments.",
           "There is no lightweight baseline suitable for constrained environments."],
   "new": ["Long-window drift detectors over-flag", "No lightweight baseline exists"],
   "source_locators": ["Section 1, p.1"], "result": "applied"},
  {"version": "v2", "slide": 3, "instruction": "插入论文 Fig.2 并改英文标题", "op": "insert_image + set_title",
   "old": null, "new": "Fig. 2 — synthetic drift curve; title 'Drift Curve'",
   "source_locators": ["Fig. 2", "Section 3.2, p.4"], "result": "applied"}
]
```

## 2. 逐页 diff（`diff` 示例片段）

```json
{"changed": 3, "unchanged": 3,
 "slides": [
   {"slide": 1, "changed": false, "detail": ["title unchanged"]},
   {"slide": 2, "changed": true, "detail": ["text: set_bullets"]},
   {"slide": 3, "changed": true, "detail": ["image added; title changed"]},
   {"slide": 4, "changed": true, "detail": ["text: set_bullets"]},
   {"slide": 5, "changed": false, "detail": ["unchanged"]},
   {"slide": 6, "changed": false, "detail": ["unchanged"]}
 ]}
```

## 3. `result.json` 示例（示例数据）

```json
{
  "case_id": "EXAMPLE-generate-edit-001",
  "deck_path": "/app/output/deck_v2.pptx",
  "evidence_mapping": [
    {"slide": 2, "claim": "长窗口漂移检测误报率高且缺乏轻量基线", "source_locators": ["Section 1, p.1"]},
    {"slide": 3, "claim": "漂移在 48 小时窗口内单调累积", "source_locators": ["Fig. 2", "Section 3.2, p.4"]}
  ],
  "change_log": [
    {"version": "v2", "slide": 2, "op": "set_bullets", "result": "applied", "reason": "instruction 1"},
    {"version": "v2", "slide": 3, "op": "insert_image+set_title", "result": "applied", "reason": "instruction 2"}
  ],
  "status": "partial",
  "verification": {
    "build": {"status": "ok", "slide_count": 6},
    "audit": {"issues": []},
    "diff": {"changed": 3, "unchanged": 3},
    "render": {"status": "partial", "reason": "renderer_unavailable (soffice/pdftoppm missing)"}
  },
  "sources": ["/input/case.json", "/input/paper.pdf", "/input/start.pptx", "/input/template.pptx", "/input/edit_instructions.md"],
  "uncertainty": [
    "示例数据，非真实论文；真实运行时数值/单位必须回查源论文。",
    "本机无渲染器，未做视觉验证。"
  ],
  "change_records": [
    {"version": "v1", "note": "起始稿 start.pptx（6 页）"},
    {"version": "v2", "note": "压缩 2/4 页、3 页插图并改标题；保留 deck_v2_previous.pptx（v1）"}
  ]
}
```

## 4. 调用方式

```bash
python scripts/extract_sources.py --case /input/case.json --input-dir /input --out sources.json
python scripts/deck_tools.py inspect --deck /input/start.pptx --out inspect_start.json
python scripts/edit_deck.py --in /input/start.pptx --out deck_v2.pptx --keep-previous --edits edits.json --report edit_report.json
python scripts/deck_tools.py diff --old /input/start.pptx --new deck_v2.pptx --out diff.json
python scripts/deck_tools.py audit --deck deck_v2.pptx --slides slides.json --out audit.json
python scripts/deck_tools.py render --deck deck_v2.pptx --out-dir render --dpi 110 --out render_report.json
python scripts/result_builder.py --case /input/case.json --out result.json --data result_data.json --status partial
```
