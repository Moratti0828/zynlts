# 隐藏测试集离线准入检查

**当前未提交正式隐藏题库。** [设计目标](../../data/benchmark-spec-v2.json)为 100 篇、800 题，中英文各 50 篇。已公开的开发题即使补完人审也不能当作未见题。命令在项目根目录运行，只读文件，无模型调用。

```sh
python scripts/audit_hidden_bank.py
python scripts/audit_hidden_bank.py --bank data/annotation/dev-collection40-20261025.json --require-ready
```

第一条显示未提供私有题库、目标数量和公开排除索引规模。第二条是负例，预期退出 1。实测 40 篇 320 题，中文、英文各 20 篇。40 篇均命中公开来源、正文或源文件摘要、文章或簇标识这三种检查。35 篇未通过首发日期检查，2 篇来源信息不完整。原因可以重叠，不得相加当作文章总数。另可运行 `python -m unittest discover -s tests -p test_hidden_bank.py` 核对内存中的合成正反例。

## 封存前复核

1. 将真实题库保存在仓库外。按[盲审流程](human-review.md)完成双人独立审题与仲裁。题库遵循 `reading-bank-v2`，每篇显式声明 `split` 为 `hidden` 或 `hidden_test`。只给已审定版本设置冻结状态。
2. 用 `python scripts/audit_hidden_bank.py --bank /path/to/private-bank.json --require-ready` 复查该版本。只分享摘要和通过范围。核对 `bank_sha256` 与交接原件的字节哈希，连同 `spec_sha256` 和代码提交号一起保存。
3. `BLOCKED` 表示有阻断项，加 `--require-ready` 时退出 1。无法读取输入、JSON 重复键或基础题库结构无效时退出 2。仅 `CHECKS_PASSED` 表示下列自动检查全部通过。工具不会改写题库、产生人审记录或启动正式运行。

| 检查 | 判定依据 |
|---|---|
| 结构与审核 | 共用 [validate_bank](../../backend/benchmark_v2.py) 的正式校验。整库有题缺审或仲裁未完成，`formal_bank_validation_failed` 即为 1。 |
| 隔离 | 比较文章、来源簇、候选排除清单、派生关系、去除片段的 URL、正文和来源摘要。对呈现文本另做 Unicode、大小写和空白归一化。排除索引覆盖首版演示、开发题库、反事实题、公开参考题与原始参考篇章，以及已标记关联的候选。前缀 `public_` 表示与排除索引重合，`reused_` 表示与本批前文重合。 |
| 配额 | 每篇六道可答、两道不可答。可答题至少覆盖三个维度，单维最多三题。D1–D5 各语言各 60 题，每维涉及至少 40 篇。 |
| 来源与时点 | 按 [采编标准](../benchmark-design-review.md) 检查至少八个来源机构，单一机构占比不超过 20%。机构取 `agency_group` 或 `source_name`。还需来源网址、权利说明、日期依据，且 2025-01-01 之后首发，首发日不晚于发布日期，发布日期不晚于检查日。 |

排除索引数量指唯一比对键数，同一文章可产生多种键。工具只查显式关联与可识别的重复，查不全翻译、改写、转载和同事件报道。审核人身份、日期及许可真实性、领域与长度分层、相对具体模型的时间隔离、输入预算、训练污染风险仍需分别复核。通过这项预检不能单独支持发布模型排名。
