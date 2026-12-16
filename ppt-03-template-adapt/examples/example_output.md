# example_output.md — 示意输出（示例，非官方结果）

> **示例说明**：以下内容全部为合成示例，用于展示 `result.json` / `layout_report` / 版式映射的写法，**不是**任何官方固定案例的运行结果或评分。

## 1. 版式映射与替代（`layout_report` 示例片段）

```json
{
  "slide_size": [13.333, 7.5],
  "template_inherited": {"masters": 1, "layouts_used": ["Title Slide", "Title and Content", "Two Content", "Title Only"], "theme_colors_inherited": true},
  "font_pair": {"latin": "Arial", "east_asian": "Noto Sans CJK SC"},
  "font_ladder": {"body": [20, 18, 16, 14, 12], "title": [28, 24, 20]},
  "substitutions": [
    {"content_type": "picture", "preferred": "Picture with Caption", "used": "Two Content", "reason": "template has no picture placeholder; image placed in right column box with contain-fit"},
    {"content_type": "table", "preferred": "Title and Content", "used": "Title Only", "reason": "table placed below title in layout geometry box"}
  ],
  "consistency": {"title_position": "all slides use template title placeholder", "footer": "inherit (title slide excludes)", "page_number": "inherit", "margins_in": [0.6, 0.5, 0.6, 0.5]}
}
```

## 2. 页级证据映射（`slides.json` 示例片段）

```json
{
  "slides": [
    {"slide": 1, "role": "title", "title": "Sensor Drift Detection", "claim": "本文提出一种轻量传感器漂移检测方法", "layout": "Title Slide", "notes": "开场...", "source_locators": ["Title, p.1"]},
    {"slide": 3, "role": "picture", "title": "漂移曲线", "claim": "漂移在 48 小时窗口内单调累积", "layout": "Two Content", "image": "figures/fig2.png", "notes": "...", "source_locators": ["Fig. 2", "Section 3.2, p.4"]}
  ]
}
```

## 3. `result.json` 示例（示例数据）

```json
{
  "case_id": "EXAMPLE-template-adapt-001",
  "deck_path": "/app/output/deck.pptx",
  "evidence_mapping": [
    {"slide": 1, "claim": "本文提出一种轻量传感器漂移检测方法", "source_locators": ["Title, p.1"]},
    {"slide": 3, "claim": "漂移在 48 小时窗口内单调累积", "source_locators": ["Fig. 2", "Section 3.2, p.4"]}
  ],
  "layout_report": {
    "template_inherited": {"masters": 1, "layouts_used": ["Title Slide", "Title and Content", "Two Content", "Title Only"], "theme_colors_inherited": true},
    "substitutions": [{"content_type": "picture", "preferred": "Picture with Caption", "used": "Two Content", "reason": "no picture placeholder in template"}]
  },
  "status": "partial",
  "verification": {
    "build": {"status": "ok", "slide_count": 6},
    "inspect_out": {"layouts_from_template": true, "theme_colors_inherited": true},
    "audit": {"issues": []},
    "render": {"status": "partial", "reason": "renderer_unavailable (soffice/pdftoppm missing)"}
  },
  "sources": ["/input/case.json", "/input/paper.pdf", "/input/template.pptx", "/input/format_spec.json"],
  "uncertainty": [
    "示例数据，非真实论文；真实运行时数值/单位必须回查源论文。",
    "本机无渲染器，未做视觉验证；字体替换风险未在真实环境验证。"
  ],
  "change_records": [
    {"version": "v1", "from": "template", "to": "deck.pptx", "action": "template inheritance + outline build (6 slides)", "result": "applied"}
  ]
}
```

## 4. 调用方式

```bash
python scripts/extract_sources.py --case /input/case.json --input-dir /input --out sources.json
python scripts/deck_tools.py inspect --deck /input/template.pptx --out inspect_template.json
python scripts/build_deck.py --template /input/template.pptx --outline outline.json --out deck.pptx --slides-out slides.json --report build_report.json
python scripts/deck_tools.py inspect --deck deck.pptx --out inspect_out.json
python scripts/deck_tools.py audit --deck deck.pptx --slides slides.json --out audit.json
python scripts/deck_tools.py render --deck deck.pptx --out-dir render --dpi 110 --out render_report.json
python scripts/result_builder.py --case /input/case.json --out result.json --data result_data.json --status partial
```
