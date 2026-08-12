"""§6.15 — the two accepted costs, and the win that is the same mechanism as the first of them.

One decision produces all three assertions in this module: the plugin carries the target's own
argument *kinds* through unchanged.

* A required collaborator that nothing wires is a `call-arg` error. That closes "a missing
  collaborator is not caught at build time" statically, and it costs nothing extra.
* Declaring a provider now and completing it later is therefore refused at the declaration. You
  cannot have the first without the second.
* And "a provider of X" is expressed as `Callable[[], X]`, which is wider than "a `Provider` of X"
  — necessarily so, because `Provider` is invariant and would refuse the correct wiring.

Each is asserted **as expected behaviour with an explanatory message**. A contributor who "fixes"
one of them is changing a decision, and these tests are where they find that out.
"""

from __future__ import annotations

from conftest import Diagnostic, Workspace, assert_anchor, assert_clean, assert_errors

DEFERRED = "probe_deferred.py"
MISSING = "probe_missing_collaborator.py"
IMPRECISION = "probe_imprecision.py"

WHY_DEFERRED_IS_REFUSED = """
This is an ACCEPTED COST, not a bug. `providers.Singleton(Target)` completed later — by
`add_kwargs`, an override, or a `DependenciesContainer` — is refused at the declaration, because the
plugin carries the target's required argument kinds through and cannot see the later call. That is
the same mechanism that makes a missing collaborator a `call-arg` error (see
test_a_missing_collaborator_is_caught), so you cannot remove one without losing the other.

Before changing it: the later `add_kwargs(...)` call is `**kwargs: Injection` and is checked by
nothing at all, so allowing the bare declaration buys back the deferred form and loses the check
entirely for it.
"""

WHY_THE_IMPRECISION_STANDS = """
This is an ACCEPTED BOUND, not a bug. A wiring site is typed `Callable[[], X]` because `Provider` is
invariant: `Provider[PriceSource]` would refuse `Singleton[CatalogPriceBook]`, which is the CORRECT
wiring. A zero-argument callable returning X is covariant in X and every provider satisfies it — and
so does any other callable of the right return type, including a bare class object, which
`dependency-injector` injects as-is rather than calling.

Closing it needs the plugin to stop using mypy's own subtype check and run its own, which means
inventing wiring diagnostics instead of producing mypy's. docs/design.md records why that was not
built.
"""


def test_declare_now_wire_later_is_refused(workspace: Workspace) -> None:
    """§6.15 — both honest library usages below are reported, and that is the trade-off."""
    assert_anchor(workspace, DEFERRED, 25, "deferred = providers.Singleton(DispatchDesk)")
    assert_anchor(
        workspace,
        DEFERRED,
        31,
        "partial = providers.Singleton(DispatchDesk, prices=providers.Singleton(CatalogPriceBook))",
    )

    result = workspace.check([DEFERRED])

    try:
        assert_errors(
            result,
            [
                Diagnostic(
                    file=DEFERRED,
                    line=25,
                    code="call-arg",
                    message=(
                        'Missing positional arguments "prices", "dispatcher", "ledger" in call to '
                        '"Singleton"'
                    ),
                ),
                Diagnostic(
                    file=DEFERRED,
                    line=31,
                    code="call-arg",
                    message=(
                        'Missing positional arguments "dispatcher", "ledger" in call to "Singleton"'
                    ),
                ),
            ],
        )
    except AssertionError as changed:  # pragma: no cover - only on a behaviour change
        raise AssertionError(str(changed) + WHY_DEFERRED_IS_REFUSED) from changed
    assert result.exit_status == 1


def test_a_missing_collaborator_is_caught(workspace: Workspace) -> None:
    """§6.15's other half — the win that the cost above pays for, with its baseline control.

    The baseline is asserted in the same test: without the plugin this container is `Success`, which
    is the finding being closed. With the plugin the missing collaborator is named.
    """
    assert_anchor(
        workspace,
        MISSING,
        25,
        "desk = providers.Factory(DispatchDesk, prices=prices, dispatcher=dispatcher)",
    )

    assert_clean(workspace.check([MISSING], config="base.ini"))

    result = workspace.check([MISSING])
    assert_errors(
        result,
        [
            Diagnostic(
                file=MISSING,
                line=25,
                code="call-arg",
                message='Missing positional argument "ledger" in call to "Factory"',
            )
        ],
    )
    assert result.exit_status == 1


def test_any_zero_argument_callable_is_accepted(workspace: Workspace) -> None:
    """§6.15 — the documented imprecision: a class object and a plain callable both pass."""
    result = workspace.check([IMPRECISION])
    if not result.is_success:
        raise AssertionError(
            "expected `Success`: the imprecision is documented behaviour.\n"
            f"$ {result.command}\n{result.stdout}exit status: {result.exit_status}\n"
            + WHY_THE_IMPRECISION_STANDS
        )
