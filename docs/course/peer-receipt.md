# 复测指定版本并交回技术记录

这份记录只覆盖 Reading Bench 的六项来件与补测、10 月归档和进程中断。旧版 [E8 回执](../../review/receipts/readingbench-recheck.jsonl)仍保留原件。此次复测不运行真实模型，不计时 EXP-001，也不给出分数。

## 复测方执行

双方先通过独立渠道确认 [GitHub](https://github.com/Moratti0828/zynlts) 的完整 40 位提交号。在信任的仓库根目录用 `git rev-parse HEAD` 核准版本。使用 Python 3.11 以上版本和 Git，无需安装第三方库。工作区应干净，临时数据库由脚本自动隔离。

```sh
python3 -B -S scripts/peer_receipt.py run --output var/peer.json
```

也可以在命令后加 `--target 完整提交号`，检出错误版本时立即终止。预期退出 0，显示 `LOCAL_CHECKS_PASSED`。执行前后均检查 Git 状态。若已修改受控文件、存在未忽略的新文件、检查发生错误或指定文件已存在，命令返回非零。保留原记录，再次执行请换新文件名。诊断失败时可单独运行以下脚本，在本地查看详细输出。

| 脚本 | 验收范围 |
|---|---|
| [verify_peer.py](../../scripts/verify_peer.py) | 16 个收到的案例及 10 个补充检查。23 次运行、1,862 条回答的既有指标应无差异 |
| [verify_expansion_delivery_20261025.py](../../scripts/verify_expansion_delivery_20261025.py) | 103 个历史文件的摘要与交付清单一致 |
| [test_process_recovery.py](../../tests/test_process_recovery.py) | [四个进程退出位置](process-recovery.md)和异常快照隔离，使用临时 SQLite 和模拟端 |

成功时只交回 `var/peer.json`。它包含提交号、干净工作区声明、系统类型、Python 版本、UTC 完成时间、关键文件指纹、计数与规范化输出摘要。不会复制用户名、绝对路径、试审材料、模型回答或详细日志。复测方另行保留本机日志。记录置于已忽略的目录，未自动发送。

## 接收方静态核对

在有对应 Git 对象的仓库根目录，将示例中的 `完整提交号` 换成双方先前约定的值。不要直接从来件复制目标版本。命令允许核对历史提交，无需切换当前分支。

```sh
python3 -B -S scripts/peer_receipt.py check var/peer.json --target 完整提交号
```

退出 0 和 `STATIC_MATCH` 表示回执中的技术断言与指定提交的 Git 原件、已知 E8 版本和预期输出相符。核对过程只按固定清单读取本地 Git 对象，不执行旧代码或来件指令。缺少目标对象、回执超过 32 KiB、重复字段、摘要变化、布尔值与数字混用等都会拒绝。该版要求目标提交已经包含四个进程退出测试及相同的原件版本。不满足时请核对实际检出范围，不能套用新版回执。

**来源确认由人完成。** 文件摘要只能发现内容差异，记录也可能由他人自行构造。两条命令均保留 `identity_verified=false`、`peer_signoff=null`。接收方须另核对伙伴提交或本人回传的来源、时间、实际运行范围及差异说明，才能在[双向时间线](../../review/README.md)登记真实复检。本组自测和 CI 生成的记录均只作技术自检。
