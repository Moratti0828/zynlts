# 可验证任务卡

金明源负责项目交付，AI 协助实现与自动检查。[使用披露](docs/course/ai-disclosure.md)列出责任边界与未完成事项。

| ID | 任务与依赖 | 验收动作 | 状态 |
|---|---|---|---|
| T01 | 核对课件与已有项目 | 从[课程审计](docs/course/completeness.md)逐项打开对应材料 | 完成 |
| T02 | 梳理需求、状态与影响，依赖 T01 | 核对[原规格 READ-01 至 READ-08](docs/specification.md)及[增补 READ-09 至 READ-26](docs/course/acceptance-matrix.md)的验收条件，按 [Harness](Harness.md) 执行 | 已建立映射 |
| T03 | 保留 F1 基线并加入候选，依赖 T02 | 对比 [26 组合成输入与 400 个随机差分用例](tests/test_short_f1_equivalence.py) | 逐项等价 |
| T04 | 比较三轮成本，依赖 T03 | 核对[六条计时记录](evidence/EXP-001-20261117/result.json)、3,120 个输出和原始文件摘要 | 已复算，结论限于短答 F1 |
| T05 | 干净状态完整回归，依赖 T03 | 完整克隆运行 [verify_course.py](scripts/verify_course.py) 并加 `--history`，逐项检查退出码、日志和无跳过测试数 | [按版本查验](docs/course/completeness.md#12-月复查) |
| T06 | 课程交接和 Git 发布，依赖 T04、T05 | 比对本机和远程 main 提交号，查阅该提交的 [Actions](https://github.com/Moratti0828/zynlts/actions/workflows/verify.yml) 及制品 | 各次发布分别核验 |
| T07 | 交叉评阅与回归，依赖 T06 和双方授权 | 核对[来件与回执](review/findings.md)及[反向复检](review/sparsevision.md)的计划、操作、结果与适用版本 | 三轮已归档。伙伴已复测补丁。本人最终评语与评定待确认 |
| T08 | 人审与正式隐藏集，依赖来源核查 | [独立盲审](docs/course/human-review.md)、[分歧仲裁](docs/course/adjudication.md)、[冻结前核查](docs/course/hidden-bank.md) | 已有工具与负例。真实独立审题为 0，正式隐藏集未冻结 |

## T07 如何判断复核进度

按第 17 周第 5 节的说明，新增需求需记录对方响应和提出方复核。缺陷验证或对比实验应给出可重复的条件、步骤和结果，未收到回复时按实注明。对方的 [Q14 空间上下文阈值](review/sv-q14/current.md)属于缺陷验证，已有公开源码比对和合成复算，尚未收到对方确认。

若要认定伙伴独立复测了某次新提交，须另取得该版本的[复测记录与范围说明](docs/course/peer-bundle.md)。同样，T08 的两份独立意见只能由实际审题人提供。

## 保留的阶段记录

2026 年 11 月 17 日完成只读评价器、K1 至 K6 校准、四类故障演练与恢复，保留[首次漏检及修正](review/evaluator/README.md)。12 月 27 日的[六项增补及回归](evidence/recheck-20261227/README.md)对应 READ-21 至 READ-26。12 月 28 日的[公开主干复查](evidence/recheck-20261228/README.md)另外检查了交付原件、候选正文和两轮真实模型对照。
