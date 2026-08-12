"""The type shapes the whole suite is built on. No `dependency_injector` import anywhere here.

This is a miniature, not an example application: every declaration below exists because some
conformance item needs exactly that shape, and nothing here is decoration. The mapping is written
out so a future contributor can tell what they would break by editing it.

    PriceSource / CatalogPriceBook   a Protocol port and a class that satisfies it STRUCTURALLY,
                                     without importing it. This is the covariance argument:
                                     `Callable[[], PriceSource]` must accept
                                     `Singleton[CatalogPriceBook]`, which `Provider[PriceSource]`
                                     would refuse because `Provider` is invariant.
    SpreadsheetImporter              a second, unrelated concrete class that satisfies no port
                                     here, so the decisive wrong-port diagnostic has something
                                     genuinely wrong to name.
    ParcelDispatcher                 a target with several keyword collaborators of DISTINCT
                                     types — a port, a concrete class, a mapping, a value object
                                     — so a per-keyword `arg-type` diagnostic is possible at all.
                                     Every parameter is defaulted, so a partially wired provider
                                     is legal and only the mistyped keyword is reported.
    DispatchDesk                     a target whose parameters are all REQUIRED, so a
                                     collaborator nothing wires is a `call-arg` error. It is also
                                     the cost: declare-now-wire-later is refused at the
                                     declaration by the same mechanism.
    AcceptsAnything                  a variadic target. "argument n supplies parameter n's type"
                                     has no meaning for it, and the plugin bails out.
    build_carrier                    a zero-argument callable of the right return type that is
                                     not a provider — the documented imprecision.

`AuditStamp` and `InMemoryLedger` are here to make the collaborator types distinct rather than to
express anything: a target whose keywords all had the same type could not show a per-keyword
diagnostic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

# --------------------------------------------------------------------------- the ports (shapes)


@dataclass(frozen=True, slots=True)
class Quote:
    """What a price source answers with."""

    sku: str
    minor_units: int


class PriceSource(Protocol):
    """Where a price comes from — a shape, not a module.

    Satisfied by :class:`CatalogPriceBook` without either declaration knowing about the other,
    which is the whole point: a container wires the concrete class to this port and the check has
    to survive that.
    """

    def quote(self, sku: str) -> Quote:
        """The price of one stock-keeping unit, or raise :class:`LookupError`."""
        ...


class Ledger(Protocol):
    """Where a dispatch is recorded."""

    def record(self, sku: str) -> None:
        """Record that this unit was dispatched."""
        ...


class Dispatcher(Protocol):
    """The operation a dispatch desk delegates to."""

    def dispatch(self, sku: str) -> str:
        """Dispatch one unit and return the carrier's booking reference."""
        ...


# ----------------------------------------------------------------- the concrete realizations


@dataclass(frozen=True, slots=True)
class CatalogPriceBook:
    """A price source backed by a catalogue. Satisfies :class:`PriceSource` structurally."""

    currency: str = "EUR"

    def quote(self, sku: str) -> Quote:
        """A fixed quote, because what it answers is not what any test here measures."""
        return Quote(sku=sku, minor_units=len(sku))


@dataclass(frozen=True, slots=True)
class SpreadsheetImporter:
    """No ``quote`` method, so it cannot satisfy :class:`PriceSource`."""

    path: str = "prices.csv"

    def unrelated(self) -> None:
        """Deliberately not ``quote``."""


@dataclass(frozen=True, slots=True)
class HttpCarrierClient:
    """The collaborator a target names by its concrete class rather than by a port."""

    base_url: str = "https://carrier.example/api"

    def book(self, sku: str) -> str:
        """Book one unit and return the reference."""
        return f"{self.base_url}/{sku}"


@dataclass(frozen=True, slots=True)
class AuditStamp:
    """A value object, so not every collaborator in the miniature is a service."""

    origin: str = "unknown"


@dataclass(frozen=True, slots=True)
class InMemoryLedger:
    """A ledger that keeps nothing. Satisfies :class:`Ledger` structurally."""

    def record(self, sku: str) -> None:
        """Record nothing, loudly enough for a type checker."""


# ------------------------------------------------------------------------------- the targets


@dataclass(frozen=True, slots=True)
class ParcelDispatcher:
    """Four collaborators of four distinct types, every one of them defaulted.

    The defaults matter: they make a partially wired provider legal, so the only diagnostic a
    mistyped keyword can produce is the one about that keyword.
    """

    prices: PriceSource = field(default_factory=CatalogPriceBook)
    """A Protocol-typed port, satisfied by whatever the container wires."""

    carrier: HttpCarrierClient = field(default_factory=HttpCarrierClient)
    """A collaborator named by concrete class."""

    zones: dict[str, str] = field(default_factory=dict)
    """A mapping, so one collaborator is not a class at all."""

    stamp: AuditStamp = field(default_factory=AuditStamp)
    """A value object."""

    def dispatch(self, sku: str) -> str:
        """Satisfies :class:`Dispatcher` structurally."""
        return self.carrier.book(sku)


@dataclass(frozen=True, slots=True)
class DispatchDesk:
    """Three REQUIRED collaborators, nothing defaulted.

    This is both halves of one trade-off: a required parameter nothing wires is a `call-arg`
    error (the win), and declaring the provider bare to complete it later is refused at the
    declaration (the cost). The plugin cannot have one without the other, because both come from
    carrying the target's own argument kinds through unchanged.
    """

    prices: PriceSource
    dispatcher: Dispatcher
    ledger: Ledger


class AcceptsAnything:
    """A target whose own constructor is variadic, so there are no parameters to map."""

    def __init__(self, *collaborators: object) -> None:
        self.collaborators = collaborators


def build_carrier() -> HttpCarrierClient:
    """A zero-argument callable of the right return type that is not a provider at all."""
    return HttpCarrierClient()
