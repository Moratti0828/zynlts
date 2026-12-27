# SV Q14 在公开版本上的复核

**2026 年 12 月 27 日读取的 [ce27d80](https://github.com/AxiomMind/SparseVision-CLI/tree/ce27d808b500dd8b0674e4e7fef980009d937e76) 中，三个关键文件与 [12 月 23 日测试头记录](results.jsonl#L1) 的 SHA-256 全部相同。** 两次记录使用相同的空间上下文判断代码。历史合成测试在固定预算下有一次总判定差异，在增量预算下有一次诊断差异。此次只读源码、复算历史数据，没有执行对方代码，也没有收到对方复测确认。

## 怎样核对两个版本

从公开提交逐个读取 Git blob，按文件原始字节核对 Git 对象标识与历史 SHA-256。再用 Python 语法树定位函数，保留函数首末行和对应源码字节的摘要。[三份原件的定位记录与复算结果](current/comparison.json)仅包含公开文件指纹与本组计算。历史记录没有对整个仓库、依赖或运行环境做同样绑定。

| 观察位置 | 对判断的影响 |
|---|---|
| [_summarize 中的分子与分母](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/scripts/eval_attention_sparse512.py#L919-L942) | 先把正确数转换成百分数，再算两个差的比值，最后与 0.60 比较 |
| [固定与增量预算分支](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/scripts/eval_attention_sparse512.py#L944-L968)及[最终判定](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/scripts/eval_attention_sparse512.py#L1055-L1070) | 固定 196 的总判定包含此条件。增量 245 只在诊断中记录该条件 |
| [_verify_gates_and_decision](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/sparsevision/verify.py#L204-L220) | 这里用计数复核的是相对 224 的净收益保留率。没有用三种正确数独立重算 Q14，故历史验证成功仍可伴随本项错判 |
| [meets_retention](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/sparsevision/budget.py#L10-L12) | 对正分母做整数交叉相乘。Q14 若复用它，应传入相对 Top196 的两个差值 |

## 让未路由图片同时多答对一张会怎样

记 Top196、空间方案、稠密方案的正确数为 A、B、C。条件为 C 大于 A 且 100 × (B − A) ≥ 60 × (C − A)。当三者同时增加 1 时，两项差值都不变。

[归档第 2 至 3 行](results.jsonl#L2-L3)中，A 从 1,226 变为 1,227。两次的 B − A 均为 15，C − A 均为 25。浮点计算把后一项判为未达标。固定预算的总判定随之改变。[第 12 至 13 行](results.jsonl#L12-L13)使用增量预算，总判定未变。

再单独检查算式。沿用 [历史合成构造](check_q14.py)，1,519 张图中路由 608 张，其中初始错误 336 张，Top196 纠正 44 张，路由部分答对 316 张。把另外 911 张图中各方法共同答对的数量从 0 增至 911。每组一共 912 种整数取值，仅计算这一个阈值，不推演整个系统。

| B − A | C − A | 百分数算式通过 | 整数判断通过 | 百分数判断在相邻两次间翻转 |
|---:|---:|---:|---:|---:|
| 14 | 25 | 0 | 0 | 0 |
| 15 | 25 | 591 | 912 | 114 |
| 16 | 25 | 912 | 912 | 0 |
| 15 | 0 | 0 | 0 | 0 |
| 15 | −1 | 0 | 0 | 0 |

等号处有 321 种取值不一致。整数判断的相邻翻转数在五组中均为 0。这是特定样本数和合成取值范围内的算术检查，不能解释为真实图片的出错率或新的模型测评。ImageNet-A 的原实验结论保持原样。

## 如何复核与验收

在 Reading Bench 根目录用 Python 3.11 以上运行。默认离线模式重建 20 条历史记录并复算上表，输出中的 files_read_from_supplied_tree 为空。要重新核验源文件，请使用后一条命令并提供 ce27d80 的本地源码目录，保留原始 LF 字节。这里只读取上表涉及的三个文件，不导入对方模块。文件缺失、摘要不符或函数定位改变会返回非零。提供的三个文件只能证明内容匹配，无法证明整个目录的 Git 身份。

```sh
python3 -B -S scripts/verify_sv_current.py
python3 -B -S scripts/verify_sv_current.py --public-tree /path/to/SparseVision-CLI
```

后续修复需要另记提交号，不能把新文件套用到旧摘要上。建议将以下三项作为验收依据。

1. 保留显示比例，按正确数做最终比较，分母为零或负值时一律不通过。历史两套预算的 20 行应与整数条件逐项一致。
2. 复核端从逐图预测重算 A、B、C。在两种预算下都核对诊断，在固定预算下另外核对总判定。单独改动记录中的诊断值或固定预算条件，复核应能识别。缺失必要预测时应报告证据不足。
3. 保留 Q13 相对 224 的对照。Q13 与 Q14 的分母不同，不能把同一个百分数代入两项。

本组另在本地核对了 12 月 23 日的临时修复对照。三个文件在应用对照改动后的摘要与当时记录相符，20 行合成输出逐项符合整数判断和对应的预算规则。该对照尚未由对方确认。上表和公开复算命令均不依赖临时对照文件。
