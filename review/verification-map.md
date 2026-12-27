# 两组怎样交叉验证

这份索引按三轮实际记录回查。**RB** 表示 SparseVision-CLI 检查 Reading Bench，**SV** 表示 Reading Bench 检查 [SparseVision-CLI](https://github.com/AxiomMind/SparseVision-CLI/tree/ce27d808b500dd8b0674e4e7fef980009d937e76)。两边分别编号。SV 的链接固定在公开提交 `ce27d80` 保存的文件，表内短提交号标明当时被测的代码。

[11 月计划](peer-plan.md)提出比较工程成本、改变路由比例或预算、复检改动。实际交付中，改变输入来检查旧规则属于边界测试，追加功能或改变约定才算需求变更。下表按三种方式核查。

- **需求变更**　先对照原提议与采纳的规则，再找实现和提出方的同输入复检。没有回执的范围单列。
- **缺陷或规则确认**　给出最小输入、预期行为和实测差异。已修复的附复检版本。仍有分歧的保留原始记录。
- **对比实验**　固定样本、基线与预算，核对逐项变化。分别说明实测、由归档推算和仍缺的证据。

## RB　选出的题和评分结果能否复查

[第一轮问题单][rb1]针对 `7ad4010`，[第二轮问题单][rb2]针对 `4359717`。本组提交了[技术答复](round-2/README.md)。对方在 `4359717` 加补丁的副本复测，补丁对应本组 [52695ef](findings.md#版本与原件核对)。下列回执行号均来自对方的原始返回文件。

| 事项与原因 | 如何比较 | 处理和复检 |
|---|---|---|
| Q1–Q3 选题需求变更，防止用户勾选的题无提示丢失 | 三题限二，颠倒请求顺序，再以只选两题作对照 | 采纳整单拒绝。两种超限请求均未保存、未入队，故不再比较优先截取哪两题。合法请求留下题号与计划。[回执 5–7 行](receipts/readingbench-recheck.jsonl#L5-L7) |
| Q4 同名题含义和精确选题扩展 | 两篇都有 q1，切换文章顺序和上限，再只选 A/q1、B/q2 | 对方核验[同名展开和拒绝](receipts/readingbench-recheck.jsonl#L8-L11)。新增精确题对由[本组另测](round-2/after-extra.jsonl#L1-L2)，不列入对方已验范围 |
| Q5 并列证据诊断不稳定 | 只交换两条同 F1 标准链的顺序 | 改用确定性选链。两次精确率均为 1/2、召回率均为 1。[回执 12–13 行](receipts/readingbench-recheck.jsonl#L12-L13) |
| Q6 两条评分路径的字段要求不同 | 合规回答对照缺字段、多字段、置信度越界 | 统一五字段校验。违规样本计错且留在计划分母。[回执 14–17 行](receipts/readingbench-recheck.jsonl#L14-L17) |

## SV　路由、验证器和实验推论

**第一轮**　在 `431d293` 核对同一预算是否选择相同样本。对方[在 2cf6621 修复 Q1、Q3 并说明 Q2][sv1]。表内记录是本组取 `012e3c7` 复检的结果。

| 事项 | 操作 | 结果 |
|---|---|---|
| Q1 取整缺陷 | 固定 50 张，在 29% 上下各取一个邻值 | [依次 14、15、15 张][q1]，中间值按十进制半数进一 |
| Q2 并列规则 | 同分时反转行序，分别给出和省略稳定 ID | [传入时均选 0、1][q2]。省略时按行号决胜，反序选 0、2 |
| Q3 输入缺陷 | 比较唯一整数、小数、重复整数 ID | [仅唯一整数通过][q3]，避免转换掩盖重复 |
| Q4 预算对比 | 对齐 20% 和 40% 两档的图像与基线，逐图比较正误 | [新增 304 张，纠正 25 张、误改 19 张][q4]。两档尚缺同条件端到端计时 |

**第二轮**　在 `83d5abf` 区分“预测能复算”和“预算与协议吻合”。对方[答复及复跑步骤][sv2]列出修复规则。本组复检 `86ed42d` 后又核对 `d40061d`，以[后者 26 项定向测试][tests]及补测判断。Q8–Q12 使用已保存的预测与批次记录。

| 事项 | 操作 | 结果 |
|---|---|---|
| Q5 清单缺陷与外部预算核对扩展 | [单改比例或 K][q5]，再给匹配及冲突的外部约定，最后同时删去两字段 | [86ed42d][q5old] 双缺且无外部约定仍通过。[d40061d][q5new] 对匹配、冲突、双缺分别返回 0、1、2 |
| Q6 网格边界缺陷 | 对比生成命令与离线校验，取 K 为 0、196、1024、1025 | [修复后][q6] 拒绝越界。1024 在网格内，仍需比例和 token 数匹配 |
| Q7 协议预检缺陷 | 展开确认性协议默认命令，再显式指定 0.2 | [默认 K=196、比例 0.4，冲突被拒绝][q7]。未运行模型 |
| Q8 额外计算预算对比 | 以 608 张稀疏推理的 token·层为上限，按相同排序取 200 张稠密推理 | [判对 1,228 与 1,218 张][q8]，不能据此推出等时优势 |
| Q9 追加预算对比 | 分别算首批和新增 304 张中稀疏、稠密相对基线的净增 | [40/52 与 6/18][q9]，整体阈值余量区间跨零 |
| Q10 分组对比 | 按类别每 20 类分组，查看各方法独对数 | [060–079 类][q10] 相对基线少对 3 张，相对路由稠密少对 11 张。事后分析不能确定原因 |
| Q11 批次成本推算 | 根据原顺序与路由掩码计数，再按每批 8 张排紧 | [40% 档 180 个非空批，排紧为 76 批][q11]。未实测重排耗时 |
| Q12 等价性检查的覆盖 | 按加载顺序推断两档首个非空批包含的 ID | [40% 档 6 张、20% 档 4 张][q12]。不能据此认定全部预测等价 |

**第三轮**　固定净增张数，检查正好 60% 时结论是否受共同正误影响。两项均为合成边界验证，分母不同。

| 事项 | 操作 | 结果 |
|---|---|---|
| Q13 标准保留率缺陷 | 固定相对 224 的净增为 153 与 255，总数由 1,519 改为 1,520 | `d40061d` [修复前][q13old] 14 例有 2 例不一致，[修复后][q13new] 为 0。独立复跑用补丁副本，公开提交 `43af9c2` 和 `ce27d80` 另核对[关键文件摘要](sparsevision.md) |
| Q14 空间上下文缺陷 | 固定相对 Top196 的差值为 15 和 25，将三种方案的正确数各加一 | [固定预算](sv-q14/results.jsonl#L2-L3)总判定翻转，[增量预算](sv-q14/results.jsonl#L12-L13)仅诊断变化。[三份源码](sv-q14/current.md)已核对，无对方回函或修复确认 |

## 复现入口

在 Reading Bench 完整克隆根目录运行，使用 Python 3.11 以上和 Git。依次检查 RB 行为、原补丁与来件摘要、SV Q14 合成记录和边界算式。Q14 离线复算成功表示重现了原有两处判定差异。

```sh
python3 -B -S scripts/verify_peer.py
python3 -B -S scripts/verify_peer_history.py
python3 -B -S scripts/verify_sv_review.py
python3 -B -S scripts/verify_sv_current.py
```

复跑 SV 其他项目需另备被测版本和相应依赖。见[第一轮脚本][s1]、[第二轮脚本][s2]、[第三轮命令][s3]。这些脚本的执行范围与本仓库的离线核查分开记录。[完整技术评阅](sparsevision.md)说明各项结论的适用范围。

[rb1]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/QUESTIONS.md
[rb2]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/round-2/README.md
[sv1]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-20261205/README.md
[sv2]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/README.md
[q1]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/round1-recheck.jsonl#L2-L4
[q2]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/round1-recheck.jsonl#L5-L8
[q3]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/round1-recheck.jsonl#L9-L12
[q4]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/round1-recheck.jsonl#L13
[tests]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/peer-d40061d-tests.log
[q5]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/results.jsonl#L6-L10
[q5old]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/peer-86ed42d-budgets.jsonl#L4
[q5new]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/peer-d40061d-budgets.jsonl#L1-L5
[q6]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/after.jsonl#L11-L18
[q7]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/after.jsonl#L19-L21
[q8]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/results.jsonl#L22
[q9]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/results.jsonl#L23-L26
[q10]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/results.jsonl#L30
[q11]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/results.jsonl#L38
[q12]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/results.jsonl#L39-L41
[q13old]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/before.jsonl
[q13new]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/after.jsonl
[s1]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-20261205/check_questions.py
[s2]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/check.py
[s3]: https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/README.md#L26-L35
