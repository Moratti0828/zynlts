# 首次提交前的四次交付与一次演示

**10 月 13 日验收列出的 16 个文件，首个 Git 提交里能直接找到同路径同内容的 11 份。另 5 份在当日的部署包中找到了。** 这 5 份的 SHA-256 同时出现在平台验收表、部署清单与服务器报告中。持有原包时还能直接核对旧版文件的字节。Git 里仍缺少 10 月逐次开发记录。

## 谁能复验哪些结果

在完整 Git 克隆的项目根目录执行。使用 Python 3.11 以上版本和 Git，无需联网、模型或第三方包。

```sh
python3 -B -S scripts/trace_milestones.py
python3 -B -S -m unittest discover -s tests -p test_trace_milestones.py
```

[公开结果](../../evidence/milestones/public.json)只使用 [d80c5f9](https://github.com/Moratti0828/zynlts/tree/d80c5f9b0571f6c61a81cbb989d2d53acfe9e47a) 中的 Git 对象。可从中取得三次版本摘要、文档更新前后两个摘要和两次验收的结果。日期采用材料内的标记，不能证明当日已经提交、推送或由谁操作。部署报告中内嵌的清单等于分开保存的清单，二者来自同一次部署。

[持原件的本组核验](../../evidence/milestones/local-check.json)还用到了 10 月 11 日交付 ZIP 以及六份同步 TAR。只读本地文件，不解包到磁盘、不运行旧代码、不公开旧包内容。仅有公开仓库时不能独立核实私有原件。另见[此前 12 份交付清单的 Git 溯源](provenance.md)。

```sh
python3 -B -S scripts/trace_milestones.py --archives /path/to/output --zip /path/to/reading-bench-delivery-20261011.zip
```

两个参数可单独使用。archives 目录中需要下表六份同名的 .tar.gz 文件。当前报告记录了各包的完整摘要。四份有首次入库时记录的整包摘要，另两份只按清单逐个核验成员。六包共比对 1,880 条文件摘要与 6 份内嵌 JSON 记录，跨包重复文件分别计入。JSON 记录按字段比对，缩进差异不影响结果。

| 原包名 | 文件摘要 | 内嵌记录 | 当时有整包摘要 |
|---|---:|---:|---|
| server-v2-payload-20261013 | 43 | 1 | 有 |
| server-v2-corpus-20261013 | 1,654 | 1 | 有 |
| server-v2-docs-20261013 | 3 | 1 | 无 |
| delivery-sync-20261025 | 132 | 0 | 有 |
| live-demo-deploy-20261026 | 6 | 1 | 无 |
| live-demo-delivery-20261026 | 42 | 2 | 有 |

## 版本变化可以追到什么程度

| 文件 | [10 月 11 日](../../output/delivery-manifest.json) | [10 月 13 日部署](../../output/server-v2-payload-20261013.tar.manifest.json) | [10 月 26 日演示](../../output/live-demo-20261026/delivery.json) | 11 月 17 日首次入库 |
|---|---|---|---|---|
| backend/server.py | ce92aaf0 | acc4e27d | 4a67f2f0 | 4a67f2f0 |
| frontend/app.js | 25310264 | c09cf3b7 | e76134a6 | e76134a6 |
| frontend/styles.css | c90da46c | c0545e5d | 35fe9479 | 35fe9479 |
| frontend/index.html | bcd947d0 | bcd947d0 | e8f00144 | e8f00144 |

表格只展示 SHA-256 前 8 位，核对时使用完整值。本地逐个验证 server.py 字节后，[脚本](../../scripts/trace_milestones.py)在语法树中检查 do_POST 对三个已知路径的相等比较。10 月 11 日仅有 `/api/runs`，13 日又出现 `/api/v2/runs`，26 日再出现 `/api/demo/runs`。这能定位代码改动，不能证明当时服务已经成功接收请求。26 日交付清单中列为已部署的五份文件与同日源文件摘要相符。

## 两次不能合并的验收

[10 月 13 日服务器记录](../../output/server-v2-deployment-20261013.json)保留了两个运行号。使用全文的 run-c92e4d3e9dfe 预计输入 1,577 个令牌，180.101 秒后失败，记录注明超时。之后的 run-9bb8ee9680af 换成单段材料，预计输入 408 个令牌，68.487 秒完成。两次输入不同，不能用后一次证明全文超时已解决。两次均为开发验证。

同一份记录中的 final_metadata_sync 更新了规约，post_corpus_report_sync 再次同步了执行文档。两份文件的最终摘要均与[平台验收表](../../output/platform-v2-verification-20261013.json)相符。其余旧代码中，Git 首次入库时的五个差异文件为 benchmark_v2.py、experiment_v2.py、server.py、app.js 与 styles.css。仅在同步包整体摘要和每份成员校验通过后，脚本才报告跨来源核实 16/16。

[10 月 20 日交付](../../output/delivery-20261020.json)中的 2,064 次模型尝试与[10 月 25 日扩展](../../output/delivery-expansion-20261025.json)标记的上一轮次数一致。新一轮为 1,862 次，合计 3,926 次。扩展交付文件的摘要还可按[同步清单](../../output/delivery-sync-manifest-20261025.json)核查。这些数字记录调用次数，不代表独立题目数。

## 从公开 Git 还原两个应用版本

[行级差异](../../evidence/milestones/source-deltas.json)来自原交付 ZIP 和部署包中 backend、frontend 下的应用文件。完整克隆现在可以在内存中还原 10 月 13 日的 10 份应用文件，再还原 10 月 11 日的 6 份。每份都逐字节比对首次入库时已有的 SHA-256。由此可以独立核对 10 月 13 日验收的全部 16 项，其中 11 项直接取自首次提交，另外 5 项来自还原结果。无需访问旧服务器或取得完整私包。

```sh
python3 -B -S scripts/rebuild_milestones.py
python3 -B -S scripts/rebuild_milestones.py --diff backend/server.py
python3 -B -S scripts/rebuild_milestones.py --diff backend/experiment_v2.py
```

第一条只列路径、接口和验收计数。第二条可看到早期运行接口、v2 题库与续跑、现场演示入口依次加入。第三条可在最后一段看到固定 8192 改为检查用户窗口与原生上限，以及对公开参考材料的模式限制。未收录在上一版清单的文件从空内容比较。脚本既不写回工作区，也不运行历史程序。

每组变更保存原始行的起止位置和替换文本，左闭右开，从 0 编号。首次入库的 app.js 先统一为 LF，再用差异恢复历史混合换行。最终比较使用原始字节而非归一化文本。路径取自固定版本清单。差异包仅涵盖应用文件，不含模型文件、部署环境、私有采集包和访问凭据。这些文件可核对当时记录的实现差异，不能补出当时的 Git 提交或证明推送时间。
