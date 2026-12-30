# Reading Bench · AI 阅读理解能力测评平台

用同一批中英文文章和问题测评固定版本的模型。每道题都可以追到当时的文章、题单、模型、原始回答和评分依据。超时与错误保留在分母中。

《专业综合能力提升 / AI 原生工程实践》课程项目，金明源（20241060148），单人组。[课程验收对照表](docs/course/completeness.md#七项验收对照表) · [三轮双向互评](review/README.md) · [答辩演示](docs/defense/walkthrough.md) · [GitHub Actions](https://github.com/Moratti0828/zynlts/actions/workflows/verify.yml)

## 先复检，再运行

**只需 Python 3.11+，无需 GPU、模型权重或额外依赖。** 在仓库根目录执行以下命令。Windows 可用 `py -3.12` 代替 `python3`。

```sh
python3 -B scripts/verify_peer.py
```

预期得到 `PASS`。同伴复测的补丁已合入 [52695ef](https://github.com/Moratti0828/zynlts/commit/52695efb532a2a6a712d75299587eb5b77935a6a)。16 条来件行为与 10 条补充检查一致，1,862 条历史作答的原有指标变化为 0。

- **复查源文件与运行状态**　见[原件恢复和回归](evidence/recovery-20261228/README.md)。完整克隆执行 `python3 -B -S scripts/check_corpus_delivery.py` 比对 1,654 个原件。用 `python3 -B -S scripts/trace_examples.py --details` 从原文核至逐题结果。
- **核查前一版存档**　在完整克隆中执行 `python3 -B -S scripts/verify_recheck.py --history`，比对[12 月 28 日验收](evidence/recheck-20261228/README.md)的 21 份日志与 199 个版本文件。该次通过 261 项 Python 测试和 32 项前端检查。
- **独立复测**　按[复测说明](docs/course/peer-bundle.md)用一条命令检查指定版本、四类进程中断并在本机重测 11 月原版短答 F1。双方先确认完整提交号。自动化运行不计作同伴签收。

| 要核查的问题 | 从哪里看 |
|---|---|
| 早期交付和后续修改如何核查？ | [10 月原件与 Git 的对应关系](docs/course/milestones.md) · [原评阅后的实现及测试](docs/course/iteration.md) |
| 选三题、上限为二，是否悄悄丢掉一题？不同文章的 q01 会不会串选？ | [Q1–Q4 修复与实测](review/findings.md#六项处理结果) · [题对与上限实现](backend/question_selection.py) |
| 调换相同 F1 的证据链会不会改变诊断？缺字段的作答还能给满分吗？ | [Q5–Q6 前后对照](review/round-2/README.md) · [评分器](backend/benchmark_v2.py) · [取舍与版本](docs/adr/ADR-003-selection-and-scoring.md) |
| 双方分别检验了什么？ | [对方的独立回执](review/receipts/readingbench-recheck.jsonl) · [本组对 SparseVision-CLI 的评阅](review/sparsevision.md) |
| 只看题干或选项能猜中多少？ | [可答性规则从 320/320 变为 213/320](docs/course/shortcut-audit.md)。原库选最长项命中 111/128，独立试审版命中 33/128。数据仍待人工复核 |
| 改写后实际答对几题？ | [双语同题对比](evidence/dev-pair-01/README.md)共 64 次真实作答，两版都对 18/32，严格正确的题完全相同。可逐题查看原始响应 |
| 限制段落编号能改善证据吗？ | [单项改动，另四篇材料](evidence/dev-id-02/README.md)。答案和证据同时正确从 2/24 升至 6/24，严格答案仍为 16/32 |
| 402 篇候选的正文和日期从哪里来？ | [逐篇核查正文和日期](docs/course/source-dates.md)。402 篇均有独立文本和原始页或接口记录。仅 39 篇有明确首发字段 |
| 11 月的提速可否复现？ | [三个环境的原件与计时](docs/course/exp001-reproduction.md)。原版 Linux 复跑核准 3,120 个值，短答 F1 计时中位数从 39.80 降至 32.15 毫秒 |
| 全部题都有记录，一定能标成正式吗？ | [最后一题的三个场景](evidence/terminal-state/README.md)。全部保留 800 行，身份发生变化、取消和未完成时都禁止正式标记 |
| 最后一题保存后服务突然退出怎么办？ | [四个跨进程恢复场景](docs/course/process-recovery.md)核对本地结果与模拟端回执，说明为何计分不重复但外部调用可能重复 |
| 能否对模型做正式排名？ | 当前只支持开发诊断和公开参考。开发库 40 篇 320 题，独立人审为 0。[双人盲审](docs/course/human-review.md) · [隐藏集准入](docs/course/hidden-bank.md) · [公开数据拒绝记录](evidence/release-20261227/development-exclusion.json) |

**单独复查题目质量**　运行 `python3 -B scripts/audit_shortcuts.py`。在「现场演示」的「自选实验」中选择 `dev-distractors-20261227` 对照原库。两者同源，试审版不计作新的独立样本。当前提示版本对模型与新盲表使用相同题面，导出保留原题及实际题干。人审为 0。以下两条命令各生成一份独立的离线演示，包含原文、草稿答案、模型响应和逐题判分。仅使用 Python 标准库。

```sh
python3 -B -S scripts/render_paired_pilot.py evidence/dev-pair-01 --output var/pairs.html
python3 -B -S scripts/render_paired_pilot.py evidence/dev-id-02 --output var/citations.html
```

## 快速启动

需要 Python 3.11+，推荐3.12。在 macOS 或 Linux 上，仅使用历史错例浏览器可直接运行 `sh start.sh`。若要完整验证或使用精确预算，先创建环境。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-tokenizer.txt
sh start.sh
```

打开[测评概览](http://127.0.0.1:8787/)，或直接进入[现场演示](http://127.0.0.1:8787/#demo)。`start.sh` 优先使用虚拟环境，也可用 `READING_BENCH_PYTHON` 指定解释器。基础页面/服务不需要额外Python库，精确输入预算和完整验证使用上述依赖。

**核对实验规模**　首页汇总四轮阅读测评，覆盖 10 款基础模型、11 种配置和 630 道题，中英文各 315 道。按文章 ID 与题号去重，包括 320 道近期开发题、300 道公开参考题、10 道同源改文诊断题。首轮 170 题包含在扩展轮的 630 题中。12 月两组复用原题，题面变体沿用原题号。8 道题在所有尝试中均出现响应错误，仍计入已测范围。4,054 次调用含重复作答与响应错误。本机运行和当前可连接模型单列。可切换轮次图的「覆盖题数」和分布图的「题型」，点任一轮查看原始记录。[逐题核查测试](tests/test_overview_coverage.py)对照四轮归档的题目、模型和语言。

**浏览题库**　在[题库](http://127.0.0.1:8787/#library)切换「演示题库」和「题库建设」。演示题库保留导入、原文和答案。建设页可按语言、机构、日期及是否有开发草稿筛选，展开草稿题可查看实际采用的段落。402 篇候选中有 40 篇关联 320 道开发草稿题，独立复核和冻结进度单列。旧的 `#workspace` 及带文章编号的链接仍可访问。

**查看判分示例**　打开[评价方法](http://127.0.0.1:8787/#methodology)，切换自由填写和限定编号，点击任一方格核对原题、模型回答和证据。示例从已核验的 DEV-ID-02 归档读取。严格答案统计全部 32 题，联合正确只统计 24 道可答题，正确拒答另看 8 道信息不足题。点击「评分细则」查看计分方法和原文档。

**查看两轮真实对照**　在[历史实验](http://127.0.0.1:8787/#experiment)的「四轮测评」下找到「12 月 · 两组同题对照」，点击「查看证据对照」，选择“仅 B 匹配”查看新增的 4 题。清空筛选后选择“B 答对但证据不符”，可查 10 道反例。到[题库 → 题库建设](http://127.0.0.1:8787/#library:workspace)点击“核对日期出处”，可以直接跳到原件的对应行。

**无 GPU 查看历史错例**　在「历史实验」中打开[错例诊断](http://127.0.0.1:8787/#experiment:errors)。10 月 25 日扩展测评的 218 条响应错误中有 206 条带有相互冲突的拒答字段。按题库标注，其中 74 条原文可答，132 条原文不可答。点击分类可逐条核对原始回答、冲突字段和归档得分。点「打开这道题的原始答卷」可按调用编号定位到该次运行的同一题。旧的 `#archive`、`#archive:errors` 和具体错例书签仍可使用。此页不调用模型。

**比较模型能力**　在[历史实验 → 模型能力对比](http://127.0.0.1:8787/#experiment:abilities)选轮次、题库和模型。条形图看正确率，雷达图和热力图看能力差异，中英文分开统计。有无文章的对照只用两边都有的题。点热力图色块进入同题答卷，再点「原始答卷与评分」核对单次回答。首页默认显示 10 月 25 日的 160 道近期开发题，每个模型中英文各 80 题，响应错误保留在分母中。证据和联合正确看 120 道可答题，正确拒答看 40 道信息不足题，有无文章对照只看配对的 80 道题。这组结果用于开发诊断。

**大规模测评**　打开[现场演示](http://127.0.0.1:8787/#demo)，按以下步骤操作。

1. 每个模型选 100、160（默认）或 320 道题。系统从 40 篇开发文章按题库顺序分别取中英文各半，按文章和题号去重。展开「核对文章与题量」检查各篇题数。所有模型使用同一份题单。
2. 选择一个或多个已连接的模型。核对「本轮调用计划」，例如两个模型各做 320 道题，共 640 次计划调用。勾选确认后点击「开始大规模测评」。只打开页面或预览题单不会发起推理。预设使用 8,192 上下文和 512 输出上限，采用预算预检，未要求严格时间隔离，题目仍待人工复核。
3. 页面自动进入运行报告，首条答卷返回后逐题更新图表。灰格表示尚未完成，响应错误单列，完成后显示最终正确率。可按模型查看题型、语言、证据、拒答、耗时和 Token 用量。可取消后续调用，在「历史实验 → 本机运行」找回报告和导出文件。
4. 演示时间有限时，点「查看 160 题历史实测图」打开[已归档的 Gemma 2 9B 结果](http://127.0.0.1:8787/#experiment:record:run-e178cdbac048)。归档与本轮独立统计。只想检查服务时，使用[快速联调](http://127.0.0.1:8787/#demo:quick)。

**接入 API**　在[模型管理](http://127.0.0.1:8787/#models)展开「通过 API 接入模型」。OpenAI 兼容服务应支持模型列表和 JSON 对话输出。认证服务的专用密钥保存在平台服务端的环境变量中，登记时通过 `POST /api/models` 的 `api_key_env` 指定变量名。兼容服务用于开发诊断。选用它会向配置的服务发送文章与问题，启动前请核对传输授权和费用。

**精确选择评测题**　在「自选实验」选择题库。开发题默认启用「指定文章中的具体题目」，在「从哪篇文章选题」切换文章并勾选题目。可展开「阅读当前文章」，跨篇选题时已选题目会保留。使用开发题时勾选「允许运行 AI 草稿」。选好模型后展开「核对逐题清单」，确认文章、题号和请求次数再运行。不同文章可以有相同题号。平台按所选文章顺序和篇内原始题序执行。自动选题按上限取前几题，手动选题超限时会提示匹配数和上限。

API 可向 `POST /api/v2/runs/preview` 提交 `bank_id` 和 `question_pairs`（每项含 `article_id`、`question_id`）。预览只读取题库。创建时将预览的 `selection_sha256` 作为 `expected_selection_sha256`、`versions` 作为 `expected_versions`，连同原选题参数提交给 `POST /api/v2/runs`，即可校验两次清单一致。已有 `question_ids` 会匹配所选文章中的同名题。批量脚本可重复传入 `--question-pair 文章ID 题号`；`--prepare-only` 会保存计划供核对。新运行的 JSON 导出在 `selection` 中保存有序题对与摘要，已有运行续跑使用各自冻结的计划。

Windows：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-tokenizer.txt
.\.venv\Scripts\python.exe -m backend.server
```

**真实推理另需模型服务和正确配置。** 克隆仓库不会带入作者数据库、模型权重或冻结tokenizer，不保证立刻显示11个在线模型。可按[模型部署](docs/model-deployment.md)、[现场演示指南](docs/live-demo-guide-20261026.md)准备Ollama与模型；历史指南中的本机/服务器“已在线”是当时记录。严格预算还需按[历史README的冻结命令](README-20261026.md)准备匹配tokenizer。未匹配时明确拒绝或仅允许标注的开发估算，不能冒称精确认证。

## 无 GPU 的完整验证

还需 Node.js（CI用22）。以下命令不调用模型，使用临时数据库；输出目录必须不存在。

```sh
.venv/bin/python scripts/verify_course.py --output var/my-verification
.venv/bin/python scripts/compare_short_f1.py --output var/my-experiment
```

完整 Git 克隆还可以给 verify_course.py 添加 `--history`，核查交付轨迹、补丁原件、历史验收日志、原版异机计时和托管环境结果。GitHub Actions 使用完整历史，还会重新计时并核验 11 月原版与当前提交。Windows替换为 `.venv\Scripts\python.exe`。课程验证执行Python测试、前端契约和历史证据SHA检查，保留日志、退出码、秒数和源码Hash。2026-11-17 首轮实测：97项Python测试无跳过、21项前端检查、103个历史证据文件通过；干净启动HTTP200。详见 [首轮验证](evidence/course-20261117/verification/verification.json) 与 [启动记录](evidence/course-20261117/startup-check.json)。GitHub Actions配置于 `.github/workflows/verify.yml`，实际状态以仓库Actions页面为准。

EXP-001比较保留的原F1实现与预测Counter复用实现，固定合成输入，三轮交替计时；所有逐项结果一致。本机中位耗时分别约16.38ms与12.95ms。只支持该微基准，不表示模型推理提速。协议、逐次输出和决定见[实验协议](docs/experiments/EXP-001-protocol.md)、[原始记录](evidence/EXP-001-20261117/result.json)、[ADR](docs/adr/ADR-002-f1-counter.md)。完整克隆可运行 `python3 -B scripts/verify_exp001.py --history`，核对 5 个历史 Git 对象和 3,120 个输出值。

## 历次验收

12 月 28 日的[后续复查](evidence/recovery-20261228/README.md)覆盖 26 组检查。此前已补查[公开主干和原始证据](evidence/recheck-20261228/README.md)，涵盖[此前六项复核](evidence/strict-20261227/README.md)的后续进度。

12 月 27 日从 GitHub 主干重新复核。原有验收虽然通过，新增的反例仍定位到题面线索、正式资格、选题元数据、跨进程恢复和证据类型判断问题。详见[原先验收](evidence/release-20261227/README.md)与[本轮复查记录](evidence/recheck-20261227/README.md)。

11 月 17 日新增[评分导航](docs/course/score-improvement.md)、[受限评价工作流](review/evaluator/README.md)、[变更与修复记录](review/change-002.md)及[8分钟答辩练习](docs/defense/walkthrough.md)。K1—K6公开样例及额外边界检查、4类内存故障检出/恢复、续跑/版本拒绝/重复请求演练都有原始记录；首次漏检也保留。本轮自组验证不能代替同伴交叉审查和个人现场考试。[11 月 17 日验证](evidence/rubric-20261117/verification/verification.json)：105项Python测试、21项前端检查、103个历史文件核验及故障演练均通过。

12 月 6 日选题与错例诊断验收通过 114 项 Python 测试、23 项前端检查及 103 个历史文件的完整性核验。验证使用临时数据库和模拟模型。[完整验收记录](evidence/selection-diagnostics-20261206/verification.json)

12 月 23 日更新了[证据并列规则与作答校验](review/round-2/README.md)。v2.2 的模型运行与外部评分共用五字段校验。旧档案按原版本只读复算。已核对 23 次运行共 1,862 条记录，原有逐题指标均未变化。[离线验收记录](evidence/peer-round2-20261223-retest/verification.json)覆盖 120 项 Python 测试、23 项前端检查和 103 个历史文件。

## 课程交付入口

| 内容 | 入口 |
|---|---|
| 课程要求、完整性与表单 | [课程审计](docs/course/completeness.md)、[可复制表单信息](docs/course/submission-form.md) |
| 目标、计划、任务 | [Global](Global.md)、[Plan](Plan.md)、[Tasks](Tasks.md) |
| 需求与规约 | [问题框架](docs/course/problem-frame.md)、[规格](docs/specification.md)、[验收矩阵](docs/course/acceptance-matrix.md) |
| 工程规则与架构 | [Harness](Harness.md)、[ADR](docs/adr/ADR-001-runtime.md)、[状态模型](docs/course/state-model.md)、[影响分析](docs/course/impact-map.md) |
| 实现与证据 | backend/、frontend/、tests/、evidence/、output/；[仓库地图](docs/course/repository-map.md) |
| 对抗组与复现 | [三轮互评](review/README.md)、[本组修复与回执](review/findings.md)、[初始计划](review/peer-plan.md) |
| AI与责任边界 | [使用披露与缺项](docs/course/ai-disclosure.md) |

对抗组 SparseVision-CLI 独立回放了本组 12 月 23 日的补丁，未复跑本次全部课程测试。双方各自从 Q1 编号。本组收到 Q1–Q6，反向评阅对方的 Q13 已复检，Q14 待回复。三轮往来、代码版本和回执分别存档。正式结论以各自核查过的版本为限。

## 历史实验与数据

打开[历史实验](http://127.0.0.1:8787/#experiment)查看四轮阅读测评，共 **4,054 次模型调用**。10 月 20 日有 28 次运行、2,064 次调用，10 月 25 日有 23 次运行、1,862 次调用。可在[全部 51 次运行](http://127.0.0.1:8787/#experiment:matrix)按模型和文章条件筛选，点进记录逐题检查。12 月两组对照各有 32 对题、64 次调用，可从各自卡片打开 A/B 答卷。调用数包含响应错误。402 篇候选文章是选材范围，未全部送测。

[本机运行](http://127.0.0.1:8787/#experiment:local)随当前数据库更新。另列[早期联调与演示](http://127.0.0.1:8787/#experiment:demos)及[11 月评分函数测速](http://127.0.0.1:8787/#experiment:engineering)，均不计入四轮合计。浏览历史只读取已保存记录，不触发推理。

10月历史开发记录包括10款基础模型/11配置、近期40篇320题及公开参考100篇章300题；两个扩展轮次记录合计3,926次调用，不能当作3,926道独立题。12 月 27 日重新核查了 10 月 25 日交付包的 103 个文件并逐条复算归档。未重新执行 GPU 推理。另用 CPU 做了[32 对题面试跑](evidence/dev-pair-01/README.md)，未发现严格正确数上升。另四篇的[编号约束对照](evidence/dev-id-02/README.md)中，联合正确从 2/24 提至 6/24，严格答案均为 16/32。其他模型与未见题上的效果仍待验证。

历史报告：[10月20日](docs/2026-10-20--reading-ability--r01--development-comparison.md)、[10月25日](docs/2026-10-25--reading-ability--r02--model-data-expansion.md)、[10月26日演示](docs/live-demo-verification-20261026.md)。历史环境和绝对路径属于捕获时信息。完整旧说明保留于 [README-20261026.md](README-20261026.md)，若与本页冲突，以本页当前状态为准。

数据来源/用途与污染边界见 [来源记录](docs/corpus-provenance.md)、[公开参考集](docs/public-reference-datasets-20261024.md)。公开材料及论文保留原来源与权利，不授予统一再许可。本项目不训练或微调模型。近期候选题的AI复核不算人审；正式隐藏集尚未冻结。

## 恢复与边界

默认仅监听127.0.0.1。远程监听必须提供 `READING_BENCH_TOKEN`，密钥通过环境变量管理。停止服务后备份整个 `var/`；不要提交SQLite、.env、模型和密钥。服务重启将未完成任务标记interrupted，v2显式续跑只处理未完成项；错误项仍在计划分母中。旧结果不覆盖、不伪造人工签署或伙伴结果。
