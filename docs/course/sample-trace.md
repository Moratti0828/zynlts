# 一道开发题如何从原文走到判分

[DEV-ID-02](../../evidence/dev-id-02/README.md) 使用四篇真实材料，题目与参考答案由 AI 编制，独立人审为 0。以下命令逐篇核对网页或接口快照、独立正文、选材记录、题目和参考证据，再按原始回答复算。一次检查覆盖 **4 份原件、43 个呈现段落、32 道题和 64 条回答**。无需模型、网络或第三方包。

```sh
python3 -B -S scripts/trace_examples.py
python3 -B -S scripts/trace_examples.py --details
```

明细按文章 ID 和题号查找。每题的 source_sets 与 evidence_sets 顺序对应，外层每项都是一套可单独接受的完整证据，内层列出每个呈现段落来自哪些原始段落。原段从 1 编号。24 道可答题共 27 套证据，其中三题各有两套。8 道信息不足题的证据为空。rows 给出 A、B 的原始响应文件行号、回答文本摘要和逐项判分。每题交替运行 AB、BA，靠题号和组别关联。

## 两个可以现场手算的例子

**国家统计局 q02**　[选材记录](../../data/annotation/development-selection-20261013.json#L273)对应[保存的网页](../../data/candidates/20261011-source-discovery/snapshots/zh-nbs-d8dd3b95e0c6.html)。原文 48 段，表格第 6 至 40 段合并为呈现段 p006，避免省名、单位和数据分离。按[命题脚本](../../scripts/build_dev_expanded_20261020.py#L68)取[总产量列](../../data/candidates/20261011-source-discovery/snapshots/zh-nbs-d8dd3b95e0c6.txt#L13)，用[湖南 740.4](../../data/candidates/20261011-source-discovery/snapshots/zh-nbs-d8dd3b95e0c6.txt#L51) 减去[江西 688.6](../../data/candidates/20261011-source-discovery/snapshots/zh-nbs-d8dd3b95e0c6.txt#L43)，得到 51.8 万吨。脚本重新读取这两格，用十进制核对操作数和差额。[第 3、4 行](../../evidence/dev-id-02/rows.jsonl#L3-L4)先 B 后 A，都答了 1.3 万吨。B 引用的段落编号存在，却指向 p004，两项都错。

**NASA q01**　[选材记录](../../data/annotation/development-selection-20261013.json#L1803)对应[官方接口单条快照](../../data/candidates/20261011-source-discovery/snapshots/en-nasa-2b3fb9c367c3.api.json)。原文 16 段，呈现第 1 至 6 段，排除后续导航。[第 2 段](../../data/candidates/20261011-source-discovery/snapshots/en-nasa-2b3fb9c367c3.txt#L3)给出了[短答题](../../scripts/build_dev_expanded_20261020.py#L97)中的模型名称 Benchmark Supercritical Wing。[第 17、18 行](../../evidence/dev-id-02/rows.jsonl#L17-L18)先 A 后 B，两版答案均正确。A 的两个编号缺少文章前缀，B 仅引用完整的 p002 编号，因此只有 B 在答案和证据上同时得分。

## 如何判断追踪是否成立

- [检查程序](../../scripts/trace_examples.py)先对照采集清单、选材记录与开发库中的网址、路径及摘要，核验原件和独立文本。再去掉 HTML 样式与脚本，按顺序在文本节点中定位每个呈现段落。此步忽略空白和统计表排版插入的竖线。独立正文按原分段、截取和合并规则另做完整文本比对。
- 读取[初版](../../scripts/build_dev_expanded_20261020.py)与[补充版](../../scripts/dev_expanded_additional_20261020.py)的题目定义，核对[三题的备选证据与别名修订](../../scripts/build_dev_expanded_20261020.py#L269-L277)。再从[合并题库](../../scripts/build_development_collection_20261025.py)追到[试审版](../../backend/development_variant.py)，核对题目、正确选项键、答案和证据的连续性。[配对验证](../../scripts/citation_trial.py)核对模型消息、输出格式和每条判分。
- 这些步骤能确认版本和内容对应。除早稻差额的独立算术检查外，题意、干扰项是否妥当、备选证据是否等价、信息是否确实不足，仍须由审题人判断。页面存档也不能证明全球首次发表、授权或模型从未见过。所有样本仅用于开发诊断。
