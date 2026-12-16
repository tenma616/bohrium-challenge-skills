# 作者侧证据与自检记录（evidence）

> 本文件只记录**作者本机实际运行过**的测试与合成示例结果；不是正式案例成绩，
> 也不替代平台用固定案例与白板 Agent 对比的评估。所有命令可在包根目录复现。

## 1. 运行环境

- Windows + Python 3.12.14（`C:\Users\HMH\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`）。
- 本机有 numpy 2.3.5 / pandas 3.0.1 / PIL 12.3.0；**没有 scipy、matplotlib、statsmodels**。
  因此本次自检实际走的是纯标准库路径（无 scipy 时正态性用内置 D'Agostino-Pearson K²，
  分布函数用内置正则化不完全 Beta/Gamma）。脚本按 Python 3.8+ 标准库编写。

## 2. 实测命令与结果

| 检查 | 命令 | 结果 |
|---|---|---|
| 数值引擎自检 | `python scripts/stats_calc.py selftest` | `selftest: OK (43 checks)` |
| 合成示例全流程 | `python scripts/demo_stats.py --out examples/demo_output` | `demo cases: 30 rows, 3 groups`；`ANOVA F=43.155 p=3.897e-09 eta2=0.762`；`Welch A vs B: t=-3.446 p=0.002923 d=-1.541`；`PASS missing_contract_fields=[]` |
| 契约校验 | `python scripts/verify_result.py --case examples/demo_output/_auto_case.json --result examples/demo_output/result.json --output-dir examples/demo_output --json` | `verdict: PASS_WITH_WARNINGS`，`errors: []`，`missing_contract_fields: []`；唯一 warning 是 sources 里的合成数据说明不是本地路径（预期） |
| 契约侦察 | `python scripts/inspect_case.py --case examples/example_case.json --input-dir examples --out examples/demo_output/inspect_example.json` | 正确列出示例契约 10 个字段（case_id、descriptives、assumptions、inference、relationships、categorical、outlier_checks、sources、uncertainty、change_records）并识别输入文件 |
| 文件规模 | 目录统计 | 22 个文本文件，最大单文件 `scripts/stats_calc.py` 40.5 KB，总计约 156 KB（提交前最终统计见下） |

> 说明：`verify_result.py` 在本机输出 `PASS_WITH_WARNINGS` 而不是 `PASS`，因为示例
> `sources` 包含一句合成数据来源说明而非真实文件路径；warning 可解释，无 error。

## 3. 覆盖的方法（均经 selftest 已知值验证）

描述统计（mean/sd/se/median/quartiles/IQR/min/max/skew/kurtosis）、缺失与非数值识别、
完全重复行检测、IQR 与 MAD 离群规则、D'Agostino-Pearson K² 正态性（有 scipy 时
Shapiro-Wilk）、Brown-Forsythe/Levene 方差齐性、Welch t / Student t / 配对 t、
单因素 ANOVA + Holm 校正的两两 Welch 事后、Mann-Whitney U / Wilcoxon 符号秩 /
Kruskal-Wallis、Pearson r（Fisher-z CI）/ Spearman rho、OLS（系数、SE、t、p、CI、
R²、调整 R²）、卡方检验 + Fisher 精确（2×2）、Wilson 区间、Bonferroni/Holm/BH。

## 4. 明确未做的事

- 没有在三个正式固定案例上运行本 Skill 的正式平台评估——那由平台在提交后用固定案例
  与白板 Agent 对比完成，结果见平台评分。
- 没有编造基准分数或质量金标（题面未提供，也不要求）。
- 没有在本机与 scipy/statsmodels 逐项对比（本机未安装这些包）；selftest 覆盖的是
  解析已知值与经典教科书小样本数值。
- 示例数据与数值是合成玩具数据，仅用于展示结构；已在 `SKILL.md`、`docs/example_case.md`、
  `examples/example_case.json`、`examples/example_output.md` 中标注 EXAMPLE ONLY。
