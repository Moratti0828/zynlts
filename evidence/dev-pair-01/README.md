# 题面改写能让模型多答对几题？

**本次多答对 0 题。** 同一模型读完四篇文章，两版都答对 18/32，且答对的是相同的题。28 对输入有变化，其中 19 对原始回复发生变化。4 对相同输入的原始回复完全相同。仅凭这批开发题，无法判断换一批文章后的效果。

| 指标 | 原题面 A | 中性题面与修改干扰项 B |
|---|---:|---:|
| 中文严格正确 | 10/16 | 10/16 |
| 英文严格正确 | 8/16 | 8/16 |
| 选择、短答、数值正确 | 15/16、3/3、0/5 | 15/16、3/3、0/5 |
| 不可答题正确拒答 | 0/8 | 0/8 |
| 可答题答案和证据同时正确 | 3/24 | 3/24 |
| 响应格式或字段冲突，计错 | 1/32 | 2/32 |

中国科学院材料 q08 的 B 版同时输出了拒答和非空答案。美国人口普查局材料 q08 的两版同时给出拒答、答案和证据。另看同篇 q01，B 版将百分号写入数值和单位两个位置，严格数值匹配失败。保留原判分，以便区分格式与求解问题。[原始回答](rows.jsonl) · [逐组计数](report.json) · [题目来源与金标草稿](../../data/annotation/dev-collection40-20261025.json)

## 不调用模型的核对方法

在仓库根目录运行。第二行创建离线单页，可以按语言、题型和对错查看题面、原文、草稿答案、证据与原始响应。已有同名文件时换一个名字。

```sh
python3 -B -S scripts/paired_pilot.py verify evidence/dev-pair-01
python3 -B -S scripts/render_paired_pilot.py evidence/dev-pair-01 --output var/pairs.html
```

[推理前的方案与脚本](https://github.com/Moratti0828/zynlts/tree/d8fd21f)确定样本、计分与运行顺序。[运行计划](plan.json)记录模型与题库摘要、时间、依赖和参数。每题按 AB、BA 交替顺序，两版均给出文章。仅此一个模型，未做无文对照。开发题已公开且未完成人审，同时改动了题干与干扰项，不能分离各项效果。该结果不用于排名或选版。

2026 年 12 月 27 日以 Ollama 0.13.5 单并发运行，四线程，单独启动 CPU 实例，服务日志记录 CPU 加载。64 次生成结束原因全部为 stop，累计调用约 388 秒。用推理前固定的分词器重新渲染，64 条输入的摘要和令牌数均与记录相符。[原生模板复核](native-check.json) · [完成标记](complete.json)

默认离线检查重建消息、校验顺序和预算、重算全部判分与分组，并核对归档的模板复核记录。要亲自重算原生模板，需要下述两份分词器文件。此过程不需要模型权重。

## 独立核对原生输入

安装 requirements-tokenizer.txt 后，在空目录名下操作。首条命令从指定版本下载两份分词器文件，已有原文件时可直接从第二条开始，将 source 改为本地目录。原清单含 10 月的下载时间，重新下载会生成另一个摘要。恢复命令先按原清单核对两份文件的长度和 SHA-256，再向新目录写入匹配的文件与归档清单，保留本次下载记录。

```sh
python3 scripts/freeze_tokenizer.py --repo Qwen/Qwen2.5-1.5B-Instruct --revision 989aa7980e4cf806f80c7fef2b1adb7bc71aa306 --dest var/qwen-download
python3 -B -S scripts/paired_pilot.py restore-tokenizer --source var/qwen-download --dest var/qwen-pinned
python3 -B scripts/paired_pilot.py verify evidence/dev-pair-01 --tokenizer var/qwen-pinned
```

确需重新推理时，另备摘要与计划一致的模型，在独立的本机端口启动只用 CPU 的服务，设置单并发。原运行设置 CUDA_VISIBLE_DEVICES=-1、ROCR_VISIBLE_DEVICES=-1、OLLAMA_NUM_PARALLEL=1。确认服务报告 CPU 加载后，按[固定方案](../../docs/experiments/DEV-PAIR-01.md)运行，将分词器指向 var/qwen-pinned，并使用新的输出路径。脚本校验模型摘要，执行设备由服务端控制。新输出按实际情况单独保存。
