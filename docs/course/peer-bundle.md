# 一个命令完成修复复测和原版计时

复测方在自己的机器上执行。先按[技术回执](peer-receipt.md)检查约定版本的 Q1 至 Q6、历史记录和进程中断，再按[11 月方案](../experiments/EXP-001-protocol.md)测量短答 F1。两个检查使用不同版本的源文件，回传材料会同时标明。使用 Python 3.11 以上和 Git。无需安装第三方包、联网、GPU 或模型。进程恢复测试需要允许本机回环通信。

## 复测方

从可信的完整 Git 克隆进入仓库根目录。双方先通过独立渠道确认目标提交的完整 40 位小写 SHA。用 git rev-parse HEAD 对照，并检查工作区干净。请将以下命令中的“完整提交号”替换为约定值。

```sh
python3 -B -S scripts/peer_bundle.py run --target 完整提交号 --output var/peer-bundle
```

Windows 可将 python3 换成 py -3.12。输出必须是 var 下一个新的一级目录，脚本不覆盖已有记录。成功时显示 LOCAL_CHECKS_PASSED。请保留原件，仅将以下三个 JSON 文件作为一组交回。操作人、复测范围与意见由本人另行说明。

| 文件 | 如何核查 |
|---|---|
| receipt.json | 16 项来件、10 项补测、103 个历史文件、4 类中断与恢复，以及本次提交和完成时间 |
| result.json | 26 组合成输入、6 次运行的 3,120 个输出、耗时、错误与采用决定。环境只保留 Python 版本、系统类型和架构类别，异常详情改用固定错误标记 |
| manifest.json | 两个文件的 SHA-256、约定版本、原实验版本和未签收声明 |

脚本从 [d80c5f9](https://github.com/Moratti0828/zynlts/tree/d80c5f9b0571f6c61a81cbb989d2d53acfe9e47a) 读取固定的结果原件，先校验其 SHA-256，再逐份校验计时脚本、两种实现和协议。四份文件只写入临时目录。原版计时在独立 Python 进程中执行，不切换当前分支。浅克隆若缺失对象，请先取得完整历史。

## 接收方

在自己的可信克隆根目录执行。把三个收到的文件单独放在 var/received 下。只使用双方事先约定的目标提交号，勿从来件生成命令。

```sh
python3 -B -S scripts/peer_bundle.py check var/received --target 完整提交号
```

核验读取回寄文件、约定版本的 Git 对象与固定原件，使用本地可信评分实现复算结果，不执行来件、历史源码或新计时。计时时间须在同机生成回执之后，系统与 Python 版本须一致。额外文件、文件替换、缺项、重复字段、判分或成本结论不一致都会阻止通过。

- STATIC_MATCH 表示回寄内容与指定版本和协议一致。摘要不能证明身份或独立执行，程序始终保留 identity_verified=false 和 peer_signoff=null。
- 若候选耗时中位数不低于原方案，decision 为 retain_baseline_or_investigate。只要逐项输出和记录符合协议，计时结论不同仍可通过核验。请如实保留结果。
- NOT_VERIFIED 表示现有材料未通过。计时脚本若产生失败报告，result.json 会保留失败状态和各轮结果。中断后已有的文件照原样保留，残缺目录不能视为成功。诊断时可分开运行[技术回执](peer-receipt.md)和[计时核对](exp001-reproduction.md)，重试请换目录。
