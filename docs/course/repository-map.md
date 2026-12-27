# 仓库地图

初次检出先读[维护入口](../../AGENTS.md)与[运行说明](../../README.md)。课程要求和已提交的材料见[七项验收对照表](completeness.md#七项验收对照表)。本地课件未随代码发布，运行不依赖课件。

| 课程类别 | 从哪里开始 | 可以核查什么 |
|---|---|---|
| brief | [项目目标](../../Global.md) · [问题框架](problem-frame.md) · [首版规格](../specification.md) | 使用者、目标、假设与边界 |
| design | [架构决策](../adr/) · [工程规则](../../Harness.md) · [状态模型](state-model.md) · [影响图](impact-map.md) | 技术取舍、失败处理和恢复路径 |
| eval | [验收增补](acceptance-matrix.md) · [全部测试](../../tests/) · [课程验收](../../scripts/verify_course.py) | 测试对应的需求、执行方式和输出 |
| evidence | [按版本查日志](completeness.md#12-月复查) · [历史交付](milestones.md) · [日期原件](source-dates.md) · [代码迭代](iteration.md) | 从提交号查文件摘要与运行结果 |
| release | [启动脚本](../../start.sh) · [Windows 启动](../../start.ps1) · [部署](../../deploy/) · [自动验收](../../.github/workflows/verify.yml) | 本地启动、托管验收与交接 |
| review | [三轮互评](../../review/README.md) · [来件和回执](../../review/findings.md) · [反向复检](../../review/sparsevision.md) · [复测步骤](peer-bundle.md) | 每次检查的项目、版本、结果与尚未确认的范围 |

## 现场追查一条记录

1. 先在[任务卡](../../Tasks.md)找到对应的[里程碑](../../Plan.md)，按[验收条件](acceptance-matrix.md)确认预期行为。
2. 从[页面](../../frontend/app.js)和[接口](../../backend/server.py)进入[选题](../../backend/question_selection.py)、[模型执行与恢复](../../backend/experiment_v2.py)、[逐题评分](../../backend/benchmark_v2.py)。例如三选二的超限拒绝与证据链并列处理分别见 READ-13、READ-15。
3. 比对[题面改写](../../evidence/dev-pair-01/README.md)和[段落编号约束](../../evidence/dev-id-02/README.md)中的逐题原始作答。涉及正式评测资格时，再查[双人盲审](human-review.md)、[仲裁](adjudication.md)和[隐藏集准入](hidden-bank.md)。

[旧任务记录](../../task_plan.md)与[早期课件提取](../course-slides-extracted.md)用于追溯当时的计划，当前交付进展以[课程审计](completeness.md)为准。

## 陌生读者定位

12 月 27 日，一名未继承本轮对话的 AI 复查者先只读[维护入口](../../AGENTS.md)，给出以下定位记录。此项只检查入口可读性。

> Reading Bench 用固定模型评测中英文阅读。后端从 server.py 进入选题、执行、评分，前端在 app.js。先跑 verify_peer、audit_shortcuts，再用 verify_course 全检。
