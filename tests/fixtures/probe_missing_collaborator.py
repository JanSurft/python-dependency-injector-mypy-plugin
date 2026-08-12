"""A required collaborator that nothing wires — caught at check time, for free.

Omitting a collaborator is not caught at build time by the bare library: the container constructs
happily and fails at first resolution with a raw `TypeError` from a Cython frame that names neither
the container nor the registration. The plugin closes that statically, and it costs nothing extra —
it falls out of carrying the target's own argument *kinds* through unchanged.

`DispatchDesk` declares three required collaborators. This container wires two.
"""

from __future__ import annotations

from dependency_injector import containers, providers
from shapes import CatalogPriceBook, DispatchDesk, ParcelDispatcher

__all__ = ["UnderwiredContainer"]


class UnderwiredContainer(containers.DeclarativeContainer):
    """Two of the desk's three required collaborators. `ledger` is nobody's job."""

    prices = providers.Singleton(CatalogPriceBook)
    dispatcher = providers.Singleton(ParcelDispatcher)

    desk = providers.Factory(DispatchDesk, prices=prices, dispatcher=dispatcher)
