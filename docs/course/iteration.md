# 公开版本的迭代粒度核查

**原评阅版本之后共有 46 次提交，其中 37 次改动实现文件，32 次同时改动测试文件。** 这 46 次提交全部集中在北京时间 2026 年 12 月 27 日 22:36 至 23:38。可以按差异逐项核对修复与测试，仍无法由此证明早期按周提交。

## 统计范围

沿第一父提交统计，区间左开右闭。[d80c5f9](https://github.com/Moratti0828/zynlts/tree/d80c5f9) 为首次集中入库，仅用作比较起点。[4359717](https://github.com/Moratti0828/zynlts/tree/4359717) 为对抗组旧报告中的公开版本。[601262a](https://github.com/Moratti0828/zynlts/tree/601262a) 是本次冻结的统计终点。后续提交单独显示。[逐次记录](../../evidence/milestones/iteration.json)包含完整提交号、提交者时间与入选路径。

| 区间 | 提交总数 | 改实现 | 其中同改测试 | 应用改动中同改测试 | 仅改工具的实现中同改测试 | 范围外 |
|---|---:|---:|---:|---:|---:|---:|
| 首次入库至旧评阅 | 3 | 2 | 2 | 1/1 | 1/1 | 1 |
| 旧评阅至冻结版本 | 46 | 37 | 32 | 19/20 | 13/17 | 9 |
| 从首次入库起合计 | 49 | 39 | 34 | 20/21 | 14/18 | 10 |

- 应用包含 backend 下的 Python 文件及 frontend 下的 JS、HTML、CSS。工具包含 scripts 下的 Python 文件。一个提交同时改应用和工具时只计入应用。测试限 tests 下以 test_ 开头的 Python、JS 和 PowerShell 文件。
- 根据 Git 文本行差异计数，忽略空行、行末空格、二进制及纯权限变更。删除也算改动，改名视为删除与新增。历史归档脚本、报告、来件、配置、数据及文档均不计入实现。仅改测试单列，以上三个区间均为零。文件变动可能包含整理和注释，不能由路径推知行为变更或独立功能数量。
- 两端直接比较时，4359717 至 601262a 有 14 条应用、19 条工具和 27 条测试路径存在净差异。多次修改同一路径只计一次。一次提交同时改了测试也不能证明该测试针对相同缺陷，更不能证明当时测试通过。请结合下面的函数和[可执行验收记录](../../evidence/strict-20261227/README.md)核实。

## 三处可以打开查看的修改

| 提交差异 | 实现改动 | 同次提交的测试 |
|---|---|---|
| [52695ef](https://github.com/Moratti0828/zynlts/commit/52695efb532a2a6a712d75299587eb5b77935a6a) | backend/benchmark_v2.py 处理同分证据链选择 | [相同 F1 时调换两侧顺序](https://github.com/Moratti0828/zynlts/blob/52695efb532a2a6a712d75299587eb5b77935a6a/tests/test_benchmark_v2.py#L19) |
| [f048d2a](https://github.com/Moratti0828/zynlts/commit/f048d2a34ae9b3c2ed5d84d355ee83645f3e7366) | backend/experiment_v2.py 和 server.py 恢复意外退出的执行任务 | [最后一行已写入时只做收尾](https://github.com/Moratti0828/zynlts/blob/f048d2a34ae9b3c2ed5d84d355ee83645f3e7366/tests/test_process_recovery.py#L150) |
| [78eca0d](https://github.com/Moratti0828/zynlts/commit/78eca0d01e001af1add1cc59327e27a0a1297e7c) | frontend/review-form.html 支持载入盲审草稿 | [草稿往返与错误文件回滚](https://github.com/Moratti0828/zynlts/blob/78eca0d01e001af1add1cc59327e27a0a1297e7c/tests/test_review_form.py#L69) |

旧评阅后另有五次实现改动未同时修改测试。f578ff6 调整演示预算，d8fd21f 固定配对试跑方案，其余 0bf1de1、14fba6e、1507629 改动验收工具。后续测试与协议分开保留，未倒填到早期提交。

## 复核方法

在完整 Git 克隆根目录用 Python 3.11 以上运行。脚本不依赖工作区中未提交的改动，也不执行早期版本代码。若是浅克隆或缺少指定版本会返回非零。

```sh
python3 -B -S scripts/verify_iteration.py --check evidence/milestones/iteration.json
python3 -B -S scripts/verify_iteration.py --check evidence/milestones/iteration.json --current
git diff 52695ef^ 52695ef -- backend/benchmark_v2.py tests/test_benchmark_v2.py
```

第二条命令在固定统计之外增加 after_freeze，给出实际 HEAD 完整提交号、增量统计、逐次改动路径与净差异。提交者日期仅供定位，不能据此反推作者投入时间、实际推送时间和 10 月的完整修改轨迹。[10 月历史交付核查](milestones.md)另按原始清单和部署包比对。
