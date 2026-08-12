# Design — why this plugin is shaped the way it is

This is the reasoning record. The plugin modules' own docstrings point here for the arguments that do
not fit beside the code, and every claim below is either measured by `tests/` or marked as measured
elsewhere.

**Provenance.** The two plugin modules were built and verified in a private evaluation before this
package existed. That evaluation measured them against nine mypy versions from 1.10.0 to 2.3.0 with
`dependency-injector==4.49.1`, compared them against three annotation-only alternatives, and produced
the numbers quoted below as "measured in the originating evaluation". Everything it measured has been
re-measured here against this package's own self-contained fixtures, and the *kind* of every outcome
matched. Where a count differs it is because the fixtures differ, and that is said each time.

---

## 1. The gap, precisely

`dependency_injector/providers.pyi:42`:

```python
Injection = Any
```

Every provider's `__init__` is `(provides=..., *args: Injection, **kwargs: Injection)`, and
`Provider.__call__` is `(*args: Injection, **kwargs: Injection) -> T`. So an injection site has
nothing for a type checker to compare against. This is not a missing strictness flag; there is no
flag that makes `Any` mean something.

## 2. Why annotations alone cannot close it

Three annotation-only mechanisms were built and measured in the originating evaluation, and all three
fix **positional** wiring only:

| mechanism | what it is | why it stops at positional |
|---|---|---|
| stub overlay | a `.pyi` for `dependency_injector.providers` earlier on `mypy_path` | overloads can pin `provides` and *n* positional injections; there is no way to say "the keyword named `carrier` must supply what `carrier` declares" |
| typed facade | a `singleton_2(target, a, b)`-style helper the container calls instead | same limit, plus the container has to be rewritten and a runtime module shipped |
| typed twin | a generic twin class shadowing the provider | same limit, plus one `Any` in its overload implementation signature |

The missing feature is a **mapped type over a `ParamSpec`**: "for each parameter *p* of `T.__init__`,
accept a keyword named *p* whose type supplies `p`'s type". Python's type system has no such
construct. PEP 827 is a Draft targeting 3.16.

There is a second cost the table understates. Each of those mechanisms costs lines *per container*;
a plugin costs lines *once for the project* and leaves every container alone. Collapsing those two
shapes into one column is how a 68-line plugin gets mistaken for being more expensive than a 74-line
facade.

## 3. Why a plugin does not need the feature

`providers.Singleton(...)` is a class instantiation, and mypy calls `get_function_signature_hook` for
those. The hook reads the first positional argument's type — for a class reference that is already
mypy's own model of the target's constructor, names, kinds and all — and returns a signature for
*this call*:

```python
providers.Singleton(ParcelDispatcher, prices=prices, carrier=carrier)
```

is checked against

```python
def (
    provides: type[ParcelDispatcher],
    prices: Callable[[], PriceSource] = ...,
    carrier: Callable[[], HttpCarrierClient] = ...,
    zones: Callable[[], dict[str, str]] = ...,
    stamp: Callable[[], AuditStamp] = ...,
) -> Singleton[ParcelDispatcher]
```

The keyword *names* are the target's own, so the check becomes an ordinary argument check and the
diagnostics are mypy's ordinary `arg-type` and `call-arg` messages. Nothing about the container
changes, and no error code a project already relies on changes.

