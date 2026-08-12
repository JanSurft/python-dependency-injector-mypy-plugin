"""The canary: it must ERROR when the plugin is not live, so an absent plugin fails closed.

Why a canary is needed at all
-----------------------------

A mypy plugin can only *add* diagnostics. So when it is absent, nothing is an error, mypy prints
`Success`, and that is byte-identical to the output of a run where every injection was checked: **a
silent green.** Four of the five ways to get the plugin wrong fail loudly — mypy refuses to start if
a configured plugin is missing, unimportable, raises, or has no entry point. The fifth, "the
`plugins =` line is not there", is silent, and it is the likely one: a second config file, a
subproject, an editor's language server, a developer running `mypy` with `--config-file` pointed
elsewhere.

How this file closes it
-----------------------

One deliberate mistake — a `str` where the carrier belongs — and one `type: ignore` for it:

* plugin **live**   → the error fires, the ignore is used, mypy is clean, exit 0.
* plugin **absent** → no error fires, the ignore is unused, and `warn_unused_ignores` (part of
  `strict`) reports it: exit 1, **in the same mypy invocation as the real check**. No extra CI step,
  no wrapper script, no exit-code assertion.

The same is true of the other silent case: if the fullname the plugin keys on ever moves upstream,
the hook stops firing, and the canary reports the unused ignore.

It is the one file in this project that contains a suppression, and here the suppression *is* the
mechanism: nothing else in mypy can say "an error is expected on this line".

What it covers only because of the staleness guard, stated so nobody over-reads it: an upstream
*signature* change is caught here too, but at second hand. The guard makes the plugin bail out, the
deliberate error stops firing, and the ignore becomes unused. Delete `STALE_ASSUMPTION` and the
plugin would go on synthesizing a signature that still rejects the `str`, and this file would stay
green while the library had changed underneath it. So this canary and that guard are one mechanism
in two places, not two independent ones.

This copy is the suite's own, wired to the suite's fixtures. The copyable template for your own
repository is in the README.
"""

from __future__ import annotations

from dependency_injector import providers
from shapes import CatalogPriceBook, ParcelDispatcher

__all__ = ["CANARY"]

CANARY = providers.Singleton(
    ParcelDispatcher,
    prices=providers.Singleton(CatalogPriceBook),
    carrier="a str is not an HttpCarrierClient",  # type: ignore[arg-type]
)
"""If this line stops being an error, the plugin is not checking this repository's wiring."""
