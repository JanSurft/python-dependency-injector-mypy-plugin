"""A mypy plugin that types `dependency-injector`'s injection sites, keywords and all.

The gap this closes
-------------------

`dependency_injector/providers.pyi:42` declares ``Injection = Any`` and every provider takes
``*args: Injection, **kwargs: Injection``, so no injection site is statically verified. A stub
overlay, a typed facade and a typed twin all fix that — but only for *positional* wiring, because
expressing "each keyword must supply the type the target's own parameter declares" needs a mapped
type over a ``ParamSpec``, which Python's type system does not have (PEP 827 is a Draft targeting
3.16). ``docs/design.md`` records that comparison and the measurements behind it.

A plugin does not need the feature. It runs *inside* the type checker, so it can read the target's
constructor signature directly and hand mypy a signature for this one call:

    providers.Singleton(ParcelDispatcher, prices=prices, carrier=carrier)

is checked against

    def (
        provides: type[ParcelDispatcher],
        prices: Callable[[], PriceSource] = ...,
        carrier: Callable[[], HttpCarrierClient] = ...,
        zones: Callable[[], dict[str, str]] = ...,
        stamp: Callable[[], AuditStamp] = ...,
    ) -> Singleton[ParcelDispatcher]

The keyword *names* are the target's own, so ``prices=`` and ``carrier=`` survive and the container
is left exactly as it was written: no facade to import, no module to shadow, no arity in a function
name.

Why ``Callable[[], X]`` and not ``Provider[X]``
----------------------------------------------

``Provider`` is invariant in its parameter, so ``Provider[PriceSource]`` refuses
``Singleton[CatalogPriceBook]`` — the *correct* wiring. A zero-argument callable returning ``X``
is covariant in ``X`` and every provider satisfies it, because ``Provider.__call__`` is declared
``(*args: Injection, **kwargs: Injection) -> T``. It is the same shape a typed facade's
``Supplies`` protocol has, built here rather than imported, so nothing is shipped to production.

Its known imprecision, stated rather than discovered: any zero-argument callable of the right
return type is accepted, including a bare class object. That is not a plugin-specific weakness —
a ``Supplies`` protocol accepts the same things — but it is a real bound on the check.

What it deliberately does not do
--------------------------------

* **It touches two provider classes**, ``Singleton`` and ``Factory``. Every other provider —
  ``Resource``, ``Object``, ``Dependency``, ``List``, ``Selector``, ``Aggregate``,
  ``Configuration`` — is left exactly as the library declares it, i.e. unchecked. That is the
  opposite of a stub overlay's failure mode: an overlay *removes* every symbol it does not
  declare, this plugin leaves them alone.
* **It bails out rather than guessing.** A target whose type mypy cannot resolve to a callable, a
  target that takes ``*args``/``**kwargs`` of its own, a ``provides`` passed by keyword or as a
  string, a provider whose declared result is not a single-argument generic — every one of those
  returns the library's own signature, which is today's behaviour. A bail-out is therefore a
  silent loss of checking, never a false error; ``tests/test_bailout.py`` records each one.
* **It invents exactly one diagnostic, and only about itself.** Every wiring diagnostic is mypy's
  own ``arg-type`` / ``call-arg`` message, produced by mypy checking a signature — so the error
  text and the error codes a project already relies on are unchanged. The single exception is
  the staleness guard below, which is about the plugin, not about the wiring.

The staleness guard, and why it has to be here
----------------------------------------------

Synthesizing a signature *replaces* the library's declaration for the call, which is the same
mechanism that makes a stub overlay and a typed twin blind to an upstream change
(``docs/design.md``, "Upstream drift"). Measured, not reasoned about: with
``*args: Injection, **kwargs: Injection`` deleted from the installed ``BaseSingleton.__init__``
— a release that stops accepting injections — the bare library reports a ``call-arg`` error at
every keyword-wired registration, and an unguarded version of this plugin reported ``Success``.
The plugin did not merely fail to notice the change; it **suppressed a diagnostic the unmodified
library produced**.

So before rewriting anything, :func:`_wiring_signature` checks that the provider it is about to
re-type still declares a star argument, i.e. still accepts injections at all. If it does not, the
plugin reports :data:`STALE_ASSUMPTION` and hands back the library's own signature, so the
library's diagnostics fire as well. That is the one thing a plugin can do that a stub overlay
cannot: notice that its own premise stopped being true, and say so.

Required parameters stay required, which is a decision
------------------------------------------------------

The target's own argument kinds are carried through unchanged, so a required ``__init__``
parameter that nothing wires is a ``call-arg`` error — "a missing collaborator is not caught at
build time" closed statically. The cost is that declaring a provider now and wiring it later
(``add_kwargs``, an override, a ``DependenciesContainer``) is refused at the declaration.
``tests/test_deferred.py`` records that tension verbatim; it is a trade-off, not a bug, and the
reader should see both halves.
"""

