# 核对清单（CHECKLIST.md）

## 输入与契约
- [ ] `snapshot.py` 已运行，原始输入 sha256 已写入 `evidence/input_manifest.json`（未覆盖原始文件）
- [ ] 已从 `case.json` 读取 `case_id`、`output_contract`（字段名/路径/格式类型）、表路径与列名
- [ ] 已提取字典、逐指标单位、QC 规则与清洗工单；优先级：工单 > 字典/规则 > schemas > 默认
- [ ] 没有用标签/文件名假设内容；没有先写死指标、单位或期望输出

## 五类处理
- [ ] 缺失/无效 token → `null`（不填补；规则声明不推断缺失/无效值）
- [ ] 越界值保留并打标（`below_qc_min`/`above_qc_max`），未擅自盖帽或删除
- [ ] 重复记录按真实主键（规范化后）识别；保留首条；被删行进 `dropped_rows` 且含原值
- [ ] 数值经 `Decimal` 解析；千分位逗号正确移除；单位换算记录因子与方向
- [ ] 乱码仅在可往返验证时修复；未知/量纲不兼容单位 → `null` + 不确定说明
- [ ] 每个改动都有逐格记录（表/行/列/原值/新值/操作/规则出处）

## 输出
- [ ] 清洗表写到 `/app/output/`（新文件，原始只读）
- [ ] `result.json` 顶层含 `case_id` + `output_contract` 全部字段（不改名、不丢）
- [ ] 含 `status`、`sources`（原始快照 sha256）、`uncertainty`、`evidence_manifest`
- [ ] `quality_report` 从落盘后的表重算并断言与表一致
- [ ] `change_record.json` 与 `rules.json` 已写出
- [ ] 严格 JSON（无 NaN/Infinity）；不写 `result.json` 之外的臆造分数

## 自检
- [ ] `python3 scripts/verify.py --case /input/case.json --result /app/output/result.json --output-dir /app/output`
      输出 `VERDICT: PASS`（有 warning 时在回复中说明）
- [ ] 未产生 `__pycache__`/`.pyc`（环境变量 `PYTHONDONTWRITEBYTECODE=1`，或清理）
- [ ] 回复中简短列出：做了什么、哪些假设/不确定、输出清单；不引用未实际运行的测试/样例

## 常见翻车点
- 把缺失或 `-999` 当数值参与均值/极值计算（错）
- 用"整行去重"代替主键去重（误删合法重复测量或漏删近似重复）
- 对超限值做盖帽/删除而没有工单授权（越权清洗）
- 用 `float()` 做单位换算导致 `2.4999999999` 之类的末尾误差（应 `Decimal`）
- 质量报告手写而与表不一致（必须由表重算）
- 把示例（EXAMPLE）的数字当作正式案例结果汇报（错）
