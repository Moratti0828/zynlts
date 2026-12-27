# 当前实施与交付计划

2026 年 12 月 28 日更新。[项目目标](Global.md)界定平台能回答的问题，[任务卡](Tasks.md)列出各项验收动作。10 月的[原计划](docs/plan.md)和[工作记录](task_plan.md)保留当时的范围和进度。

| 里程碑 | 交付与验收 | 进展 |
|---|---|---|
| P1 课程对齐 | 将七项表单与十二项材料对应到[课程审计](docs/course/completeness.md) | 已整理。个人答辩由本人完成 |
| P2 工程约定 | [工程规则](Harness.md)、[状态模型](docs/course/state-model.md)、[影响图](docs/course/impact-map.md)、[架构决策](docs/adr/) | 已提交 |
| P3 最小变更实验 | 固定原实现和候选，逐轮核对输出与成本 | [EXP-001](docs/course/exp001-reproduction.md) 已复算，伙伴重跑结果尚未收到 |
| P4 回归 | 在干净克隆中运行代码、前端、历史文件与 Git 对象核验 | [归档验收](evidence/recheck-20261228/README.md)按提交保留日志，复跑方法见 [Harness](Harness.md) |
| P5 发布 | 检查变更范围和敏感文件，核对远程提交与自动验收 | 按 [main](https://github.com/Moratti0828/zynlts/commits/main/) 提交号查找同一版本的 [Actions 结果](https://github.com/Moratti0828/zynlts/actions/workflows/verify.yml) |
| P6 交叉评阅 | [三轮往来](review/README.md)、[问题与回执](review/findings.md) | 伙伴已复测 12 月 23 日补丁。新版主干的独立复测与本组自动回归分开记录 |
| P7 正式研究 | 逐篇核实来源，完成独立双人审题、仲裁和隐藏集冻结，再启用正式评测 | 开发题独立人审为 0，正式隐藏集未冻结。当前可演示开发诊断和公开参考 |

下一步先从[日期原件](docs/course/source-dates.md)检查首发、转载和授权，再按[盲审流程](docs/course/human-review.md)安排独立复核。公开开发题用于检验流程，另行准备的未见题须通过[整库准入](docs/course/hidden-bank.md)。演示时可离线查看[题面对照](evidence/dev-pair-01/README.md)和[证据编号对照](evidence/dev-id-02/README.md)，现场推理另按 [README](README.md) 准备模型与预算。

每次修改先保存测试记录，再核对提交范围。失败保留原日志，重跑新建输出目录。发布后从远程重新检出，按提交号核对源文件摘要与验收结果。