`get_expression_type` — the one call that makes this possible — was added to mypy in 2023-06
(PR #15369) with exactly this rationale: *"This enables the common scenario in method/function
signature hooks, where the actual type of an argument affects the rest of the signature."* The
comment's own example is `ctx.default_signature.copy_modified(...)`. This is the sanctioned shape, not
a clever one.

## 4. Why `Callable[[], X]` and not `Provider[X]`

This is the single most important type-level decision in the plugin.

`Provider` is **invariant** in its parameter. So a wiring site typed `Provider[PriceSource]` would
*refuse* `Singleton[CatalogPriceBook]` — which is the **correct** wiring, and the whole point of
declaring a port and satisfying it with a concrete class. Measured in the originating evaluation as
its own result; reproduced here by the fact that `tests/fixtures/container_correct.py` wires a
`Singleton[CatalogPriceBook]` into a `PriceSource`-typed parameter and must stay clean.

A zero-argument callable returning `X` is **covariant** in `X`, and every provider satisfies it
because `Provider.__call__` is declared `(*args: Injection, **kwargs: Injection) -> T`. So
`Callable[[], X]` accepts every provider of every subtype of `X`, which is exactly the relation a
wiring site needs.

**Its imprecision, stated rather than discovered.** Anything else callable with the right return type
is accepted too: a bare class object, a plain function, a `lambda`. `dependency-injector` injects a
non-`Provider` value **as-is** rather than calling it, so all three are wrong at runtime and clean
here (`tests/fixtures/probe_imprecision.py`, asserted as expected behaviour in
`tests/test_deferred.py`).

This is not a plugin-specific weakness — a typed facade's `Supplies` protocol (`def __call__(self) ->
A_co`) accepts exactly the same three things, so the comparison against the alternatives is like for
like. Closing it would mean the plugin stops using mypy's own subtype check and runs its own ("a
`Provider` whose parameter is a subtype of `X`, or a plain value of type `X`"), which means inventing
wiring diagnostics instead of producing mypy's. That would trade the property that makes this plugin
cheap to trust — *every wiring diagnostic is mypy's own message under mypy's own code* — for a
narrower bound. It was deliberately not built.

## 5. Required parameters stay required, which is a decision

The target's own argument **kinds** are carried through unchanged. Two consequences fall out of that
one line, and you cannot have either without the other:

* **The win.** A required `__init__` parameter that nothing wires is a `call-arg` error at the
  declaration. The bare library does not catch this at build time at all: the container constructs
  happily and raises a bare `TypeError` from a Cython frame at first resolution, naming neither the
  container nor the registration.
* **The cost.** Declaring a provider now and completing it later — `add_kwargs`, an override, a
  `DependenciesContainer`, a container subclass that supplies the rest — is honest library usage, and
  it is refused at the point the declaration is written, because the plugin cannot see the later call.

Both are asserted, in the same module, with an explanatory failure message
(`tests/test_deferred.py`). One further fact belongs in any decision to change this: the later
`add_kwargs(...)` call is `**kwargs: Injection` and is checked by nothing at all, so allowing the bare
declaration buys back the deferred form and loses the check entirely for it.

## 6. The four bail-outs, and why silence is the right direction

`_wiring_signature` returns `ctx.default_signature` unchanged whenever it cannot understand the call.
The worst it can then do to a wiring it does not recognise is leave it as unchecked as it is today.

In bail-out order as the function tests them:

1. the provider no longer declares a star argument — **not** a bail-out but the staleness guard
   (§7), which reports;
2. the call is not a `CallExpr`, or has no arguments;
3. the first argument is not positional — `provides` passed by keyword;
4. the first argument's type is not a `CallableType` — `provides` given as a string for late binding,
   where there is no constructor to read;
5. the target takes `*args`/`**kwargs` of its own — "argument *n* supplies parameter *n*'s type" has
   no meaning for a variadic target;
6. the provider's declared result is not a single-argument generic.

A fifth shape never reaches the hook at all: a provider **subscripted at the call site**
(`providers.Singleton[Target](...)`). The callee is no longer a plain reference, so mypy does not call
a function signature hook for it. That is a bound of the technique, not of this implementation, and a
reader cannot tell the difference from outside — which is why it is recorded as a test
(`tests/test_bailout.py`) rather than a sentence.

**A bail-out is a silent loss of checking, never a false error.** That is the safe direction, and it
is also the thing a user discovers by surprise in their ninth service, so the boundary is asserted
rather than described: every bail-out fixture contains a mistake the plugin catches elsewhere, and
mypy's `Success` over that file is the measurement of what is not covered.

## 7. The staleness guard, and the measured masking it prevents

Synthesizing a signature **replaces** the library's declaration for the call. That is the same
mechanism that makes a stub overlay and a typed twin blind to an upstream change — and for a plugin it
is worse, because a plugin replaces the declaration more completely than a `.pyi` does.

Measured, in the originating evaluation, by deleting `*args: Injection, **kwargs: Injection` from the
installed `BaseSingleton.__init__` — a release that stops accepting injections at all:

* the bare library reported **nine** `call-arg` errors on a nine-registration container;
* an **unguarded** version of this plugin reported `Success`, exit 0.

The plugin did not merely fail to notice the change. **It suppressed nine diagnostics the unmodified
library produced.**

So `_wiring_signature`'s first act is to check that the provider it is about to re-type still declares
a star argument, i.e. still accepts injections at all. If it does not, it reports `STALE_ASSUMPTION`
and hands the library's own signature back, so the library's own diagnostics fire as well. With the
guard, against the same patched stub, that container produced 18 errors: nine from the guard, one per
registration, **plus** the library's own nine. The guard *adds*; it never *replaces*.

Re-measured here on this package's own six-provider container
(`tests/test_drift.py::test_drift_signature_the_guard_adds_and_never_masks`): the bare library reports
6 `call-arg` errors, and the plugin reports 12 — the same 6, plus one `STALE_ASSUMPTION` per hooked
provider call. Same kind, different counts, because the container is smaller.

**And the masking itself, re-measured first-hand rather than quoted.** Against the same patched stub,
with the three guard lines deleted from a throwaway copy of `wiring.py`:

```
$ mypy --config-file drift-base.ini   container_correct.py     # bare library
container_correct.py:38: error: Unexpected keyword argument "prices" for "Singleton"  [call-arg]
... 6 errors
$ mypy --config-file drift-plugin.ini container_correct.py     # UNGUARDED plugin
Success: no issues found in 1 source file
$ mypy --config-file drift-plugin.ini plugin_canary.py         # and the canary
Success: no issues found in 1 source file
```

Six diagnostics the unmodified library produced, gone — and the canary green while the library had
changed underneath it. That is the whole argument for the guard, and it is why deleting it fails
`tests/test_drift.py` rather than merely losing a feature.

**That is the one thing a plugin can do that a stub overlay cannot: notice that its own premise
stopped being true, and say so.** It is also the reason the plugin invents exactly one diagnostic, and
why that diagnostic is about the plugin rather than about anybody's wiring.

Its limit: it covers the premise somebody thought to state. It knows about the star arguments because
that is what the synthesis rests on. It knows nothing about a change it was not told to look for.

## 8. The second drift: a moved fullname, and why the canary is not optional

The hook is keyed on the string `dependency_injector.providers.Singleton`. Simulate `Singleton` moving
to a submodule and being re-exported: `providers.Singleton` still resolves, the plugin still loads,
and it silently stops checking anything. **A string that matches nothing matches silently**, and the
guard cannot help — it never runs.

`tests/test_drift.py` simulates this by rewriting a copy of the installed stub tree so that
`providers.pyi` re-exports from a submodule, and asserts both halves: the decisive check goes to
`Success`, exit 0, *and* the correct container plus every `assert_type` over it stays clean (so the
symbol demonstrably still resolves — only its fullname moved).

The canary catches it, with `Unused "type: ignore" comment  [unused-ignore]`. That is the strongest
single argument for keeping one.

## 9. The canary is two-parted, and the parts are not substitutes

A mypy plugin can only **add** diagnostics. When it is absent nothing is an error, mypy prints
`Success`, and that is byte-identical to the output of a fully checked run. Four of the five ways to
get the plugin wrong fail loudly; the fifth — "the `plugins =` line is not there" — is silent, and it
is the likely one.

* **Plugin-side** (this package's suite) proves *what* is checked. Broad. It can say **nothing** about
  whether any given repository has the plugin enabled, because every one of its runs configures the
  plugin itself.
* **Project-side** (a file in *your* repository) proves the plugin is applying *here*. One deliberate
  mistake, one `type: ignore`, and `warn_unused_ignores` — part of `strict` — inverts an absent plugin
  from silent-green into a failure **in the same mypy invocation as the real check**. No extra CI
  step, no wrapper script, no exit-code assertion. The template is in the README.

And the coupling that must not be oversold: the canary catches an upstream *signature* change only at
second hand, via the guard making the plugin bail out so the deliberate error stops firing. **The
guard and the canary are one mechanism in two places, not two independent ones.**

There is a seventh state with the same shape as the silent one, and no configuration is wrong in it at
all: **any other type checker**. A plugin is a mypy-only artefact by construction.

## 10. The internal mypy surface this rests on

Mypy's own documentation is unambiguous: *"The plugin system is experimental and prone to change. … In
particular, there are no guarantees about backwards compatibility"*, with changes announced in
python/mypy#6617 rather than deprecated. So the coupling is measured, against the **installed** mypy,
on every leg of the matrix (`tests/test_api_surface.py`).

Ten declarations:

| declaration | judgement |
|---|---|
| `mypy.plugin.Plugin.get_function_signature_hook` | documented hook; the public surface |
| `mypy.plugin.FunctionSigContext` | documented; four fields |
| `mypy.plugin.CheckerPluginInterface.get_expression_type` | added for exactly this use case (§3) |
| `mypy.plugin.CheckerPluginInterface.named_generic_type` | documented; used by mypy's own plugins |
| `mypy.plugin.CheckerPluginInterface.fail` | **moved just below the floor**; this is what sets it |
| `mypy.types.CallableType.copy_modified(variables=)` | internal, but the standard plugin idiom |
| `mypy.types.Instance.copy_modified(args=)` | internal |
| `mypy.types.get_proper_type` | internal, ubiquitous |
| `mypy.nodes.ArgKind.is_star` | internal, trivial |
| `mypy.nodes.CallExpr.arg_kinds` | internal AST field |

The one that moved:

```
[below 1.18]  def fail( self, msg: str | ErrorMessage, ctx: Context, *, code: ErrorCode | None = None ) -> None:
[1.18 .. 2.3] def fail( self, msg: str | ErrorMessage, ctx: Context, /, *, code: ErrorCode | None = None ) -> ErrorInfo | None:
```

`ctx` became positional-only and the return type changed. The plugin calls it positionally and
discards the result, so **both spellings accept the call unchanged** — the declaration moved and the
usage did not have to. That is the most useful single data point about this coupling.

**The declared floor is deliberately conservative, and here is by how much.** Measured on two
below-floor legs with this suite:

| leg | outcome |
|---|---|
| mypy 1.17.1 | every conformance test passes; all ten declarations already read as they do at 1.18 |
| mypy 1.10.0 | every conformance test passes **except** the `fail` declaration, which still has the older spelling |

So the technique demonstrably works below 1.18, and on 1.10.0 it works despite `fail`'s declaration
differing — because the plugin's *call* survives both spellings. What 1.18 buys is not function; it is
the point from which every declaration this plugin reads is byte-identical to the newest release
measured. **Support is claimed from 1.18 and nowhere lower**, and
`test_the_mypy_under_test_is_at_or_above_the_declared_floor` makes a below-floor run say so out loud
rather than look like a regression. Lowering the floor would be a decision to support versions whose
internals are still moving, and it should be made with a reason.

Read from the announcement issue, the pattern is not reassuring in general and is reassuring for this
plugin in particular. The changes that broke plugins are overwhelmingly about **constructing or
mutating** mypy's nodes and types (`TypeVarDef` removed, `TypedDictType.__init__` gaining
`readonly_keys`, `TypeVarLikeType` gaining `default`, `CallableType.variables` becoming a tuple) and
about **class-modifying** hooks. This plugin builds one `CallableType`, calls `copy_modified` twice,
and modifies no class.

Two coupling costs that are not about the API:

* `plugins =` is a **configuration change for everything that type-checks under that config**. It is
  narrow in effect — a hook on two fullnames — but it is not scoped to one file.
* **`dmypy` is untested.** Mypy hashes plugin files for cache validation
  (`build.py`'s `take_module_snapshot`), which is why an edit invalidates the incremental cache, but
  the daemon is a different code path and no claim is made about it.

## 11. Zero runtime artefact

A mypy plugin is a check-time artefact. Nothing here is imported by an application at run time: the
plugin never imports `dependency_injector` (it knows two strings), and `dependency_injector` never
imports the plugin. `dependency-injector` is a **test** dependency of this package and not a runtime
one, and `__init__.py` imports neither plugin module, so a broken `port_key` cannot take `wiring`
down with it.

## 12. What would make this obsolete

Two things, and both are worth wanting:

* **PEP 827, or any mapped-type-over-`ParamSpec` construct.** Then a stub overlay could express
  keyword wiring directly and no plugin would be needed by anyone.
* **`dependency-injector` typing its own providers.** The plugin's whole premise is
  `Injection = Any`; it is written to be upstreamable for exactly that reason, and the staleness guard
  is what makes an upstream change visible rather than silent.
