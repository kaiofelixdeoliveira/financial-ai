"""AST-based import boundary tests.

Enforces AD-1 (Hexagonal Dependency Direction) without running any code.

Rules enforced:
- domain/ must not import application, infrastructure, api, worker, or any
  external framework (boto3, sqlalchemy, alembic, fastapi, langchain*,
  langgraph, structlog, opentelemetry, ...).
- application/ must not import infrastructure, api, worker, or the same
  external framework list.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Generator


PROJECT_ROOT = Path(__file__).parents[2]
SRC_ROOT = PROJECT_ROOT / "src" / "financial_ai"


DOMAIN_EXTERNAL_FRAMEWORKS: frozenset[str] = frozenset(
    {
        "boto3",
        "botocore",
        "sqlalchemy",
        "alembic",
        "fastapi",
        "starlette",
        "langchain",
        "langchain_core",
        "langchain_aws",
        "langchain_community",
        "langgraph",
        "structlog",
        "opentelemetry",
    }
)

# application/ may import langchain_core (@tool decoration) and langgraph (StateGraph orchestration)
APPLICATION_EXTERNAL_FRAMEWORKS: frozenset[str] = DOMAIN_EXTERNAL_FRAMEWORKS - frozenset({"langchain_core", "langgraph"})

DOMAIN_FORBIDDEN_INTERNAL_PREFIXES: frozenset[str] = frozenset(
    {
        "financial_ai.application",
        "financial_ai.infrastructure",
        "financial_ai.api",
        "financial_ai.worker",
    }
)

APPLICATION_FORBIDDEN_INTERNAL_PREFIXES: frozenset[str] = frozenset(
    {
        "financial_ai.infrastructure",
        "financial_ai.api",
        "financial_ai.worker",
    }
)


def iter_python_files(directory: Path) -> Generator[Path, None, None]:
    for path in sorted(directory.rglob("*.py")):
        yield path


def collect_imports(filepath: Path) -> list[tuple[int, str]]:
    """Return (lineno, absolute_module_name) pairs for every import in *filepath*.

    Handles four forms:
    1. ``import foo.bar``  → ("foo.bar",)
    2. ``from foo.bar import baz`` (absolute) → ("foo.bar", "foo.bar.baz")
    3. ``from ..pkg import x`` (relative, module not None) → resolved absolute name
    4. ``from . import x`` (relative, module None) → skipped (intra-package)
    """
    source = filepath.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(filepath))
    results: list[tuple[int, str]] = []
    src_root = SRC_ROOT.parent  # the "src/" directory

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                results.append((node.lineno, alias.name))

        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                # Relative import — resolve to absolute module path.
                if node.module is not None:
                    try:
                        rel = filepath.relative_to(src_root)
                        pkg_parts = list(rel.with_suffix("").parts)
                        # Drop the last `level` path components to find the base package.
                        base = pkg_parts[: len(pkg_parts) - node.level]
                        absolute_module = ".".join(base + [node.module])
                        results.append((node.lineno, absolute_module))
                    except (ValueError, IndexError):
                        pass  # file outside src_root or level exceeds depth; skip
                # level > 0, module None → ``from . import x``; intra-package, safe.

            elif node.module is not None:
                # Absolute from-import.  Collect both the module and the qualified
                # name for each imported name so split-form imports are caught:
                # ``from financial_ai import infrastructure`` must flag
                # "financial_ai.infrastructure", not just "financial_ai".
                results.append((node.lineno, node.module))
                for alias in node.names:
                    results.append((node.lineno, f"{node.module}.{alias.name}"))

    return results


def is_forbidden(
    module_name: str,
    forbidden_internal_prefixes: frozenset[str],
    external_frameworks: frozenset[str] | None = None,
) -> bool:
    for prefix in forbidden_internal_prefixes:
        if module_name == prefix or module_name.startswith(prefix + "."):
            return True
    if external_frameworks is not None:
        top_level = module_name.split(".")[0]
        if top_level in external_frameworks:
            return True
    return False


def find_violations(
    package_dir: Path,
    forbidden_internal_prefixes: frozenset[str],
    external_frameworks: frozenset[str] | None = DOMAIN_EXTERNAL_FRAMEWORKS,
) -> list[str]:
    violations: list[str] = []
    for filepath in iter_python_files(package_dir):
        for lineno, module_name in collect_imports(filepath):
            if is_forbidden(module_name, forbidden_internal_prefixes, external_frameworks):
                rel_path = filepath.relative_to(PROJECT_ROOT)
                violations.append(
                    f"{rel_path}:{lineno} — forbidden import '{module_name}'"
                )
    return violations


def test_domain_has_no_forbidden_imports() -> None:
    domain_dir = SRC_ROOT / "domain"
    violations = find_violations(
        domain_dir, DOMAIN_FORBIDDEN_INTERNAL_PREFIXES, DOMAIN_EXTERNAL_FRAMEWORKS
    )
    assert not violations, (
        "Domain boundary violations detected:\n" + "\n".join(violations)
    )


def test_application_has_no_forbidden_imports() -> None:
    application_dir = SRC_ROOT / "application"
    violations = find_violations(
        application_dir,
        APPLICATION_FORBIDDEN_INTERNAL_PREFIXES,
        APPLICATION_EXTERNAL_FRAMEWORKS,
    )
    assert not violations, (
        "Application boundary violations detected:\n" + "\n".join(violations)
    )


def test_domain_boundary_catches_violation(tmp_path: Path) -> None:
    fake_module = tmp_path / "fake_domain_module.py"
    fake_module.write_text(
        "from financial_ai.infrastructure import something\n", encoding="utf-8"
    )

    imports = collect_imports(fake_module)
    violations: list[str] = []
    for lineno, module_name in imports:
        if is_forbidden(module_name, DOMAIN_FORBIDDEN_INTERNAL_PREFIXES):
            violations.append(
                f"{fake_module}:{lineno} — forbidden import '{module_name}'"
            )

    assert violations, (
        "Expected at least one violation for 'financial_ai.infrastructure' import, "
        "but none were detected — the boundary checker may be broken."
    )
    assert "financial_ai.infrastructure" in violations[0], (
        f"Violation message did not name the offending import; got: {violations[0]}"
    )


def test_domain_boundary_catches_split_form_violation(tmp_path: Path) -> None:
    """``from financial_ai import infrastructure`` must be detected."""
    fake_module = tmp_path / "fake_domain_split.py"
    fake_module.write_text(
        "from financial_ai import infrastructure\n", encoding="utf-8"
    )

    imports = collect_imports(fake_module)
    violations: list[str] = []
    for lineno, module_name in imports:
        if is_forbidden(module_name, DOMAIN_FORBIDDEN_INTERNAL_PREFIXES):
            violations.append(
                f"{fake_module}:{lineno} — forbidden import '{module_name}'"
            )

    assert violations, (
        "Expected violation for 'from financial_ai import infrastructure' "
        "(split-form import), but none were detected."
    )
    assert any("financial_ai.infrastructure" in v for v in violations), (
        f"No violation message named 'financial_ai.infrastructure'; got: {violations}"
    )
