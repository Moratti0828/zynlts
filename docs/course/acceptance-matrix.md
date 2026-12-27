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

原规格对应的自动检查覆盖：READ-02/03/04/05/06/07见 test_contract.py；READ-08见test_experiment_v2.py、test_live_demo.py。READ-01的真实推理仅由历史run输出支持，本次离线测试中的fake模型不能计作真实调用。Python回归证据必须结合exit_code与日志看，不能只读报告结论。
