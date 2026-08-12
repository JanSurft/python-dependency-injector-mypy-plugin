"""Static type-checking for `dependency-injector`'s wiring, keywords included.

Two independent mypy plugins live in this package and **neither is imported here**:

* ``dependency_injector_mypy_plugin.wiring`` — types the injection sites of
  ``providers.Singleton`` and ``providers.Factory``, keyword by keyword.
* ``dependency_injector_mypy_plugin.port_key`` — optional; makes
  ``providers.Dependency(instance_of=<Protocol>)`` expressible under strict mode.

A consumer names the module they want in their mypy configuration::

    [mypy]
    plugins = dependency_injector_mypy_plugin.wiring

Importing either module here would couple them: a `port_key` that failed to import would take
`wiring` down with it, and they are deliberately adoptable one without the other. So this module
exports a version and nothing else.
"""

from __future__ import annotations

__all__ = ["__version__"]

__version__ = "0.1.0"
