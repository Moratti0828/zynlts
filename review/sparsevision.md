# Reading Bench 对 SparseVision-CLI 的评阅与复检

2026 年 12 月 27 日整理　｜　[被评仓库及核对版本 ce27d80](https://github.com/AxiomMind/SparseVision-CLI/tree/ce27d808b500dd8b0674e4e7fef980009d937e76)　｜　[双向评阅索引](README.md)

**评阅结论。** 对方能从逐图记录复算路由数量、净增正确数和部分决策条件。我们复现了取整、输入校验、预算核对和 60% 阈值的边界问题。SV Q1、Q3、Q5–Q7、Q13 的修复通过对应复检。[SV Q14](sv-q14/current.md) 涉及另一套空间上下文指标。三份关键源码已与公开提交逐一核对，仍待对方确认。编号均针对 SparseVision-CLI。

**真实实验的判断维持 NO-GO。** ImageNet-A 的 1,519 张图中，40% 路由覆盖 608 张。相对低分辨率基线，稀疏路径纠正 107 张、误改 61 张，净增 46 张。路由稠密路径净增 70 张。46/70 约为 65.71%，超过 60% 收益门槛，但二次前向耗时比约 68.01%，超过 50% 上限。[逐项复算](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/imageneta-r040.json) · [耗时与批次说明](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/README.md)

## 为什么这样测

对方按低分辨率预测的分差挑选难图，再分配高分辨率计算。若入选样本数、并列规则或预算不一致，两次实验即使报告同一比例也可能比较了不同的图片。若判定依赖百分数的浮点舍入，复核人可能对相同净收益得出相反结论。我们先用合成输入隔离单个变量，再从归档核对这些问题是否改变真实实验的判断。复检使用 CPU，未重做训练、GPU 推理和设备计时。

## 第一轮　预算与输入，12 月 3–6 日

在 `431d293` 提交用例，对方在 [`2cf6621`](https://github.com/AxiomMind/SparseVision-CLI/commit/2cf6621ad645fcd278f7300be588143899b10e9d) 修正取整与 ID 校验。本组在 `012e3c7` 独立复检。[对方答复](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-20261205/README.md) · [本组逐项输出](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/round1-recheck.jsonl)

| 问题 | 观察与评阅结论 |
|---|---|
| Q1 预算进一 | 50 张图按 29% 应选 15 张，旧版只选 14 张。按十进制半数进一后，0.289999、0.29、0.290001 分别选 14、15、15 张。通过 |
| Q2 同分重排 | 传稳定 ID 时正、反序均选 {0,1}。省略 ID 时依当前行号决胜，反序变为 {0,2}。接受此约定，比较重排结果必须传 ID |
| Q3 小数与重复 ID | 小数类型和重复整数分别拒绝，唯一整数通过。通过 |
| Q4 额外预算换来多少收益 | 路由从 20% 增至 40%，新增 304 张，纠正 25 张、误改 19 张，净增 6 张。缺少同条件端到端计时，暂不判断部署优劣 |

## 第二轮　验证器与实验解释，12 月 17–23 日

[原问题单](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/questions.md)及[原始输出](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/results.jsonl)对应 `83d5abf`。本组先复检 [`86ed42d` 的 5 项预算用例](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/peer-86ed42d-budgets.jsonl)，再复检 [`d40061d` 的同组用例](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/peer-d40061d-budgets.jsonl)及 [26 项定向测试](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/peer-d40061d-tests.log)。采用 `d40061d` 作为这一轮的验收版本。[对方逐项答复](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-2/README.md)

| 问题 | 观察与评阅结论 |
|---|---|
| Q5 清单和外部约定 | 只改清单中的比例或 K，旧版仍通过。修复后单项冲突退出 1。两项同时缺失且没有外部约定时，`86ed42d` 仍通过，`d40061d` 已报告证据不足，退出 2 |
| Q6 网格上限 | 拒绝 K=0 和 1,025。1,024 只有在比例与 token 数等字段也一致时通过。不能从分类预测反推实际选点 |
| Q7 协议预检 | 确认性协议默认 K=196、比例 0.4，显式给 0.2 时预检拒绝。已核查直接 Python 入口 |
| Q8 同预算对照 | 以额外 token·层为预算，608 张稀疏和 200 张稠密分别判对 1,228 和 1,218 张，配对双侧 p≈0.407。尚无等时优势证据 |
| Q9 增加预算的边际收益 | 首批 304 张保留 40/52，新增 304 张仅保留 6/18。固定路由重采样所得整体门槛余量的 95% 区间为 [−1.429, +1.917] 个百分点，跨过零 |
| Q10 分组退步 | 060–079 类共 222 张，相对基线少对 3 张，相对路由稠密少对 11 张。属于事后分组，尚不能判断原因 |
| Q11 实际批大小 | 40% 路由形成 180 个非空批，若按每批 8 张重新排紧，只需 76 批。该数字由掩码推算，实际速度仍需同机复测 |
| Q12 等价性覆盖 | 从加载顺序推测，40% 和 20% 首个非空批分别仅为 6 张和 4 张。建议记录抽检 ID、最大误差所在样本及分歧数 |

## 第三轮　临界值与决策，12 月 23–27 日

### Q13　相同净增张数应产生相同的保留率判断

在 `d40061d` 上，合成样本总数从 1,519 改为 1,520，稀疏和稠密仍分别净增 153 和 255 张，摘要却从 NO-GO 变为 GO。前一组将恰好 60% 算成 0.5999999999999999，验证器退出 2。对方改为要求稠密净增 D 大于零，再比较 `5S ≥ 3D`。同批合成用例由 [2/14 不一致](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/before.jsonl)降至 [0/14](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/after.jsonl)。

12 月 23 日本组在 `d40061d` 的独立副本应用对方 Q13 补丁后复跑，14 条行为记录和汇总与对方一致，环境版本存在差异。12 月 27 日另核对公开修复 [`43af9c2`](https://github.com/AxiomMind/SparseVision-CLI/commit/43af9c213aeb752df735936bd6a0fdbd7e22b4e8) 和后续 [`ce27d80`](https://github.com/AxiomMind/SparseVision-CLI/commit/ce27d808b500dd8b0674e4e7fef980009d937e76)。两个提交的评测器、预算函数、CLI、验证器和路由模块的 SHA-256 均与补丁复检记录相同，详见[结果首行](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/after.jsonl#L1)。[复测脚本](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/check_q13.py)也与本组使用的文件一致。此次公开版核查仅比较这些文件，无整库复跑结论。

在对方仓库的上述公开版本安装其 CPU 测试依赖后执行。末行应为 `inconsistent=0`、`total=14`。

```sh
python -B peer-review/response-round-3/check_q13.py . --require-consistency
```

### Q14　空间上下文补回的差距

Q13 的分母是稠密与 224 的净增。另一项指标的分母是稠密与 Top196 的差距。[公开代码第 919–942 行](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/scripts/eval_attention_sparse512.py#L919-L942)仍先求百分数的差，再比较 60%。本组在 12 月 23 日的 Q13 修复副本中固定 1,519 张合成图和 608 张路由图，只改变一张未路由图的共同正误，得到下表。两行的验证器均退出 0。

| 共同预测 | Top196 正确 A | 空间方案正确 B | 稠密正确 C | 程序使用的比值 | 固定预算判定 |
|---|---:|---:|---:|---:|---|
| 错 | 1,226 | 1,241 | 1,251 | 0.6 | 通过 |
| 对 | 1,227 | 1,242 | 1,252 | 0.5999999999999965 | 未通过 |

以下算例只复现舍入问题，无需模型或对方代码。两行真实的净增比均为 15/25。

```python
for a, b, c in [(1226, 1241, 1251), (1227, 1242, 1252)]:
    x, y, z = (n / 1519 * 100 for n in (a, b, c))
    print((y - x) / (z - x), c > a and 5 * (b - a) >= 3 * (c - a))
```

**建议的验收条件。** 在固定 196 和增量 245 两套预算下各测 14/25、15/25、16/25、15/0、15/(−1)，再分别切换共同正误。20 组条件应依次为假、真、真、假、假，且不受共同正误影响。固定预算下该条件参与总决策，增量预算下只影响诊断。对方尚未回传 SV Q14 的修复或复测记录。当前结论限于合成边界，不据此改变真实 ImageNet-A 的 NO-GO。

[原始测试脚本](sv-q14/check_q14.py)和[20 组实测输出](sv-q14/results.jsonl)保留在本仓库。脚本依赖对方工程及其 CPU 测试环境。用本组仓库运行以下命令，参数指向待检查的 SparseVision-CLI 副本。

```sh
python -B review/sv-q14/check_q14.py /path/to/SparseVision-CLI --require-consistency
```

12 月 23 日的复检副本有 2 组不一致，命令在该版本应返回 1。比较新版本时先核对首行源码指纹，检查末行 `inconsistent` 是否归零。这一项单独运行，不需要在 Reading Bench 的自动验收中安装对方依赖。

### 离线复算 12 月 23 日的 Q14 记录

在 Reading Bench 根目录执行以下命令。只需 Python 3.11 或更新版本，脚本不会导入被评仓库或运行原测试程序。

```sh
python3 -B -S scripts/verify_sv_review.py
python3 -B -S -m unittest tests.test_sv_review -v
```

[离线脚本](../scripts/verify_sv_review.py)核对留存脚本与原始记录的摘要，按合成样本规则重建 608 个路由 ID 和四组预测。它逐行比较计数、预测摘要、浮点计算与整数判定，并核对末行汇总。[回归用例](../tests/test_sv_review.py)检查漏行、重复、错误计数和只改汇总等情况。

预期 `ARCHIVE_REPRODUCED`，即 20 项归档与复算吻合。历史程序与整数判定仍有 **2 项不一致**，均发生在共同预测正确、恢复量恰为 15/25 时。

| 记录位置 | 影响 |
|---|---|
| [第 3 行，固定预算](sv-q14/results.jsonl#L3) | 参与总判定，历史结果从通过变成未通过 |
| [第 13 行，增量预算](sv-q14/results.jsonl#L13) | 仅诊断项变化，总判定仍为支持 |

这次核对只覆盖已保存的合成记录，未重新运行对方现行版本，也未重测 ImageNet-A 或耗时。SV Q14 仍待对方复检。
