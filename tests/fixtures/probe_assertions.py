"""What every provider resolves to, stated exactly rather than inferred.

A container that resolved everything to `Any` would type-check cleanly under `mypy --strict` and
silently destroy the dependency inversion the wiring exists for. So a clean mypy run is *not*
evidence. `assert_type` is: it compares the inferred type of an expression against a named type
**exactly**, so a single assertion rules out three failure modes at once — the protocol, a declared
base, and `Any`.

Two distinct properties are asserted, and both are needed:

1. **The concrete type survived the container.** `assert_type(container.prices(), CatalogPriceBook)`
   states that what comes back is the concrete class — not `PriceSource`, not `object`, not `Any`.
2. **The port is really a port.** The `_accepts_*` helpers take the *Protocol*, so passing a
   container resolution to one is a static check that the concrete realization still conforms
   structurally after the container has handled it.

`assert_type` is imported from `typing_extensions` rather than `typing` so this fixture runs
identically on the package's declared 3.10 floor, where `typing.assert_type` does not exist yet.
`typing_extensions` is already a dependency of mypy itself, so this adds nothing to any
environment.
"""

from __future__ import annotations

from container_correct import ShippingContainer
from shapes import (
    AuditStamp,
    CatalogPriceBook,
    DispatchDesk,
    Dispatcher,
    HttpCarrierClient,
    InMemoryLedger,
    Ledger,
    ParcelDispatcher,
    PriceSource,
)
from typing_extensions import assert_type


def _accepts_price_source(port: PriceSource) -> None: ...
def _accepts_ledger(port: Ledger) -> None: ...
def _accepts_dispatcher(port: Dispatcher) -> None: ...


def probe() -> None:
    """Resolve every provider and state, exactly, what came back."""
    container = ShippingContainer()

    # --- 1. the concrete type survives the container, for all six providers
    assert_type(container.prices(), CatalogPriceBook)
    assert_type(container.carrier(), HttpCarrierClient)
    assert_type(container.stamp(), AuditStamp)
    assert_type(container.ledger(), InMemoryLedger)
    assert_type(container.dispatcher(), ParcelDispatcher)
    assert_type(container.desk(), DispatchDesk)

    # --- 2. and what came back still conforms to the Protocol-typed port it is consumed as
    _accepts_price_source(container.prices())
    _accepts_ledger(container.ledger())
    _accepts_dispatcher(container.dispatcher())

    # --- 3. the target's declared collaborations keep the types the target declared
    assert_type(container.dispatcher().prices, PriceSource)
    assert_type(container.dispatcher().carrier, HttpCarrierClient)
    assert_type(container.dispatcher().stamp, AuditStamp)

    # --- 4. and so do the required ones on the Factory target
    desk = container.desk()
    assert_type(desk.prices, PriceSource)
    assert_type(desk.dispatcher, Dispatcher)
    assert_type(desk.ledger, Ledger)
