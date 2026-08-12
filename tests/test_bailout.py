"""§6.8 — the four call shapes the plugin declines, asserted as the documented coverage bound.

Every provider in the fixture wires a `str` into `carrier`, which is exactly the mistake
`test_wiring.py` proves the plugin catches. None of them is caught here, and mypy prints `Success`.

A bail-out is a silent loss of checking, never a false error — that is the safe direction, and it is
also the thing a user will otherwise discover by surprise in their ninth service. So the bound is a
test rather than a sentence in a README: adding a fifth bail-out, or accidentally removing one, fails
here.
"""

from __future__ import annotations

import pytest

from conftest import Workspace, assert_anchor, assert_clean

BAILOUT = "probe_bailout.py"

SHAPES = [
    pytest.param(
        20,
        'by_keyword = providers.Singleton(provides=ParcelDispatcher, carrier="not a carrier")',
        id="1-provides-by-keyword",
    ),
    pytest.param(
        25,
        '"shapes.ParcelDispatcher", carrier="not a carrier"',
        id="2-provides-as-a-string",
    ),
    pytest.param(
        31,
        'subscripted = providers.Singleton[ParcelDispatcher](ParcelDispatcher, carrier="not a carrier")',
        id="3-subscripted-at-the-call-site",
    ),
    pytest.param(
        35,
        'variadic = providers.Singleton(AcceptsAnything, "anything at all", 17, object())',
        id="4-variadic-target",
    ),
]


@pytest.mark.parametrize(("line", "text"), SHAPES)
def test_the_bailout_shape_is_where_the_test_says_it_is(
    workspace: Workspace, line: int, text: str
) -> None:
    """Each of the four shapes is still the construct this module is about."""
    assert_anchor(workspace, BAILOUT, line, text)


def test_every_bailout_is_silent(workspace: Workspace) -> None:
    """§6.8 — all four shapes, each containing a mistake caught elsewhere, produce `Success`.

    Shape 3 is worth naming: a subscripted callee means mypy does not call a function signature hook
    at all, so it is not even the plugin's decision. It is a bound of the technique, not of this
    implementation, and it is recorded here because a reader cannot tell the difference from the
    outside.
    """
    result = workspace.check([BAILOUT])
    assert_clean(result)
    assert result.exit_status == 0
