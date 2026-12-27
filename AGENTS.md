# Reading Bench 维护入口

本项目用固定版本的模型回答中英文阅读题，让评阅者按原文、题单、作答和评分依据逐题复查。

## 从哪里读

- HTTP 入口和 SQLite 存储在 [backend/server.py](backend/server.py)。新版实验从 [选题](backend/question_selection.py) 到 [执行与续跑](backend/experiment_v2.py)，再到 [评分](backend/benchmark_v2.py)。操作页在 [frontend/app.js](frontend/app.js)。
- [课程地图](docs/course/repository-map.md)列出需求、设计、测试和证据。[同伴问题单](review/findings.md)记录六个反例及其验证范围。
- [README](README.md)给出启动和依赖安装命令。基础服务使用 Python 标准库，无需编译。完整验证还需要 Python 3.11+、requirements-tokenizer.txt 和 Node.js。

## 三个约定

1. 文章 ID 和题号共同标识一道题。显式选题超限必须报错，错误和未完成项留在计划分母中。
2. 模型只能看到公开的题面和指定材料。历史题库、提示版本和逐题结果按原版本复核。改变题意、输入或评分规则时另立版本。
3. 开发诊断、公开参考和正式评测分别报告。自动检查不能代签人审。私有材料和本地试审表放在受版本控制排除的目录中。

## 最短验证路径

在项目根目录以 Python 3.11+ 执行。完整检查使用临时数据库，输出目录须是新路径。

```sh
python3 -B scripts/verify_peer.py
python3 -B scripts/audit_shortcuts.py
.venv/bin/python scripts/verify_course.py --output var/verify-local
```

如需现场演示，先读[答辩练习](docs/defense/walkthrough.md)。离线核验无需模型，启动真实推理另需模型服务与预算。
