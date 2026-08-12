# Working on this project

A mypy plugin that statically type-checks `dependency-injector`'s wiring, **keywords included** —
something the library cannot do for itself, because `dependency_injector/providers.pyi` declares
`Injection = Any` and every provider takes `*args: Injection, **kwargs: Injection`.

Read `README.md` for what it is and how a consumer uses it, and `docs/design.md` for *why it is
shaped this way* — twelve sections covering the gap, why annotations alone cannot close it, why
`Callable[[], X]` and not `Provider[X]`, the bail-outs, the staleness guard and the two-part canary.
**`docs/design.md` is the design record. Read it before changing anything in `src/`.**

This file is about working on the project: the invariants, how the test suite earns its green, and
which changes are decisions rather than edits.

---

## Orientation

```
src/dependency_injector_mypy_plugin/
  wiring.py      the plugin — types Singleton and Factory injection sites
  port_key.py    an independent optional plugin — Dependency(instance_of=<Protocol>)
  __init__.py    __version__ and nothing else, deliberately
tests/
  conftest.py    the mypy-invoking harness; its docstring states five load-bearing rules
  fixtures/      input DATA, not code meant to type-check — every fixture is deliberately wrong
  configs/       one .ini per scenario
  canary/        plugin_canary.py — the template a consumer copies into their own repo
  test_*.py      nine modules, one per conformance concern
tools/matrix.sh  the mypy and Python matrices, in throwaway venvs outside the repo
```

Two plugins, two entry points, deliberately independent — either is adoptable without the other, so
`__init__.py` imports neither. A broken `port_key` must not be able to break `wiring`.

## Commands

```bash
uv venv && uv pip install -e . && uv pip install --group dev   # first time
pytest                        # the suite (addopts = -q)
pytest --evidence-dir ./ev    # ...and write every mypy invocation + verbatim output
ruff check . && ruff format --check .
mypy                          # the plugin's own source, strict, at the 3.10 floor
tools/matrix.sh               # every declared mypy on the default Python
tools/matrix.sh --python 3.10
tools/matrix.sh --mypy 1.18.1 2.3.0
```

`pytest` accepts `--mypy-exe` and `--plugin-path` so a matrix leg can point at a throwaway
environment's mypy without installing anything into this project's own environment.

---

## Invariants — do not break these

Each one is here because it was measured, not reasoned about. `docs/design.md` has the evidence.

**1. The staleness guard is the first thing `_wiring_signature` does.**

```python
if not any(kind.is_star() for kind in default.arg_kinds):
    ctx.api.fail(STALE_ASSUMPTION, ctx.context)
    return default
```

Synthesizing a signature *replaces* the library's declaration for that call. Without the guard, an
upstream release that stops accepting injections doesn't merely go unnoticed — the plugin
**suppresses diagnostics the unmodified library produced**, and the canary stays green while it
happens. That is measured, and `test_drift_signature_the_guard_adds_and_never_masks` is what stands
between the project and it. The guard must **add** and never **replace**.

**2. A bail-out returns `ctx.default_signature`, and never a diagnostic.**

When the plugin cannot understand a call it hands back the library's own signature, so the wiring is
as unchecked as it is today. That is a *silent loss of checking* and never a false error, and the
direction matters more than the coverage: a false positive on legitimate library usage would make the
plugin unusable. Four shapes bail out (`tests/fixtures/probe_bailout.py`) and `test_every_bailout_is_silent`
pins them as documented behaviour rather than accident.

**3. Every wiring diagnostic is mypy's own, under mypy's own error code.**

`arg-type`, `call-arg`. The plugin invents exactly one message, `STALE_ASSUMPTION`, and it is about
the plugin — not about the wiring. Consumers grep and suppress by error code; inventing codes breaks
them.

**4. `Callable[[], X]`, not `Provider[X]`.**

`Provider` is invariant in its parameter, so `Provider[Port]` **refuses `Singleton[Concrete]`** — the
*correct* wiring. A zero-argument callable returning `X` is covariant and every provider satisfies
it. The correct-container fixture wires `Singleton[CatalogPriceBook]` into a parameter annotated with
the `PriceSource` Protocol precisely so a regression here goes red.

**5. `WIRED_PROVIDERS` is exactly `Singleton` and `Factory`.**

Every other provider is left exactly as the library declares it. This is the deliberate opposite of a
stub overlay's failure mode: an overlay *removes* every symbol it does not declare; this plugin leaves
them alone. `test_unhooked_providers_are_untouched` asserts byte-identical mypy output with and
without the plugin over the other seven. Widening this set is a **decision** — see below.

