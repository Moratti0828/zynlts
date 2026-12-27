# 8分钟展示与个人练习

这是一份练习提纲，不是已完成的个人答辩记录。先用自己的话练，再打开对应代码/原始结果；不知道的地方说明未验证。

## 展示顺序

| 时间 | 要解释的内容 | 打开的证据 |
|---|---|---|
| 0:00—1:00 | 平台解决什么问题、适用范围与三个不变量 | Global.md、specification.md |
| 1:00—2:30 | 请求从创建到导出的路径；金标为何不会发给模型 | backend/experiment_v2.py的create_run/messages/execute_run；test_public_prompt_does_not_leak_gold_or_review_metadata |
| 2:30—4:00 | 现场一次故障演练：正常通过→故障被抓→恢复通过 | 运行下方drill，打开M3或M4三段日志 |
| 4:00—5:00 | 一次恢复：已完成项不重复，外部未知请求留attempt | test_unknown_inflight_attempt_survives_resume_and_new_result_is_linked；drill输出 |
| 5:00—6:00 | 工程实验的比较与成本；为什么不能推断整个系统提速 | EXP-001六条运行、协议和ADR-002 |
| 6:00—7:00 | 评价器如何区分已知失败、缺证据和不适用 | review/evaluator；K2/K3/K5/K6测试 |
| 7:00—8:00 | 现场解释为什么三选二应拒绝、如何确认没入队 | [六项修复与回执](../../review/findings.md)、[隐藏集未就绪](../course/hidden-bank.md) |

```sh
.venv/bin/python scripts/course_defense_drill.py --output evidence/my-live-rehearsal
```

该命令不下载模型，不接触真实数据库；固定白名单本地测试，注入只存在内存，记录明确写作模拟。若老师要求真实推理，需预先准备模型服务；无模型时说明只演示工程路径，不能拿模拟回答冒充推理。

## 用一道错例说明严格计分

用[同题作答页面](../../evidence/dev-pair-01/README.md)筛选英文数值题，打开美国人口普查局材料 q01。先向听众展示试审版回答里的数值和单位，再对照金标草稿。数值字段写成 31%，单位又填了 %，严格格式要求数值 31 与单位 % 分开。现场说明为何保留这次失败，以及格式识别和阅读能力的区别。

两版均答对 18/32，但可答题答案和证据同时正确只有 3/24。两者的分母与判分条件不同。四篇材料、一个模型、两个同时变化的因素不足以支持正式排名。回答提速问题时另用[原版跨机计时](../course/exp001-reproduction.md)，避免把评分耗时解释为模型推理速度。

## 五道自测题（先答再核验）

1. 一题正确、一题超时，准确率是多少？为什么不能只统计成功题？核验test_request_errors_remain_in_accuracy_denominator。
2. “red red red blue”对“red blue”的F1为什么是2/3？词序/否定变化为何不能只看F1？核验test_benchmark_v2.py。
3. 输入恰好达到预算和多1 token时分别怎样？能否直接截断正文？核验test_token_budget.py的test_boundary_and_no_truncation。
4. 请求已发出但服务重启，为什么不能说“没执行过”？续跑怎样保留原attempt？核验experiment_v2.resume_run及对应测试。
5. 看到记录的status=PASS，凭什么只能给STATIC？如何才算伙伴REPRODUCED？解释Hash完整性与来源真实性的差别。

## 可练的现场变更

练习A：把预算fixture减1，先写预期拒绝，再运行，最后恢复。练习B：增加一个否定词，比较严格答案与词重叠F1；说明为什么不能修改金标迁就输出。练习C：构造错版本证据，预测评价器的状态及最小补查。

每次自己记：初始commit、预判、实际操作、结果路径、差异原因、如何恢复、用时。不要直接将此提纲填为“已独立完成”。单人组不虚构两人轮换，老师如要求实现/核查阶段说明，可展示本人分时完成的真实记录。

## 从真实反例解释设计取舍

- **最初要测阅读，为什么先做无文章对照？** 旧题面只靠拒答词和问号就能分对 320 题。展示[同一规则的新结果](../course/shortcut-audit.md)，指出误拒 107 道。再解释为何仅修改提示词仍会留下选项长度线索。试审版由已知题改写，仍须独立审题。
- **同一题会不会收费两次？** 打开[四次中断的回执](../course/process-recovery.md)。模拟端收到三次请求但只有两道题计分的场景，说明平台能保证的范围。
- **如何向对方解释判断？** 先展示 [RB 六个问题](../../review/findings.md)的原始来件，再切到 [SV 三轮复检](../../review/sparsevision.md)。用 46/70 说明收益达标，再用约 68% 对照 50% 耗时上限，解释为何仍保留 NO-GO。区分对方已修复的 Q13 和仍无回执的 Q14。
