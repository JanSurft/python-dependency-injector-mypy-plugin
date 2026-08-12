"""Every way the plugin declines to type a wiring — and what is silently lost when it does.

The plugin returns the library's own signature whenever it cannot understand the call. That is the
safe direction (a bail-out can never produce a false error) but it is *silent*: the wiring goes back
to being as unchecked as it is today, with no diagnostic saying so. So each bail-out is written out
here with a deliberate mistake in it, and mypy's `Success` over this file is the measurement of what
the plugin does not cover.

Every provider below wires a `str` into `carrier`, which the plugin catches in
`probe_mistyped.py`. None of them is caught here.
"""

from __future__ import annotations

from dependency_injector import providers
from shapes import AcceptsAnything, ParcelDispatcher

# --- 1. `provides` passed by keyword: the plugin requires it positionally, as every provider
#        call in the library's own documentation writes it.
by_keyword = providers.Singleton(provides=ParcelDispatcher, carrier="not a carrier")

# --- 2. `provides` given as a string for late binding, which the library's stub allows
#        (`provides: Optional[Union[_Callable[..., T], str]]`). There is no constructor to read.
late_bound: providers.Singleton[ParcelDispatcher] = providers.Singleton(
    "shapes.ParcelDispatcher", carrier="not a carrier"
)

# --- 3. subscripted at the call site. The callee is no longer a plain reference, so mypy does
#        not call a function signature hook for it at all — this one is not even a decision the
#        plugin gets to make.
subscripted = providers.Singleton[ParcelDispatcher](ParcelDispatcher, carrier="not a carrier")

# --- 4. a variadic target: "argument n must supply parameter n's type" has no meaning, so the
#        plugin declines rather than guessing.
variadic = providers.Singleton(AcceptsAnything, "anything at all", 17, object())
