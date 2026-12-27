# 从提交记录到实际作答，六项复核

从公开主干 [81d36b4](https://github.com/Moratti0828/zynlts/tree/81d36b4) 开始。下表列明各项证据能支持的结论和仍待核实的事项。对方的旧报告、双方确认的往来与本组补查分开保留。

| 问题 | 已核实 | 还缺什么 |
|---|---|---|
| 早期资料能否追到原件？ | [12 份记录](../../docs/course/provenance.md)逐项定位到 Git 对象。10 月旧包与清单相符 109/109，首次入库时同路径相符 94/109 | 缺少逐次开发提交。原包由本组本地核验，其他人需持有相同原件才能重验 |
| 工程实验能否在另一台机器重现？ | [原版异机计时](../../docs/course/exp001-reproduction.md)和 GitHub Actions 的后续版本均与 11 月各 3,120 个输出相同。三次候选中位耗时都较低 | 对方在独立副本执行原协议并交回实际结果 |
| 题目和金标由谁核对？ | [盲审表](../../docs/course/human-review.md)可保存与恢复未签署草稿。[分歧清单](../../docs/course/adjudication.md)要求两份不同的完整回执 | 真实独立审题、分歧裁决与版本封存尚未完成 |
| 新题面能否改善作答并用于正式排名？ | [真实配对](../dev-pair-01/README.md)两版均答对 18/32，严格答案没有增益。[402 篇候选](../../docs/course/hidden-bank.md)逐篇核对后，有完整日期字段且全文长度适合的剩中文 0 篇、英文 30 篇 | 还需核实首发时间、权利和同源簇，另建并审核 100 篇 800 题未见集。公开开发题不能转用 |
| 旧回执覆盖当前版本吗？ | [已有回执](../../review/findings.md)覆盖 12 月 23 日补丁。[新回执工具](../../docs/course/peer-receipt.md)绑定完整提交号并核对六项来件与补测、历史记录和恢复行为 | 本组运行只算自测。需要伙伴提交指定版本的记录，并另行核实执行身份 |
| 对方 Q14 复核到哪一步？ | [独立复算](../../review/sparsevision.md)重建 20 个历史合成条件。2 个与精确阈值不一致，1 个影响总判定 | 仍待对方反馈，并由本人审阅评语和分数。合成案例不能代替真实数据集结果 |

## 从干净克隆复查

[验收报告](verification/verification.json)对应 [1507629](https://github.com/Moratti0828/zynlts/tree/1507629)。14 个检查环节通过，含 216 项 Python 测试且无跳过、两套前端检查共 29 项、103 个历史文件和 4 类故障演练。报告保留 165 个输入文件的摘要，逐项退出码、耗时及日志摘要可查。当前目录收录该版本的原始验收输出。真实推理记录另见上表，运行验收本身不发起模型调用。

使用 Python 3.11 以上、Git、Node.js 和 requirements-tokenizer.txt 中的依赖。在仓库根目录执行以下命令，输出必须使用新目录。

```sh
python3 -B scripts/verify_course.py --history --output var/strict-check
```

普通源码包或浅克隆请去掉 `--history`。这样会省略旧交付溯源、原版 Linux 计时核对以及 GitHub Actions 版本计时核对三项。若只看改写的题目，可直接用标准库生成离线页面。

```sh
python3 -B -S scripts/render_paired_pilot.py evidence/dev-pair-01 --output var/pairs.html
```
