# METHOD — 学术 PPT 生成与编辑的方法论

本文档说明 `SKILL.md` 工作流背后的方法。适用于：给定研究材料与/或既有学术演示稿、模板、编辑指令，产出可编辑、证据可追溯、版本可回退的学术演示。

## 1. 输入读取与约束
1. 读取 `/input/case.json` 与 `task.md`：`case_id`、`output_contract` 字段、页数上限/固定页数、听众、时长、语言、模板与起始稿路径、编辑指令。
2. 枚举 `/input` 下实际文件并用 `extract_sources.py` 抽取：论文 PDF（PyMuPDF / pdftotext / 纯标准库 `pdflite.py` 回退）、docx/txt/md/csv/tsv/json、图表目录。
3. 抽取失败的输入写入 `uncertainty`，不凭文件名猜内容。

## 2. 起始稿与模板分析
- `deck_tools.py inspect --deck START.pptx`：slide 尺寸、母版、版式、占位符类型与几何、主题色、字体、每页文本、备注、图片及尺寸。
- `deck_tools.py text --deck START.pptx`：建立页索引 → 标题 → 角色 → 对应编辑指令的映射表。
- 编辑任务：逐条解析编辑指令，标注目标页（1-based 当前顺序）、指令类型（压缩/扩写/换受众/换语言/改标题/改备注/插图/增删/移动/改字体）、是否涉及结构位移。

## 3. 生成分支：页级大纲
- 提炼 thesis（≤40 字）与叙事骨架：title → background/question → methods → results → limitations → conclusion。
- 每页写 `claim`（带限定条件的完整句）、`role`、`bullets`（≤5 条短语）、`source_locators`（`Fig. 3b` / `Table 2` / `Section 4.1, p.7` / 原句）、`notes`（过渡/强调/可能提问的补充证据）。
- 按约束（页数、听众、时长）取舍：合并支撑性结果、细节移备注、保留主结论及关键数字。
- 写 `outline.json`：`slide_size`（如指定）、`font_pair`、`layout_map`、`slides[]`（见 SKILL.md 的字段与 `build_deck.py`）。

## 4. 编辑分支：指令 → 编辑清单
- 每条指令翻译成 `edits.json` 的 operations，附 `reason`（引用指令原文）。
- 编辑语义：
  - **压缩**：保留 claim 与关键数字，合并重复要点；不删支撑主张的数字。
  - **扩写**：补充源中真实存在的细节并给 locator，不注水。
  - **换受众**：调整深度与措辞（导师/评审/同行），术语与符号不变。
  - **换语言**：忠实翻译，保留数字、单位、图/表号、专名、模型/数据集名；保持原句的确定性强度（”may“≠”proves“）。
  - **插图**：只用源图/源表数据；等比缩放；图注含编号与条件；不生成假曲线。
  - **增删/移动**：记录位置映射；未受影响的页面内容保持不变。
- 无法忠实执行的指令：做保守且准确的部分，记录到 `change_log` 与 `uncertainty`，不编造。

## 5. 编辑操作（`edit_deck.py`）
`{"version": "...", "change_log": "...", "operations": [...]}`，支持：
| op | 关键参数 | 说明 |
|---|---|---|
| `replace_text` | `from`, `to`, `slide?` | 精确子串替换；常用语言/术语修改 |
| `delete_slide` | `slide` | 1-based 当前页号 |
| `duplicate_slide` | `slide` | 复制页并修复部件命名 |
| `reorder` | `order` | 1-based 全排列，如 `[1,3,2,4,5]` |
| `set_title` | `slide`, `title` | 改标题占位符 |
| `set_notes` | `slide`, `notes` | 改讲解备注 |
| `set_bullets` | `slide`, `texts`, `max_pt`, `min_pt` | 重写正文要点（含层级），自动适配字号 |
| `insert_image` | `slide`, `image`, `box`/`rel_box`, `caption` | 等比 contain-fit 插图 |
| `append_slide` | `slide` | 按大纲项 schema 追加新页 |
| `set_font_pair` | `latin`, `east_asian` | 设置中英文字体搭配 |

`--keep-previous` 将上一版保存为 `<out>_previous.pptx`（或报告中的 previous 路径）。每次编辑写出独立新文件，不覆盖旧版；改坏时用 `--in <旧版>` 重新编辑实现回退。

## 6. 验证
- `audit`：字号/字体、越界、溢出估计、空占位符、图片宽高比、引用定位。
- `diff --old prev --new new`：逐页 changed/unchanged；未涉及页面应 unchanged；结构位移在 `change_records` 记录映射。
- `render`：LibreOffice `soffice --headless` → PDF → PNG（pdftoppm / PyMuPDF）；缺失时 `status: partial`。
- 数字核对：每个数字回查源文本/表格，单位保留。
- 字体替换、无渲染器、缺图等写入 `uncertainty` 与 `verification`。

## 7. 结构化结果
`result.json` 顶层：`case_id` + 原 `output_contract` 全部字段（缺失为 null 并说明）+ `status`、`sources`、`uncertainty`、`change_records`、`verification`。路径指向 `/app/output` 下真实文件。
