# dependency-injector-mypy-plugin

Two mypy plugins that make [`dependency-injector`](https://github.com/ets-labs/python-dependency-injector)'s
wiring statically checked — **keywords included** — without changing a line of your container.

```python
# your container, unchanged
invocation = providers.Singleton(
    ParcelDispatcher,
    prices=registry,  # checked
    carrier="a str is not an HttpCarrierClient",  # error: arg-type
)
```

---

## The gap

`dependency_injector/providers.pyi:42` declares

```python
Injection = Any
```

and every provider takes `*args: Injection, **kwargs: Injection`. So **no injection site in a
`dependency-injector` container is statically verified**. A container can wire a `str` where a
transport belongs, or a class that satisfies none of the target's ports, and `mypy --strict` reports:

```
Success: no issues found in 1 source file
```

That is not a strictness setting you have failed to turn on. There is nothing to turn on: the
declaration says `Any`, so the checker has nothing to compare against.

Annotations alone cannot close it for *keyword* wiring. Expressing "each keyword must supply the type
the target's own parameter declares" needs a mapped type over a `ParamSpec`, which Python's type
system does not have (PEP 827 is a Draft targeting 3.16). A stub overlay, a typed facade and a typed
twin each fix positional wiring only, and each forces the container to be rewritten.

A **plugin** does not need the language feature. It runs inside the type checker, reads the target's
own `__init__` signature, and hands mypy a synthesized signature for that one call. The keyword names
are the target's own, so your container is left byte-for-byte as you wrote it — no facade to import,
no module to shadow, no arity in a function name.

### Before and after — the same file

```python
from dependency_injector import containers, providers


class ShippingContainer(containers.DeclarativeContainer):
    prices = providers.Singleton(CatalogPriceBook)
    dispatcher = providers.Singleton(
        ParcelDispatcher,
        prices=prices,
        carrier="a str is not an HttpCarrierClient",
    )
```

| | mypy says |
|---|---|
| without this plugin | `Success: no issues found in 1 source file` |
| with it | `error: Argument "carrier" to "Singleton" has incompatible type "str"; expected "Callable[[], HttpCarrierClient]"  [arg-type]` |

The diagnostic is **mypy's own** `arg-type` message under mypy's own error code. This plugin invents
exactly one diagnostic of its own, and it is about the plugin, never about your wiring (see
[the staleness guard](#the-staleness-guard)).

---

## Install and configure

```console
pip install dependency-injector-mypy-plugin
```

```ini
[mypy]
plugins = dependency_injector_mypy_plugin.wiring
```

or in `pyproject.toml`:

```toml
[tool.mypy]
plugins = ["dependency_injector_mypy_plugin.wiring"]
```

There are **two independent entry points**, and neither imports the other:

| module | what it does |
|---|---|
| `dependency_injector_mypy_plugin.wiring` | types the injection sites of `Singleton` and `Factory` |
| `dependency_injector_mypy_plugin.port_key` | optional; makes `Dependency(instance_of=<Protocol>)` expressible under strict mode |

Name one or both. They are separate because they close separate problems, and either should be
adoptable without the other.

**`mypy>=1.18`, and that floor is measured rather than chosen.** All ten internal mypy declarations
this plugin touches are byte-identical from 1.18.1 to 2.3.0 — the suite asserts each one against the
installed mypy, on every leg of the matrix. `CheckerPluginInterface.fail` is the one that moved just
below the floor: it gained a positional-only marker for `ctx` and an `ErrorInfo | None` return at
1.18. The plugin calls it positionally and discards the result, so both spellings accept the call —
but 1.18 is where the declarations stop moving, so 1.18 is the floor. `requires-python = ">=3.10"`,
because the plugin runs inside *mypy's* interpreter and must not impose your application's floor on
it.

`dependency-injector` is **not** a dependency of this package. The plugin never imports it; it knows
two fullname strings.

---

## What is checked

* **`providers.Singleton` and `providers.Factory` injection sites, keywords included.** One
  `arg-type` diagnostic per mistyped keyword, naming the keyword and both types.
* **A required constructor parameter that nothing wires**, as a `call-arg` error at the declaration.
  The bare library does not catch this at build time: the container constructs happily and fails at
  first resolution with a raw `TypeError` from a Cython frame that names neither the container nor
  the registration.
* **Nothing is degraded to buy that.** What a provider resolves to is unchanged — asserted with
  `assert_type` over every provider in the suite's container, and again under `--disallow-any-expr`.

## What is *not* checked

State these to yourself before adopting. A coverage boundary a user discovers by surprise is a bug
report.

* **Every other provider.** `Resource`, `Object`, `Dependency`, `List`, `Selector`, `Aggregate`,
  `Configuration` are left exactly as the library declares them, i.e. unchecked. That is deliberate,
  and it is the opposite of a stub overlay's failure mode: an overlay *removes* every symbol it does
  not declare, so your first `Resource` becomes an `attr-defined` error. This plugin leaves them
  alone. The suite asserts that its output over those seven providers is byte-identical with the
  plugin and without it.
* **Four call shapes bail out, silently.** Each returns the library's own signature, so the wiring
  goes back to being as unchecked as it is today. A bail-out is a silent loss of checking, never a
  false error:
  1. `provides` passed by keyword — `providers.Singleton(provides=Target, ...)`;
  2. `provides` given as a string for late binding — `providers.Singleton("pkg.mod.Target", ...)`;
  3. the provider subscripted at the call site — `providers.Singleton[Target](Target, ...)`, where
     mypy does not call a function signature hook at all, so it is not even this plugin's decision;
  4. a target whose own constructor is variadic — `def __init__(self, *collaborators: object)`.
* **Any zero-argument callable of the right return type is accepted**, including a bare class object
  and a `lambda`. `dependency-injector` injects a non-`Provider` value as-is rather than calling it,
  so those are wrong at runtime and clean here. This is not specific to the plugin — a typed facade's
  `Supplies` protocol is exactly as wide — but it is a real bound. See
  [docs/design.md](docs/design.md) for why `Callable[[], X]` and not `Provider[X]`.
* **Declare-now-wire-later is refused.** `providers.Singleton(Target)` completed afterwards by
  `add_kwargs`, an override or a `DependenciesContainer` is a `call-arg` error at the declaration,
  because the plugin carries the target's required argument kinds through and cannot see the later
  call. This is the *same* mechanism that catches a missing collaborator — you cannot have one
  without the other. Worth knowing before you weigh it: the later `add_kwargs(...)` is
  `**kwargs: Injection` and is checked by nothing at all.
* **Any other type checker.** A mypy plugin is a mypy-only artefact by construction. Pyright, `ty`
  and anything else see the `Injection = Any` wiring exactly as it is today.

---

## The canary — read this before you trust a green run

A mypy plugin can only **add** diagnostics. So when it is absent, nothing is an error, mypy prints
`Success`, and **that output is byte-identical to a run in which every injection was checked.**

Six configuration states, measured:

| state | mistyped container | canary | silently green? |
|---|---|---|---|
| plugin live | exit 1, every diagnostic | exit 0 | no |
| **`plugins =` line simply absent** | **exit 0, `Success`** | **exit 1** | **YES** |
| configured file missing | exit 2, `Can't find plugin` | exit 2 | no |
| configured as a non-importable module | exit 2, `Error importing plugin` | exit 2 | no |
| plugin raises at import | exit 2, `Error importing plugin` | exit 2 | no |
| plugin has no `plugin()` entry point | exit 2, `does not define entry point function` | exit 2 | no |

Four misconfigurations fail loudly — mypy refuses to start. The fifth is silent, and it is the likely
one: a second config file, a subproject, an editor's language server started with different
arguments, a developer with `--config-file` pointed elsewhere, someone deleting a line they did not
understand.

**The canary is two-parted, and the two parts are not substitutes.**

*This package's suite* proves **what** is checked: the provider shapes covered, the bail-out
boundary, the drift guard, the failure modes, the mypy matrix. It can say **nothing** about whether
*your* repository has the plugin enabled — every one of its runs configures the plugin itself.

*A file in your repository* proves the plugin is applying **here**. Copy this into whatever mypy
actually checks in your project — not into a directory your `mypy` invocation skips:

```python
"""The canary: it must ERROR when the plugin is not live, so an absent plugin fails closed.

  * plugin live   -> the error fires, the ignore is used, mypy is clean, exit 0.
  * plugin absent -> no error fires, the ignore is unused, and `warn_unused_ignores` (part of
    `strict`) reports it: exit 1, IN THE SAME mypy INVOCATION as the real check. No extra CI
    step, no wrapper script, no exit-code assertion.

Replace the two names below with a target of your own and a collaborator it declares. The
deliberate mistake must be one this plugin catches: a wrong type for a declared keyword.
"""

from dependency_injector import providers

from your_package.somewhere import YourTarget

CANARY = providers.Singleton(
    YourTarget,
    a_declared_keyword="a str is not what this parameter declares",  # type: ignore[arg-type]
)
"""If this line stops being an error, the plugin is not checking this repository's wiring."""
```

It needs `warn_unused_ignores`, which `strict = true` already sets.

Its costs, stated rather than left to be found: it is a file whose only purpose is to be wrong, which
somebody will eventually "fix"; and it is the one file in your repository that carries a suppression.

**The guard and the canary are one mechanism in two places, not two independent ones.** An upstream
*signature* change is caught by the canary only at second hand — the staleness guard makes the plugin
bail out, so the deliberate error stops firing, so the ignore becomes unused. Delete the guard and
the canary stays green while the library changes underneath it. Do not read them as belt and braces.

### The staleness guard

Synthesizing a signature *replaces* the library's declaration for that call — the same mechanism that
makes a stub overlay blind to an upstream change. Measured: with `*args: Injection, **kwargs:
Injection` removed from the installed `BaseSingleton.__init__`, the bare library reports a `call-arg`
error at every keyword-wired registration, and an **unguarded** version of this plugin reported
`Success`. It did not merely fail to notice; it suppressed a diagnostic the unmodified library
produced.

So before rewriting anything, the plugin checks that the provider still declares a star argument. If
it does not, it reports

```
error: the installed "dependency_injector" no longer declares this provider as accepting injections
through *args/**kwargs, so dependency_injector_mypy_plugin.wiring's synthesized signature is stale
and this wiring is NOT being checked by it  [misc]
```

and hands the library's own signature back, so **the library's own diagnostics fire as well**. That
is the one thing a plugin can do that a stub overlay cannot: notice that its own premise stopped
being true, and say so.

There is a second kind of drift the guard cannot help with, and it is why the canary exists: the hook
is keyed on the string `dependency_injector.providers.Singleton`. If that symbol moves to a submodule
and is re-exported, `providers.Singleton` still resolves, the plugin still loads, and it silently
stops checking anything. **A string that matches nothing matches silently.** The suite simulates both
kinds of drift on a copy of the installed stub tree.

---

## Development

```console
uv venv
uv pip install -e .
uv pip install --group dev
uv run pytest                      # the whole conformance suite
uv run mypy                        # the plugin's own source, and the suite's, under --strict
tools/matrix.sh                    # every declared mypy, in throwaway environments
tools/matrix.sh --python 3.10      # and the Python floor
```

The suite is the acceptance criterion, not a smoke test. Every conformance item has a control that
proves it is live: the gap reproduces without the plugin (§6.1) and a deliberately wrong
`assert_type` is rejected with it (§6.4). Without those two, every other passing test is worthless.

Every mypy invocation in it is a subprocess with `--no-incremental`, its own `--cache-dir` and an
explicit `--config-file`, over fixtures copied into a `tmp_path`. Assertions are on exact diagnostics
— file, line, error code, message — never on the exit status alone.

## Further reading

[docs/design.md](docs/design.md) — why `Callable[[], X]` and not `Provider[X]`; why a plugin rather
than a stub overlay, a typed facade or a typed twin; why the staleness guard exists, with the
measured masking it prevents; and the ten internal mypy declarations this rests on.

## Licence

BSD-3-Clause, matching `dependency-injector`'s own. See [LICENSE](LICENSE).