**6. The consumer's container is never modified.** That is the entire claim over every alternative
(stub overlay, typed facade, typed twin): no facade to import, no module to shadow, no arity in a
function name, the keyword names are the target's own. Any change requiring consumers to rewrite
wiring defeats the purpose of the project.

**7. Zero runtime artefact.** The plugin never imports `dependency-injector` — it knows two fullname
strings. `dependency-injector` is a **test** dependency. Nothing here may end up on a consumer's
runtime import path.

**8. `wiring.py` and `port_key.py` are ported verified code.** They were built and measured in an
external evaluation across eight mypy versions before this package existed. Their docstrings carry
the reasoning and are part of the deliverable — **do not strip them to "clean up"**. If something in
them looks wrong, it may well be; report it rather than silently improving it, because the
alternatives were tried and rejected for reasons the design doc records.

---

## The test harness contract

`tests/conftest.py`'s docstring states the five rules. They are not stylistic:

1. **Subprocess, never `mypy.api.run()`.** Mypy *refusing to start* is only observable as a real
   process exit status, and in-process runs share plugin module state between cases.
2. **`--no-incremental` *and* a per-run `--cache-dir`.** A cached result that contradicts the source
   is the characteristic hazard of this kind of work. Neither mechanism is relied on alone.
3. **An explicit `--config-file` every time**, so no user-level `~/.mypy.ini` decides what a result
   was measured under.
4. **Fixtures are copied into `tmp_path`**, never checked in place.
5. **Assert exact diagnostics — file, line, code, message. Never the exit status alone.** Exit 1 does
   not distinguish "caught the wiring bug" from "the fixture is broken", and that distinction is the
   whole suite.

### Adding a test

```python
result = workspace.check(["probe_thing.py"], config="wiring.ini")
assert_anchor(workspace, "probe_thing.py", 30, 'carrier="not a carrier",')
assert_errors(
    result,
    [
        Diagnostic(
            file="probe_thing.py",
            line=30,
            code="arg-type",
            message='Argument "carrier" to "Singleton" has incompatible type ...',
        ),
    ],
)
```

Note that `ruff format` formats Python blocks inside Markdown too, and `test_ruff_is_clean` runs it
over the **whole project** — so code examples in `CLAUDE.md`, `README.md` and `docs/design.md` are
formatter-checked like source. Run `ruff format .` after editing one.

- `assert_errors` compares the **whole set** — an unexpected error fails as loudly as a missing one.
- `assert_clean` requires mypy's own `Success: no issues found` **and** exit 0.
- **`assert_anchor` is required whenever you assert a literal line number.** Every expectation in
  this suite carries one, and editing a fixture above it would silently repoint it at the wrong
  construct. The anchor turns that into a loud failure naming the fixture and line.
- Notes are captured but asserted only where a test is specifically about them — mypy's explanatory
  notes are not part of its error-code contract and have moved between versions.

---

## Why the suite's green means something

A conformance suite for a type-checker plugin can pass while checking nothing. Two controls stop
that, and **if you add a positive check you owe it a control**:

- `test_baseline_reproduces_the_gap` — the same fixture, plugin **not** configured, is `Success`,
  exit 0. Without this, a passing positive test could be a fixture that was never wrong.
- `test_a_wrong_assert_type_is_rejected` — a deliberately wrong `assert_type` **must** be rejected
  with the plugin live, proving the assertion mechanism is wired up at all.

**Mutation testing is the standing practice here.** Copy the tree to a temp dir, break the plugin,
and confirm the suite goes red. These five were **measured** — every one is caught, and the table
records which test does the catching:

| mutation | caught by |
|---|---|
| `_wiring_signature` → `return ctx.default_signature` unconditionally | `test_wiring.py`, several |
| delete the staleness guard | `test_drift.py::test_drift_signature_the_guard_adds_and_never_masks` |
| drop `Factory` from `WIRED_PROVIDERS` | `test_wiring.py::test_factory_is_hooked_too` |
| add `Resource` to `WIRED_PROVIDERS` | `test_wiring.py::test_unhooked_providers_are_untouched` |
| `_supplier_of` returns the supplied type directly | `test_assertions.py::test_no_any_leak` |

The last row is worth reading twice. Collapsing `Callable[[], X]` to a bare `X` is caught by the
**`Any`-leak tripwire**, not by the covariance assertion you would expect — the resolution degrades
before it disagrees. That is why `test_no_any_leak` is not optional decoration.

A mutation that survives is a gap in the suite, and worth more than a new feature.

---

## Bounds that are decisions, not bugs

