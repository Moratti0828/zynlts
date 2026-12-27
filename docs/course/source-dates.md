# 候选材料的日期能追溯到哪里？

**402 条登记日期均可在现有归档中定位，只有 39 条的接口明确标出本站首发。** 另外 269 条能查到文章页或接口的发布日期，94 条只能查到机构发布目录，仓库缺少其文章页快照。三类互斥。目录日期与登记一致只能说明该链接当日列在目录中，无法抵消文章页缺失或排除更早的转载。

| 范围 | 明确首发字段 | 文章或接口发布日期 | 仅机构目录 | 合计 |
|---|---:|---:|---:|---:|
| 中文全部 | 0 | 74 | 94 | 168 |
| 英文全部 | 39 | 195 | 0 | 234 |
| 中文排除公开重合且全文符合长度 | 0 | 63 | 70 | 133 |
| 英文排除公开重合且全文符合长度 | 30 | 174 | 0 | 204 |

后两行是前两行的子集，沿用[候选池清查](hidden-bank.md)的筛选条件。94 个缺页中，国家统计局 40 个、生态环境部 29 个、文化和旅游部 23 个、中科院 2 个。另有 36 个中科院材料可将文章页与目录交叉核对。以上均未完成人工复核，未更改首发字段或[正式准入检查](../../backend/hidden_bank.py)。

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
- 生态环境部的一条记录同时见于[第一份目录第 346 行](../../data/candidates/20261011-source-discovery/discovery-pages/mee-844f6f1e617a.html#L346)与[另一份目录第 298 行](../../data/candidates/20261011-source-discovery/discovery-pages/mee-0272fab57d39.html#L298)。两次均为 9 月 6 日，按一篇计，文章页仍缺失。

目录核对仅接受同一列表项中的唯一链接及明确日期，按完整网址关联，忽略网址内嵌日期。NASA 条目须与原始 HTTP 响应中相同 ID 的完整对象一致。美国地质调查局只取文章署名栏日期，避免误采相关文章的时间。提取规则只覆盖本次归档涉及的页面结构，换站点或版式须重新核对。

下一步优先核实 63 条中文文章页的原始来源，再补查只有目录的 70 条。需要单独核实更早发表、转载、授权和同源关系。日期线索不能代替人工审题，公开开发题仍不进入隐藏集。
