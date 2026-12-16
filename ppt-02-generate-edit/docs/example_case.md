# example_case.md — 示意走查（示例，不是官方测试案例）

> 本文件是**示例**，用于说明输入/输出接口与完整使用流程，所有内容为合成数据，不是任何官方固定案例的答案。

## 示例输入（`examples/example_case.json` 摘要）
- `task.md`：给定一篇合成论文与一份 6 页起始演示稿，完成两轮指令：
  1) 把第 2、4 页压缩为面向导师的要点；2) 在第 3 页插入论文 Fig.2，并把标题改为英文；保留其余页不变。
- 起始稿：`start.pptx`（合成，6 页）；模板 `template.pptx`；源图 `figures/fig2.png`。
- `output_contract`：`deck_path`、`evidence_mapping`、`change_log`、`verification`（示例字段，真实案例以 `/input/case.json` 为准）。

## 示例步骤
1. 读 `case.json` 与 `task.md`，`extract_sources.py` 抽取论文与素材。
2. `deck_tools.py inspect --deck start.pptx` / `text --deck start.pptx`，建立页映射：1 标题、2 问题（目标）、3 方法（目标插图）、4 结果（目标压缩）、5 局限、6 结论。
3. 写 `edits.json`（示例片段）：

```json
{"version": "v2", "change_log": "compress slides 2,4 for supervisor; insert Fig.2 on slide 3; English title",
 "operations": [
   {"op": "set_bullets", "slide": 2, "texts": [{"text": "Existing detectors over-flag drift", "level": 0}, {"text": "No lightweight baseline for long windows", "level": 0}], "max_pt": 20, "min_pt": 12, "reason": "compress per instruction 1"},
   {"op": "insert_image", "slide": 3, "image": "figures/fig2.png", "rel_box": [0.52, 0.18, 0.44, 0.62], "caption": "Fig. 2 — synthetic drift curve", "reason": "instruction 2"},
   {"op": "set_title", "slide": 3, "title": "Drift Curve"},
   {"op": "set_bullets", "slide": 4, "texts": [{"text": "...", "level": 0}], "max_pt": 20, "min_pt": 12, "reason": "compress per instruction 1"}
 ]}
```

4. `edit_deck.py --in start.pptx --out deck_v2.pptx --keep-previous --edits edits.json --report edit_report.json`
5. `deck_tools.py diff --old start.pptx --new deck_v2.pptx --out diff.json` → changed=3，unchanged=3（页 1/5/6 未变）。
6. `deck_tools.py audit --deck deck_v2.pptx --slides slides.json --out audit.json`。
7. `deck_tools.py render --deck deck_v2.pptx --out-dir render --dpi 110 --out render_report.json`
   （无 LibreOffice/poppler 时 `status: partial` + 原因；有则生成 render/*.png。）
8. `result_builder.py --case /input/case.json --out result.json --data result_data.json --status ok|partial`。

## 示例输出文件清单
- `/app/output/deck_v2.pptx`（最终可编辑稿）与 `deck_v2_previous.pptx`（上一版）
- `/app/output/slides.json`（页级证据映射）
- `/app/output/diff.json`、`audit.json`、`render/`（真实预览若可用）
- `/app/output/result.json`（case_id + output_contract 字段 + status/sources/uncertainty/change_records/verification）
- `/app/work/` 下的 sources、edits、reports、versions。

## 示例 result.json 形状
见 `examples/example_output.md` 的代码块（标注为示例）；字段形状以运行时 `/input/case.json` 的 `output_contract` 为准。
