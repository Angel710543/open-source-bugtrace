# BugTrace

BugTrace 是一个面向 Python 开源项目的缺陷演化分析平台。当前案例为
`pypa/packaging`，完整链路覆盖：

- Git 提交、GitHub Issue、标签与评论采集，以及 Bugfix 提交识别和 Issue 关联；
- 修复前后函数、参数、条件表达式和调用关系的 AST/LibCST 差异分析；
- 版本范围与简单分支条件的 Z3 约束建模、可满足样例和冲突核心；
- 隔离子进程跨版本执行、`sys.monitoring` 调用追踪、Hypothesis 模糊测试、
  自动缩小输入、追踪文件与复现脚本；
- SQLite 归一化存储、Pandas 指标分析、Matplotlib 图表、统一 CLI 和 Flask 仪表盘。

## 快速开始

需要 Python 3.11+ 和 Git。

```bash
python --version
python -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pytest
```

## 一键离线演示

没有 GitHub Token 或网络时，可直接生成完整演示数据、SQLite 数据库、图表和差分复现产物：

```bash
python -m bugtrace demo --output-dir data/demo
python -m bugtrace serve \
  --data-dir data/demo \
  --db data/demo/bugtrace.db \
  --charts data/demo/charts \
  --port 5000
```

浏览器打开 `http://127.0.0.1:5000`。演示数据使用独立的 `demo_pkg` 前后版本包，
实际执行差分测试，不依赖外部服务。

内置的真实历史回归场景对应 `pypa/packaging` 23.2 → 24.0 的 Issue #683：
`Specifier("==2!1.0.0.0.*").contains("2!1")` 在 23.2 返回 `False`，在 24.0 返回
`True`。差分流水线会自动把初始输入缩小为 `2!1`，并生成调用路径追踪和复现脚本。

## 真实项目流水线

复制 `.env.example` 为 `.env` 并在需要时填写 `GITHUB_TOKEN`。未设置 Token 时仍可采集
Git 历史，GitHub API 会使用匿名额度并对可选评论抓取做保守降级。

```bash
export GITHUB_TOKEN=""
python -m bugtrace pipeline --data-dir data
python -m bugtrace serve --data-dir data --port 5000
```

流水线执行顺序：

```text
Git/GitHub
  -> commits.jsonl / issues.jsonl / bugfix_links.jsonl
  -> static_findings.jsonl
  -> constraint_cases.jsonl
  -> differential_cases.jsonl + traces/ + reproductions/
  -> bugtrace.db + charts/
  -> Flask dashboard
```

也可以分阶段运行：

| 命令 | 作用 |
|---|---|
| `python -m bugtrace mine` | 克隆或复用仓库并采集 Git/GitHub 数据 |
| `python -m bugtrace static --repo <repo>` | 对 Bugfix 提交做 AST/LibCST 分析 |
| `python -m bugtrace constraints` | 生成并求解 Z3 约束用例 |
| `python -m bugtrace fuzz --old-source <v1> --new-source <v2>` | 运行跨版本差分与 Hypothesis 模糊测试 |
| `python -m bugtrace import --data-dir data` | 将 JSONL 结果导入 SQLite 并生成图表 |
| `python -m bugtrace report --data-dir data` | 只重新生成图表 |
| `python -m bugtrace serve --data-dir data` | 启动 Flask 仪表盘 |
| `python -m bugtrace demo` | 生成完整离线演示 |

每个业务模块也可以单独运行：

```bash
python -m bugtrace.mining --repo <repo>
python -m bugtrace.static_analysis --repo <repo>
python -m bugtrace.constraints
python -m bugtrace.dynamic_fuzz --old-source <v1> --new-source <v2>
```

## 输出产物

```text
data/
├── processed/
│   ├── commits.jsonl
│   ├── issues.jsonl
│   ├── bugfix_links.jsonl
│   ├── commits.csv
│   ├── issues.csv
│   ├── static_findings.jsonl
│   ├── constraint_cases.jsonl
│   └── differential_cases.jsonl
├── traces/                 # 每个差分用例的旧/新调用轨迹
├── reproductions/          # 可独立运行的自动生成复现脚本
├── charts/                 # Matplotlib PNG 图表
└── bugtrace.db             # SQLite 分析数据库
```

所有跨模块 JSONL 记录均使用 `ArtifactRecord` 公共信封，详细字段见
[`docs/contracts.md`](docs/contracts.md)。

## 模块与成员分工

| 成员 | 目录 | 核心职责 | 主要输出 |
|---|---|---|---|
| 成员1 | `bugtrace/mining/` | Git/GitHub 采集、Bugfix 识别与关联 | `commits.jsonl`、`issues.jsonl`、`bugfix_links.jsonl` |
| 成员2 | `bugtrace/static_analysis/` | AST + LibCST 跨版本差异 | `static_findings.jsonl` |
| 成员3 | `bugtrace/constraints/` | Z3 版本范围与分支约束 | `constraint_cases.jsonl` |
| 成员4 | `bugtrace/dynamic_fuzz/` | 跨版本差分、调用追踪、Hypothesis 缩小 | `differential_cases.jsonl`、轨迹、复现脚本 |
| 成员5 | `bugtrace/common/`、`bugtrace/platform/` | 公共契约、SQLite、图表、CLI、Flask | SQLite DB、图表、Web 页面 |

更细的任务对照见 [`docs/member_tasks.md`](docs/member_tasks.md)，部署与运维说明见
[`docs/deployment.md`](docs/deployment.md)。

## 测试

```bash
python -m pytest
python -m pytest --cov=bugtrace --cov-report=term-missing
```

测试覆盖真实临时 Git 仓库、GitHub 客户端模拟、AST/LibCST 差异、Z3 边界与冲突核心、
隔离子进程差分、Hypothesis 缩小、SQLite 幂等导入、Flask API、图表生成和离线完整流水线。

## 数据与安全

- `.env`、虚拟环境、SQLite、原始数据和追踪文件默认被 `.gitignore` 忽略。
- GitHub Token 仅从 `GITHUB_TOKEN` 环境变量或命令参数读取，不写入生成数据。
- 差分测试在独立 Python 子进程中执行，并设置单次超时；输入生成范围有上限。
- 当前版本限定分析 Python 与 `pypa/packaging`，版本约束覆盖常规 PEP 440 语义，
  不处理 local version label 和 pre-release 的 post-release 等复杂组合。
