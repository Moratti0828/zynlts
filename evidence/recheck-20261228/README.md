# 12 月 28 日公开主干复查

[代码版本 918290f](https://github.com/Moratti0828/zynlts/tree/918290fcf8cc90cba4f4c9ccf6b432bc959ad864) 的干净克隆通过全部 21 组检查。含 261 项无跳过的 Python 测试、两套前端检查共 32 项、103 个历史文件和 4 类模拟故障。此处保留[验收报告](verification/verification.json)及其所列全部日志。校验这份存档的程序在验收完成后加入。后续提交的测试数与运行结果请看对应的 [GitHub Actions](https://github.com/Moratti0828/zynlts/actions/workflows/verify.yml)。

| 评阅问题 | 可复查的结果 | 范围 |
|---|---|---|
| 公开库是否合入来件对应的补丁？ | [从两个提交重建](verification/peer-history.log)得到 18 个文件、112,764 字节，摘要一致。当前实现通过 [16 项来件与 10 项补测](verification/peer-regression.log)，1,862 条记录原有指标未变 | 来件覆盖历史补丁。新版的结果由本组复跑 |
| 改动能否追到实现和测试？ | [10 月交付记录](../../docs/course/milestones.md)补齐 5 份旧文件的摘要关联。[逐次提交](verification/iteration-history.log)在原评阅后至 601262a 有 37 次涉及实现，之后至 918290f 又有 12 次，其中 10 次同改测试 | 10 月原件由持包者核验，Git 增量集中在期末 |
| 预览正文后能否查到首发日期？ | [402 个详情接口](verification/candidate-previews.log)全部读到与记录一致的正文。95 篇从清单恢复预览。[日期原件](../../docs/course/source-dates.md)中有 39 条明确首发字段，94 条只有目录日期 | 可预览不表示有独立审题记录、授权或隐藏测试资格 |
| 模型能否在限制编号后选对段落？ | [新对照](../dev-id-02/README.md)的证据完全匹配从 2/24 提至 6/24，严格答案均为 16/32。[原题面对照](../dev-pair-01/README.md)的严格答案均为 18/32 | 两轮共 128 次真实调用，各自使用四篇公开开发材料。离线复查不再调用模型 |
| EXP-001 能否按旧版重现？ | [原版 Linux 记录](verification/exp001-original.log)和[后续托管记录](verification/exp001-hosted.log)各核对 3,120 项输出。[复测工具](../../docs/course/peer-bundle.md)可提取固定版本重新计时 | 仅测短答 F1。自动化运行不能证明伙伴独立执行 |
| 三轮交叉检查留了什么？ | [双方往来](../../review/README.md)按项目与版本区分。[SV Q14](../../review/sv-q14/current.md)已核对三个公开文件，保留了历史测试与边界计算 | 未收到 Q14 的对方意见，未将本组复核当作对方回复 |

## 一分钟验证归档

在完整 Git 克隆的根目录执行以下命令。仅需 Python 3.11 以上与 Git。程序核对固定报告摘要以及 21 个文件的原始字节，再从 918290f 读取报告列出的全部 199 个 Git 文件，逐一比对路径与 SHA-256。仅有源码压缩包时可省去 --history，此时输出的 verified_git_inputs 为 null。

```sh
python3 -B -S scripts/verify_recheck.py --history
```

[测试日志](verification/python-tests.log)中的 Run JSON export hash mismatch 来自篡改后必须拒绝的用例，该用例随后显示 ok。[故障演练](verification/defense-drill.log)保留检出数量。要看完整故障堆栈，可按[仓库说明](../../README.md#无-gpu-的完整验证)实际运行验收，打开输出目录的 defense-drill/result.json。

## 独立复测

在完整干净克隆中，按[复测说明](../../docs/course/peer-bundle.md)对双方约定的版本运行。GitHub Actions 同时对本次提交和 11 月版本计时并上传原件。验收日志校验只能说明记录与相应文件一致。复测人的身份、执行范围及独立意见需另行确认。
