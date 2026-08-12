# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `CLAUDE.md` — a contributor and agent entry point: the invariants that must not be broken, the test
  harness contract, the measured mutation table, the bounds that are decisions rather than gaps, and
  which changes need a human decision instead of an edit.

### Changed

- Project URLs point at the repository now that the host is settled, replacing the `OWNER`
  placeholders.

## [0.1.0] — unreleased

First cut. Not published to PyPI, and the distribution name has not been checked for availability
there.

### Added

- `dependency_injector_mypy_plugin.wiring` — a mypy plugin that types the injection sites of
  `providers.Singleton` and `providers.Factory`, **keywords included**, by reading the target's own
  `__init__` signature and synthesizing a signature for that one call. Every wiring diagnostic is
  mypy's own `arg-type` / `call-arg` message under mypy's own error code; the container is not
  modified in any way.
- A required constructor parameter that nothing wires is reported as a `call-arg` error at the
  declaration, closing statically a failure the bare library only produces at first resolution, as a
  bare `TypeError` from a Cython frame.
- A staleness guard. If the installed `dependency_injector` stops declaring a provider as accepting
  injections through `*args`/`**kwargs`, the plugin reports `STALE_ASSUMPTION` and hands the
  library's own signature back, so the library's own diagnostics still fire. An unguarded version was
  measured *suppressing* diagnostics the unmodified library produced.
- `dependency_injector_mypy_plugin.port_key` — an optional, independent plugin that makes
  `providers.Dependency(instance_of=<Protocol>)` expressible under strict mode, removing the
  `type-abstract` diagnostic without changing what the provider resolves to.
- A conformance suite that is the acceptance criterion, not a smoke test: 16 items including the
  baseline that proves the gap reproduces *without* the plugin, a negative control that proves a
  wrong `assert_type` is rejected *with* it, the four documented bail-outs, six configuration states
  with exactly one silently green, two kinds of simulated upstream drift, the ten internal mypy
  declarations read out of the installed mypy, and the plugin's own hygiene.
- `tools/matrix.sh` — the mypy matrix (1.18.1 … 2.3.0) and the Python matrix, each leg in a
  throwaway environment created outside the repository and removed afterwards.
- A copyable project-side canary template in the README, with the explicit warning that it and the
  staleness guard are one mechanism in two places rather than two independent ones.

### Known bounds

Stated here because a coverage boundary a user discovers by surprise is a bug report. All are
asserted as expected behaviour in the suite, and explained in `docs/design.md`.

- Only `Singleton` and `Factory` are hooked. Every other provider is left exactly as the library
  declares it, i.e. unchecked.
- Four call shapes bail out silently: `provides` by keyword, `provides` as a string, a provider
  subscripted at the call site, and a variadic target.
- Any zero-argument callable of the right return type is accepted, including a bare class object.
- Declare-now-wire-later is refused at the declaration — the same mechanism that catches a missing
  collaborator.
- Running under `dmypy` is untested and unclaimed.

[Unreleased]: https://github.com/JanSurft/python-dependency-injector-mypy-plugin/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/JanSurft/python-dependency-injector-mypy-plugin/releases/tag/v0.1.0
