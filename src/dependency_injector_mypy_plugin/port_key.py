"""Optional plugin: make `providers.Dependency(instance_of=<Protocol>)` expressible.

The provider meant for "a dependency declared by interface and supplied later" cannot take a
``Protocol`` under strict mode, which is the type shape every structurally-typed port has:

    probe_port_key.py:29: error: Only concrete class can be given where
    "type[PriceSource]" is expected  [type-abstract]

Mypy raises `type-abstract` when a protocol or abstract class object is passed where a `type[T]`
formal is declared. A signature hook can replace that formal with one that is not a `type[...]`
and solve the provider's result type itself, from the class object it was handed — so the
diagnostic goes and nothing about the resolved type changes.

It is a **separate** plugin from ``dependency_injector_mypy_plugin.wiring``, deliberately: the
wiring question and this one are different findings, and keeping them apart means the cost table
for the wiring plugin is not inflated by a bonus, and either can be adopted without the other.

Its limit, so nobody over-reads it: this makes the *declaration* type-check. It says nothing about
whether what is later supplied for that dependency conforms — `Dependency.__init__`'s `default`
and the container's override argument are both `Injection = Any`, and this plugin does not touch
either.
"""

from __future__ import annotations

from collections.abc import Callable

from mypy.nodes import CallExpr
from mypy.plugin import FunctionSigContext, Plugin
from mypy.types import CallableType, FunctionLike, Instance, Type, TypeType, get_proper_type

DEPENDENCY = "dependency_injector.providers.Dependency"
"""The one provider this plugin touches."""

OBJECT_FALLBACK = "builtins.object"
"""What ``instance_of`` is accepted as instead of ``type[T]``, which is what raises `type-abstract`."""


def _declared_type(argument: Type) -> Type | None:
    """The instance type a class object names, or None if the argument is not one."""
    proper = get_proper_type(argument)
    if isinstance(proper, TypeType):
        return proper.item
    if isinstance(proper, CallableType) and proper.is_type_obj():
        return proper.ret_type
    return None


def _port_key_signature(ctx: FunctionSigContext) -> FunctionLike:
    """``instance_of`` accepted as a plain object, with the result type solved from it."""
    default = ctx.default_signature
    call = ctx.context
    if not isinstance(call, CallExpr) or not call.args:
        return default
    named = _declared_type(ctx.api.get_expression_type(call.args[0]))
    if named is None:
        return default
    provider = get_proper_type(default.ret_type)
    if not isinstance(provider, Instance) or len(provider.args) != 1:
        return default
    arg_types: list[Type] = [ctx.api.named_generic_type(OBJECT_FALLBACK, [])]
    arg_types.extend(default.arg_types[1:])
    return default.copy_modified(
        arg_types=arg_types, ret_type=provider.copy_modified(args=[named]), variables=[]
    )


class PortKeyPlugin(Plugin):
    """Only ``providers.Dependency``, and only its ``instance_of`` argument."""

    def get_function_signature_hook(
        self, fullname: str
    ) -> Callable[[FunctionSigContext], FunctionLike] | None:
        """Mypy calls this for class instantiation, which is what a provider call is."""
        if fullname == DEPENDENCY:
            return _port_key_signature
        return None


def plugin(version: str) -> type[Plugin]:
    """Mypy's entry point. ``version`` is mypy's own version, and this plugin does not read it."""
    return PortKeyPlugin
