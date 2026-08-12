"""BONUS: a `Protocol` port as the key of `providers.Dependency`, which strict mode refuses.

`providers.Dependency(instance_of=...)` is the provider meant for "a dependency declared by
interface and supplied later" — and it cannot take a `Protocol` under strict mode, which is the type
shape every structurally-typed port has. Mypy raises `type-abstract` when a protocol or abstract
class object is passed where a `type[T]` formal is declared.

The `port_key` plugin replaces that formal with one that is not a `type[...]` and solves the
provider's result type itself, from the class object it was handed. So the diagnostic goes and the
revealed types are unchanged — which is the whole claim, and why both are revealed here rather than
asserted: the interesting outcome is not pass/fail but *what type comes back*.

This is tested with its own config and in its own module, so the wiring plugin's cost and coverage
are never inflated by a bonus.
"""

from __future__ import annotations

from dependency_injector import containers, providers
from shapes import CatalogPriceBook, PriceSource
from typing_extensions import reveal_type


class PortKeyedContainer(containers.DeclarativeContainer):
    """The `PriceSource` port declared as a container-level dependency."""

    prices = providers.Dependency(instance_of=PriceSource)
    book = providers.Singleton(CatalogPriceBook)


def report() -> None:
    """Reveal what naming the port to the container yields."""
    container = PortKeyedContainer(prices=PortKeyedContainer.book)
    reveal_type(container.prices)
    reveal_type(container.prices())