Four things the plugin deliberately does not do. Each is asserted **as expected behaviour with an
explanatory message**, so a contributor "fixing" one is told they are changing a decision. Do not
quietly close them, and keep them stated in `README.md` — a coverage boundary a user discovers by
surprise is a bug report.

- **Providers other than `Singleton`/`Factory` are unchecked** (invariant 5).
- **The four bail-out shapes** — `provides` by keyword, `provides` as a string, a subscripted
  provider, a variadic target.
- **The imprecision:** any zero-argument callable of the right return type is accepted, including a
  bare class object or a lambda. Not plugin-specific — a `Supplies`-protocol facade is exactly as
  wide — but a real bound.
- **Declare-now-wire-later is refused.** `providers.Singleton(Target)` completed later via
  `add_kwargs`, an override or a `DependenciesContainer` is a `call-arg` error at the declaration.
  This is the **same mechanism** that catches a missing collaborator statically — you cannot have one
  without the other. It is a trade, and both halves are tested side by side.

## The canary is two-parted, and the parts are not substitutes

A mypy plugin can only *add* diagnostics. Absent, it prints `Success` — byte-identical to a run where
everything was checked. Of six configuration states, exactly **one** is silently green: the
`plugins =` line simply not being there. The other four fail loudly because mypy refuses to start.

- **Plugin-side (this repo):** proves *what* is checked — covered shapes, bail-out boundary, drift
  guard, failure modes, mypy matrix. It can say **nothing** about whether a given repository has the
  plugin enabled, because every one of its runs configures the plugin itself.
- **Project-side (the consumer's repo):** `tests/canary/plugin_canary.py` is the template. One
  deliberate mistake, one `type: ignore`. Plugin live → the error fires, the ignore is used, mypy is
  clean. Plugin absent → the ignore is unused and `warn_unused_ignores` (part of `strict`) reports it,
  **in the same invocation as the real check**. It proves the plugin applies *here*, and says nothing
  about breadth.

And they are **one mechanism in two places, not belt-and-braces**: the canary catches an upstream
*signature* change only at second hand, via the guard making the plugin bail out so the deliberate
error stops firing. Delete the guard and the canary stays green while the library moves underneath
it. Do not let `README.md` oversell this.

---

## Stop and ask — these are decisions, not tasks

Surface them; do not decide them.

- **Widening `WIRED_PROVIDERS`** past `Singleton`/`Factory` — to `Resource`, `Selector`, `List`,
  `Dict`, delegates. A real coverage/complexity trade with its own bail-out analysis. This is also
  the trigger at which this project's decisions should move from `docs/design.md` prose into a proper
  decision log; it is no longer a project with one decision.
- **Lowering the `mypy>=1.18` floor.** 1.17.1 measures green, and the floor is *deliberately*
  conservative: 1.18 is where the internal API this rests on stops moving. Lowering it is a support
  commitment.
- **The package name.** PyPI availability has never been checked. Renaming is mechanical — three
  config strings, two docstring references, one README section — but it is not yours to choose.
- **Publishing, the remote, the upstream PR.** `pyproject.toml` and `CHANGELOG.md` carry literal
  `OWNER` placeholders because the host is undecided. There is no publish job in CI on purpose.
- **Anything that changes what the canary means.** The canary is the only thing between a consumer
  and a false green.

## Conventions

- **Docstrings carry reasoning, not description.** That is why `docs/design.md` and the module
  docstrings are long. Preserve that register in anything you add.
- **No host-project identifiers.** The fixtures are a deliberately self-contained miniature
  (`tests/fixtures/shapes.py`) — a `PriceSource` Protocol, a `CatalogPriceBook`, a shipping
  container. They stand in for real shapes from a private evaluation, and none of that project's
  names, paths or vocabulary appears anywhere here. Keep it that way.
- **`CHANGELOG.md` follows Keep a Changelog.** Update it in the same change, not afterwards.
- Commit messages end with:
  ```
  Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
  ```

## Never

- **Never `git push`, add a remote, or publish.** Local commits are fine; distribution is a human
  decision.
- **Never commit a red tree.** Run `pytest`, `ruff check`, `ruff format --check` and `mypy` first.
- **Never install a matrix mypy into this project's own environment.** `tools/matrix.sh` uses
  throwaway venvs outside the repository, removed on every exit path. That separation is what makes a
  matrix leg a measurement.
- **Never assert on an exit status alone**, and never reach for `mypy.api.run()`.
- **Never relax a config to make a test pass.** `tests/configs/wiring.ini` is `base.ini` verbatim plus
  exactly one `plugins =` line, and `test_the_only_difference_between_checked_and_unchecked_is_one_line`
  enforces that — so "not configured" can never silently also mean "strictness changed".
