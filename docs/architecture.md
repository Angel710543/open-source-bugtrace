# BugTrace 系统架构

## 1. 项目目标

BugTrace 面向 Python 开源项目，以 `pypa/packaging` 为案例，结合 Git 与 GitHub
历史、静态差异分析、Z3 约束求解、跨版本动态差分和 Hypothesis 模糊测试，分析缺陷
演化规律与测试薄弱点，并通过 SQLite、图表、CLI 与 Flask 页面展示结果。

## 2. 模块边界

| 模块 | 目录 | 负责人 | 主要职责 |
|---|---|---|---|
| 数据采集 | `bugtrace/mining/` | 成员1 | 获取提交、Issue、标签、评论，识别 Bugfix 并关联 Issue |
| 静态分析 | `bugtrace/static_analysis/` | 成员2 | 使用 AST/LibCST 比较函数、参数、条件和调用关系 |
| 约束求解 | `bugtrace/constraints/` | 成员3 | 使用 Z3 分析版本范围和简单分支条件 |
| 动态分析 | `bugtrace/dynamic_fuzz/` | 成员4 | 隔离执行、动态追踪、跨版本差分、Hypothesis 缩小与复现 |
| 平台集成 | `bugtrace/common/`、`bugtrace/platform/` | 成员5 | 公共信封、SQLite、Pandas、图表、CLI、Flask、集成测试 |

各业务模块只通过 JSONL 文件交换数据，不直接调用其他业务模块的内部实现。
平台层可以将各模块作为流水线阶段编排，并统一读取产物。

## 3. 数据流

```text
Git / GitHub
    │
    ▼
mining ──► commits.jsonl / issues.jsonl / bugfix_links.jsonl
    │
    ▼
static_analysis ──► static_findings.jsonl
    │
    ├──────────────► constraints ──► constraint_cases.jsonl
    │
    └──────────────► dynamic_fuzz ──► differential_cases.jsonl
                                      traces/*.trace.txt
                                      reproductions/*.py
    │
    ▼
platform
    ├── SQLite（artifacts + 归一化业务表）
    ├── Pandas 指标与脆弱文件评分
    ├── Matplotlib 图表
    ├── argparse 统一 CLI
    └── Flask 仪表盘与 JSON API
```

## 4. 核心设计

### 4.1 公共信封

`ArtifactRecord` 对 `id`、`type`、`source`、`status`、`created_at`、`data` 做统一
验证。`load_jsonl` 在读取时校验每条记录，`save_jsonl` 和 `append_jsonl` 在写入前
规范化时间戳和枚举值。

### 4.2 Git 采集

mining 使用 `git log --numstat` 一次批量读取提交与文件统计；Bugfix 识别排除纯合并
提交并综合 conventional commit、Bug 关键词和显式 Issue 引用。Issue 关联按
显式引用、Issue 中提交哈希、保守文本相似度的优先级执行。

### 4.3 静态分析

AST 用于稳定提取函数定义、签名、参数、行号与规范化函数体；LibCST 用于精确遍历
`If`、`IfExp`、`While`、`Assert` 和 `Call` 节点。所有比较先规范化表达式文本，
避免缩进或空格变化产生噪声。

### 4.4 Z3 版本模型

每个版本被编码为固定长度的有序整数向量：

```text
(epoch, release_0..release_n, category, stage, pre_num, dev_flag, dev_num, post_num)
```

关系操作符转换为字典序比较；`~=` 和通配符转换成前缀条件与上下界组合。每条用户
约束使用 `assert_and_track` 跟踪，不可满足时直接返回对应原始约束作为冲突核心。

### 4.5 动态差分与模糊测试

- 旧版和新版在同一输入上分别启动独立 Python 子进程，避免 `sys.modules` 污染；
- Python 3.12+ 通过 `sys.monitoring` 记录 in-root `call/return/exception` 事件，
  低版本回退到 `sys.setprofile`；
- Hypothesis 的 `find` 搜索可触发差异的输入并自动缩小；对确定性种子命中的差异
  再执行 delta debugging；
- 每个差异写出调用路径追踪和独立复现脚本，复现脚本可脱离测试框架执行。

### 4.6 平台分析

SQLite 同时保留通用 `artifacts` 和按类型归一的表，便于审计与 SQL 查询。脆弱文件
评分为：

```text
score = 3.0 * bugfix_touches
      + 2.5 * condition_changes
      + 2.0 * signature_changes
      + 1.5 * call_relation_changes
      + 1.0 * static_findings
```

Flask 页面直接读取 SQLite 最新聚合结果；Matplotlib 使用非交互 `Agg` 后端生成静态
PNG 图表，便于离线展示。

## 5. 当前范围与限制

- 当前只支持 Python 和 `pypa/packaging` 案例；
- Z3 模型限定为常见版本运算符与简单 `and/or/not` 分支条件；
- 不支持 local version label 和 pre-release 的 post-release 组合；
- GitHub 匿名 API 有速率限制，评论抓取会保守降级；
- 动态模糊测试限制场景、输入长度、示例数和单次进程超时。
