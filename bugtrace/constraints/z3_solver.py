"""Z3 encoding for version ranges and simple branch predicates."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

import z3

from .version_model import (
    ConstraintError,
    Specifier,
    VersionTerm,
    normalize_constraints,
    parse_specifier,
    parse_version,
)


@dataclass(slots=True)
class VersionVariables:
    epoch: z3.ArithRef
    release: list[z3.ArithRef]
    category: z3.ArithRef
    stage: z3.ArithRef
    pre_num: z3.ArithRef
    dev_flag: z3.ArithRef
    dev_num: z3.ArithRef
    post_num: z3.ArithRef
    domain: list[z3.BoolRef]

    def as_tuple(self) -> tuple[z3.ArithRef, ...]:
        return (
            self.epoch,
            *self.release,
            self.category,
            self.stage,
            self.pre_num,
            self.dev_flag,
            self.dev_num,
            self.post_num,
        )

    def release_var(self, index: int) -> z3.ArithRef:
        if index < len(self.release):
            return self.release[index]
        return z3.Int(f"release_overflow_{index}")


def _make_variables(release_width: int) -> VersionVariables:
    epoch = z3.Int("epoch")
    release = [z3.Int(f"release_{index}") for index in range(release_width)]
    category = z3.Int("category")
    stage = z3.Int("stage")
    pre_num = z3.Int("pre_num")
    dev_flag = z3.Int("dev_flag")
    dev_num = z3.Int("dev_num")
    post_num = z3.Int("post_num")

    domain: list[z3.BoolRef] = [
        epoch >= 0,
        *[part >= 0 for part in release],
        z3.Or(category == 0, category == 1, category == 3, category == 4),
        stage >= 0,
        stage <= 2,
        pre_num >= 0,
        z3.Or(dev_flag == 0, dev_flag == 1),
        dev_num >= 0,
        post_num >= 0,
        z3.Implies(
            category == 0,
            z3.And(
                stage == 0,
                pre_num == 0,
                dev_flag == 0,
                post_num == 0,
            ),
        ),
        z3.Implies(
            category == 1,
            z3.And(post_num == 0, z3.Implies(dev_flag == 1, dev_num == 0)),
        ),
        z3.Implies(
            category == 3,
            z3.And(
                stage == 0,
                pre_num == 0,
                dev_flag == 1,
                dev_num == 0,
                post_num == 0,
            ),
        ),
        z3.Implies(
            category == 4,
            z3.And(
                stage == 0,
                pre_num == 0,
                z3.Implies(dev_flag == 1, dev_num == 0),
            ),
        ),
    ]
    return VersionVariables(
        epoch=epoch,
        release=release,
        category=category,
        stage=stage,
        pre_num=pre_num,
        dev_flag=dev_flag,
        dev_num=dev_num,
        post_num=post_num,
        domain=domain,
    )


def _tuple_equal(left: tuple[Any, ...], right: tuple[Any, ...]) -> z3.BoolRef:
    return z3.And(*[a == b for a, b in zip(left, right)])


def _lex_less(left: tuple[Any, ...], right: tuple[Any, ...]) -> z3.BoolRef:
    disjunctions = []
    for index in range(len(left)):
        equal_prefix = [left[pos] == right[pos] for pos in range(index)]
        disjunctions.append(z3.And(*equal_prefix, left[index] < right[index]))
    return z3.Or(*disjunctions)


def _lex_less_equal(left: tuple[Any, ...], right: tuple[Any, ...]) -> z3.BoolRef:
    return z3.Or(_tuple_equal(left, right), _lex_less(left, right))


def _compare_tuples(
    left: tuple[Any, ...],
    right: tuple[Any, ...],
    operator: str,
) -> z3.BoolRef:
    if operator == "==":
        return _tuple_equal(left, right)
    if operator == "!=":
        return z3.Not(_tuple_equal(left, right))
    if operator == "<":
        return _lex_less(left, right)
    if operator == "<=":
        return _lex_less_equal(left, right)
    if operator == ">":
        return _lex_less(right, left)
    if operator == ">=":
        return _lex_less_equal(right, left)
    raise ConstraintError(f"Unsupported comparison operator: {operator!r}")


def _prefix_expression(
    variables: VersionVariables,
    term: VersionTerm,
    prefix: tuple[int, ...],
) -> z3.BoolRef:
    parts: list[z3.BoolRef] = [variables.epoch == term.epoch]
    for index, expected in enumerate(prefix):
        parts.append(variables.release_var(index) == expected)
    return z3.And(*parts)


def _specifier_expression(
    variables: VersionVariables,
    specifier: Specifier,
    release_width: int,
) -> z3.BoolRef:
    term = specifier.term
    if specifier.operator == "~=":
        if len(term.release) < 2:
            raise ConstraintError("Compatible release (~=) needs at least two parts.")
        lower = _compare_tuples(
            variables.as_tuple(),
            term.fields(release_width),
            ">=",
        )
        upper = _prefix_expression(variables, term, term.release[:-1])
        return z3.And(lower, upper)

    if specifier.wildcard:
        assert specifier.prefix is not None
        prefix = _prefix_expression(variables, term, specifier.prefix)
        return prefix if specifier.operator == "==" else z3.Not(prefix)

    return _compare_tuples(
        variables.as_tuple(),
        term.fields(release_width),
        specifier.operator,
    )


def _term_from_model(model: z3.ModelRef, variables: VersionVariables) -> VersionTerm:
    def value(expression: z3.ArithRef) -> int:
        return int(model.eval(expression, model_completion=True).as_long())

    return VersionTerm(
        epoch=value(variables.epoch),
        release=tuple(value(part) for part in variables.release),
        category=value(variables.category),
        stage=value(variables.stage),
        pre_num=value(variables.pre_num),
        dev_flag=value(variables.dev_flag),
        dev_num=value(variables.dev_num),
        post_num=value(variables.post_num),
    )


def _model_dict(term: VersionTerm, release_width: int) -> dict[str, int]:
    labels = ["major", "minor", "patch"]
    labels.extend(f"release_{index}" for index in range(3, release_width))
    result = {label: term.release[index] for index, label in enumerate(labels)}
    if term.epoch:
        result["epoch"] = term.epoch
    return result


def _solve(
    variables: VersionVariables,
    assertions: list[tuple[z3.BoolRef, str]],
    original_constraints: list[str],
    *,
    release_width: int,
    source_function: str | None,
    timeout_ms: int,
) -> dict[str, Any]:
    solver = z3.Solver()
    solver.set("timeout", timeout_ms)
    solver.add(*variables.domain)
    for assertion, label in assertions:
        solver.assert_and_track(assertion, label)

    check = solver.check()
    if check == z3.sat:
        model = solver.model()
        term = _term_from_model(model, variables)
        return {
            "constraints": original_constraints,
            "satisfiable": True,
            "model": _model_dict(term, release_width),
            "candidate_version": term.format(release_width),
            "unsat_core": [],
            "source_function": source_function,
        }
    if check == z3.unsat:
        by_label = {
            label: constraint
            for (_, label), constraint in zip(assertions, original_constraints)
        }
        core_labels = [str(item) for item in solver.unsat_core()]
        core = [
            by_label[label]
            for label in sorted(core_labels, key=lambda text: int(text[1:]))
            if label in by_label
        ]
        return {
            "constraints": original_constraints,
            "satisfiable": False,
            "model": None,
            "candidate_version": None,
            "unsat_core": core,
            "source_function": source_function,
        }
    return {
        "constraints": original_constraints,
        "satisfiable": None,
        "model": None,
        "candidate_version": None,
        "unsat_core": [],
        "source_function": source_function,
        "reason": "solver_unknown",
    }


def solve_constraints(
    constraints: str | Iterable[str] | Mapping[str, Any],
    *,
    source_function: str | None = None,
    timeout_ms: int = 5000,
    release_width: int | None = None,
) -> dict[str, Any]:
    """Check a version-range conjunction with Z3 and return a model/core."""

    normalized = normalize_constraints(constraints)
    specifiers: list[Specifier] = []
    for text in normalized:
        try:
            specifiers.append(parse_specifier(text))
        except ConstraintError:
            # normalize_constraints can leave boolean expressions intact.
            raise

    width = max(
        [release_width or 3, 3, *(len(spec.term.release) for spec in specifiers)]
    )
    variables = _make_variables(width)
    assertions = [
        (
            _specifier_expression(variables, specifier, width),
            f"c{index}",
        )
        for index, specifier in enumerate(specifiers)
    ]
    return _solve(
        variables,
        assertions,
        normalized,
        release_width=width,
        source_function=source_function,
        timeout_ms=timeout_ms,
    )


class _BranchCompiler:
    def __init__(self, variables: VersionVariables, release_width: int) -> None:
        self.variables = variables
        self.release_width = release_width

    def compile(self, expression: str) -> z3.BoolRef:
        try:
            tree = ast.parse(expression, mode="eval")
        except SyntaxError as exc:
            raise ConstraintError(f"Invalid branch expression: {expression!r}") from exc
        return self._bool(tree.body)

    def _bool(self, node: ast.AST) -> z3.BoolRef:
        if isinstance(node, ast.BoolOp):
            values = [self._bool(value) for value in node.values]
            return z3.And(*values) if isinstance(node.op, ast.And) else z3.Or(*values)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return z3.Not(self._bool(node.operand))
        if isinstance(node, ast.Constant) and isinstance(node.value, bool):
            return z3.BoolVal(node.value)
        if isinstance(node, ast.Compare):
            if len(node.ops) != 1:
                raise ConstraintError("Chained comparisons are not supported.")
            left = self._operand(node.left)
            right = self._operand(node.comparators[0])
            operator = self._operator(node.ops[0])
            if left[0] != right[0]:
                raise ConstraintError("Cannot compare a version with an integer field.")
            if left[0] == "version":
                return _compare_tuples(left[1], right[1], operator)
            return _compare_tuples(left[1], right[1], operator)
        raise ConstraintError(
            f"Unsupported branch condition node: {type(node).__name__}"
        )

    def _operand(
        self, node: ast.AST
    ) -> tuple[str, tuple[Any, ...]]:
        if isinstance(node, ast.Name):
            if node.id == "version":
                return "version", self.variables.as_tuple()
            int_names = {
                "major": self.variables.release_var(0),
                "minor": self.variables.release_var(1),
                "patch": self.variables.release_var(2),
            }
            if node.id in int_names:
                return "int", (int_names[node.id],)
            raise ConstraintError(f"Unsupported branch variable: {node.id!r}")
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                term = parse_version(node.value)
                return "version", term.fields(self.release_width)
            if isinstance(node.value, int) and not isinstance(node.value, bool):
                return "int", (int(node.value),)
        raise ConstraintError("Unsupported branch operand.")

    @staticmethod
    def _operator(node: ast.cmpop) -> str:
        mapping = {
            ast.Lt: "<",
            ast.LtE: "<=",
            ast.Gt: ">",
            ast.GtE: ">=",
            ast.Eq: "==",
            ast.NotEq: "!=",
        }
        for cls, operator in mapping.items():
            if isinstance(node, cls):
                return operator
        raise ConstraintError(f"Unsupported comparison: {type(node).__name__}")


def solve_branch_condition(
    condition: str,
    *,
    source_function: str | None = None,
    timeout_ms: int = 5000,
) -> dict[str, Any]:
    """Compile a simple ``and/or/not`` branch predicate into Z3."""

    variables = _make_variables(3)
    compiler = _BranchCompiler(variables, 3)
    expression = compiler.compile(condition)
    return _solve(
        variables,
        [(expression, "c0")],
        [condition],
        release_width=3,
        source_function=source_function,
        timeout_ms=timeout_ms,
    )
