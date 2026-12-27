# 课程要求与项目完整性审计

金明源（20241060148），单人组。11 月 17 日首次整理，12 月 28 日补入主干验收与两轮真实模型对照。每条验收只对应当次提交。复查其他版本时，请按[工程验收步骤](../../Harness.md)核对提交号和日志，并查看同一提交的 [GitHub Actions](https://github.com/Moratti0828/zynlts/actions/workflows/verify.yml)。

[原件与执行状态复核](../../evidence/recovery-20261228/README.md)补入完整语料清单、样题到判分的追踪、旧代码对照和 800 题合成边界测试。

## 七项验收对照表

下表对应进度表单第 5 题。七项均有对应材料。[伙伴补丁复测](../../review/findings.md)已有原始回执。[独立人审](human-review.md)、[正式隐藏集](hidden-bank.md)与 EXP-001 的伙伴重跑仍待完成。

| 填报项 | 已提交的材料 | 可核查的内容 |
|---|---|---|
| 需求 | [问题框架](problem-frame.md) | 使用者、实验流程、项目范围和验收前提 |
| 规约 | [规格](../specification.md) · [验收矩阵](acceptance-matrix.md) | READ-01 至 READ-26 的验收条件及对应测试 |
| ADR、前置调研与研究路线 | [文献调研](../literature-review-20261013.md) · [研究路线](../research-and-experiment-plan-20261013.md) · [ADR-001 平台架构](../adr/ADR-001-runtime.md) · [ADR-002 短答评分](../adr/ADR-002-f1-counter.md) | ADR-001 补记架构取舍，ADR-002 记录词频计数的实验依据，[ADR-003](../adr/ADR-003-selection-and-scoring.md) 记录选题与评分取舍 |
| 项目级 Harness | [开发与 AI 操作约定](../../Harness.md) · [仓库地图](repository-map.md) · [验证脚本](../../scripts/verify_course.py) | 开发规范、日志与可观测性、停止与恢复、离线验收命令 |
| Global、Plan、Tasks | [项目目标](../../Global.md) · [里程碑](../../Plan.md) · [任务卡](../../Tasks.md) | 每个里程碑的状态，8 张任务卡的依赖和验收动作 |
| 可执行代码与评测证据 | [后端](../../backend/) · [前端](../../frontend/) · [测试用例](../../tests/) · [按提交查验收记录](#12-月复查) · [F1 实验原始结果](../../evidence/EXP-001-20261117/result.json) | 可复跑平台测试，并逐轮核对两种 F1 实现的输出和耗时 |
| 其他（数据集、训练或微调说明） | [语料来源](../corpus-provenance.md) · [公开参考集](../public-reference-datasets-20261024.md) · [项目说明](../../README.md#历史实验与数据) | 记录了数据来源和使用范围。本项目评测已有模型，未训练或微调模型 |

### 12 月复查

- 12 月 28 日，[4e661de](https://github.com/Moratti0828/zynlts/tree/4e661deef3ec3f3f69e27018d25b57843b11eacd) 的 [Actions 52135252372](https://github.com/Moratti0828/zynlts/actions/runs/52135252372) 通过 22 组检查，包括 263 项无跳过 Python 测试和 32 项前端检查。该次验收列出 201 个输入文件的摘要，包含对[上一版 918290f 验收日志](../../evidence/recheck-20261228/README.md)的核验。
- [题面改写对照](../../evidence/dev-pair-01/README.md)和[段落编号约束对照](../../evidence/dev-id-02/README.md)各有 32 对真实作答。两轮文章不同，分别报告同题差异。可从[日期原件](source-dates.md)核对候选来源，从[历史交付](milestones.md)检查材料的版本变化。
- [六项复核](../../evidence/strict-20261227/README.md)记录 10 月材料溯源、原版异机计时与盲审工具。两份独立审题回执尚未取得。
- [再次克隆主干后的复查](../../evidence/recheck-20261227/README.md)通过 175 项 Python 测试和 29 项前端检查。复查发现题面偏差、正式准入与跨进程重启问题，另有版本和导出边界的回归记录。
- [本组的六项修复](../../review/findings.md)包括公开基线、补丁 SHA-256、对应提交和独立原件。反向评阅见[本组对 SparseVision-CLI 的报告](../../review/sparsevision.md)。
- [12 月 23 日验收](../../evidence/peer-round2-20261223-retest/verification.json)通过 120 项 Python 测试、23 项前端检查。12 月 27 日增加批处理版本保护、盲审、隐藏集准入与同伴回归检查。
- [12 月 27 日干净克隆](../../evidence/release-20261227/README.md)通过 144 项 Python 测试、27 项前端检查、103 个历史文件核查，保留首次 4K 预算测试失败与修复。各轮通过数不累加。
- [分项复查依据](score-improvement.md#12-月-27-日复查)把对方提出的四类问题逐项对应到实物。

### 11 月两轮离线验收记录

两轮均于 2026-11-17 执行，模型调用均为 0。每行列出该轮独立的通过数。

| 轮次与提交 | Python 测试 | 前端检查 | 历史文件校验 | 验收证据 |
|---|---:|---:|---:|---|
| 首轮 `d80c5f9` | 97 | 21 | 103 | [验证报告](../../evidence/course-20261117/verification/verification.json) · [启动检查](../../evidence/course-20261117/startup-check.json) · [Actions #1](https://github.com/Moratti0828/zynlts/actions/runs/44038105542) |
| 第二轮 `7ad4010` | 105 | 21 | 103 | [验证报告](../../evidence/rubric-20261117/verification/verification.json) · [故障检出与恢复记录](../../evidence/rubric-20261117/verification/defense-drill/result.json) · [Actions #2](https://github.com/Moratti0828/zynlts/actions/runs/44039695927) |

后续提交的验证状态可在 [GitHub Actions 课程验收记录](https://github.com/Moratti0828/zynlts/actions/workflows/verify.yml) 查看。

## 课件要求

- 章节01（68页）：以Specification、Harness、Evaluation、Responsibility组织AI工程，重在证据而非功能截图。
- 章节02（94页）第75—76页：12项材料（问题框架、规格、验收、状态、影响、ADR、计划、5—8任务卡、仓库地图、Harness、AI披露、未解决问题）及可观察验收/真实授权/证据/假设/可运行命令等红线。该章模板针对PaperManagement案例，本项目按能力映射，不照搬不相关业务。
- 项目设计与结对评价（119页）第11页：brief/design/eval/evidence/release/review允许目录映射；第70—76页：异题只互查工程证据，E1实验、E2变更、E3受控反例，固定版本链。第106页支持自选题迁移，未见本项目教师审批记录。
- 新增章节04（39页）第2/6—12页：事先比较约定、可定位两方案、共同检查、逐次真实结果及失败；第20—27页：成本按阶段/单位/来源，未知不是零；第28—37页：伙伴独立新结果和范围说明，不能用材料整理冒充复现。第38页四项25分是本章参考量规，不冒充整门课最终分配。
- 前导15页已逐图阅读：第6—7页强调自动测试全绿不等于无缺陷、需外部证据；第10—12页要求问题/机制/证据/不确定性/接管责任，以及预判—规格—生成—验证—诊断—迁移；第13页“一题、一错、一证、一变”；第14页区分工程作品与个人现场能力，示例权重40%/25%/20%/15%不作为最终评分承诺。第15页要求本人能够说明假设、证据、未覆盖边界和接管方法。

## 11 月 17 日初次交接记录

| 缺项/风险 | 处理 | 证据 |
|---|---|---|
| 原文件夹无Git历史、远程为空 | 创建独立zynlts发布副本，保留原文件夹 | Git main历史从本轮开始，不伪造10月提交 |
| 文档当前/历史状态混杂 | 新README/Global/Plan/Tasks，旧README保留 | 根目录入口 |
| ADR/Harness等仅零散简述 | 补齐12项材料映射 | 见本页七项验收对照表 |
| 没有适配新第四章的轻量复现入口 | 固定F1原算法、候选、协议、三轮实际结果 | EXP-001协议、结果、ADR-002 |
| macOS默认Python3.9触发不明类型错误 | 提前版本诊断、启动脚本选择支持版本 | startup-check.json；97测试 |
| 对抗组仍未落地 | 按已给资料写E1/E2/E3与交接步骤 | review/peer-plan.md；未声称实际完成 |

12项详细映射：problem-frame；specification；acceptance-matrix；state-model；impact-map；docs/adr；Plan；Tasks；repository-map；Harness；ai-disclosure；同一ai-disclosure的未解决问题表。无须为凑数量重复另建相同内容。

## 完整性结论

开发平台已可运行、复验。三轮结对活动含独立回执，具体范围以原始输出为准。伙伴未重跑全部检查，正式研究题库未完成双人审核和隐藏集冻结。没有补写教师审批或人工签署。

课程验收重算归档结果，期间不调用模型。文件摘要可校验字节一致性，执行来源还需结合原始记录核对。Python 测试中的模拟模型与真实推理分别列示。
