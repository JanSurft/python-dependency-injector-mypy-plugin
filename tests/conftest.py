"""The mypy-invoking harness. Five rules, and every one of them is load-bearing.

1. **Subprocess, never `mypy.api.run()`.** Mypy refusing to *start* — a configured plugin that is
   missing, unimportable, raising or entry-pointless — is only observable as an exit status from a
   real process, and in-process runs share plugin module state between cases.
2. **`--no-incremental` and a per-run `--cache-dir` under `tmp_path`.** Mypy's incremental cache
   keys on a snapshot of the loaded plugin modules, so a stale cache is unlikely — and a cached
   result that contradicts the source is the exact hazard this kind of work gets bitten by, so
   neither mechanism is relied on alone.
3. **An explicit `--config-file` every time.** Otherwise a user-level `~/.mypy.ini`, or a
   `pyproject.toml` found by upward search, silently decides what strictness a result was measured
   under.
4. **Fixtures are copied into `tmp_path`**, never checked in place. A checked-in fixture tree must
   not accumulate a `__pycache__`, and two cases must not be able to see each other's cache.
5. **Assertions are on exact diagnostics** — file, line, error code, message — never on the exit
   status alone. Exit 1 does not distinguish "caught the wiring bug" from "the fixture is broken",
   and that distinction is the whole suite.

`notes` are captured but asserted separately from `errors`, because mypy's explanatory notes are
not part of its error-code contract and have moved between versions; the *errors* are compared
exactly, as a whole set, so an unexpected error fails just as loudly as a missing one.
"""

from __future__ import annotations

import dataclasses
import itertools
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

TESTS = Path(__file__).parent
FIXTURES = TESTS / "fixtures"
CONFIGS = TESTS / "configs"
CANARY = TESTS / "canary"
PROJECT = TESTS.parent
SRC = PROJECT / "src"

DIAGNOSTIC = re.compile(
    r"^(?P<file>[^\s:][^:]*):(?P<line>\d+): (?P<severity>error|warning|note): (?P<rest>.*)$"
)
CODE = re.compile(r"^(?P<message>.*?)  \[(?P<code>[a-z][a-z0-9-]*)\]$")


def pytest_addoption(parser: pytest.Parser) -> None:
    """Where mypy comes from, where the plugin comes from, and where evidence goes."""
    group = parser.getgroup("dependency-injector-mypy-plugin")
    group.addoption(
        "--mypy-exe",
        default=None,
        help=(
            "The mypy executable to invoke. Defaults to the one beside the interpreter running "
            "pytest. A matrix leg points this at a throwaway environment's mypy."
        ),
    )
    group.addoption(
        "--plugin-path",
        default=None,
        help=(
            "Prepended to PYTHONPATH for every mypy invocation, so a matrix leg can load the "
            "plugin without installing it. Unset means the plugin is imported from wherever the "
            "mypy environment already has it installed."
        ),
    )
    group.addoption(
        "--evidence-dir",
        default=None,
        help="Write every mypy invocation and its verbatim output under this directory.",
    )


@dataclasses.dataclass(frozen=True)
class Diagnostic:
    """One mypy diagnostic, in the four parts an assertion should be about."""

    file: str
    line: int
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.message}  [{self.code}]"


@dataclasses.dataclass(frozen=True)
class Note:
    """One mypy note. Captured, and asserted only where a test is specifically about it."""

    file: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: note: {self.message}"


@dataclasses.dataclass(frozen=True)
class MypyResult:
    """One mypy invocation: what was run, what it printed, and what that means."""

    command: str
    exit_status: int
    stdout: str
    errors: tuple[Diagnostic, ...]
    notes: tuple[Note, ...]

    @property
    def is_success(self) -> bool:
        """Mypy's own words for "nothing to report", not merely exit 0."""
        return self.exit_status == 0 and "Success: no issues found" in self.stdout

    def verbatim(self) -> str:
        """The block a report can quote."""
        return f"$ {self.command}\n{self.stdout}exit status: {self.exit_status}\n"


def _parse(stdout: str) -> tuple[tuple[Diagnostic, ...], tuple[Note, ...]]:
    """Mypy's output as diagnostics, with the error code kept separate from the message."""
    errors: list[Diagnostic] = []
    notes: list[Note] = []
    for raw in stdout.splitlines():
        matched = DIAGNOSTIC.match(raw)
        if matched is None:
            continue
        rest = matched.group("rest")
        line = int(matched.group("line"))
        name = matched.group("file")
        if matched.group("severity") == "note":
            notes.append(Note(file=name, line=line, message=rest))
            continue
        coded = CODE.match(rest)
        message, code = (coded.group("message"), coded.group("code")) if coded else (rest, "")
        errors.append(Diagnostic(file=name, line=line, code=code, message=message))
    return tuple(errors), tuple(notes)


