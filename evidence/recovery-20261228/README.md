# 从缺失原件到正式结果的复查

[4e661de](https://github.com/Moratti0828/zynlts/tree/4e661deef3ec3f3f69e27018d25b57843b11eacd) 的原有 22 组检查都通过，仍有两类问题。10 月语料交付清单内的 283 个原件在公开库中缺失。保存了所有题目行的任务有时还未正常完成，却已带有正式评测标记。本次增加源文件核查与最后一题的错误场景。

[680a590 的完整克隆](https://github.com/Moratti0828/zynlts/tree/680a59063e1ef3a208e85e9bd2e95cafd4e9f3fb)通过 26 组检查，含 292 个无跳过 Python 测试和两套前端检查共 32 项。[报告](verification/verification.json)记录 213 份输入摘要、命令、退出码、耗时和 26 份原始日志的摘要。后续提交另见 [GitHub Actions](https://github.com/Moratti0828/zynlts/actions/workflows/verify.yml)。

## 从任一问题开始复核

| 要核实的事实 | 验证方法与结论 |
|---|---|
| 10 月的应用版本能从公开库还原吗？ | [还原日志](verification/milestone-bytes.log)逐一比对两个历史版本。10 月 13 日验收的 16 项中，11 项取自第一次 Git 提交，另 5 项使用原包中的[应用差异](../../docs/course/milestones.md)还原。未改写 Git 历史 |
| 缺失原件是否恢复？ | [清单核对](verification/corpus-delivery.log)从 1,371/1,654 提至 1,654/1,654。恢复的 95 份文本、94 份 HTML 和 94 份元数据共 18,416,502 字节，逐一核对原摘要。全部 [402 个接口](verification/candidate-previews.log)使用独立正文，不再依赖清单预览 |
| 数据与作答能追到哪一级？ | [逐题复算](verification/sample-trace.log)覆盖 4 份文章原件、43 段、32 题、27 套证据、64 条真实历史响应。[实例](../../docs/course/sample-trace.md)展示如何从原表核对数值答案，以及编号正确但证据选错的情况 |
| 最后一题失败、取消或正常完成会怎样？ | [前后测试](../terminal-state/README.md)均保留 800 行，修复后只有正常完成的测试任务能标为正式。这里使用合成数据，只验证系统行为 |
| 如何阻止一批盲审冒充整库？ | [分批工具](../../docs/course/human-review.md)核对批次和槽位。按[全库统计](../../docs/course/adjudication.md)检查重复覆盖、漏题、回执与仲裁状态。人审仍为 0 |
| 对抗用例真的能发现旧错误吗？ | [同一组探针前后结果](verification/peer-sensitivity.log)重现旧回执 20 行。26 条行为中 16 条输出变化、10 条保持一致，见[变化解释](../../review/findings.md)和[双向验证索引](../../review/verification-map.md) |

## 只用标准库复查四个新增环节

完整克隆后在根目录执行。前两条静态核对，第三条按保存的答卷重算。第四条会在独立的临时目录中运行经过固定摘要核对的 4359717 项目代码，使用合成输入与原有记录。均无需 GPU、模型或联网。

```sh
python3 -B -S scripts/rebuild_milestones.py
python3 -B -S scripts/check_corpus_delivery.py
python3 -B -S scripts/trace_examples.py --details
python3 -B -S scripts/peer_sensitivity.py
```

恢复文章页有助于复查资料来源，目前[明确首发字段](../../docs/course/source-dates.md)仍只有 39 条。隐藏集需要独立材料、权利核对与人工审核。第二轮模型对照的真实响应在此前已经取得，本次使用归档复核。对方实测范围仍限其实际回执。
