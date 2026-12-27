# 验收矩阵增补

READ-01—08 的 GWT 见 [原规格](../specification.md)。旧归档按原评分版本复算。下表列出新增验收要求。

| ID | Given / When / Then | 验证 |
|---|---|---|
| READ-09 | Python低于3.11 / 导入后端 / 明确报版本要求；支持版本正常启动 | backend/__init__.py；本轮启动检查记录 |
| READ-10 | 多参考别名与重复token / 候选F1评分 / 与保留原实现逐项完全一致 | test_short_f1_equivalence.py；EXP-001逐项输出 |
| READ-11 | 新机器与空状态 / 执行课程检查 / 不依赖旧数据库或本地权重，保留日志/退出码 | scripts/verify_course.py；CI |
| READ-12 | 已存在实验输出目录 / 重跑比较 / 拒绝覆盖；失败不能伪装PASS | compare_short_f1.py使用exist_ok=False；错误和状态写入result |
| READ-13 | 多篇文章共用题号时，指定文章与题号只执行对应题；显式选三题且上限二题时，建单前拒绝。预览、执行与导出的有序题对一致 | test_experiment_v2.py、test_model_matrix.py、test_public_reference_frontend.js |
| READ-14 | 对 10 月 25 日归档的 218 条响应错误按原文可答性、拒答声明和冲突字段回查；逐题原始得分可核对 | test_archive.py 对照 206 条冲突及原始运行 |
| READ-15 | 对同题调换备选链及链内段落顺序，最高 F1 并列时按段落 ID 字典序选同一条链。选中链、并列数、精确率和召回率稳定 | test_benchmark_v2.py、review/round-2/check.py |
| READ-16 | 外部评分与在线解析共用五字段校验。违规作答保留计划分母、计失败，排除于 Brier 有效样本。旧版按版本只读复算，混合评分版本拒绝合并 | test_benchmark_v2.py、test_expansion_analysis.py、review/round-2/archive_check.py |
| READ-17 | 来源题库、模型摘要、提示版本在批量建单前变化时拒绝。精确题对、同名筛选和自动模式都预览，导出摘要须与计划一致 | [批量测试](../../tests/test_model_matrix.py)、[导出一致性](../../tests/test_expansion_analysis.py) |
| READ-18 | 回执仅核对历史原件，当前版本分别比对 16 条行为、10 条补测与全量归档。任一差异或缺行退出非零 | [自动检查](../../scripts/verify_peer.py)、[差异反例](../../tests/test_verify_peer.py) |
| READ-19 | 同一审题人重复、仲裁字段为字符串、过期题单、缺回执、公开来源重合均无法作为合格证据。空表无金标，回执只在本地生成 | [正式资格](../../tests/test_formal_admission.py)、[盲审](../../tests/test_human_review.py)、[网页](../../tests/test_review_form.py)、[隔离与配额](../../tests/test_hidden_bank.py) |
| READ-20 | 中英文拒答与完整引用格式不含金标，旧提示词只读复算，不混合版本。4K 中文单题须在完整原文及原预留量下可用。重复 JSON 键不得悄悄取末值 | [提示词](../../tests/test_experiment_v2.py)、[预算](../../tests/test_live_demo.py)、[解析](../../tests/test_response_json.py) |
| READ-21 | 同一选择题倒序存储选项时，模型与新盲表仍按同一标签顺序展示。两种模式均无针对单题的拒答指令 | [共用题面](../../tests/test_question_text.py) |
| READ-22 | 从原库生成试审版时，正文、证据、正确项含义和题序不变。拒绝金标替换、改错语种或引入重复选项 | [派生检查](../../tests/test_development_variant.py) |
| READ-23 | 从整库删除一题、混入公开 URL 或出现同篇重复题时，不授予正式资格。命令行、创建和恢复路径一致 | [整库准入](../../tests/test_hidden_bank.py) |
| READ-24 | 在模拟请求交给服务前、收到后、首题和末题落盘后分别退出。重启后每题只计一次，未知的在途尝试保留 | [跨进程场景](../../tests/test_process_recovery.py) |
| READ-25 | 证据含重复键、非有限值或嵌套类型混同时，即便摘要一致也不得通过。空测试或跳过项不得算全量通过 | [评价器](../../tests/test_evidence_reviewer.py)和[验收工具](../../tests/test_course_verification.py) |
| READ-26 | 改动 EXP-001 任一轮的输出、成本、顺序或采用结论，复核必须失败 | [原始记录与反例](../../tests/test_short_f1_equivalence.py) |

原规格对应的自动检查覆盖：READ-02/03/04/05/06/07见 test_contract.py；READ-08见test_experiment_v2.py、test_live_demo.py。READ-01的真实推理仅由历史run输出支持，本次离线测试中的fake模型不能计作真实调用。Python回归证据必须结合exit_code与日志看，不能只读报告结论。
