# 12 月 27 日从干净克隆验收

在独立本地克隆执行 `python -B scripts/verify_course.py --output evidence/release-20261227`。使用 Python 3.12.16 和 Node.js 26.13.0，数据库为临时目录。源文件摘要、每步退出码、耗时与日志摘要见[机器记录](verification.json)。后续仅增补证据和说明时，以该文件列出的源码摘要核对。

| 核查 | 结果与记录 |
|---|---|
| 首次克隆 `0bf1de1` | [144 项中有 1 项失败](../release-20261227-first/python-tests.log)，4K 中文单题超出开发预算。保留[首次报告](../release-20261227-first/verification.json) |
| 修复后新克隆 `f578ff6` | [144 项 Python 测试通过](python-tests.log)，[演示页 14 项](demo-frontend.log)及[题库与选题 13 项](reference-frontend.log)通过 |
| 伙伴回归 | [16 条来件行为、10 条补充检查](peer-regression.log)一致。23 次历史运行共 1,862 条作答，旧指标字段变化 0 条。保留 218 条响应错误 |
| 归档与演练 | [103 个历史文件](history-integrity.log)摘要相符，[4 处受控故障](defense-drill/result.json)全部检出并验证恢复 |
| 隐藏集负例 | 以开发库运行下方命令，[预检拒绝全部 40 篇公开材料](development-exclusion.json)，按预期退出 1 |

```sh
python scripts/audit_hidden_bank.py --bank data/annotation/dev-collection40-20261025.json --require-ready
```

单独进行的本机浏览器检查使用临时数据库。在 `#v2experiment` 选择开发库前两篇各自的 q01，预览列出不同的文章 ID，摘要显示两篇两题。把上限从 16 改到 1，页面显示超限并禁用启动。在 `#archive:errors` 核对 218 条错误、206 条冲突及 74/132 分组，进入不可答组第一条查看原回答。独立试审 A 空表可从第二题跳回第一道漏填项，保持 0/16。未替审题人填写或提交。

本次没有调用受试模型。上述自测、[同伴在 12 月 23 日补丁上的复测](../../review/findings.md)和 GitHub Actions 各自独立。隐藏集、人审和模型效果仍需另行核验。
