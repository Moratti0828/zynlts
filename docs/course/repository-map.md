# 仓库地图

| 课程类别 | 本仓库入口 |
|---|---|
| brief | Global.md、docs/course/problem-frame.md、docs/specification.md |
| design | docs/adr/、Harness.md、docs/course/state-model.md、impact-map.md |
| eval | [全部测试](../../tests/) · [课程验收](../../scripts/verify_course.py) · [同伴回归](../../scripts/verify_peer.py) |
| evidence | evidence/（本轮）；output/（历史逐题/成本/分析）；data/（题库/来源） |
| release | README.md、start.sh/start.ps1、deploy/ |
| review | [双向评阅](../../review/README.md) · [本组整改](../../review/findings.md) · [独立审题](human-review.md) · [隐藏集预检](hidden-bank.md) |
| 计划 | Plan.md、Tasks.md；task_plan.md为历史记录 |
| 实现 | backend/server.py、experiment_v2.py、benchmark_v2.py、live_demo.py；frontend/ |

旧docs/course-slides-extracted.md对应早期课件提取；本轮课程要求以completeness.md列出的本地PPT页码为准。课程原PPT与图片不进入发布仓库；不是运行依赖。

## 陌生读者定位

12 月 27 日，一名未继承本轮对话的 AI 复查者先只读[维护入口](../../AGENTS.md)，给出以下定位记录。此项只检查入口可读性。

> Reading Bench 用固定模型评测中英文阅读。后端从 server.py 进入选题、执行、评分，前端在 app.js。先跑 verify_peer、audit_shortcuts，再用 verify_course 全检。
