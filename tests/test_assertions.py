"""§6.3, §6.4, §6.5 — the resolutions are unchanged, the harness can fail, and nothing became `Any`.

These three are a set. §6.3 says the check was not bought by degrading what the container resolves
to; §6.4 proves the run that said so was capable of failing; §6.5 closes the one way §6.3 could pass
while checking nothing downstream.
"""

from __future__ import annotations

from conftest import Diagnostic, Workspace, assert_anchor, assert_clean, assert_errors

CORRECT = "container_correct.py"
ASSERTIONS = "probe_assertions.py"
CONTROL = "probe_negative_control.py"
ANY_LEAK = "probe_any_leak.py"


def test_resolutions_are_unchanged(workspace: Workspace) -> None:
    """§6.3 — fifteen `assert_type`s and three port acceptances, plugin live, exit 0.

    `assert_type` compares exactly, so each assertion rules out the protocol, a declared base and
    `Any` in one go. A plugin that constrained the wiring by changing a provider's result type would
    fail here rather than somewhere subtle downstream.
    """
    assert_clean(workspace.check([CORRECT, ASSERTIONS]))


def test_a_wrong_assert_type_is_rejected(workspace: Workspace) -> None:
    """§6.4 NEGATIVE CONTROL — a deliberately wrong `assert_type` must be reported.

    Exit 0 here would mean the checker stopped seeing the container — a plugin that failed to load,
    a config that was never read, a subprocess whose output nobody parsed — and then every pass in
    this module would be worthless.
    """
    assert_anchor(workspace, CONTROL, 22, "assert_type(container.prices(), SpreadsheetImporter)")

    result = workspace.check([CORRECT, CONTROL])

    assert_errors(
        result,
        [
            Diagnostic(
                file=CONTROL,
                line=22,
                code="assert-type",
                message='Expression is of type "CatalogPriceBook", not "SpreadsheetImporter"',
            )
        ],
    )
    assert result.exit_status == 1


def test_no_any_leak(workspace: Workspace) -> None:
    """§6.5 — every resolution under `--disallow-any-expr`, plugin live, clean.

    A synthesized signature that resolved to `Any` would satisfy the wiring check and then check
    nothing at all for whoever consumes the resolution.
    """
    assert_clean(workspace.check([ANY_LEAK], flags=["--disallow-any-expr"]))
