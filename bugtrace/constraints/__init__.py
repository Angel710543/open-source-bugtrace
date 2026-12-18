"""Member 3: Z3 version and branch constraint modelling."""

from .cases import ConstraintResult, DEFAULT_CASES, run_constraint_cases, solve_case
from .version_model import (
    ConstraintError,
    Specifier,
    VersionTerm,
    normalize_constraints,
    parse_specifier,
    parse_version,
)
from .z3_solver import (
    solve_branch_condition,
    solve_constraints,
)

__all__ = [
    "ConstraintError",
    "ConstraintResult",
    "DEFAULT_CASES",
    "Specifier",
    "VersionTerm",
    "normalize_constraints",
    "parse_specifier",
    "parse_version",
    "run_constraint_cases",
    "solve_branch_condition",
    "solve_case",
    "solve_constraints",
]
