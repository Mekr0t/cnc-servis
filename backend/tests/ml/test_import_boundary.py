"""Leakage boundary: no module under app.ml may import app.sim.

The AI4I dataset generation rules (e.g. the dT < 8.6 K failure rule) live in the
simulator and are used only for checks. If app.ml imported app.sim, those rules
could reach the model features and leak the labels (CLAUDE.md, ML rules).

The check is static: each module is parsed with ``ast`` and never imported.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[2]
ML_ROOT = BACKEND_ROOT / "app" / "ml"
FORBIDDEN = "app.sim"


def _is_forbidden(module: str) -> bool:
    return module == FORBIDDEN or module.startswith(FORBIDDEN + ".")


def _resolve_from(node: ast.ImportFrom, package: tuple[str, ...]) -> str | None:
    """Return the absolute dotted module of a ``from ... import`` statement."""
    if node.level == 0:
        return node.module
    if node.level - 1 > len(package):
        return None  # relative import escapes the top-level package
    base = package[: len(package) - (node.level - 1)]
    parts = base + ((node.module,) if node.module else ())
    return ".".join(parts)


def find_sim_imports(source: str, package: tuple[str, ...]) -> list[str]:
    """Return the forbidden module names imported by ``source``.

    ``package`` is the dotted package of the file, e.g. ``("app", "ml")``
    for ``app/ml/features.py``; it is used to resolve relative imports.
    """
    flagged: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            flagged.extend(a.name for a in node.names if _is_forbidden(a.name))
        elif isinstance(node, ast.ImportFrom):
            target = _resolve_from(node, package)
            if target is None:
                continue
            if _is_forbidden(target):
                flagged.append(target)
            # ``from app import sim`` / ``from .. import sim`` name the module
            # through the alias, not the ``module`` attribute.
            flagged.extend(
                f"{target}.{a.name}"
                for a in node.names
                if _is_forbidden(f"{target}.{a.name}")
            )
    return flagged


def scan_ml_sources() -> tuple[int, list[str]]:
    """Scan every ``*.py`` under app/ml. Return (files scanned, violations)."""
    scanned = 0
    violations: list[str] = []
    for path in sorted(ML_ROOT.rglob("*.py")):
        scanned += 1
        package = path.relative_to(BACKEND_ROOT).parent.parts
        source = path.read_text(encoding="utf-8")
        for module in find_sim_imports(source, package):
            rel = path.relative_to(BACKEND_ROOT).as_posix()
            violations.append(f"{rel} imports {module}")
    return scanned, violations


def test_ml_package_never_imports_sim() -> None:
    scanned, violations = scan_ml_sources()
    assert scanned > 0, f"no .py files found under {ML_ROOT}"
    assert not violations, "app.ml must not import app.sim: " + "; ".join(violations)


@pytest.mark.parametrize(
    "source",
    [
        "import app.sim",
        "import app.sim.generator as g",
        "from app.sim import generator",
        "from app.sim.generator import build",
        "from app import sim",
    ],
)
def test_checker_flags_absolute_sim_imports(source: str) -> None:
    assert find_sim_imports(source, ("app", "ml")), source


@pytest.mark.parametrize(
    "source",
    [
        "from ..sim import generator",
        "from ..sim.generator import build",
        "from .. import sim",
    ],
)
def test_checker_flags_relative_sim_imports(source: str) -> None:
    assert find_sim_imports(source, ("app", "ml")), source


@pytest.mark.parametrize(
    "source",
    [
        "from app.ml import features",
        "from . import features",
        "from .features import build_features",
        "import app.simulation_helpers",
        "from app.simulator import x",
        "import pandas",
    ],
)
def test_checker_allows_unrelated_imports(source: str) -> None:
    assert find_sim_imports(source, ("app", "ml")) == [], source
