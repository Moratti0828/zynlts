# 候选材料的日期能追溯到哪里？

**402 条登记日期均可在现有归档中定位，只有 39 条的接口明确标出本站首发。** 其余 363 条可定位到文章或接口的发布日期。此前只有目录记录的 94 条现已找回文章页。发布、更新和首发三者分别记录。

| 范围 | 明确首发字段 | 文章或接口发布日期 | 仅机构目录 | 合计 |
|---|---:|---:|---:|---:|
| 中文全部 | 0 | 168 | 0 | 168 |
| 英文全部 | 39 | 195 | 0 | 234 |
| 中文排除公开重合且全文符合长度 | 0 | 133 | 0 | 133 |
| 英文排除公开重合且全文符合长度 | 30 | 174 | 0 | 204 |

后两行是前两行的子集，沿用[候选池清查](hidden-bank.md)的筛选条件。恢复的 94 个页面中，国家统计局 40 个、生态环境部 29 个、文化和旅游部 23 个、中科院 2 个。连同已有的 36 篇，现有 130 篇可按文章页与目录交叉核对。以上均未完成人工复核，未更改首发字段。正式入选还需通过[整库审核](hidden-bank.md)。

## 复现和定位

在完整的仓库文件目录运行，Python 3.11 以上，无联网或推理。[脚本](../../scripts/source_dates.py)核对归档字节的 SHA-256 并重新读取日期。[汇总](../../evidence/source-dates/summary.json)记录五批采集清单摘要和逐篇定位清单的摘要。缺少可用证据、快照被修改、日期冲突或与已存汇总不符均会失败。

```sh
python3 -B -S scripts/source_dates.py --check evidence/source-dates/summary.json
python3 -B -S scripts/source_dates.py --show en-govuk-0efb1164b746
python3 -B -S scripts/source_dates.py --show zh-mee-6094a5339838
python3 -B -S scripts/source_dates.py --queue ../source-date-locators.json
```

最后一条可选，只写入新文件。按 candidate 与候选来源清单关联。primary 表示文章或接口的日期位置，listings 列出机构目录的行，updates 单列修改日期。路径相对仓库根目录，行号从 1 开始。单行 JSON 使用字段路径，数组下标从 0 开始。public_overlap 非空表示需排除，possible_bins 为空表示全文不在规定长度内。

## 三个可核对的例子

- [英国政府内容接口](../../data/candidates/20261011-source-discovery/snapshots/en-govuk-0efb1164b746.api.json)的 first_published_at 为 9 月 18 日，public_updated_at 为 10 月 5 日。取发布方当地日期，保留两个字段。共 120 条提取了修改字段，33 条修改日与发布日不同，分别为美国人口普查局 17 条、NASA 14 条、英国政府 2 条。
- [中科院文章页第 10 行](../../data/candidates/20261011-source-discovery/snapshots/zh-cas-001ccd66ec38.html#L10)的 PubDate 与[目录第 1138 行](../../data/candidates/20261011-source-discovery/discovery-pages/cas-409052eaeb14.html#L1138)均为 9 月 28 日。两处一致仍无法排除更早的刊载。
- 生态环境部的一条记录同时见于[第一份目录第 346 行](../../data/candidates/20261011-source-discovery/discovery-pages/mee-844f6f1e617a.html#L346)与[另一份目录第 298 行](../../data/candidates/20261011-source-discovery/discovery-pages/mee-0272fab57d39.html#L298)。两次均为 9 月 6 日，按一篇计。可以与[恢复的原文第 13 行](../../data/candidates/20261011-source-discovery/snapshots/zh-mee-6094a5339838.html#L13)交叉核对。

目录核对仅接受同一列表项中的唯一链接及明确日期，按完整网址关联，忽略网址内嵌日期。NASA 条目须与原始 HTTP 响应中相同 ID 的完整对象一致。美国地质调查局只取文章署名栏日期，避免误采相关文章的时间。提取规则只覆盖本次归档涉及的页面结构，换站点或版式须重新核对。

可先查 133 条符合长度且未命中公开排除项的中文材料。需要单独核实更早发表、转载、授权和同源关系。日期线索不能代替人工审题，公开开发题仍不进入隐藏集。

## 在工作台逐篇复核

启动工作台，进入[题库 → 题库建设](http://127.0.0.1:8787/#library:workspace)，点击“核对日期出处”。页面先核对 402 条原件的摘要、证据位置与候选版本，再提供交叉筛选。选择“待核中文文章页”可找到 133 篇未命中公开排除项、全文长度合适且具备文章页发布日期的材料。每条证据可跳到归档原件的对应行。修改日与发布日期不同的 33 条记录可另行筛选。

旧版缺少 95 份独立文本，曾通过清单正文恢复预览。当前从原部署包中恢复了上述 95 份文本、94 份原始 HTML 和 94 份元数据，各自匹配首次入库时已有的[部署清单](../../output/server-v2-corpus-20261013.tar.manifest.json)。网页只作为原始字节读取，核查源码时可用纯文本方式打开。预览仍先检查路径和文件类型。独立文件缺失且清单保存了同一摘要的全文时，才在只读预览中使用清单正文。已有文件超限、损坏或与登记摘要不符都会拒绝显示。历史建库脚本仍要求独立的文本文件，预览不会重写缺失的文件，也不改变审题、授权或冻结状态。

[逐篇接口实测](../../evidence/source-dates/previews.json)中，402 篇均来自独立文本，未使用清单正文代替。正文副本与首发日期证明是两类材料。以下命令在临时本机服务上逐个核对 402 条详情、来源与正文摘要。只输出统计，不调用模型。

```sh
python3 -B -S scripts/verify_candidate_previews.py
```
