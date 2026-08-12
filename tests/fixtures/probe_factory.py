"""The second provider class the plugin hooks, probed rather than assumed.

`WIRED_PROVIDERS` names two fullnames, `providers.Singleton` and `providers.Factory`. Nearly every
other fixture here exercises `Singleton`. This one exercises `Factory` on its own, so "it hooks two
provider classes" is a measurement rather than a claim about code that was never run.

The same kinds of mistake as `probe_mistyped.py`, and a correct wiring beside them that must stay
clean — otherwise a passing check here would only mean the plugin refuses everything.
"""

from __future__ import annotations

from dependency_injector import providers
from shapes import CatalogPriceBook, HttpCarrierClient, ParcelDispatcher, SpreadsheetImporter

prices = providers.Factory(CatalogPriceBook)
carrier = providers.Factory(HttpCarrierClient)
wrong_prices = providers.Factory(SpreadsheetImporter)

# --- the CORRECT wiring, through Factory: no diagnostic wanted
correct = providers.Factory(ParcelDispatcher, prices=prices, carrier=carrier)

# --- and the two mistakes: both must be reported, per keyword
mistyped = providers.Factory(
    ParcelDispatcher,
    prices=wrong_prices,
    carrier="a str is not an HttpCarrierClient",
)
