"""§6.13 — the ten internal mypy declarations this plugin depends on, read out of the installed mypy.

Mypy's own documentation is unambiguous: *"The plugin system is experimental and prone to change. …
In particular, there are no guarantees about backwards compatibility."* So the coupling is measured
rather than trusted, and it is measured against the **installed** mypy rather than against
documentation.

Each declaration below is pinned to the text it has throughout the declared support range
(`mypy>=1.18`, measured from 1.18.1 to 2.3.0). Running this module under every leg of the mypy matrix
is what turns "it works on eight versions" into "and here is exactly which ten declarations that rests
on, and what would break it".

One of the ten moved just below the floor and is worth naming, because it is the kind of change the
mypy team announces in the plugin API changes issue (python/mypy#6617):
`CheckerPluginInterface.fail` gained a positional-only marker for `ctx` and now returns
`ErrorInfo | None` instead of `None`. The plugin calls it positionally and discards the result, so
both spellings accept the call unchanged — the declaration moved and the usage did not have to. That
is what sets the floor at 1.18.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from conftest import SRC

DECLARATIONS = {
    "mypy.plugin.FunctionSigContext": (
        "plugin.py",
        r"class FunctionSigContext\(NamedTuple\):(?:\n    .*)+",
        "class FunctionSigContext(NamedTuple): args: list[list[Expression]] # Actual expressions "
        "for each formal argument default_signature: CallableType # Original signature of the "
        "method context: Context # Relevant location context (e.g. for error messages) api: "
        "CheckerPluginInterface",
    ),
    "mypy.plugin.Plugin.get_function_signature_hook": (
        "plugin.py",
        r"def get_function_signature_hook\(\n        self, fullname: str\n    \) -> [^\n]+",
        "def get_function_signature_hook( self, fullname: str ) -> "
        "Callable[[FunctionSigContext], FunctionLike] | None:",
    ),
    "mypy.plugin.CheckerPluginInterface.get_expression_type": (
        "plugin.py",
        r"def get_expression_type\(self[^)]*\) -> Type:",
        "def get_expression_type(self, node: Expression, type_context: Type | None = None) -> Type:",
    ),
    "mypy.plugin.CheckerPluginInterface.named_generic_type": (
        "plugin.py",
        r"def named_generic_type\(self[^)]*\) -> Instance:",
        "def named_generic_type(self, name: str, args: list[Type]) -> Instance:",
    ),
    "mypy.plugin.CheckerPluginInterface.fail": (
        "plugin.py",
        r"def fail\(\n        self, msg[^)]*\n    \) -> [^\n]+",
        "def fail( self, msg: str | ErrorMessage, ctx: Context, /, *, code: ErrorCode | None = "
        "None ) -> ErrorInfo | None:",
    ),
    "mypy.types.CallableType.copy_modified(variables=)": (
        "types.py",
        r"variables: Bogus\[Sequence\[TypeVarLikeType\]\] = _dummy,",
        "variables: Bogus[Sequence[TypeVarLikeType]] = _dummy,",
    ),
    "mypy.types.Instance.copy_modified(args=)": (
        "types.py",
        r"def copy_modified\(\n        self,\n        \*,\n        args:[^\n]+",
        "def copy_modified( self, *, args: Bogus[list[Type]] = _dummy,",
    ),
    "mypy.types.get_proper_type": (
        "types.py",
        r"def get_proper_type\(typ: Type \| None\) -> ProperType \| None:",
        "def get_proper_type(typ: Type | None) -> ProperType | None:",
    ),
    "mypy.nodes.ArgKind.is_star": (
        "nodes.py",
        r"def is_star\(self\) -> bool:\n        return[^\n]+",
        "def is_star(self) -> bool: return self == ARG_STAR or self == ARG_STAR2",
    ),
    "mypy.nodes.CallExpr.arg_kinds": (
        "nodes.py",
        r"arg_kinds: list\[ArgKind\][^\n]*",
        "arg_kinds: list[ArgKind] = [arg.kind for arg in self.arguments]",
    ),
}


@pytest.fixture(scope="session")
def mypy_source(mypy_exe: Path) -> Path:
    """Mypy's own source directory, in the environment the mypy under test comes from."""
    python = mypy_exe.parent / "python"
    completed = subprocess.run(
        [str(python), "-c", "import mypy, pathlib; print(pathlib.Path(mypy.__file__).parent)"],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:  # pragma: no cover - a broken environment
        pytest.fail(f"cannot locate mypy's source: {completed.stderr}")
    return Path(completed.stdout.strip())


@pytest.mark.parametrize("symbol", sorted(DECLARATIONS))
def test_the_declaration_is_what_the_plugin_was_measured_against(
    mypy_source: Path, mypy_version: str, symbol: str
) -> None:
    """One internal declaration, read out of the installed mypy and compared to the recorded text."""
    module, pattern, expected = DECLARATIONS[symbol]
    text = (mypy_source / module).read_text(encoding="utf-8")
    found = re.search(pattern, text)
    assert found is not None, (
        f"{symbol} is not declared as this plugin expects in mypy {mypy_version} "
        f"(mypy/{module}). The plugin's premise about mypy's internals has changed."
    )
    normalised = " ".join(found.group(0).split())
    assert normalised == expected, (
        f"{symbol} has moved in mypy {mypy_version}.\n"
        f"  recorded: {expected}\n"
        f"  installed: {normalised}\n"
        "This is the coupling docs/design.md documents. Whether the plugin still works is a "
        "separate question — the rest of the suite answers it — but the declaration it rests on is "
        "no longer the one it was measured against."
    )


def test_the_plugin_touches_exactly_these_declarations() -> None:
    """The inventory is ten, and it is the inventory the README and docs/design.md quote."""
    assert len(DECLARATIONS) == 10


def test_the_mypy_under_test_is_at_or_above_the_declared_floor(mypy_version: str) -> None:
    """§6.12 — a leg below the declared floor is not evidence for the floor being right.

    The declarations above are pinned to the text they have from 1.18 upward. Running this module
    against an older mypy would fail them for the right reason, but the failure would look like a
    regression rather than like "you are below the supported range", so it is named here instead.
    """
    project = (SRC.parent / "pyproject.toml").read_text(encoding="utf-8")
    declared = re.search(r'dependencies = \["mypy>=(?P<floor>[0-9.]+)"\]', project)
    assert declared is not None, "pyproject.toml no longer declares a single mypy floor"
    floor = tuple(int(part) for part in declared.group("floor").split("."))
    installed = tuple(int(part) for part in mypy_version.split(".")[: len(floor)])
    assert installed >= floor, (
        f"mypy {mypy_version} is below the declared floor {declared.group('floor')}; "
        "the plugin may well work, but nothing here is evidence that it is supported"
    )


def test_the_declared_matrix_and_the_ci_matrix_agree() -> None:
    """The two places the supported mypy range is written down cannot drift apart.

    `tools/matrix.sh` is what a contributor runs; `.github/workflows/ci.yml` is what gates a change.
    A range recorded twice is a range that will eventually be recorded differently.
    """
    project = SRC.parent
    script = (project / "tools" / "matrix.sh").read_text(encoding="utf-8")
    workflow = (project / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

    declared = re.search(r"MYPY_VERSIONS=\((?P<versions>[^)]*)\)", script)
    assert declared is not None, "tools/matrix.sh no longer declares MYPY_VERSIONS"
    from_script = declared.group("versions").split()

    in_ci = re.search(r"mypy: \[(?P<versions>[^\]]*)\]", workflow)
    assert in_ci is not None, "ci.yml no longer declares a mypy matrix"
    from_ci = [entry.strip().strip('"') for entry in in_ci.group("versions").split(",")]

    assert from_script == from_ci, (
        f"tools/matrix.sh says {from_script}\n.github/workflows/ci.yml says {from_ci}"
    )
