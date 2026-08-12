"""§6.14 — the plugin's own source: strict-clean, no escape hatch, no explicit `Any`, ruff-clean.

The escape-hatch check is **tokenized**, not a substring grep. These modules have to *discuss*
suppression and `Any` in their docstrings to be reviewable, and a docstring that names
`# type: ignore` is not a use of one. So the check looks only at what the parser sees: a comment token
that suppresses, or a `cast`/`Any` **name** token. If the name is never bound or referenced it cannot
appear in an annotation, which is a stronger statement than "no such substring".

String literals are deliberately not inspected, which leaves exactly one gap — a stringified
annotation such as `x: "Any"`. That gap is closed from the other side, by mypy's own
`--disallow-any-explicit` over the same files. Two mechanisms, and neither is the only one.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tokenize
from pathlib import Path

import pytest

from conftest import SRC, Workspace, assert_clean

PLUGIN_SOURCES = ("wiring.py", "port_key.py")
FORBIDDEN_NAMES = frozenset({"cast", "Any"})
PACKAGE = SRC / "dependency_injector_mypy_plugin"


def _copies(workspace: Workspace) -> list[str]:
    """The plugin sources, copied into `tmp_path` like every other checked file."""
    for name in PLUGIN_SOURCES:
        shutil.copy2(PACKAGE / name, workspace.root / name)
    return list(PLUGIN_SOURCES)


@pytest.mark.parametrize("name", PLUGIN_SOURCES)
def test_no_escape_hatch(name: str) -> None:
    """No suppression comment, and no `cast` or `Any` name token, in either plugin."""
    offences: list[str] = []
    source = (PACKAGE / name).read_text(encoding="utf-8")
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            body = token.string.lstrip("#").strip().replace(" ", "")
            if body.startswith("type:ignore"):
                offences.append(f"{name}:{token.start[0]}: suppression {token.string.strip()!r}")
        elif token.type == tokenize.NAME and token.string in FORBIDDEN_NAMES:
            offences.append(f"{name}:{token.start[0]}: forbidden name {token.string!r}")
    assert not offences, "an escape hatch appears in the plugin's own source:\n" + "\n".join(
        offences
    )


def test_the_plugin_self_checks_under_strict(workspace: Workspace) -> None:
    """The plugin's own source, under the same strictness the fixtures are judged by."""
    assert_clean(workspace.check(_copies(workspace), config="base.ini"))


def test_the_plugin_declares_no_explicit_any(workspace: Workspace) -> None:
    """And under `--disallow-any-explicit`, which closes the tokenizer's one gap."""
    assert_clean(
        workspace.check(_copies(workspace), config="base.ini", flags=["--disallow-any-explicit"])
    )


def test_the_package_exports_only_a_version() -> None:
    """§4 — importing either plugin at package level would couple two independent plugins."""
    text = (PACKAGE / "__init__.py").read_text(encoding="utf-8")
    assert '__all__ = ["__version__"]' in text
    assert "import wiring" not in text
    assert "import port_key" not in text
    assert "from dependency_injector_mypy_plugin" not in text


def test_ruff_is_clean() -> None:
    """The project's own linter and formatter, over the whole project, with no cache written."""
    ruff = Path(sys.executable).parent / "ruff"
    if not ruff.exists():  # pragma: no cover - ruff is a dev dependency
        pytest.skip(f"no ruff beside {sys.executable}")
    project = SRC.parent
    for argv in (
        [str(ruff), "check", "--no-cache", str(project)],
        [str(ruff), "format", "--check", "--no-cache", str(project)],
    ):
        completed = subprocess.run(argv, capture_output=True, text=True, check=False)
        assert completed.returncode == 0, (
            f"$ {' '.join(argv)}\n{completed.stdout}{completed.stderr}"
        )
