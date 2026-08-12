"""The providers this plugin does not touch, and must leave exactly as the library declares them.

The wiring plugin hooks two fullnames. Every other provider — `Resource`, `Object`, `Dependency`,
`List`, `Selector`, `Aggregate`, `Configuration` — has to behave *identically* with the plugin loaded
and without it. That is the deliberate opposite of a stub overlay's failure mode: an overlay removes
every symbol it does not declare, so the first `Resource` becomes an `attr-defined` error until
somebody adds it.

Two kinds of call are here on purpose. The first seven are calls the bare library accepts (its
injections are `Injection = Any`, so a wrong collaborator is invisible) and they must stay accepted.
The last one is a call the bare library *rejects*, and it must be rejected in exactly the same words
— without it, "the outputs are identical" could be satisfied by two runs that both checked nothing.

A future contributor who widens `WIRED_PROVIDERS` will fail this test. That is the point: the
coverage boundary is a test rather than a sentence in a README.
"""

from __future__ import annotations

from dependency_injector import providers
from shapes import CatalogPriceBook, HttpCarrierClient, build_carrier

# --- 1..7: the unhooked providers, each carrying something the bare library does not check
resource = providers.Resource(build_carrier, prices="not a price source")
obj = providers.Object(CatalogPriceBook())
dependency = providers.Dependency(instance_of=CatalogPriceBook)
listing = providers.List(obj, "not a provider at all", 17)
selector = providers.Selector(lambda: "first", first=obj)
aggregate = providers.Aggregate(first=obj)
configuration = providers.Configuration()

# --- 8: and one call the bare library DOES reject, so the comparison cannot pass vacuously
wrong_object: providers.Object[HttpCarrierClient] = providers.Object(CatalogPriceBook())
