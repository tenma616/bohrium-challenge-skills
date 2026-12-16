# example_case.md — 示意走查（示例，不是官方测试案例）

> 本文件是**示例**，用于说明输入/输出接口与完整使用流程，所有内容为合成数据，不是任何官方固定案例的答案。

## 示例输入（`examples/example_case.json` 摘要）
- `task.md`：把一篇论文整理成 6 页组会报告，听众为课题组同行，10 分钟，使用给定模板 `template.pptx`。
- 源论文（合成）：《A Lightweight Method for Detecting Sensor Drift》，正文含 Fig.1 框架、Fig.2 漂移曲线、Table 1 对比数据。
- `output_contract`：`presentation_path`、`evidence_mapping`、`status`、`verification`（示例字段，真实案例以 `/input/case.json` 为准）。

## 示例步骤
1. 读 `case.json`：确认 6 页、模板、同行听众、10 分钟。
2. 读论文与模板：提取 thesis “轻量漂移检测在 48 小时窗口内可降低误报”；`inspect` 模板看到 Title Slide / Section Header / Title and Content / Two Content / Picture with Caption / Title Only / Blank。
3. 写大纲 `outline.json`（示例片段）：

```json
{
  "font_pair": {"latin": "Arial", "east_asian": "Noto Sans CJK SC"},
  "layout_map": {"title": "Title Slide", "bullets": "Title and Content", "picture": "Two Content"},
  "slides": [
    {"role": "title", "title": "Sensor Drift Detection", "subtitle": "组会示例 · 10 min", "notes": "开场介绍问题背景。"},
    {"role": "bullets", "title": "研究问题", "bullets": ["现有方法误报率高", "长时窗口缺少轻量方案"], "claim": "需要低成本低误报的漂移检测", "source_locators": ["Section 1, p.1"], "notes": "..."},
    {"role": "picture", "title": "漂移曲线", "image": "fig2.png", "image_rel_box": [0.52, 0.18, 0.44, 0.62], "image_caption": "Fig. 2 合成示意", "claim": "...", "source_locators": ["Fig. 2"], "notes": "..."}
  ]
}
```

4. 构建：`python scripts/build_deck.py --template template.pptx --outline outline.json --out out.pptx --slides-out slides_out.json --report build_report.json`
5. 编辑（可选）：`python scripts/edit_deck.py --in out.pptx --out out_v2.pptx --keep-previous --edits edits.json --report edit_report.json`
6. 检查：`python scripts/deck_tools.py inspect --deck out_v2.pptx --out inspect.json`；`audit --deck out_v2.pptx --slides slides_out.json --out audit.json`
7. 渲染：`python scripts/deck_tools.py render --deck out_v2.pptx --out-dir render --dpi 110 --out render_report.json`
   （无 LibreOffice/poppler 时返回 `status: partial` + 原因；有则生成 render/*.png。）
8. 写 `result.json`：把数据传给 `result_builder.write_result("/input/case.json", "/app/output/result.json", data={...}, status=...)`，补齐 uncertainty/verification。

## 示例输出文件清单
- `/app/output/deck.pptx`（可编辑源文件）
- `/app/output/slides.json`（页级证据映射）
- `/app/output/render/`（真实渲染预览，若可用）
- `/app/output/result.json`（case_id + output_contract 字段 + status/sources/uncertainty/change_records/verification）
- `/app/work/` 下的 outline、reports、versions。

## 示例 result.json 形状
见 `examples/example_output.md` 的代码块（标注为示例）；字段形状以运行时 `/input/case.json` 的 `output_contract` 为准。
