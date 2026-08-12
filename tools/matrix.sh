#!/usr/bin/env bash
# The mypy matrix (§6.12) and the Python matrix (§8), run locally without installing anything
# into this project's own environment.
#
#   tools/matrix.sh                          every declared mypy, on the default Python
#   tools/matrix.sh --python 3.10            every declared mypy, on Python 3.10
#   tools/matrix.sh --mypy 1.18.1 2.3.0      only these mypys
#
# One throwaway virtual environment per leg, created OUTSIDE this repository under a temp dir that
# is removed on every exit path including failures. Each leg gets exactly one mypy and the pinned
# `dependency-injector`; the plugin is reached through PYTHONPATH rather than installed, so a leg
# can never drag its own mypy in as a dependency and quietly re-pin the version under test.
#
# pytest itself always runs from this project's own environment. That separation is the point: the
# plugin runs inside *mypy's* interpreter, and that is the interpreter a leg varies.
set -euo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_VERSION="3.13"
DEPENDENCY_INJECTOR="dependency-injector==4.49.1"
MYPY_VERSIONS=(1.18.1 1.18.2 1.19.1 1.20.2 2.0.0 2.1.0 2.2.0 2.3.0)

while [[ $# -gt 0 ]]; do
  case "$1" in
    --python) PYTHON_VERSION="$2"; shift 2 ;;
    --mypy) shift; MYPY_VERSIONS=("$@"); break ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ ! -x "$PROJECT/.venv/bin/pytest" ]]; then
  echo "no pytest in $PROJECT/.venv — create the development environment first:" >&2
  echo "  uv venv && uv pip install -e . && uv pip install --group dev" >&2
  exit 2
fi

WORK="$(mktemp -d -t di-mypy-matrix-XXXXXXXX)"
cleanup() { rm -rf "$WORK"; }
trap cleanup EXIT INT TERM

FAILED=()
for version in "${MYPY_VERSIONS[@]}"; do
  echo "================ mypy $version on Python $PYTHON_VERSION"
  venv="$WORK/venv-$version"
  uv venv --quiet --python "$PYTHON_VERSION" "$venv"
  uv pip install --quiet --python "$venv/bin/python" "mypy==$version" "$DEPENDENCY_INJECTOR"
  if "$PROJECT/.venv/bin/pytest" -q \
      --rootdir "$PROJECT" -c "$PROJECT/pyproject.toml" \
      --mypy-exe "$venv/bin/mypy" \
      --plugin-path "$PROJECT/src" \
      "$PROJECT/tests"; then
    echo "  PASS mypy $version"
  else
    echo "  FAIL mypy $version"
    FAILED+=("$version")
  fi
  rm -rf "$venv"
done

echo
if [[ ${#FAILED[@]} -gt 0 ]]; then
  echo "FAILED legs: ${FAILED[*]}"
  exit 1
fi
echo "every leg passed: ${MYPY_VERSIONS[*]} on Python $PYTHON_VERSION"