class Workspace:
    """A `tmp_path` containing copies of every fixture, config and the canary."""

    def __init__(
        self,
        root: Path,
        mypy_exe: Path,
        plugin_path: str | None,
        evidence: Path | None,
        node_id: str,
    ) -> None:
        self.root = root
        self.mypy_exe = mypy_exe
        self.plugin_path = plugin_path
        self.evidence = evidence
        self.node_id = node_id
        self._runs = itertools.count()
        for source in (*FIXTURES.glob("*.py"), *CONFIGS.glob("*.ini"), *CANARY.glob("*.py")):
            shutil.copy2(source, root / source.name)

    def write(self, name: str, body: str) -> Path:
        """A file this case needs that is not a checked-in fixture — a config variant, say."""
        path = self.root / name
        path.write_text(body, encoding="utf-8")
        return path

    def read(self, name: str) -> str:
        """The copied fixture's own text, for an anchor assertion."""
        return (self.root / name).read_text(encoding="utf-8")

    def check(
        self,
        files: Sequence[str],
        *,
        config: str = "wiring.ini",
        flags: Sequence[str] = (),
        mypy_path: Sequence[Path] = (),
        env: Mapping[str, str] | None = None,
    ) -> MypyResult:
        """One mypy subprocess over the copies, with its own cache and an explicit config."""
        cache = self.root / ".caches" / f"run-{next(self._runs)}"
        argv = [
            str(self.mypy_exe),
            "--config-file",
            config,
            "--no-incremental",
            "--cache-dir",
            str(cache),
            *flags,
            *files,
        ]
        environment = dict(os.environ)
        environment.pop("MYPYPATH", None)
        environment.pop("MYPY_CACHE_DIR", None)
        if mypy_path:
            environment["MYPYPATH"] = os.pathsep.join(str(entry) for entry in mypy_path)
        if self.plugin_path:
            existing = environment.get("PYTHONPATH")
            environment["PYTHONPATH"] = (
                self.plugin_path if not existing else f"{self.plugin_path}{os.pathsep}{existing}"
            )
        if env:
            environment.update(env)
        completed = subprocess.run(
            argv,
            cwd=self.root,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        stdout = completed.stdout + completed.stderr
        errors, notes = _parse(stdout)
        command = "mypy " + " ".join(argv[1:])
        result = MypyResult(
            command=command,
            exit_status=completed.returncode,
            stdout=stdout,
            errors=errors,
            notes=notes,
        )
        self._record(result)
        if "INTERNAL ERROR" in stdout:
            raise AssertionError(
                "mypy crashed. No expected outcome in this suite is a crash, on any version.\n"
                + result.verbatim()
            )
        return result

    def _record(self, result: MypyResult) -> None:
        """Append this invocation to the evidence file, if one was asked for."""
        if self.evidence is None:
            return
        self.evidence.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", self.node_id)
        with (self.evidence / f"{safe}.txt").open("a", encoding="utf-8") as handle:
            handle.write(result.verbatim() + "\n")


@pytest.fixture(scope="session")
def mypy_exe(pytestconfig: pytest.Config) -> Path:
    """The mypy under test, resolved once and reported in the failure message if missing."""
    chosen = pytestconfig.getoption("--mypy-exe")
    if chosen:
        path = Path(str(chosen))
    else:
        path = Path(sys.executable).parent / "mypy"
    if not path.exists():
        pytest.fail(f"no mypy executable at {path}; pass --mypy-exe")
    return path


@pytest.fixture(scope="session")
def mypy_version(mypy_exe: Path) -> str:
    """The version string of the mypy actually being used, for skips and for the record."""
    completed = subprocess.run(
        [str(mypy_exe), "--version"], capture_output=True, text=True, check=True
    )
    return completed.stdout.split()[1]


@pytest.fixture
def workspace(
    tmp_path: Path,
    mypy_exe: Path,
    pytestconfig: pytest.Config,
    request: pytest.FixtureRequest,
) -> Workspace:
    """A throwaway copy of the fixture tree, one per test."""
    evidence = pytestconfig.getoption("--evidence-dir")
    plugin_path = pytestconfig.getoption("--plugin-path")
    return Workspace(
        root=tmp_path,
        mypy_exe=mypy_exe,
        plugin_path=str(plugin_path) if plugin_path else None,
        evidence=Path(str(evidence)) if evidence else None,
        node_id=request.node.nodeid,
    )


def assert_errors(result: MypyResult, expected: Sequence[Diagnostic]) -> None:
    """The result's errors are EXACTLY these — same files, lines, codes and messages."""
    actual = sorted(
        result.errors, key=lambda diagnostic: (diagnostic.file, diagnostic.line, str(diagnostic))
    )
    wanted = sorted(
        expected, key=lambda diagnostic: (diagnostic.file, diagnostic.line, str(diagnostic))
    )
    if actual != wanted:
        missing = [str(item) for item in wanted if item not in actual]
        unexpected = [str(item) for item in actual if item not in wanted]
        raise AssertionError(
            "mypy's diagnostics are not the expected set.\n"
            f"$ {result.command}\n"
            f"--- verbatim output\n{result.stdout}"
            f"exit status: {result.exit_status}\n"
            f"--- missing ({len(missing)})\n"
            + "".join(f"  {item}\n" for item in missing)
            + f"--- unexpected ({len(unexpected)})\n"
            + "".join(f"  {item}\n" for item in unexpected)
        )


def assert_clean(result: MypyResult) -> None:
    """Mypy found nothing, said so in its own words, and exited 0."""
    if not result.is_success or result.errors:
        raise AssertionError(
            "expected `Success: no issues found`, exit 0.\n"
            f"$ {result.command}\n"
            f"--- verbatim output\n{result.stdout}"
            f"exit status: {result.exit_status}\n"
        )


def assert_anchor(workspace: Workspace, fixture: str, line: int, text: str) -> None:
    """The asserted line number really is the construct the test is about.

    Every expected diagnostic in this suite carries a literal line number, which is exact and which
    would silently point at the wrong construct if a fixture were edited above it. This turns that
    into a loud failure that names the fixture and the line.
    """
    lines = workspace.read(fixture).splitlines()
    if not 1 <= line <= len(lines):
        raise AssertionError(f"{fixture} has no line {line}")
    if lines[line - 1].strip() != text.strip():
        raise AssertionError(
            f"{fixture}:{line} is not the construct this test asserts about.\n"
            f"  expected: {text.strip()!r}\n"
            f"  actual:   {lines[line - 1].strip()!r}"
        )
