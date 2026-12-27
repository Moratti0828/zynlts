# 从公开主干重新复查 Reading Bench

12 月 27 日从 GitHub 重新克隆 [d29eac4](https://github.com/Moratti0828/zynlts/tree/d29eac497c4abae4d0641cf6d056403200fd490d)，原有六组检查均通过。增加反例后发现，部分输入能绕过预期的质量判断，最后一次落盘后的重启也会卡住。下表记录修复后在另一份干净克隆 [26231e3](https://github.com/Moratti0828/zynlts/tree/26231e361e5d0fbb9451d89789066951a9e3d786) 中的复核结果。与原主干的[代码差异](https://github.com/Moratti0828/zynlts/compare/d29eac4...26231e3)可单独查看。本页由本组整理，不代表教师或对方确认。

| 核查问题 | 原来会怎样 | 当前结果与证据 |
|---|---|---|
| 不读文章能否预测拒答？ | 只看题尾和拒答词就能分对 320/320 | 两种实验模式和新盲表共用题面。同一规则分对 213/320，误拒 107 题。[完整规则与分母](../../docs/course/shortcut-audit.md) |
| 选最长选项有多大优势？ | 原库命中 111/128 | 独立试审版命中 33/128。125 题改了 366 个干扰项，正确选项字母和证据不变。[逐语言结果](shortcut-audit.log) |
| 公开材料是否会被当作隐藏集？ | 可构造预检拒绝、评分却允许的题库 | 执行、续跑、离线评分均查整库。公开库预期 [BLOCKED](development-exclusion.json)。[测试](../../tests/test_hidden_bank.py)另覆盖减少一题、记录不全和混入公开 URL |
| 题单摘要相同就一定能执行吗？ | 规则、版本、数量可冲突，选项对象顺序还可能改变输入 | [矩阵](../../tests/test_model_matrix.py)与网页预览都拦截矛盾字段，选项按标签排序。真实本机 HTTP [预览](http-smoke.json)选三题成功，上限设为二时返回 400 |
| 进程在最后一题保存后退出怎么办？ | 启动后标为中断，续跑又提示全已完成 | 核对版本、快照、计划和每次调用记录后完成结算。[四个进程中断场景](../../docs/course/process-recovery.md)只用模拟端。未落盘的外部请求仍可能发生两次 |
| 历史证据有没有改变？ | 新增导出列时曾导致旧 CSV 比对失败 | [按版本保留旧表头](https://github.com/Moratti0828/zynlts/commit/093d0cb)。[同伴回放](peer-regression.log)核对 16 条原用例、10 条补测和 23 次运行的 1,862 条作答，已有指标变动 0 |
| 评价器能否识别歧义？ | 同名字段会覆盖先前结果，嵌套的数字 1 与布尔真可能混同 | [反例](../../tests/test_evidence_reviewer.py)返回证据不足。新契约的[九项静态断言](static-review.json)都通过，其中包含开发库必须被拒绝、人审仍为 0 |

## 复跑

按[项目说明](../../README.md)准备 Python 和 Node.js。仓库根目录执行，输出目录须未使用。后两项为单独核查。历史 Git 核对需完整克隆，本机服务使用临时数据库及随机回环端口。

```sh
.venv/bin/python scripts/verify_course.py --output var/verify-clean
.venv/bin/python -B -S scripts/verify_exp001.py --history
.venv/bin/python -B -S evidence/recheck-20261227/http-smoke.py
```

[验收清单](verification.json)记录 Python 3.12.16、Node.js 26.13.0、132 个文件摘要、8 组命令及日志摘要。逐项为 [Python 无跳过 175 项](python-tests.log)、[演示页 14 项](demo-frontend.log)、[实验与归档页 15 项](reference-frontend.log)、[历史文件 103 份](history-integrity.log)、[六项问题回放](peer-regression.log)、[题面诊断](shortcut-audit.log)、[短答指标复核](exp001-replay.log)、[四种模拟故障全部检出并恢复](defense-drill/result.json)。前端检查在 Node 环境运行，未覆盖所有浏览器。

[历史 Git 复核](historical-f1.json)比对 EXP-001 的四个源文件和原结果，共复算 3,120 个值，未重新计时。普通验收不依赖完整 Git 历史，其日志中相应字段为 null。[复现版本与适用范围](../../review/peer-plan.md#12-月补充的-exp-001-复核入口)

## 结论边界

本轮未调用真实模型。选项是依据公开开发集改写的 AI 草稿，不能据此推断模型能力、题目难度或未见材料的结果。原库和试审版不能合并扩大样本。独立人审仍为 0，100 篇 800 题的正式隐藏集未冻结。对方对旧补丁的回执不覆盖这些新改动。
