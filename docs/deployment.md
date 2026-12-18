# BugTrace 部署与运行说明

## 1. 环境要求

- Python 3.11 或更高版本
- Git 2.30+
- 可选：GitHub Personal Access Token（只读公共仓库即可）
- 支持 Windows、Linux 和 macOS；Shell 示例以 PowerShell / Git Bash 为主

## 2. 安装

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Linux/macOS 使用 `source .venv/bin/activate`。

## 3. 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `GITHUB_TOKEN` | 空 | GitHub API Bearer Token |
| `TARGET_REPO` | `pypa/packaging` | 目标仓库 |
| `TARGET_BRANCH` | `main` | 目标分支 |
| `OUTPUT_DIR` | `data` | 默认输出根目录 |
| `BUGTRACE_DATA_DIR` | `data` | Flask 默认数据目录 |
| `BUGTRACE_DB_PATH` | `<data>/bugtrace.db` | Flask 默认数据库 |
| `BUGTRACE_CHART_DIR` | `<data>/charts` | Flask 默认图表目录 |

不要把 `.env` 或 Token 提交到 Git。

## 4. 离线演示部署

```bash
python -m bugtrace demo --output-dir data/demo
python -m bugtrace serve \
  --data-dir data/demo \
  --db data/demo/bugtrace.db \
  --charts data/demo/charts \
  --host 127.0.0.1 \
  --port 5000
```

健康检查：

```bash
curl http://127.0.0.1:5000/healthz
curl http://127.0.0.1:5000/api/summary
```

## 5. 真实仓库部署

```bash
export GITHUB_TOKEN="<optional-token>"
python -m bugtrace pipeline --data-dir data --max-commits 300 --max-issues 60 --max-fuzz-examples 30
python -m bugtrace serve --data-dir data --host 127.0.0.1 --port 5000
```

首次运行会把仓库浅对象克隆到 `data/raw/packaging-source/`，后续运行复用该仓库。
如需重新抓取最新提交，可删除该克隆目录后再次执行流水线。

匿名 GitHub API 每小时额度较低，`max-issues` 较大时部分评论会被标记为未完整采集，
不影响 Issue 主体、标签和关联分析。生产环境建议配置 `GITHUB_TOKEN`。

## 6. 增量阶段运行

```bash
python -m bugtrace mine --data-dir data
python -m bugtrace static --data-dir data --repo data/raw/packaging-source
python -m bugtrace constraints --data-dir data
python -m bugtrace fuzz --data-dir data \
  --repo data/raw/packaging-source --old-ref 23.2 --new-ref 24.0
python -m bugtrace import --data-dir data
python -m bugtrace report --data-dir data
```

`import` 可重复执行，记录按 ID upsert，不会重复入库。

## 7. 生产 WSGI

Flask 自带服务器仅用于本地开发。生产部署可使用任意 WSGI 服务器，例如安装
`waitress` 后运行：

```bash
python -m pip install waitress
waitress-serve --listen=0.0.0.0:5000 \
  --call bugtrace.platform.web:create_app
```

当前 `create_app` 是可调用工厂，适合 WSGI 服务器调用。若位于反向代理后，应由代理
终止 TLS 并限制数据目录的只读访问；不要直接暴露 SQLite 文件或仓库目录。

## 8. 验证与故障排查

```bash
python -m pytest
python -m bugtrace --version
python -m bugtrace demo --output-dir data/demo --max-examples 0
```

- **GitHub 403 / rate limit**：配置 `GITHUB_TOKEN`，减少 `--max-issues`，或增加
  `--no-github` 只分析 Git 历史。
- **图表中文缺字**：图表标签统一使用英文；页面文本由浏览器系统字体渲染。
- **动态差分无结果**：确认目标模块位于 `--old-source` / `--new-source` 的导入根目录，
  并适当增加 `--max-examples`；查看 `data/traces/` 每个用例的调用路径。
- **复现脚本找不到包**：从仓库根目录运行复现脚本，或先执行 `pip install -e .`。
- **端口占用**：给 `serve` 指定其他 `--port`。
