# CHECKLIST — 提交前自查（学术 PPT 生成与编辑）

运行中每次交付前逐项核对；能自动检查的用 `deck_tools.py audit` 与 `diff`。

## 输入与契约
- [ ] 已实际读取 `/input/case.json`、`task.md` 及全部输入材料（论文、起始稿、模板、图、编辑指令）。
- [ ] 确认 `case_id`、`output_contract` 字段、页数/听众/时长/语言/模板约束。
- [ ] 未凭题目标签或文件名假造内容。
- [ ] 所有必填 `output_contract` 字段在 `result.json` 顶层出现（缺失项为 null + 说明）。

## 生成
- [ ] 有一句 thesis；页序符合 title→background/question→methods→results→limitations→conclusion。
- [ ] 每页一个 claim、≤5 条要点；无整段搬运。
- [ ] 数字、单位、方法名、结论限定词与论文一致；未按印象取整。
- [ ] 图/表编号与正文引用一致；示意图未冒充实验数据；缺图有说明与 uncertainty。
- [ ] 每页 `source_locators` 具体且真实存在。

## 编辑
- [ ] 每条编辑指令都已应用或明确说明无法应用的原因（写进 change_log/uncertainty）。
- [ ] 只改了被指令点名的页；未涉页在 diff 中 unchanged（结构位移有记录）。
- [ ] 压缩保留主张与关键数字；扩写只加源中有据的细节；换语言不丢数字/单位/专名；情态强度不升级。
- [ ] 插图来自源图/源表，等比缩放，图注含编号与条件。
- [ ] 每轮生成新文件，旧版保留（`--keep-previous`），可回退。
- [ ] `change_records` 记录“版本→指令→操作→旧→新→证据定位→结果”。

## 模板与版面
- [ ] 模板/起始稿母版、版式、占位符真实继承，未改坏母版/页脚/主题色。
- [ ] 占位符缺失有回退记录（`placeholder_substitution`）。
- [ ] 字号阶梯生效，正文 ≥ min_body_pt（默认 12pt），无越界/溢出（audit issues 为空或已解释）。
- [ ] 图片等比缩放（aspect distortion ≈ 0），不裁坐标轴/图例/图注。
- [ ] 中英文字体搭配已设置或已记录缺失风险。

## 讲解备注
- [ ] 每页有 notes，且不与页内文字重复；含过渡/强调/可能提问的证据。
- [ ] 备注写明关键条件（样本量、误差条、基线）。

## 输出与渲染
- [ ] 源 `.pptx` 在 `/app/output`，可被 python-pptx 重新打开、逐页可编辑。
- [ ] 运行了 render：有真实 PDF/PNG 预览则列出；渲染器缺失则 `status: partial` 并说明，绝不伪造已视觉验证。
- [ ] 所有声明路径真实存在；`result.json` 为合法 UTF-8 JSON。

## 诚实性
- [ ] `status` 反映真实完成度（ok / partial）。
- [ ] `uncertainty` 列出缺图、字体替换、渲染缺失、原文歧义等。
- [ ] 不编造官方分数、不写“已验证”却没有证据。
