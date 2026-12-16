# CHECKLIST — 提交前自查（论文转学术 PPT）

运行中每次交付前逐项核对；能自动检查的用 `deck_tools.py audit`。

## 输入与契约
- [ ] 已实际读取 `/input/case.json` 与 `task.md`，确认 `case_id`、`output_contract` 字段、页数/听众/时长/模板约束。
- [ ] 未凭题目标签或文件名假造论文内容。
- [ ] 所有必填 `output_contract` 字段在 `result.json` 顶层出现（缺失项为 null + 说明）。

## 主线与内容
- [ ] 有一句 thesis；页序符合 title→background/question→methods→results→limitations→conclusion 的可讲主线。
- [ ] 每页一个 claim，要点 ≤5 条，无整段搬运。
- [ ] 数字、单位、方法名、结论限定词与论文一致；未按印象取整。
- [ ] 图/表编号与正文引用一致；示意图未冒充实验数据；缺图有说明和 uncertainty。
- [ ] 每页 `source_locators` 具体（图号/表号/章节/页码/原句）且真实存在。

## 模板与版面
- [ ] `inspect` 到模板母版/版式/占位符并被真实继承（非默认白板覆盖）。
- [ ] 占位符缺失有回退记录（`placeholder_substitution`），未改坏母版/页脚/主题色。
- [ ] 字号阶梯生效，正文 ≥ min_body_pt（默认 12pt），无溢出/越界（audit issues 为空或已解释）。
- [ ] 图片等比缩放（aspect distortion ≈ 0），不裁掉坐标轴/图例/图注。
- [ ] 中英文字体搭配已设置或已记录缺失风险。

## 讲解与备注
- [ ] 每页有 notes，且不等于页内文字重复；含过渡/强调/可能提问的证据。
- [ ] 备注写明关键条件（样本量、误差条、基线）。

## 输出与渲染
- [ ] 源 `.pptx` 在 `/app/output`，可被 python-pptx 重新打开、逐页可编辑。
- [ ] 运行了 render：有真实 PDF/PNG 预览则列出；渲染器缺失则 `status: partial` 并说明，绝不如实声称已视觉验证。
- [ ] 有版本/变更记录（`change_records`），改动用 `--keep-previous` 留档旧版。
- [ ] 所有声明路径真实存在；`result.json` 为合法 UTF-8 JSON。

## 诚实性
- [ ] `status` 反映真实完成度（ok / partial）。
- [ ] `uncertainty` 列出缺图、字体替换、渲染缺失、原文歧义等。
- [ ] 不编造官方分数、不写“已验证”却没有证据。
