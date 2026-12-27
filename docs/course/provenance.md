# 从交付清单核对 Git 中的开发轨迹

本次核查截至 [81d36b4](https://github.com/Moratti0828/zynlts/tree/81d36b441e18eb4e1692519b812b5823b8f12ec7)。沿第一父提交共 37 个提交。最早可见的是 [d80c5f9](https://github.com/Moratti0828/zynlts/commit/d80c5f9b0571f6c61a81cbb989d2d53acfe9e47a)，提交者时间为 2026 年 11 月 17 日 15 时 19 分（北京时间）。10 月的交付清单都从这次提交起可见。仓库中没有对应的 10 月逐次提交。

## 从完整克隆复核

在项目根目录用 Python 3.11 或更新版本运行。命令只读本地 Git 对象，不切换工作区、不执行旧代码、不拉取网络内容。

```sh
python3 -B -S scripts/verify_provenance.py --require-history
python3 -B -S -m unittest tests.test_provenance -v
```

[核查程序](../../scripts/verify_provenance.py)在每份报告首次出现的提交中读取报告原件。报告若注明源码版本 `git_head`，就比较该版本下同路径文件的原始字节。否则只能比较报告入库当时的文件。以下时间均由报告或提交自行记录，不能据此确定第一次推送、真实执行时间或作者身份。

| 材料内日期 | 报告首次入库及提交日期 | 比对版本 | 字节吻合 / 清单数量 | 还可核实什么 |
|---|---|---|---:|---|
| [10 月 11 日](../../output/delivery-manifest.json) | d80c5f9 · 11 月 17 日 | 入库时 | 94/109 | 14 份内容不同，1 份未入库。可按下文另核原始压缩包 |
| [10 月 13 日](../../output/platform-v2-verification-20261013.json) | d80c5f9 · 11 月 17 日 | 入库时 | 11/16 | 5 份前后端旧文件在本次范围内没有找到同路径同字节版本 |
| [10 月 20 日](../../output/delivery-20261020.json) | d80c5f9 · 11 月 17 日 | 入库时 | 12/12 | 9 份来源清单、报告、分析总表和平台状态 |
| [10 月 25 日](../../output/delivery-expansion-20261025.json) | d80c5f9 · 11 月 17 日 | 入库时 | 87/87 | 本表只查直接引用。连同分析总表内的文件，另有[103 份历史文件核查](../../evidence/recheck-20261227/history-integrity.log) |
| [11 月 17 日首轮](../../evidence/course-20261117/verification/verification.json) | d80c5f9 · 11 月 17 日 | 入库时 | 77/77 | 同次提交包含 EXP-001 协议与结果，不能单凭 Git 证明预注册 |
| [11 月 17 日第二轮](../../evidence/rubric-20261117/verification/verification.json) | 7ad4010 · 11 月 17 日 | 入库时 | 80/80 | 增加评价器、故障和恢复演练 |
| [12 月 6 日](../../evidence/selection-diagnostics-20261206/verification.json) | 1abc4d5 · 12 月 27 日 | 入库时 | 75/83 | 另 4 份在早期提交吻合，仍有 4 份无法按路径找回。无法证明 83 份代码曾在一次提交中同时存在 |
| [12 月 23 日失败](../../evidence/peer-round2-20261223/verification.json) | 1abc4d5 · 12 月 27 日 | 入库时 | 82/83 | 当时的 test_live_demo.py 版本没有找到 |
| [12 月 23 日复测](../../evidence/peer-round2-20261223-retest/verification.json) | 1abc4d5 · 12 月 27 日 | 入库时 | 83/83 | 保留同日首轮失败记录 |
| [12 月 27 日预算失败](../../evidence/release-20261227-first/verification.json) | f578ff6 · 12 月 27 日 | 0bf1de1 | 105/105 | 6 份日志中的 1 份随报告入库，其余 5 份首次在 0e835c2 吻合 |
| [12 月 27 日预算复测](../../evidence/release-20261227/verification.json) | 0e835c2 · 12 月 27 日 | f578ff6 | 105/105 | 4K 快速演示保留全文及预留量 |
| [12 月 27 日复查](../../evidence/recheck-20261227/verification.json) | 9b197be · 12 月 27 日 | 26231e3 | 132/132 | 新增干扰项对照、整库准入和跨进程恢复 |

`INVENTORIED` 表示已完成清点。逐项查看 `sources.exact`、`first_exact_elsewhere` 和 `unmatched_in_history`。后两项分别列出其他提交才能找到的版本，以及在本次历史范围找不到的版本。日志按报告入库时单独核对。历史报告记录的 `FAIL` 仍是当时的失败，不会因文件内容吻合而变成通过。

在浅克隆、无 Git 的压缩包或缺少指定祖先的副本上，脚本报告 `HISTORY_UNAVAILABLE`。默认返回 0 便于离线使用，带 `--require-history` 或 `--archive` 时返回 2。评阅者应看状态字段。

## 单独核对 10 月 11 日的原始交付包

持有同一原件的人可在本地追加以下参数。只核对清单和文件内容，不向磁盘解包，也不输出私有成员名称或文件内容。未持有原件时，请保留“未独立验证”的结论。

```sh
python3 -B -S scripts/verify_provenance.py --require-history --archive /path/to/reading-bench-delivery-20261011.zip
```

本组本地核对的压缩包 SHA-256 为 `a47ced1773f538564bf9c3ad7d5640f729b2ba7a73dfba3ae20f9fcccb27ce1b`。包内清单与 d80c5f9 收录的清单逐字节相同。清单中 109 个文件的长度和 SHA-256 全部匹配，缺少、不同及未列名的额外文件均为 0。清单本身单独核对。归档内容不一致或损坏时返回 1。

两次核对回答不同问题。109/109 表示现存旧包与其清单一致，94/109 表示首个 Git 提交中仍有多少份文件与旧包一致。不能把旧包的内部日期当作 Git 时间戳，不能由这次补查证明每一次早期修改和工作分工。
