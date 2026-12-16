# METHOD — 学术 PPT 模板与格式适配的方法论

本文档说明 `SKILL.md` 工作流背后的方法。适用于：给定研究材料与/或源演示稿、**目标模板**、格式规范，产出真实继承模板母版/版式/占位符、整册一致、可编辑、可渲染检查的学术演示。

## 1. 输入读取与约束
1. 读 `/input/case.json` 与 `task.md`：`case_id`、`output_contract` 字段、目标模板路径、源稿/论文路径、格式规范（字体、字号、颜色、边距、页脚/页码规则、图表规则）、听众/时长/页数。
2. 枚举 `/input` 并 `extract_sources.py` 抽取论文/文本/表格；`deck_tools.py inspect/text` 读取模板与源稿。
3. 抽取失败的输入写入 `uncertainty`，不凭文件名猜测。

## 2. 模板解剖（先看再排）
`deck_tools.py inspect --deck TEMPLATE.pptx --out inspect_template.json` 获取：
- slide 尺寸；母版数量与名称；每个版式名；每个版式的占位符类型（title/body/object/subtitle/date/footer/slide number/picture）与几何框（left/top/width/height）；主题色；主题字体；模板自带的示例页。
- 记录“可用版式清单”和每个版式的“可容纳内容类型”。

## 3. 内容类型 → 版式映射
| 内容类型 | 首选版式/占位符 | 缺失时的替代 |
|---|---|---|
| 标题页 | Title Slide（标题+副标题占位符） | 用有 title 占位符的版式 + 文本框副标题 |
| 章节页 | Section Header | Title Only / 带标题的空白版式 |
| 要点页 | Title and Content（title+body） | 带 title 的版式 + body 几何框回退文本框 |
| 双栏 | Two Content（两个 body） | Title and Content 分两栏文本框 |
| 图/表 | picture/object 占位符 或 Two Content | Title Only + 按版心几何放图/表 |
| 纯图/留白 | Blank / Title Only | — |

所有替代记入 `layout_map` / `substitutions` 与 builder 的 `placeholder_substitution` / `layout_substitution` 日志；**不修改母版**来补占位符。

## 4. 版式约束与字号阶梯
- 版心：slide 尺寸减去边距；元素定位在版式占位符几何框或版心内。
- 宽度估算：CJK ≈ 1em，Latin ≈ 0.5em，空格更窄；行高 ≈ 1.2×字号；文本框扣除内边距。
- 字号阶梯：正文 20pt 起，按 18/16/14/12 降级，下限 `min_pt`（默认 12pt）；标题 28→24→20pt。每次降级记 `font_ladder` 日志。
- 降到下限仍溢出：精简要点、合并页、移入 notes；不得接受裁剪或出界。
- 长标题、多图并排（用 `two_content` 或显式 `image_rel_box`）、大表格（缩小列宽/字号≥12pt/拆页）。

## 5. 字体、颜色、主题
- 主题色继承模板（`theme colors`），强调色仅在规范/模板允许时使用。
- 中英文字体搭配：`font_pair = {"latin": ..., "east_asian": ...}`；优先系统常见字体（Arial / Liberation / Noto Sans CJK SC / Source Han Sans）；缺失导致替换时记录 `uncertainty`。
- 不随意改主题/母版字体；若格式规范要求覆盖，按 task 优先级执行并记录决策。

## 6. 图表适配
- `build_deck.py add_image` 按容器 **contain-fit**（等比缩放、居中），不拉伸、不裁坐标轴/图例/图注。
- 图注保留图号与条件；引用编号与正文一致。
- 矢量/位图混排优先无损源；源图不可用则说明缺口，不生成替代曲线。

## 7. 批处理一致性
- 整册应用同一规则：标题位置/字号、边距、页脚/页码（仅模板已定义时保留）、字体层级、项目符号缩进、图注样式。
- `audit` 逐页检查字号、越界、溢出估计、空占位符、图片宽高比、引用定位；`diff` 比对源稿/旧版与新版逐页差异；`inspect_out` 确认版式来源来自模板、主题继承、notes 保留。

## 8. 导出保真
- `render`：LibreOffice `soffice --headless --convert-to pdf` → PNG（pdftoppm / PyMuPDF）；检查字体替换、溢出、图片裁切、notes 保留。
- 无渲染器时返回 `status: partial` + 原因；绝不伪造“已视觉验证”。

## 9. 结构化结果
`result.json` 顶层：`case_id` + 原 `output_contract` 全部字段（缺失为 null + 说明）+ `status/sources/uncertainty/change_records/verification`（可含 `layout_report`、`page_diffs`）。路径指向 `/app/output` 下真实文件。
