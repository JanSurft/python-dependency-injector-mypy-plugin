"""§6.1, §6.2, §6.6, §6.7 — the gap, the check that closes it, both hooked classes, and the bound.

Read in order, these four are one argument:

* the mistyped fixture is accepted by mypy when the plugin is not configured (so the gap is real,
  and not an artefact of a broken fixture);
* the same file, same environment, plugin live, produces one `arg-type` diagnostic per mistyped
  keyword, and the target and container are unmodified;
* both members of `WIRED_PROVIDERS` do it;
* and every provider that is not one of the two behaves exactly as the bare library declares it.
"""

from __future__ import annotations

from conftest import Diagnostic, Workspace, assert_anchor, assert_clean, assert_errors

MISTYPED = "probe_mistyped.py"
FACTORY = "probe_factory.py"
CORRECT = "container_correct.py"
UNHOOKED = "probe_unhooked.py"

WRONG_PORT = (
    'Argument "prices" to "Singleton" has incompatible type "Singleton[SpreadsheetImporter]"; '
    'expected "Callable[[], PriceSource]"'
)
WRONG_CONCRETE = (
    'Argument "carrier" to "Singleton" has incompatible type "str"; '
    'expected "Callable[[], HttpCarrierClient]"'
)
WRONG_MAPPING = (
    'Argument "zones" to "Singleton" has incompatible type "int"; '
    'expected "Callable[[], dict[str, str]]"'
)


def test_baseline_reproduces_the_gap(workspace: Workspace) -> None:
    """§6.1 — without the plugin, three mistyped keywords are `Success: no issues found`.

    Without this, nothing else in the suite means anything: a fixture that mypy cannot understand,
    or a container that never type-checked in the first place, would make every later pass vacuous.
    """
    result = workspace.check([MISTYPED], config="base.ini")
    assert_clean(result)
    assert result.exit_status == 0


def test_the_mistakes_are_caught_per_keyword(workspace: Workspace) -> None:
    """§6.2 DECISIVE — one `arg-type` diagnostic per mistyped keyword, target unmodified.

    The error code asserted is mypy's own `arg-type`, not something this plugin invented. The
    plugin invents exactly one diagnostic and it is about the plugin, never about a wiring.
    """
    assert_anchor(workspace, MISTYPED, 30, "prices=wrong_prices,")
    assert_anchor(workspace, MISTYPED, 31, 'carrier="a str is not an HttpCarrierClient",')
    assert_anchor(workspace, MISTYPED, 32, "zones=17,")

    result = workspace.check([MISTYPED])

    assert_errors(
        result,
        [
            Diagnostic(file=MISTYPED, line=30, code="arg-type", message=WRONG_PORT),
            Diagnostic(file=MISTYPED, line=31, code="arg-type", message=WRONG_CONCRETE),
            Diagnostic(file=MISTYPED, line=32, code="arg-type", message=WRONG_MAPPING),
        ],
    )
    assert result.exit_status == 1


def test_the_correct_container_stays_clean(workspace: Workspace) -> None:
    """§6.2/§6.3 — the correctly wired container produces nothing, with the plugin live.

    A plugin that reported everything would pass the test above and be useless. This is the other
    half of that measurement, and it is asserted in every configuration the suite has.
    """
    assert_clean(workspace.check([CORRECT]))


def test_factory_is_hooked_too(workspace: Workspace) -> None:
    """§6.6 — `providers.Factory` is checked, and a correct `Factory` beside it stays clean."""
    assert_anchor(
        workspace,
        FACTORY,
        21,
        "correct = providers.Factory(ParcelDispatcher, prices=prices, carrier=carrier)",
    )
    assert_anchor(workspace, FACTORY, 26, "prices=wrong_prices,")
    assert_anchor(workspace, FACTORY, 27, 'carrier="a str is not an HttpCarrierClient",')

    result = workspace.check([FACTORY])

    assert_errors(
        result,
        [
            Diagnostic(
                file=FACTORY,
                line=26,
                code="arg-type",
                message=(
                    'Argument "prices" to "Factory" has incompatible type '
                    '"Factory[SpreadsheetImporter]"; expected "Callable[[], PriceSource]"'
                ),
            ),
            Diagnostic(
                file=FACTORY,
                line=27,
                code="arg-type",
                message=(
                    'Argument "carrier" to "Factory" has incompatible type "str"; '
                    'expected "Callable[[], HttpCarrierClient]"'
                ),
            ),
        ],
    )
    assert result.exit_status == 1


def test_unhooked_providers_are_untouched(workspace: Workspace) -> None:
    """§6.7 — `Resource`, `Object`, `Dependency`, `List`, `Selector`, `Aggregate`, `Configuration`.

    Asserted as byte-identical output with and without the plugin, plus the requirement that the
    output is not empty — otherwise "identical" could be satisfied by two runs that both checked
    nothing. This is the deliberate opposite of a stub overlay, which removes every symbol it does
    not declare. A contributor who widens `WIRED_PROVIDERS` fails here, which is the point.
    """
    bare = workspace.check([UNHOOKED], config="base.ini")
    live = workspace.check([UNHOOKED])

    rejected = Diagnostic(
        file=UNHOOKED,
        line=33,
        code="arg-type",
        message=(
            'Argument 1 to "Object" has incompatible type "CatalogPriceBook"; '
            'expected "HttpCarrierClient | None"'
        ),
    )
    assert_errors(bare, [rejected])
    assert_errors(live, [rejected])
    assert live.stdout == bare.stdout
    assert live.exit_status == bare.exit_status == 1
