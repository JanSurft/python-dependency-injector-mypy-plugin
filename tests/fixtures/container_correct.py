"""A correctly wired container, mixing `Singleton` and `Factory`. It must stay clean, always.

Both of the classes the wiring plugin hooks appear here, and both of `ParcelDispatcher`'s
interesting collaborations go through the container's own mechanism — provider references passed to
the provider that builds the target — rather than by calling a factory and handing the result over
positionally. Wiring it the second way would prove nothing about the library.

If this file ever produces a diagnostic, the suite is measuring a broken fixture and every other
result in it is worthless. That is asserted rather than hoped for: `test_wiring.py` checks it under
every configuration, and `test_assertions.py` states what each provider resolves to, exactly.
"""

from __future__ import annotations

from dependency_injector import containers, providers
from shapes import (
    AuditStamp,
    CatalogPriceBook,
    DispatchDesk,
    HttpCarrierClient,
    InMemoryLedger,
    ParcelDispatcher,
)

__all__ = ["ShippingContainer"]


class ShippingContainer(containers.DeclarativeContainer):
    """Six providers: four leaves, one `Singleton` target and one `Factory` target."""

    # ------------------------------------------------------------------------- the leaves
    prices = providers.Singleton(CatalogPriceBook)
    carrier = providers.Singleton(HttpCarrierClient)
    stamp = providers.Singleton(AuditStamp)
    ledger = providers.Factory(InMemoryLedger)

    # ----------------------------- a Singleton target, wired through keywords, correctly
    dispatcher = providers.Singleton(
        ParcelDispatcher,
        prices=prices,
        carrier=carrier,
        stamp=stamp,
    )

    # ------------------------- a Factory target whose three required collaborators are all
    #                           supplied, one of them the Singleton above
    desk = providers.Factory(
        DispatchDesk,
        prices=prices,
        dispatcher=dispatcher,
        ledger=ledger,
    )
