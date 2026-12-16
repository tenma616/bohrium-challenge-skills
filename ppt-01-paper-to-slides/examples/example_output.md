# example_output.md — 示意输出（示例，非官方结果）

> **示例说明**：以下内容全部为合成示例，用于展示 `result.json` 的形状与页级证据映射的写法，**不是**任何官方固定案例的运行结果或评分。

## 1. 页级证据映射（`slides.json` 示例片段）

```json
{
  "slides": [
    {
      "slide": 1,
      "role": "title",
      "title": "Sensor Drift Detection",
      "claim": "本文提出一种轻量传感器漂移检测方法",
      "layout": "Title Slide",
      "bullets": [],
      "image": null,
      "notes": "开场：问题、方法一句话、汇报路线。",
      "source_locators": ["Title, p.1"]
    },
    {
      "slide": 3,
      "role": "picture",
      "title": "漂移曲线",
      "claim": "漂移在 48 小时窗口内呈单调累积",
      "layout": "Two Content",
      "image": "figures/fig2.png",
      "bullets": ["误差条为 5 次重复的 95% CI"],
      "notes": "过渡到方法；若被问基线，见 Table 1。",
      "source_locators": ["Fig. 2", "Section 3.2, p.4"]
    }
  ]
}
```

## 2. `result.json` 示例（示例数据）

```json
{
  "case_id": "EXAMPLE-paper2deck-001",
  "presentation_path": "/app/output/deck.pptx",
  "evidence_mapping": [
    {"slide": 1, "claim": "本文提出一种轻量传感器漂移检测方法", "source_locators": ["Title, p.1"]},
    {"slide": 3, "claim": "漂移在 48 小时窗口内呈单调累积", "source_locators": ["Fig. 2", "Section 3.2, p.4"]}
  ],
  "status": "partial",
  "verification": {
    "build": {"status": "ok", "slide_count": 6},
    "audit": {"issues": []},
    "render": {"status": "partial", "reason": "renderer_unavailable (soffice/pdftoppm missing)"},
    "diff": {"changed": 4, "unchanged": 2}
  },
  "sources": ["/input/case.json", "/input/paper.pdf", "/input/template.pptx"],
  "uncertainty": [
    "示例字段，非真实论文；真实运行时数值/单位必须回查源论文。",
    "本机无渲染器，未做视觉验证。"
  ],
  "change_records": [
    {"version": "v1", "note": "由 outline.json 生成 6 页"},
    {"version": "v2", "note": "替换文本、删除第 4 页、改备注、复制第 5 页并改标题；旧版保留 v1_previous.pptx"}
  ]
}
```

## 3. 调用方式

```bash
python scripts/build_deck.py --template template.pptx --outline outline.json --out deck.pptx --slides-out slides.json --report build_report.json
python scripts/deck_tools.py audit --deck deck.pptx --slides slides.json --out audit.json
python scripts/deck_tools.py render --deck deck.pptx --out-dir render --dpi 110 --out render_report.json
python scripts/result_builder.py --case /input/case.json --out result.json --data data.json --status partial
```
