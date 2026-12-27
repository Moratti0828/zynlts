# Reading Bench 问题、修复与独立复测

**本组修复了显式选题、证据选链和作答校验三类问题。** SparseVision-CLI 已在 `4359717` 加 12 月 23 日补丁的隔离副本上复测。下文记录实际复测范围，区分伙伴回传、本组补测和后续仓库版本。另一方向的评阅见[本组对 SparseVision-CLI 的报告](sparsevision.md)。

## 三轮往来

[11 月原始记录](https://github.com/Moratti0828/zynlts/blob/435971757ea4c573ab1820ad0e0b73cf9ef762c5/review/findings.md)保留当时的伙伴空表。这里根据 12 月的问题单、脚本和复测回执补录，SELF-001 仍单列为本组历史自查。

1. **12 月 2–3 日，收到首轮选题问题。** 对方在 [`7ad4010`](https://github.com/Moratti0828/zynlts/tree/7ad4010dd188e54155520d35270f4880ebab83d0) 以合成题与模拟模型复核 [9 项评分测试](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/scoring-tests.log)、[3 项流程检查和含超时题的独立计分](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/offline-checks.log)。两题中一题超时仍计入分母，EM 为 0.5。另有[三组请求](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/selection-results.jsonl)暴露了选题意图丢失，形成 [Q1–Q3](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/QUESTIONS.md)。
2. **12 月 16–23 日，收到新增边界并交付修复。** 对方在 [`4359717`](https://github.com/Moratti0828/zynlts/tree/435971757ea4c573ab1820ad0e0b73cf9ef762c5) 提出 [Q4–Q6](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/round-2/README.md)。本组用[来件脚本](receipts/original.py)复现[公开基线](round-2/4359717.jsonl)，保留[选题先修版](round-2/before.jsonl)和[六项修复后结果](round-2/after.jsonl)。12 月 23 日交付 `readingbench.patch`。
3. **12 月 23–27 日，对方回传独立复测。** [伙伴回执](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/README.md)及[对方评阅 E8](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/EVALUATION_REPORT.md)确认补丁复测。对方回传的[20 行记录](receipts/readingbench-recheck.jsonl)与本组修复后输出逐字节一致。双方各自使用相同的合成输入，没有调用大模型。下文的仓库提交对应关系由本组核对，后续主干的伙伴复检以对方新回执为准。

## 六项处理结果

| 编号 | 可复现的旧行为与影响 | 采用的规则及验证方式 |
|---|---|---|
| Q1 显式超限 | 勾选 q1、q2、q3，上限为 2，仍建单且遗漏 q3 | 显式超限在存储和入队前拒绝，提示命中数和上限。两种请求顺序均返回 `saved=false`、`queued=false`。自动选题仍按上限截取 |
| Q2 颠倒顺序 | 反向传入 q3、q2、q1，超限后仍取 q1、q2 | 超限请求整体拒绝，取消“保留哪两题”的选择。合法计划按选中文章顺序和篇内题序执行 |
| Q3 审计记录 | 主动只选两题与三题被截为两题产生相同计划，配置缺原始题号 | 合法请求保留原始选择、最终有序题对和摘要。超限请求不新增运行。本组[原子性测试](../tests/test_experiment_v2.py)另核对旧运行未变 |
| Q4 多篇同名 | A、B 均有 q1，上限为 1，换文章顺序就换了入选题 | `question_ids` 仍匹配范围内所有同名题，超限一律拒绝。新增 `question_pairs` 精确选择。E8 检查同名题的展开与拒绝，本组[补测第 1–2 行](round-2/after-extra.jsonl#L1-L2)另验 A/q1、B/q2 不串选 |
| Q5 等分证据 | 引用 {1,2}，标准链 {1} 和 {1,2,3,4} 调换顺序。F1 仍为 2/3，精确率和召回率对调 | 以整数交叉相乘比较 F1，正分并列时按规范化 ID 序列取字典序最小链。两种顺序均为 P=1/2、R=1。本组[补测第 3–4 行](round-2/after-extra.jsonl#L3-L4)另验非嵌套链 |
| Q6 违规作答 | 缺 `confidence` 或多 `extra` 时运行解析拒绝，独立复算仍给 EM=1 | v2.2 共用五字段校验。缺项、多项、置信度越界均计 1 个错误、EM=0、计划分母 1、Brier 有效数 0。合规对照 EM=1。本组[命令行补测](round-2/after-extra.jsonl#L5-L8)另验上游错误不被洗掉 |

**实现与回归**　[选题规则](../backend/question_selection.py)和[建单、解析、导出](../backend/experiment_v2.py)对应 [READ-13](../docs/course/acceptance-matrix.md)，由[运行测试](../tests/test_experiment_v2.py)覆盖。[证据选链与作答校验](../backend/benchmark_v2.py)和[命令行评分](../scripts/score_benchmark_v2.py)对应 READ-15、READ-16，由[评分测试](../tests/test_benchmark_v2.py)覆盖。评分版本、诊断字段与兼容模式见[技术答复](round-2/README.md)。

## 版本与原件核对

| 对象 | 标识或 SHA-256 |
|---|---|
| 原公开基线 | `435971757ea4c573ab1820ad0e0b73cf9ef762c5` |
| 12 月 23 日 `readingbench.patch`，112,764 字节 | `b5b0610050274218a9619490c07b3b026fb6f31ff332a13690ab74860c3cc204` |
| 修复提交，17 个既有文件和 1 个新增文件 | `52695efb532a2a6a712d75299587eb5b77935a6a` |
| [原始复测脚本](receipts/original.py)，来自[对方二轮脚本](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/round-2/check.py) | `b353e10ae7c41c8ea9888ce0e17078215db70afd5e925cd82993283d9f432885` |
| [伙伴返回值](receipts/readingbench-recheck.jsonl)，对应[对方 peer-local.jsonl](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/response-round-3/peer-local.jsonl) | `001fb8c8be1477af23b025f23a8ebbdf338356d9ebd9a0cdb79eab779daae11a` |

本组将原补丁应用到 `4359717` 对应文件的临时副本，逐字节对照 `52695ef`，18 个文件均一致。补丁先列 17 个已有文件，再附新增文件。完整 Git 历史可在仓库根目录按原顺序重建摘要。下列命令使用 macOS 的 `shasum`，无需私下文件。

```sh
{
  git diff --abbrev=7 4359717 52695ef -- . ':!backend/question_selection.py'
  git diff --abbrev=7 4359717 52695ef -- backend/question_selection.py
} | shasum -a 256
```

## 如何判断复测通过

```sh
python -B scripts/verify_peer.py
```

- [自动复测](../scripts/verify_peer.py)按 LF 换行核对来件脚本和双方历史输出摘要。E8 的 20 行包括 **4 行源码标识和 16 行行为记录**。新版本单列当前源码标识，要求原行为仍匹配。仅比较 4 个文件的标识不足以识别完整补丁，故另核对上表的 18 个文件。
- 本组还比对 [10 条补充记录](round-2/after-extra.jsonl)及[历史复算](round-2/archive.json)。10 月 25 日共 23 次运行、1,862 条作答、218 条原有错误、1,644 个 Brier 有效样本，原有指标字段变化为 0。对方未独立复查这批历史归档。
- [首次完整验收](../evidence/peer-round2-20261223/verification.json)有回环 HTTP 502。测试客户端改为直连本机服务后，[复测](../evidence/peer-round2-20261223-retest/verification.json)通过。此处保留两次记录。
- 回执没有覆盖真实模型推理、前端浏览器操作、生产费用、整套课程检查或 EXP-001 的伙伴重跑。历史[自组语义检查](evaluator/semantic-review.json)和人工审题也不在 E8 范围内。

## SELF-001：默认Python过旧时启动错误不明确

类型：本组自查，非对抗组Finding。基线为接收的reading-bench快照；环境macOS默认Python3.9。运行 `python3 -m unittest discover -s tests -v`，live_demo的 `list | None` 在运行时产生TypeError；项目原声明要求3.11+，因此这是启动诊断/环境可复现性问题，不是支持版本上的评分缺陷。

修复：backend包在过旧Python下明确报3.11+；start.sh优先虚拟环境/可用新版；完整验收改用Python3.12。回归见 evidence/course-20261117/verification 及 startup-check.json。首次受沙箱限制不能绑定回环端口也明确保留为执行环境问题，不能伪装功能失败或测试通过。

## 用公开证据逐项复评

[对方报告](https://github.com/AxiomMind/SparseVision-CLI/blob/ce27d808b500dd8b0674e4e7fef980009d937e76/peer-review/EVALUATION_REPORT.md#L61-L79)评阅的是 4359717。以下逐项列出可在当前版本复验的变化。新提交的判分和签收由复测方自行决定。

| 对方原证据 | 复查入口 | 可核实的范围 |
|---|---|---|
| E1、E2 | [迭代粒度](../docs/course/iteration.md) · [10 月交付快照](../docs/course/milestones.md) | 分辨代码、测试、报告与旧包，旧版本的集中提交时间保持原状 |
| E3 | [时间题的两种输入契约](../tests/test_peer_denominator.py) | 原三字段回答使用历史规则，或补齐 unit、confidence 后使用现行规则，均为 1/2。直接把三字段回答交给现行规则会被判错，得到 0/2。两种情况下超时题都保留在分母。对方旧脚本锁定原文件，现行版使用同题重建 |
| E4、E5、E6 | [六项处理结果](#六项处理结果) · [选题契约](../tests/test_experiment_v2.py) | 比对两种顺序下的超限请求、选题对和快照，确认异常在调用模型和入队前拒绝 |
| E7 | [双向时间线](README.md) · [SV Q14 源文件核对](sv-q14/current.md) | 对方三份公开源码与 12 月 23 日历史用例记录一致。没有收到 SV Q14 最新复测回执 |
| E8 | [补丁及四份文件对照](../evidence/milestones/peer-objects.json) | 直接从历史 Git 对象重建补丁。原脚本、修复前输出、对方复测输出及本组回传输出与 ce27d80 公开记录对应。后两份记录的 Git blob 相同 |

在完整 Git 克隆根目录复算时，只读本组固定 Git 对象。对方版本在原件核对时固定，命令本身不联网，不执行外部仓库代码。

```sh
python3 -B -S scripts/verify_peer_history.py
python3 -B -S -m unittest discover -s tests -p test_peer_denominator.py
```

需要同时完成当前提交的回归复测与 11 月原版计时，可使用[一键复核命令](../docs/course/peer-bundle.md)。GitHub Actions 的记录仅供自测对比，不能充作伙伴回执。

## 同一份用例能否检出旧错误？

完整克隆中运行 `python3 -B -S scripts/peer_sensitivity.py`。程序从 4359717 取五份固定摘要的源码、一份题库与 23 份历史运行，在独立临时目录和当前工作区各跑一次相同的检查。输出逐行列出变化前后的结果。无需模型和网络，旧版代码只在临时副本中执行。

- [对方原脚本](receipts/original.py)在旧版重现[全部 20 行](round-2/4359717.jsonl)。除去四行源码标识，其余 16 条中 11 条输出有变化，涉及计划与元数据、证据计分、无效作答等。
- [本组补测](round-2/check.py)的 10 条中有 5 条输出变化。原有[补测前记录](round-2/before-extra.jsonl)已包含部分选题修复。直接运行 4359717 时，前两条指定的两个题对被忽略，返回全部四个组合。对照脚本对这两行另设预期，并保留旧记录。
- 两类合计 10 条对照行为保持不变。变化行数包含元数据，不按缺陷个数解释。本次由本组重放，不能代替对方在当前提交上的独立执行。
