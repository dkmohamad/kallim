"""Guard: modules inside the ``kallim`` package import siblings relatively.

The package is relocatable, so its internal dependencies must use relative
imports (``from .model import X``). Absolute self-imports (``from kallim.model
import X``) are reserved for external consumers (the tests). Neither
ruff nor pyright can require relative imports, so this test enforces it.
"""

import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "kallim"


def _absolute_self_imports(path: Path) -> list[tuple[int, str]]:
    """Return (lineno, module) for every absolute ``kallim.*`` import in a file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level == 0 and (node.module or "").startswith("kallim"):
                found.append((node.lineno, node.module or ""))
        elif isinstance(node, ast.Import):
            found.extend(
                (node.lineno, alias.name)
                for alias in node.names
                if alias.name == "kallim" or alias.name.startswith("kallim.")
            )
    return found


def test_package_uses_relative_self_imports() -> None:
    """Every src/kallim/*.py imports siblings relatively, never ``from kallim...``.

    Guards the relocatable-package rule: an absolute self-import inside the
    package couples it to its top-level name. Reserve absolute ``kallim.x``
    imports for external consumers like the tests. Fails if one is reintroduced.
    """
    modules = sorted(PACKAGE.glob("*.py"))
    assert modules, f"no modules under {PACKAGE}"
    offenders = {
        path.name: hits for path in modules if (hits := _absolute_self_imports(path))
    }
    assert not offenders, f"absolute self-imports inside src/kallim/: {offenders}"
