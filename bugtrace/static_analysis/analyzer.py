"""AST and LibCST comparison of functions across two file revisions."""

from __future__ import annotations

import ast
import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from bugtrace.common import ArtifactRecord, RecordType

try:  # LibCST is a declared dependency, but keeping AST available is useful.
    import libcst as cst
    from libcst.metadata import MetadataWrapper, PositionProvider
except ImportError:  # pragma: no cover - exercised only in minimal environments
    cst = None
    MetadataWrapper = None
    PositionProvider = None


@dataclass(slots=True)
class FunctionSummary:
    qualified_name: str
    line: int
    end_line: int
    signature: str
    parameters: list[str] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    body: str = ""


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _normalize_expression(text: str) -> str:
    code = _collapse(text)
    try:
        return ast.unparse(ast.parse(code, mode="eval"))
    except SyntaxError:
        return code


def _format_arg(arg: ast.arg, default: ast.expr | None = None) -> str:
    text = arg.arg
    if arg.annotation is not None:
        text += f": {ast.unparse(arg.annotation)}"
    if default is not None:
        separator = " = " if arg.annotation is not None else "="
        text += f"{separator}{ast.unparse(default)}"
    return text


def _format_arguments(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    arguments = node.args
    result: list[str] = []
    positional = [*arguments.posonlyargs, *arguments.args]
    defaults: list[ast.expr | None] = [None] * (
        len(positional) - len(arguments.defaults)
    ) + list(arguments.defaults)
    for index, (arg, default) in enumerate(zip(positional, defaults)):
        result.append(_format_arg(arg, default))
        if arguments.posonlyargs and index == len(arguments.posonlyargs) - 1:
            result.append("/")
    if arguments.vararg is not None:
        result.append("*" + _format_arg(arguments.vararg))
    elif arguments.kwonlyargs:
        result.append("*")
    for arg, default in zip(arguments.kwonlyargs, arguments.kw_defaults):
        result.append(_format_arg(arg, default))
    if arguments.kwarg is not None:
        result.append("**" + _format_arg(arguments.kwarg))
    return result


class _BodyFacts(ast.NodeVisitor):
    """Collect conditions/calls without descending into nested definitions."""

    def __init__(self) -> None:
        self.conditions: list[str] = []
        self.calls: list[str] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        return

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        return

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        return

    def visit_If(self, node: ast.If) -> None:
        self.conditions.append(_normalize_expression(ast.unparse(node.test)))
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> None:
        self.conditions.append(_normalize_expression(ast.unparse(node.test)))
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        self.conditions.append(_normalize_expression(ast.unparse(node.test)))
        self.generic_visit(node)

    def visit_Assert(self, node: ast.Assert) -> None:
        self.conditions.append(_normalize_expression(ast.unparse(node.test)))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        self.calls.append(_normalize_expression(ast.unparse(node.func)))
        self.generic_visit(node)


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def summarize_ast(source: str) -> dict[str, FunctionSummary]:
    """Extract functions, signatures, conditions, and call relations."""

    tree = ast.parse(source)
    summaries: dict[str, FunctionSummary] = {}
    occurrences: dict[str, int] = {}

    def visit_body(body: list[ast.stmt], prefix: str = "") -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                base_name = f"{prefix}{node.name}"
                occurrences[base_name] = occurrences.get(base_name, 0) + 1
                count = occurrences[base_name]
                key = base_name if count == 1 else f"{base_name}#{count}"

                facts = _BodyFacts()
                for statement in node.body:
                    facts.visit(statement)
                parameters = _format_arguments(node)
                returns = (
                    f" -> {ast.unparse(node.returns)}"
                    if node.returns is not None
                    else ""
                )
                signature = f"({', '.join(parameters)}){returns}"
                summaries[key] = FunctionSummary(
                    qualified_name=base_name,
                    line=node.lineno,
                    end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
                    signature=signature,
                    parameters=parameters,
                    conditions=_unique(facts.conditions),
                    calls=sorted(set(facts.calls)),
                    body=ast.unparse(node),
                )
            elif isinstance(node, ast.ClassDef):
                visit_body(node.body, f"{prefix}{node.name}.")

    visit_body(tree.body)
    return summaries


def _collect_libcst(source: str) -> dict[str, dict[str, Any]]:
    """Use LibCST to extract line numbers, conditions, and call expressions."""

    if cst is None or MetadataWrapper is None or PositionProvider is None:
        return {}

    holder: dict[str, dict[str, Any]] = {}

    class Visitor(cst.CSTVisitor):
        METADATA_DEPENDENCIES = (PositionProvider,)

        def __init__(self, module: cst.Module) -> None:
            self.module = module
            self.class_stack: list[str] = []
            self.function_stack: list[tuple[str, dict[str, Any]]] = []
            self.occurrences: dict[str, int] = {}
            self.results: dict[str, dict[str, Any]] = {}

        def visit_ClassDef(self, node: cst.ClassDef) -> None:
            self.class_stack.append(node.name.value)

        def leave_ClassDef(self, original_node: cst.ClassDef) -> None:
            self.class_stack.pop()

        def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
            if self.function_stack:
                prefix = self.function_stack[-1][0]
            elif self.class_stack:
                prefix = ".".join(self.class_stack) + "."
            else:
                prefix = ""
            base_name = f"{prefix}{node.name.value}"
            self.occurrences[base_name] = self.occurrences.get(base_name, 0) + 1
            count = self.occurrences[base_name]
            key = base_name if count == 1 else f"{base_name}#{count}"
            position = self.get_metadata(PositionProvider, node)
            record: dict[str, Any] = {
                "line": position.start.line,
                "conditions": [],
                "calls": [],
            }
            self.results[key] = record
            self.function_stack.append((key, record))

        def leave_FunctionDef(self, original_node: cst.FunctionDef) -> None:
            self.function_stack.pop()

        def _record_condition(self, expression: cst.BaseExpression) -> None:
            if not self.function_stack:
                return
            code = self.module.code_for_node(expression)
            self.function_stack[-1][1]["conditions"].append(_normalize_expression(code))

        def visit_If(self, node: cst.If) -> None:
            self._record_condition(node.test)

        def visit_IfExp(self, node: cst.IfExp) -> None:
            self._record_condition(node.test)

        def visit_While(self, node: cst.While) -> None:
            self._record_condition(node.test)

        def visit_Assert(self, node: cst.Assert) -> None:
            self._record_condition(node.test)

        def visit_Call(self, node: cst.Call) -> None:
            if not self.function_stack:
                return
            code = self.module.code_for_node(node.func)
            self.function_stack[-1][1]["calls"].append(_normalize_expression(code))

    module = cst.parse_module(source)
    wrapper = MetadataWrapper(module)
    visitor = Visitor(wrapper.module)
    wrapper.visit(visitor)
    holder.update(visitor.results)
    return holder


def summarize_functions(source: str) -> dict[str, FunctionSummary]:
    """Combine AST facts with LibCST-extracted conditions and calls."""

    summaries = summarize_ast(source)
    try:
        cst_facts = _collect_libcst(source)
    except Exception:
        cst_facts = {}
    for key, summary in summaries.items():
        facts = cst_facts.get(key)
        if not facts:
            continue
        summary.line = int(facts.get("line", summary.line))
        summary.conditions = _unique(facts.get("conditions", summary.conditions))
        summary.calls = sorted(set(facts.get("calls", summary.calls)))
    return summaries


def _record_id(
    commit_id: str,
    file_path: str,
    function: str,
    change_type: str,
) -> str:
    digest = hashlib.sha1(
        f"{commit_id}:{file_path}:{function}:{change_type}".encode("utf-8")
    ).hexdigest()[:12]
    return f"static-{commit_id[:10]}-{digest}"


def _common_fields(
    commit_id: str,
    file_path: str,
    function: str,
    line: int,
    before: FunctionSummary | None,
    after: FunctionSummary | None,
) -> dict[str, Any]:
    return {
        "commit_id": commit_id,
        "file": file_path,
        "function": function,
        "line": line,
        "parameters_before": before.parameters if before else [],
        "parameters_after": after.parameters if after else [],
        "conditions_before": before.conditions if before else [],
        "conditions_after": after.conditions if after else [],
        "calls_before": before.calls if before else [],
        "calls_after": after.calls if after else [],
    }


def analyze_file_change(
    *,
    commit_id: str,
    file_path: str,
    before_source: str | None,
    after_source: str | None,
) -> list[ArtifactRecord]:
    """Compare two Python file revisions and return structured findings."""

    before_source = before_source or ""
    after_source = after_source or ""
    try:
        before_functions = summarize_functions(before_source) if before_source else {}
        after_functions = summarize_functions(after_source) if after_source else {}
    except SyntaxError as exc:
        body = _common_fields(commit_id, file_path, "", 0, None, None)
        body.update(
            {
                "before": before_source[:2000],
                "after": after_source[:2000],
                "change_type": "parse_error",
                "error": str(exc),
            }
        )
        return [
            ArtifactRecord(
                id=_record_id(commit_id, file_path, "", "parse_error"),
                type=RecordType.STATIC_FINDING,
                source=commit_id,
                status="error",
                data=body,
            )
        ]

    records: list[ArtifactRecord] = []
    ordered_names = [
        *after_functions.keys(),
        *(name for name in before_functions if name not in after_functions),
    ]

    for name in ordered_names:
        before = before_functions.get(name)
        after = after_functions.get(name)
        public_name = (after or before).qualified_name  # type: ignore[union-attr]
        line = after.line if after else before.line  # type: ignore[union-attr]
        common = _common_fields(
            commit_id,
            file_path,
            public_name,
            line,
            before,
            after,
        )

        if before is None and after is not None:
            data = {
                **common,
                "before": "",
                "after": after.signature,
                "change_type": "function_added",
            }
            records.append(
                ArtifactRecord(
                    id=_record_id(commit_id, file_path, public_name, "function_added"),
                    type=RecordType.STATIC_FINDING,
                    source=commit_id,
                    data=data,
                )
            )
            continue

        if after is None and before is not None:
            data = {
                **common,
                "before": before.signature,
                "after": "",
                "change_type": "function_removed",
            }
            records.append(
                ArtifactRecord(
                    id=_record_id(
                        commit_id, file_path, public_name, "function_removed"
                    ),
                    type=RecordType.STATIC_FINDING,
                    source=commit_id,
                    data=data,
                )
            )
            continue

        assert before is not None and after is not None
        changed = False

        if before.signature != after.signature:
            changed = True
            data = {
                **common,
                "before": before.signature,
                "after": after.signature,
                "change_type": "signature_changed",
            }
            records.append(
                ArtifactRecord(
                    id=_record_id(
                        commit_id, file_path, public_name, "signature_changed"
                    ),
                    type=RecordType.STATIC_FINDING,
                    source=commit_id,
                    data=data,
                )
            )

        if before.conditions != after.conditions:
            changed = True
            data = {
                **common,
                "before": "\n".join(before.conditions),
                "after": "\n".join(after.conditions),
                "change_type": "condition_changed",
            }
            records.append(
                ArtifactRecord(
                    id=_record_id(
                        commit_id, file_path, public_name, "condition_changed"
                    ),
                    type=RecordType.STATIC_FINDING,
                    source=commit_id,
                    data=data,
                )
            )

        if before.calls != after.calls:
            changed = True
            data = {
                **common,
                "before": ", ".join(before.calls),
                "after": ", ".join(after.calls),
                "change_type": "call_relation_changed",
            }
            records.append(
                ArtifactRecord(
                    id=_record_id(
                        commit_id,
                        file_path,
                        public_name,
                        "call_relation_changed",
                    ),
                    type=RecordType.STATIC_FINDING,
                    source=commit_id,
                    data=data,
                )
            )

        if before.body != after.body and not changed:
            data = {
                **common,
                "before": before.body[:4000],
                "after": after.body[:4000],
                "change_type": "function_changed",
            }
            records.append(
                ArtifactRecord(
                    id=_record_id(
                        commit_id, file_path, public_name, "function_changed"
                    ),
                    type=RecordType.STATIC_FINDING,
                    source=commit_id,
                    data=data,
                )
            )

    return records


def function_summary_to_dict(summary: FunctionSummary) -> dict[str, Any]:
    """Expose a JSON-friendly representation for debugging/tests."""

    return asdict(summary)
