# BugTrace 数据接口规范

所有模块使用 UTF-8 编码的 JSONL，一行一条 JSON 记录。公共记录格式如下：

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

固定字段：

| 字段 | 含义 |
|---|---|
| `id` | 全组唯一标识 |
| `type` | `bugfix_link`、`static_finding`、`constraint_case` 或 `differential_case` |
| `source` | 数据来源，例如 `pypa/packaging` 或提交 ID |
| `created_at` | ISO-8601 时间 |
| `status` | 建议使用 `ok`、`unsupported`、`error` |
| `data` | 模块自己的业务数据对象 |

## 1. mining 输出

文件：`data/processed/bugfix_links.jsonl`

`type` 为 `bugfix_link`，`data` 建议包含：

```text
issue_number, issue_title, issue_url, issue_created_at,
issue_labels, issue_comments, commit_id, commit_date,
commit_message, author, files
```

## 2. static_analysis 输出

文件：`data/processed/static_findings.jsonl`

`type` 为 `static_finding`，`data` 建议包含：

```text
commit_id, file, function, line, before, after, change_type
```

## 3. constraints 输出

文件：`data/processed/constraint_cases.jsonl`

`type` 为 `constraint_case`，`data` 建议包含：

```text
constraints, satisfiable, model, unsat_core, source_function
```

## 4. dynamic_fuzz 输出

文件：`data/processed/differential_cases.jsonl`

`type` 为 `differential_case`，`data` 建议包含：

```text
function, input, old_version, new_version, old_result,
new_result, difference, trace_file
```

任何模块需要调整字段时，应先在 GitHub Issue 中说明，并同步修改本文件和
`bugtrace/common/schema.py`。
