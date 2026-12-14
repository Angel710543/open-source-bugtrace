# BugTrace 系统架构

## 1. 项目目标

BugTrace 面向 Python 开源项目，结合 Git 历史、GitHub Issue、静态分析、
Z3 约束求解、动态追踪和跨版本模糊测试，分析缺陷演化规律与测试薄弱点。
当前案例为 `pypa/packaging`。

## 2. 系统模块

| 模块 | 目录 | 负责人 | 主要职责 |
|---|---|---|---|
| 数据采集 | `bugtrace/mining` | 成员1 | 获取 Git 提交、Issue 和 Bugfix 关联数据 |
| 静态分析 | `bugtrace/static_analysis` | 成员2 | 使用 AST/LibCST 分析修复前后的代码变化 |
| 约束求解 | `bugtrace/constraints` | 成员3 | 使用 Z3 分析版本范围和简单分支条件 |
| 动态分析 | `bugtrace/dynamic_fuzz` | 成员4 | 动态追踪、跨版本差分和 Hypothesis 模糊测试 |
| 平台集成 | `bugtrace/platform` | 成员5 | SQLite、CLI、Flask 和图表展示 |

## 3. 数据流

```text
GitHub / Git
     -> mining
     -> bugfix_links.jsonl
     -> static_analysis
     -> static_findings.jsonl
     -> constraints
     -> constraint_cases.jsonl
     -> dynamic_fuzz
     -> differential_cases.jsonl
     -> platform
     -> SQLite -> Flask -> Charts
```

各模块只通过公共 JSONL 数据交互，不直接调用其他成员模块的内部函数。

## 4. 公共接口

- `bugtrace/common/schema.py`：公共记录对象 `ArtifactRecord`。
- `bugtrace/common/io.py`：`load_jsonl`、`save_jsonl`、`append_jsonl`。
- `docs/contracts.md`：各模块输出的详细数据规范。

## 5. 技术栈

Python 3.11+、Git、Requests、SQLite、Pandas、Matplotlib、Flask、
`ast`、`libcst`、`z3-solver`、`pysnooper`/`sys.monitoring`、
Hypothesis 和 pytest。

## 6. 当前版本范围

当前版本只分析一个开源项目 `pypa/packaging`，只支持 Python、有限的
版本约束和数量受控的模糊测试样本。多语言分析、完整 PEP 440 约束
和大型分布式运行暂不实现。
