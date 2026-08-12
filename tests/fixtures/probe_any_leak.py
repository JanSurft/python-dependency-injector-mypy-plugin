"""The `Any`-leak tripwire: every resolution, under `--disallow-any-expr`.

A synthesized signature that resolved to `Any` would pass every `assert_type` in
`probe_assertions.py` — `assert_type(x, T)` where `x` is `Any` is an error, but a *resolution* that
became `Any` somewhere downstream is not — while checking nothing at all for whoever consumes it.
So the resolutions are also checked with `--disallow-any-expr`, where any dynamically typed
expression is reported in mypy's own words instead of passing quietly.

The providers are declared at module level rather than in a `DeclarativeContainer`, because the
container metaclass makes `type[SomeContainer]` a dynamically typed expression under that flag —
a pre-existing property of the library, unrelated to wiring, which would otherwise be the only
thing this file measured.
"""

from __future__ import annotations

from dependency_injector import providers
from shapes import (
    AuditStamp,
    CatalogPriceBook,
    DispatchDesk,
    HttpCarrierClient,
    InMemoryLedger,
    ParcelDispatcher,
)

prices = providers.Singleton(CatalogPriceBook)
carrier = providers.Singleton(HttpCarrierClient)
stamp = providers.Singleton(AuditStamp)
ledger = providers.Factory(InMemoryLedger)
dispatcher = providers.Singleton(ParcelDispatcher, prices=prices, carrier=carrier, stamp=stamp)
desk = providers.Factory(DispatchDesk, prices=prices, dispatcher=dispatcher, ledger=ledger)


def resolutions() -> None:
    """Resolve all six, so all six expressions are checked for dynamic typing."""
    resolved_prices: CatalogPriceBook = prices()
    resolved_carrier: HttpCarrierClient = carrier()
    resolved_stamp: AuditStamp = stamp()
    resolved_ledger: InMemoryLedger = ledger()
    resolved_dispatcher: ParcelDispatcher = dispatcher()
    resolved_desk: DispatchDesk = desk()
    consume(
        resolved_prices,
        resolved_carrier,
        resolved_stamp,
        resolved_ledger,
        resolved_dispatcher,
        resolved_desk,
    )


def consume(
    a: CatalogPriceBook,
    b: HttpCarrierClient,
    c: AuditStamp,
    d: InMemoryLedger,
    e: ParcelDispatcher,
    f: DispatchDesk,
) -> None:
    """So none of the six resolutions is an unused local."""
