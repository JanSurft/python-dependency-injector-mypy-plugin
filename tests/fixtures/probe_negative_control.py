"""The negative control: a deliberately WRONG `assert_type`, which mypy must reject.

Everything `probe_assertions.py` proves rests on the harness being capable of failing. A plugin
that silently stopped loading, a config file that was never read, a subprocess whose output nobody
looked at — each of those produces the same `Success` as a run where every assertion held. So one
assertion here is false on purpose, and the suite asserts that mypy says so.

Exit 0 over this file would mean the checker stopped seeing the container, and no pass anywhere
else in the suite would count.
"""

from __future__ import annotations

from container_correct import ShippingContainer
from shapes import SpreadsheetImporter
from typing_extensions import assert_type


def probe() -> None:
    """One resolution, asserted to be a type it is not."""
    container = ShippingContainer()
    assert_type(container.prices(), SpreadsheetImporter)
