"""The bound on the check: "a provider of X" is expressed as `Callable[[], X]`, which is wider.

`Provider` is invariant, so `Provider[PriceSource]` would refuse `Singleton[CatalogPriceBook]` — the
*correct* wiring. The plugin therefore expresses "supplies an X" as a zero-argument callable
returning X, which is covariant and which every provider satisfies. So does anything else callable
with the right return type, and `dependency-injector` injects a non-`Provider` value **as-is**
rather than calling it. All three wirings below are therefore wrong at runtime and clean under the
plugin: the first two inject a callable object that is never called, the third injects the class
itself.

This is not a plugin-specific weakness — a typed facade's `Supplies` protocol accepts exactly the
same things. Closing it would need the plugin to stop using mypy's own subtype check and run its own
("a `Provider` whose parameter is a subtype of X, or a plain value of type X"), which means
inventing wiring diagnostics; `docs/design.md` records why that was not built.
"""

from __future__ import annotations

from dependency_injector import providers
from shapes import HttpCarrierClient, ParcelDispatcher, build_carrier

# --- 1. the class object itself, not a provider of it: injected as the class, never instantiated
class_object = providers.Singleton(ParcelDispatcher, carrier=HttpCarrierClient)

# --- 2. a plain function of the right return type: injected as the function, never called
plain_callable = providers.Singleton(ParcelDispatcher, carrier=build_carrier)

# --- 3. and a lambda, for the same reason
lambda_supplier = providers.Singleton(ParcelDispatcher, carrier=lambda: HttpCarrierClient())