from __future__ import annotations

from collections.abc import Callable

from mypy.nodes import ARG_POS, ArgKind, CallExpr
from mypy.plugin import FunctionSigContext, Plugin
from mypy.types import CallableType, FunctionLike, Instance, Type, get_proper_type

WIRED_PROVIDERS = frozenset(
    {
        "dependency_injector.providers.Singleton",
        "dependency_injector.providers.Factory",
    }
)
"""The provider classes whose injection sites this plugin types. Everything else is untouched."""

FUNCTION_FALLBACK = "builtins.function"
"""The fallback every synthesized ``Callable[[], X]`` carries, as mypy's own plugins build it."""

STALE_ASSUMPTION = (
    'the installed "dependency_injector" no longer declares this provider as accepting '
    "injections through *args/**kwargs, so dependency_injector_mypy_plugin.wiring's "
    "synthesized signature is stale and this wiring is NOT being checked by it"
)
"""What the guard says when the library stopped matching the premise this plugin rests on."""


def _supplier_of(supplied: Type, fallback: Instance) -> CallableType:
    """``Callable[[], X]`` — what "a provider of X" looks like at a wiring site."""
    return CallableType(
        arg_types=[], arg_kinds=[], arg_names=[], ret_type=supplied, fallback=fallback
    )


def _wiring_signature(ctx: FunctionSigContext) -> FunctionLike:
    """The provider call's signature, derived from the target's own constructor.

    Returns ``ctx.default_signature`` unchanged whenever the call cannot be understood, so the
    worst this plugin can do to a wiring it does not recognise is leave it as unchecked as it is
    today.
    """
    default = ctx.default_signature
    if not any(kind.is_star() for kind in default.arg_kinds):
        ctx.api.fail(STALE_ASSUMPTION, ctx.context)
        return default
    call = ctx.context
    if not isinstance(call, CallExpr) or not call.args:
        return default
    if call.arg_kinds[0] is not ARG_POS:
        return default
    target = get_proper_type(ctx.api.get_expression_type(call.args[0]))
    if not isinstance(target, CallableType):
        return default
    if any(kind.is_star() for kind in target.arg_kinds):
        return default
    provider = get_proper_type(default.ret_type)
    if not isinstance(provider, Instance) or len(provider.args) != 1:
        return default

    arg_types: list[Type] = [target]
    arg_kinds: list[ArgKind] = [ARG_POS]
    arg_names: list[str | None] = [default.arg_names[0] if default.arg_names else None]
    fallback = ctx.api.named_generic_type(FUNCTION_FALLBACK, [])
    for supplied, kind, name in zip(
        target.arg_types, target.arg_kinds, target.arg_names, strict=True
    ):
        arg_types.append(_supplier_of(supplied, fallback))
        arg_kinds.append(kind)
        arg_names.append(name)

    return default.copy_modified(
        arg_types=arg_types,
        arg_kinds=arg_kinds,
        arg_names=arg_names,
        ret_type=provider.copy_modified(args=[target.ret_type]),
        variables=[],
    )


class DependencyInjectorWiringPlugin(Plugin):
    """Types the injection sites of the provider classes named in ``WIRED_PROVIDERS``."""

    def get_function_signature_hook(
        self, fullname: str
    ) -> Callable[[FunctionSigContext], FunctionLike] | None:
        """Mypy calls this for class instantiation too, which is what a provider call is."""
        if fullname in WIRED_PROVIDERS:
            return _wiring_signature
        return None


def plugin(version: str) -> type[Plugin]:
    """Mypy's entry point. ``version`` is mypy's own version, and this plugin does not read it."""
    return DependencyInjectorWiringPlugin
