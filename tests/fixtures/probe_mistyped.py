"""THE DECISIVE FIXTURE: three mistyped keywords in one provider call.

Without the plugin, mypy reports nothing here — `Injection = Any` means every one of these is
accepted. With the plugin, each mistyped keyword gets its own `arg-type` diagnostic, naming the
keyword and both types, and the container below is written exactly as a `dependency-injector` user
would write it: no facade, no shadowed module, no annotation added to make the check possible.

Three different kinds of mistake, so the check is not an artefact of one:

  * a provider of a class that does not satisfy the port the target declares,
  * a plain `str` where a concrete collaborator belongs,
  * an `int` where a mapping belongs.
"""

from __future__ import annotations

from dependency_injector import containers, providers
from shapes import ParcelDispatcher, SpreadsheetImporter

__all__ = ["MistypedContainer"]


class MistypedContainer(containers.DeclarativeContainer):
    """Every collaborator wired to something that cannot serve it."""

    wrong_prices = providers.Singleton(SpreadsheetImporter)

    dispatcher = providers.Singleton(
        ParcelDispatcher,
        prices=wrong_prices,
        carrier="a str is not an HttpCarrierClient",
        zones=17,
    )
