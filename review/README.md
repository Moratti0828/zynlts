# Reading Bench 与 SparseVision-CLI 的三轮互评

2026 年 12 月 28 日更新。两组各自从 Q1 编号。下文用 **RB** 表示被评项目 Reading Bench，用 **SV** 表示被评项目 SparseVision-CLI。

- **按问题查看证据**　[交叉验证计划与逐项复检](verification-map.md)列出两组的需求变更、缺陷验证与对比实验，直接链接至原始记录对应行。
- **核对 Reading Bench 的修复**　[六项问题及签收范围](findings.md) · [12 月 23 日技术答复](round-2/README.md) · [对方 12 月 27 日综合评阅](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/EVALUATION_REPORT.md)
- **核对本组的评阅工作**　[对 SparseVision-CLI 的复检报告](sparsevision.md) · [对方的三轮答复索引](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/README.md)

建议使用[一条命令生成复测材料](../docs/course/peer-bundle.md)。其中[按提交号复测 RB](../docs/course/peer-receipt.md)和[独立计时 EXP-001](peer-plan.md#12-月补充的-exp-001-复核入口)也可分别运行，前者不含计时。另可核对 [SV Q14 所涉公开源码及边界取值](sv-q14/current.md)。

## 时间线

| 轮次 | SparseVision-CLI 检查 Reading Bench | Reading Bench 检查 SparseVision-CLI |
|---|---|---|
| 第一轮，12 月 2–6 日 | 在 `7ad4010` 复算失败分母和旧快照，提出 [RB Q1–Q3 选题问题](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/QUESTIONS.md) | 在 `431d293` 检查 SV Q1–Q4 的取整、同分、ID 和预算收益。对方提交 `2cf6621`，本组用 [`012e3c7` 独立复检](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/round1-recheck.jsonl) |
| 第二轮，12 月 16–23 日 | 在 `4359717` 发出 [RB Q4–Q6](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/round-2/README.md)。本组接受，交付选题与评分补丁和[复测输出](round-2/after.jsonl) | [SV Q5–Q12](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/questions.md) 覆盖预算、协议和实验推论。对方修复后，本组分别复检 `86ed42d` 和 `d40061d` |
| 第三轮，12 月 23–27 日 | 对方在隔离副本复测补丁，返回 [E8 原始记录](receipts/readingbench-recheck.jsonl)。本组按补丁重建 `52695ef` 并核对 18 个文件 | 本组独立验证 SV Q13 修复，核对公开版本核心文件。另在本地发现 SV Q14 空间上下文边界，尚无对方回执 |

## 在 Reading Bench 仓库根目录复检

```sh
python -B scripts/verify_peer.py
```

使用 Python 3.11+，无需 GPU、数据库副本、模型权重或同伴仓库。检查同时覆盖 16 条来件行为、10 条本组补充记录及 23 次历史运行。详见[回放规则](findings.md#如何判断复测通过)。本地回放不会更新历史文件，也不代表伙伴已验收之后的每一次提交。

[11 月的结对计划](peer-plan.md)保留原始提议。[评价器校准](evaluator/README.md)和[自主演练](change-002.md)记录本组自测。其结论与同伴独立回执分开列示。
