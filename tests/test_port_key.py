"""§6.16 — the bonus: a `Protocol` port as the key of `providers.Dependency`.

Kept in its own module with its own config, so the wiring plugin's cost and coverage are never
inflated by a bonus and either can be adopted without the other.

The claim is narrow and both halves are asserted: the `type-abstract` diagnostic goes, and the
revealed types do not change. Its limit is asserted too — this makes the *declaration* check and says
nothing about what is later supplied, because `Dependency.__init__`'s `default` and the container's
override argument are both `Injection = Any`.
"""

from __future__ import annotations

from conftest import Diagnostic, Note, Workspace, assert_anchor, assert_clean, assert_errors

PORT_KEY = "probe_port_key.py"

REVEALED = (
    Note(
        file=PORT_KEY,
        line=34,
        message='Revealed type is "dependency_injector.providers.Dependency[shapes.PriceSource]"',
    ),
    Note(file=PORT_KEY, line=35, message='Revealed type is "shapes.PriceSource"'),
)


def _plugin_lines(workspace: Workspace, config: str) -> list[str]:
    """Every `plugins =` line in a config, so a prose mention of the other one cannot satisfy this."""
    return [
        line.strip()
        for line in workspace.read(config).splitlines()
        if line.strip().startswith("plugins")
    ]


def test_a_protocol_port_is_refused_without_the_plugin(workspace: Workspace) -> None:
    """The finding: `Dependency(instance_of=<Protocol>)` is a `type-abstract` error under strict."""
    assert_anchor(workspace, PORT_KEY, 27, "prices = providers.Dependency(instance_of=PriceSource)")

    result = workspace.check([PORT_KEY], config="base.ini")

    assert_errors(
        result,
        [
            Diagnostic(
                file=PORT_KEY,
                line=27,
                code="type-abstract",
                message='Only concrete class can be given where "type[PriceSource]" is expected',
            )
        ],
    )
    assert result.exit_status == 1
    assert result.notes == REVEALED


def test_the_port_key_plugin_makes_it_expressible(workspace: Workspace) -> None:
    """§6.16 — with `port_key` the diagnostic is gone and both revealed types are unchanged.

    "Unchanged" is the whole claim: nothing about the resolved type was traded for the declaration
    becoming expressible. `Dependency[PriceSource]` still resolves to `PriceSource`.
    """
    result = workspace.check([PORT_KEY], config="port_key.ini")

    assert_clean(result)
    assert result.notes == REVEALED


def test_the_bonus_is_configured_separately(workspace: Workspace) -> None:
    """`port_key.ini` names only `port_key`, and `wiring.ini` names only `wiring`.

    Two independent plugins, two independent configurations, so a cost table for one can never be
    inflated by the other — and importing either at package level would have coupled them.
    """
    port_key_plugins = _plugin_lines(workspace, "port_key.ini")
    wiring_plugins = _plugin_lines(workspace, "wiring.ini")
    assert port_key_plugins == ["plugins = dependency_injector_mypy_plugin.port_key"]
    assert wiring_plugins == ["plugins = dependency_injector_mypy_plugin.wiring"]


def test_what_is_supplied_later_is_still_unchecked(workspace: Workspace) -> None:
    """§6.16's limit, asserted so it is not over-read.

    The container override argument is `Injection = Any`, so supplying something that cannot satisfy
    the declared port is accepted with the plugin exactly as it is without it. `port_key` makes the
    *declaration* type-check and claims nothing more.
    """
    workspace.write(
        "probe_port_key_supplied.py",
        "from __future__ import annotations\n\n"
        "from dependency_injector import providers\n"
        "from probe_port_key import PortKeyedContainer\n"
        "from shapes import SpreadsheetImporter\n\n\n"
        "def supply() -> None:\n"
        '    """`SpreadsheetImporter` cannot satisfy `PriceSource`, and nothing says so."""\n'
        "    PortKeyedContainer(prices=providers.Singleton(SpreadsheetImporter))\n",
    )
    assert_clean(workspace.check(["probe_port_key_supplied.py"], config="port_key.ini"))
