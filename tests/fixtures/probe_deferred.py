"""The other half of the missing-collaborator win: declaring a provider and wiring it later.

The plugin carries the target's own argument kinds through unchanged, so a required `__init__`
parameter that nothing wires is a `call-arg` error at the declaration. That closes the "a missing
collaborator is not caught at build time" finding statically — and it is a trade, not a free win.
This file is the other side of it.

`providers.Singleton` is legitimately used to declare a provider now and complete it later —
`add_kwargs`, an override, a `DependenciesContainer`, or a container subclass that supplies the
rest. Under the plugin that declaration is refused at the point it is written, because the plugin
cannot see the later call.

Both providers below are honest library usage and both are reported. Anyone deciding whether to
adopt this plugin needs to see the cost in the same output as the benefit. Worth knowing before
"fixing" it: the later `add_kwargs(...)` call is `**kwargs: Injection` and is checked by nothing, so
allowing the bare declaration would buy back the deferred form and lose the check entirely for it.
"""

from __future__ import annotations

from dependency_injector import providers
from shapes import CatalogPriceBook, DispatchDesk, InMemoryLedger, ParcelDispatcher

# --- 1. declared bare, to be completed by `add_kwargs` at composition time
deferred = providers.Singleton(DispatchDesk)
deferred.add_kwargs(
    prices=CatalogPriceBook(), dispatcher=ParcelDispatcher(), ledger=InMemoryLedger()
)

# --- 2. partially wired, the rest supplied by whoever assembles the container
partial = providers.Singleton(DispatchDesk, prices=providers.Singleton(CatalogPriceBook))
