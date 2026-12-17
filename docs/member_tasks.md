# 成员任务完成对照

## 成员1：数据采集与 Bug 演化数据

- 负责目录：`bugtrace/mining/`
- Git 历史：`git.py` 使用 `git log --numstat` 批量采集提交、作者、时间、文件、增删行。
- GitHub：`github.py` 使用 Requests 获取 Issue、标签和评论，处理分页与匿名速率额度。
- Bugfix 识别：`links.py` 识别修复关键词与 conventional commit，过滤纯合并提交。
- Issue 关联：优先显式 `#编号` / Issue URL，其次 Issue 中的提交哈希，最后使用保守文本相似度。
- 输出：`commits.jsonl`、`issues.jsonl`、`bugfix_links.jsonl` 以及 `commits.csv`、`issues.csv`。
- 测试：`tests/test_mining.py`。

## 成员2：AST 与 LibCST 静态分析

- 负责目录：`bugtrace/static_analysis/`
- AST：提取函数签名、参数、行号、条件、调用关系与规范化函数体。
- LibCST：精确遍历 `If`、`IfExp`、`While`、`Assert`、`Call`，提取条件与调用表达式。
- 跨版本比较：读取 Bugfix 提交及其父提交，按函数输出新增、删除、签名变化、条件变化、
  调用关系变化和一般函数体变化。
- 输出：`static_findings.jsonl`。
- 测试：`tests/test_static_analysis.py`。

## 成员3：Z3 约束建模与边界输入

- 负责目录：`bugtrace/constraints/`
- 支持操作符：`>`、`>=`、`<`、`<=`、`==`、`!=`，并扩展 `~=` 与 `==/!= x.y.*`。
- 可满足时输出 `model` 与 `candidate_version`。
- 不可满足时通过 Z3 unsat core 输出原始冲突约束。
- 支持 `version` 与 `major/minor/patch` 上的简单 `and/or/not` 分支条件。
- 输出：`constraint_cases.jsonl`。
- 测试：`tests/test_constraints.py`。

## 成员4：动态追踪、跨版本差分与模糊测试

- 负责目录：`bugtrace/dynamic_fuzz/`
- 隔离执行：旧/新版本分别在独立 Python 子进程中运行。
- 差异类型：返回值、异常行为、异常类型、异常消息、调用路径。
- 动态追踪：Python 3.12+ 使用 `sys.monitoring`，低版本回退 `sys.setprofile`；
  `tracer.py` 同时提供 PySnooper 逐行追踪辅助函数。
- 模糊测试：Hypothesis 生成版本、Requirement 与 Specifier 输入并搜索差异；
  对种子命中的差异执行 delta debugging。
- 自动产物：`differential_cases.jsonl`、`traces/*.trace.txt`、
  `reproductions/*.py`。
- 真实回归场景：`pypa/packaging` 23.2 → 24.0，`Specifier("==2!1.0.0.0.*")`
  对输入 `2!1` 的匹配结果由 `False` 变为 `True`，可自动缩小并生成追踪与复现脚本。
- 测试：`tests/test_dynamic_fuzz.py`。

## 成员5：平台集成、数据库、CLI 与 Web

- 负责目录：`bugtrace/common/`、`bugtrace/platform/`
- 公共契约：`ArtifactRecord`、JSONL 读写、提交与 Issue 记录类型。
- 数据库：`db.py` 建立通用 `artifacts` 与归一化业务表，支持幂等导入。
- 分析：`analytics.py` 使用 SQLite/Pandas 计算时间线、生命周期、作者、标签和脆弱文件排行。
- 图表：`charts.py` 使用 Matplotlib `Agg` 后端生成 5 张 PNG。
- CLI：`cli.py` 提供 `mine`、`static`、`constraints`、`fuzz`、`import`、`report`、
  `serve`、`demo`、`pipeline`。
- Web：`web.py` + `templates/dashboard.html` + `static/dashboard.css/js` 展示全部模块结果，
  并提供 `/api/summary`、`/api/metrics`、`/api/artifacts/<type>`、`/healthz`。
- 集成测试：`tests/test_platform.py`、`tests/test_pipeline.py`。
