# example_case.md — 示意走查（示例，不是官方测试案例）

> 本文件是**示例**，用于说明输入/输出接口与完整使用流程，所有内容为合成数据，不是任何官方固定案例的答案。

## 示例输入（`examples/example_case.json` 摘要）
- `task.md`：把合成论文《A Lightweight Method for Detecting Sensor Drift》做成 6 页汇报，**套用给定目标模板**（`template.pptx`，含 Title Slide / Section Header / Title and Content / Two Content / Title Only / Blank），中英文字体 Arial / Noto Sans CJK SC，正文 ≥12pt，保持模板主题色，页脚/页码继承模板。
- `output_contract`：`deck_path`、`evidence_mapping`、`layout_report`、`verification`（示例字段，真实案例以 `/input/case.json` 为准）。

## 示例步骤
1. 读 `case.json` 与 `task.md`；`extract_sources.py` 抽取论文与图件。
2. `deck_tools.py inspect --deck template.pptx --out inspect_template.json` → 记录 1 个母版、6 个版式、各占位符几何、主题色、示例页（build 时移除）。
3. 写 `outline.json`（示例片段）：

```json
{
  "font_pair": {"latin": "Arial", "east_asian": "Noto Sans CJK SC"},
  "layout_map": {"title": "Title Slide", "bullets": "Title and Content", "two_content": "Two Content", "picture": "Two Content", "blank": "Title Only"},
  "slides": [
    {"role": "title", "title": "Sensor Drift Detection", "subtitle": "组会示例 · 10 min", "notes": "开场..."},
    {"role": "bullets", "title": "研究问题", "bullets": ["现有方法误报率高", "长时窗口缺少轻量方案"], "claim": "...", "source_locators": ["Section 1, p.1"], "notes": "..."},
    {"role": "picture", "title": "漂移曲线", "image": "fig2.png", "image_rel_box": [0.52, 0.18, 0.44, 0.62], "image_caption": "Fig. 2 — 合成示意", "claim": "...", "source_locators": ["Fig. 2"], "notes": "..."}
  ]
}
```

4. 构建：`python scripts/build_deck.py --template template.pptx --outline outline.json --out deck.pptx --slides-out slides.json --report build_report.json`
   （模板版式/占位符继承；缺版式记 `layout_substitution`；正文溢出按阶梯降字号至 ≥12pt；图片 contain-fit。）
5. 适配编辑（可选）：`python scripts/edit_deck.py --in deck.pptx --out deck_v2.pptx --keep-previous --edits edits.json --report edit_report.json`
6. 检查：
   - `inspect --deck deck.pptx --out inspect_out.json`（版式来源、主题继承、notes）
   - `audit --deck deck.pptx --slides slides.json --out audit.json`（字号/越界/溢出/空占位符/图片宽高比/引用定位）
7. 渲染：`render --deck deck.pptx --out-dir render --dpi 110 --out render_report.json`（无 LibreOffice/poppler → `status: partial` + 原因；有则生成 render/*.png）
8. 写 `result.json`：`result_builder.py --case /input/case.json --out result.json --data result_data.json --status ok|partial`。

## 示例输出文件清单
- `/app/output/deck.pptx`（模板适配后可编辑稿）与 `deck_v2.pptx`/`deck_v2_previous.pptx`（如编辑）
- `/app/output/slides.json`（页级证据映射）
- `/app/output/inspect_out.json`、`audit.json`、`diff.json`、`render/`（真实预览若可用）
- `/app/output/result.json`（case_id + output_contract 字段 + status/sources/uncertainty/change_records/verification）
- `/app/work/` 下的 sources、inspect_template、layout_plan、build/edit reports。

## 示例 result.json 形状
见 `examples/example_output.md` 的代码块（标注为示例）；字段形状以运行时 `/input/case.json` 的 `output_contract` 为准。
