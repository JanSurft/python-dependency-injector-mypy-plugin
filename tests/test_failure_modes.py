"""§6.9 — six configuration states, and exactly one of them is silently green.

This is the finding that motivates the canary, and it is the most important thing in the suite after
the decisive check itself. A mypy plugin can only *add* diagnostics, so when it is absent nothing is
an error, mypy prints `Success`, and that output is byte-identical to a run in which every injection
was checked.

Four of the five non-live states fail loudly: mypy refuses to start if a configured plugin is
missing, unimportable, raises at import, or has no entry point. The fifth — "the `plugins =` line is
not there" — is silent, and it is the likely one: a second config file, a subproject, an editor's
language server, a developer with `--config-file` pointed elsewhere, someone deleting a line they did
not understand.

The canary is non-zero in all five.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping

import pytest

from conftest import Workspace

MISTYPED = "probe_mistyped.py"
CANARY = "plugin_canary.py"
PLUGIN_LINE = "plugins = dependency_injector_mypy_plugin.wiring\n"

CHECKED_KEYWORDS = (
    'Argument "prices" to "Singleton"',
    'Argument "carrier" to "Singleton"',
    'Argument "zones" to "Singleton"',
)

LOUD_STATES = {
    "file-missing": ("plugins = ./no_such_plugin.py", "Can't find plugin \""),
    "not-importable": (
        "plugins = definitely_not_an_installed_module_wjqx",
        'Error importing plugin "definitely_not_an_installed_module_wjqx": '
        "No module named 'definitely_not_an_installed_module_wjqx'",
    ),
    "raises-on-import": ("plugins = ./raising_plugin.py", "the plugin could not initialise"),
    "no-entry-point": (
        "plugins = ./no_entry_plugin.py",
        'does not define entry point function "plugin"',
    ),
}


@dataclasses.dataclass(frozen=True)
class State:
    """What one configuration state does to the two files that matter."""

    mistyped_exit: int
    canary_exit: int
    wiring_is_checked: bool
    silently_green: bool


EXPECTED: Mapping[str, State] = {
    "live": State(mistyped_exit=1, canary_exit=0, wiring_is_checked=True, silently_green=False),
    "not-configured": State(
        mistyped_exit=0, canary_exit=1, wiring_is_checked=False, silently_green=True
    ),
    "file-missing": State(
        mistyped_exit=2, canary_exit=2, wiring_is_checked=False, silently_green=False
    ),
    "not-importable": State(
        mistyped_exit=2, canary_exit=2, wiring_is_checked=False, silently_green=False
    ),
    "raises-on-import": State(
        mistyped_exit=2, canary_exit=2, wiring_is_checked=False, silently_green=False
    ),
    "no-entry-point": State(
        mistyped_exit=2, canary_exit=2, wiring_is_checked=False, silently_green=False
    ),
}


def _configure(workspace: Workspace) -> dict[str, str]:
    """Write one config per state and return the state-to-config-file mapping."""
    workspace.write("raising_plugin.py", 'raise RuntimeError("the plugin could not initialise")\n')
    workspace.write("no_entry_plugin.py", "X = 1\n")
    base = workspace.read("base.ini")
    configs = {"live": "wiring.ini", "not-configured": "base.ini"}
    for state, (spelling, _) in LOUD_STATES.items():
        name = f"state-{state}.ini"
        workspace.write(name, f"{base}{spelling}\n")
        configs[state] = name
    return configs


def test_the_only_difference_between_checked_and_unchecked_is_one_line(
    workspace: Workspace,
) -> None:
    """`wiring.ini` is `base.ini` VERBATIM plus exactly the `plugins` key.

    Without this, "the plugin is not configured" could quietly also mean "and the strictness
    changed", and the silent-green finding below would be measuring two things at once.
    """
    assert workspace.read("wiring.ini") == workspace.read("base.ini") + PLUGIN_LINE


def test_six_configuration_states(workspace: Workspace) -> None:
    """§6.9 — the whole matrix at once, so "exactly one is silently green" is the assertion."""
    configs = _configure(workspace)
    measured: dict[str, State] = {}
    verbatim: list[str] = []
    for state, config in configs.items():
        mistyped = workspace.check([MISTYPED], config=config)
        canary = workspace.check([CANARY], config=config)
        checked = all(fragment in mistyped.stdout for fragment in CHECKED_KEYWORDS)
        measured[state] = State(
            mistyped_exit=mistyped.exit_status,
            canary_exit=canary.exit_status,
            wiring_is_checked=checked,
            silently_green=mistyped.exit_status == 0 and not checked,
        )
        verbatim += [f"--- state: {state}   ({config})", mistyped.verbatim(), canary.verbatim()]

    if measured != dict(EXPECTED):
        raise AssertionError(
            "the configuration matrix is not what was measured for this plugin.\n"
            + "".join(
                f"  {state}: expected {EXPECTED[state]}\n           measured {measured[state]}\n"
                for state in EXPECTED
                if measured.get(state) != EXPECTED[state]
            )
            + "\n".join(verbatim)
        )

    silent = [state for state, entry in measured.items() if entry.silently_green]
    assert silent == ["not-configured"], (
        "exactly one state must be silently green, and it must be the one where the `plugins =` "
        f"line is simply absent; measured {silent}"
    )
    assert [state for state, entry in measured.items() if entry.canary_exit == 0] == ["live"], (
        "the canary must fail closed in every state where the plugin is not live"
    )


@pytest.mark.parametrize("state", sorted(LOUD_STATES))
def test_a_misconfiguration_stops_mypy_starting(workspace: Workspace, state: str) -> None:
    """§6.9 — each of the four loud states, with the message mypy actually prints.

    Exit 2 is "mypy refused to start", which is categorically different from exit 1 ("checked, found
    errors") and from exit 0 ("checked, found none"). Asserting the message as well as the status is
    what distinguishes a plugin that could not load from a plugin that loaded and found nothing.
    """
    configs = _configure(workspace)
    _, fragment = LOUD_STATES[state]
    for target in (MISTYPED, CANARY):
        result = workspace.check([target], config=configs[state])
        assert result.exit_status == 2, result.verbatim()
        assert fragment in result.stdout, result.verbatim()
        assert not any(keyword in result.stdout for keyword in CHECKED_KEYWORDS), (
            f"nothing was checked, so no wiring diagnostic may appear:\n{result.verbatim()}"
        )
