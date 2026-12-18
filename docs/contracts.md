# BugTrace 数据接口规范

所有模块使用 UTF-8 编码的 JSONL，一行一条 JSON 记录。公共信封由
`bugtrace.common.ArtifactRecord` 校验和序列化。

```json
{
  "id": "unique-id",
  "type": "bugfix_link",
  "source": "pypa/packaging",
  "created_at": "2026-12-14T00:00:00+00:00",
  "status": "ok",
  "data": {}
}
```

| 字段 | 含义 |
|---|---|
| `id` | 全组唯一标识 |
| `type` | `commit`、`issue`、`bugfix_link`、`static_finding`、`constraint_case` 或 `differential_case` |
| `source` | 数据来源，例如 `pypa/packaging`、版本标签或提交 ID |
| `created_at` | ISO-8601 时间 |
| `status` | `ok`、`unsupported`、`error` |
| `data` | 模块业务数据对象，必须是 JSON object |

## 1. mining 输出

输出目录默认为 `data/processed/`，同时生成：

- `commits.jsonl`
- `issues.jsonl`
- `bugfix_links.jsonl`
- `commits.csv`
- `issues.csv`

### commit

`type` 为 `commit`，`data` 字段：

```text
commit_id, commit_date, author, author_email, subject, message, body,
parents, files, files_changed, insertions, deletions, is_bugfix, linked_issues
```

`is_bugfix` 综合 conventional commit 和 Bug 修复关键词判断，合并提交不会仅因出现
普通关键词而被标记。`linked_issues` 在关联步骤完成后回填。

### issue

`type` 为 `issue`，`data` 字段：

```text
issue_number, title, url, state, created_at, updated_at, closed_at,
author, labels, label_details, comments, comments_count,
comments_complete, body
```

`comments` 是对象数组，包含 `id`、`author`、`created_at`、`updated_at`、`body`、
`url`。匿名 GitHub API 额度不足时 `comments_complete` 可为 `false`，不会破坏记录格式。

### bugfix_link

`type` 为 `bugfix_link`，`data` 字段：

```text
issue_number, issue_title, issue_url, issue_created_at, issue_closed_at,
issue_state, issue_labels, issue_comments,
commit_id, commit_date, commit_message, author, files,
link_method, confidence
```

`link_method` 为以下之一：

- `explicit_reference`：提交信息含 `#123` 或 issue URL，置信度 `1.0`；
- `commit_reference`：Issue 正文/评论包含完整或缩写提交 ID，置信度 `0.95`；
- `text_similarity`：无前两种信号时的保守文本相似度匹配，置信度不低于 `0.42`。

## 2. static_analysis 输出

文件：`data/processed/static_findings.jsonl`

`type` 为 `static_finding`，每条记录对应一个变更类型：

- `function_added`
- `function_removed`
- `signature_changed`
- `condition_changed`
- `call_relation_changed`
- `function_changed`
- `parse_error`（`status` 为 `error`）

`data` 字段：

```text
commit_id, file, function, line, before, after, change_type,
parameters_before, parameters_after,
conditions_before, conditions_after,
calls_before, calls_after
```

AST 提供函数、参数、行号和函数体摘要；LibCST 提供跨版本条件和调用表达式的结构化
提取。条件表达式和调用名会做 AST 规范化，避免无关空白导致误报。

## 3. constraints 输出

文件：`data/processed/constraint_cases.jsonl`

`type` 为 `constraint_case`，`data` 字段：

```text
constraints, satisfiable, model, candidate_version,
unsat_core, source_function
```

`model` 至少包含 `major`、`minor`、`patch`；`candidate_version` 是格式化后的可满足
版本字符串。当 `satisfiable` 为 `false` 时，`unsat_core` 只包含参与冲突的原始约束。
求解超时时 `satisfiable` 为 `null`，`status` 为 `unsupported`。

支持的操作符：

```text
>  >=  <  <=  ==  !=  ~=  ==1.2.*  !=1.2.*
```

版本模型支持 epoch、稳定版、常见 pre/dev/post 版本；不支持的 local label 会明确抛出
`ConstraintError`，不会给出错误样例。

## 4. dynamic_fuzz 输出

文件：`data/processed/differential_cases.jsonl`

`type` 为 `differential_case`，`data` 字段：

```text
function, scenario, input, old_version, new_version,
old_result, new_result, difference, trace_file, repro_file,
old_call_path_length, new_call_path_length, minimized, generated_by
```

`difference` 取值：

- `return_value_changed`
- `exception_behavior_changed`
- `exception_type_changed`
- `exception_message_changed`
- `call_path_changed`

`trace_file` 相对于 data 根目录，例如 `traces/case_001_abcd1234.trace.txt`；
`repro_file` 例如 `reproductions/case_001_abcd1234.py`。复现脚本可直接运行：

```bash
python data/reproductions/case_001_abcd1234.py
```

每个旧/新执行都发生在独立子进程中。Python 3.12+ 优先使用 `sys.monitoring` 记录
调用路径，低版本回退到 `sys.setprofile`；`pysnooper` 提供显式逐行追踪辅助函数。

## 5. SQLite 数据库

`bugtrace.platform.db.import_data_dir` 读取上述文件并幂等导入：

- `artifacts`：通用信封表；
- `commits`、`issues`、`bugfix_links`；
- `static_findings`、`constraint_cases`、`differential_cases`；
- `import_history`：每次文件导入计数与时间。

同名 ID 使用 upsert，重复导入不会产生重复行。
