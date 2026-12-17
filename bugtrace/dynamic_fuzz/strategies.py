"""Hypothesis strategies for generated parser and version inputs."""

from __future__ import annotations

from typing import Any


def get_strategy(kind: str) -> Any:
    """Return a Hypothesis strategy for *kind*."""

    from hypothesis import strategies as st

    if kind == "version":

        @st.composite
        def version_input(draw: Any) -> str:
            major = draw(st.integers(min_value=0, max_value=20))
            minor = draw(st.integers(min_value=0, max_value=20))
            patch = draw(st.integers(min_value=0, max_value=20))
            extra = draw(st.one_of(st.none(), st.integers(min_value=0, max_value=20)))
            suffix = draw(
                st.sampled_from(
                    (
                        "",
                        "a1",
                        "b2",
                        "rc1",
                        ".post1",
                        ".dev0",
                        ".dev2",
                        "a1.dev1",
                    )
                )
            )
            value = f"{major}.{minor}.{patch}"
            if extra is not None:
                value += f".{extra}"
            return value + suffix

        return version_input()

    if kind == "requirement":
        names = st.sampled_from(["demo", "demo-pkg", "pkg_name", "x"])
        operators = st.sampled_from([">=", ">", "<=", "<", "==", "!=", "~="])
        versions = st.sampled_from(
            ["0.1", "1.0", "1.2.3", "2.0", "2.0.dev1", "1.4.*"]
        )
        extras = st.sampled_from(["", "[cli]", "[a,b]"])
        markers = st.sampled_from(
            ["", "; python_version >= '3.11'", "; os_name == 'posix'"]
        )

        @st.composite
        def requirement_input(draw: Any) -> str:
            name = draw(names)
            extra = draw(extras)
            operator = draw(operators)
            version = draw(versions)
            marker = draw(markers)
            if operator not in {"==", "!="} and version.endswith(".*"):
                version = "1.2.3"
            return f"{name}{extra}{operator}{version}{marker}"

        return requirement_input()

    if kind == "specifier":
        operators = st.sampled_from([">=", ">", "<=", "<", "==", "!=", "~="])
        versions = st.sampled_from(
            ["0.1", "1.0", "1.2.3", "2.0", "2.0.dev1", "1.4.*"]
        )

        @st.composite
        def specifier_input(draw: Any) -> str:
            operator = draw(operators)
            version = draw(versions)
            if operator not in {"==", "!="} and version.endswith(".*"):
                version = "1.2.3"
            return f"{operator}{version}"

        return specifier_input()

    return st.text(
        alphabet="0123456789abcdefghijklmnopqrstuvwxyz.-+!~_<=>[]; ",
        min_size=0,
        max_size=32,
    )
