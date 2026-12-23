"""Read a recorded JUnit XML file: test results, the acceptance items they name, the revision.

The parser streams the file through expat and builds no tree. A document type declaration is
refused as soon as it starts, so no entity can be declared, expanded or fetched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Literal
from xml.parsers import expat

from etat_major.evidence_records import OID_PATTERN
from etat_major.localfiles import open_directory, read_text
from etat_major.taskfile import TaskFileError

ITEM_PROPERTY = "etat-major.acceptance"
REVISION_PROPERTY = "etat-major.revision"
_PREFIX = "etat-major."
_LIMIT_MIB = 8
_MAX_DEPTH = 32
_MAX_ENTRIES = 50_000
_SUITES = ("testsuites", "testsuite")
_RESULTS = {"failure": "failed", "error": "failed", "skipped": "skipped"}
# Some producers also write the result as a testcase attribute. GoogleTest marks a disabled
# test only that way, so an attribute this table does not know never counts as a pass.
_ATTRIBUTES = {
    **dict.fromkeys(("passed", "pass", "success", "ok", "run", "completed"), "passed"),
    **dict.fromkeys(("failed", "fail", "failure", "error"), "failed"),
    **dict.fromkeys(("skipped", "skip", "notrun", "disabled", "ignored", "suppressed"), "skipped"),
}
_WORST = ("failed", "unverified", "skipped", "passed")

type Result = Literal["passed", "failed", "skipped", "unverified"]


def worst(results: list[Result]) -> Result:
    """Return the result that least supports a pass."""
    return min(results, key=_WORST.index)


@dataclass(frozen=True)
class JUnitTest:
    """A test (or a suite, when ``on_test`` is false) that names acceptance items."""

    name: str
    result: Result
    revision: str | None
    refs: tuple[str, ...]
    on_test: bool = True


@dataclass(frozen=True)
class JUnitReport:
    tests: tuple[JUnitTest, ...]
    tests_read: int
    digest: str


@dataclass(eq=False)
class _Node:
    """One open element. Only suites and tests carry a name, a result and properties."""

    tag: str
    parent: _Node | None
    name: str = ""
    results: list[Result] = field(default_factory=list)
    refs: dict[str, None] = field(default_factory=dict)
    revisions: set[str] = field(default_factory=set)


def _attribute_result(attributes: dict[str, str]) -> Result:
    values = [attributes[key].strip().lower() for key in ("status", "result") if key in attributes]
    return worst(["passed", *(_ATTRIBUTES.get(value, "unverified") for value in values)])


class _Reader:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.stack: list[_Node] = []
        self.named: list[_Node] = []
        self.tests = self.refs = 0

    def fail(self, field_name: str, message: str) -> TaskFileError:
        return TaskFileError(self.path, field_name, message)

    def doctype(self, *_args: object) -> None:
        raise self.fail("DOCTYPE", "document type declarations and entities are not allowed")

    def start(self, tag: str, attributes: dict[str, str]) -> None:
        if len(self.stack) >= _MAX_DEPTH:
            raise self.fail("depth", f"nesting exceeds {_MAX_DEPTH} levels")
        parent = self.stack[-1] if self.stack else None
        if parent is None and tag not in _SUITES:
            raise self.fail("root", "expected a testsuites or testsuite element")
        node = _Node(tag, parent)
        if tag in (*_SUITES, "testcase"):
            if parent is not None and parent.tag not in _SUITES:
                raise self.fail(tag, "expected inside a testsuite")
            self._open(node, attributes)
        elif tag == "property":
            self._property(attributes)
        elif tag in _RESULTS and parent is not None and parent.tag == "testcase":
            parent.results.append(_RESULTS[tag])
        self.stack.append(node)

    def end(self, _tag: str) -> None:
        self.stack.pop()

    def _open(self, node: _Node, attributes: dict[str, str]) -> None:
        node.name = attributes.get("name", "")
        if node.tag != "testcase":
            return
        if owner := attributes.get("classname"):
            node.name = f"{owner}.{node.name}"
        node.results.append(_attribute_result(attributes))
        self.tests += 1
        if self.tests > _MAX_ENTRIES:
            raise self.fail("testcase", f"more than {_MAX_ENTRIES} tests")

    def _property(self, attributes: dict[str, str]) -> None:
        name, value = attributes.get("name", ""), attributes.get("value", "")
        if not name.startswith(_PREFIX):
            return
        if name not in (ITEM_PROPERTY, REVISION_PROPERTY):
            raise self.fail("property", f"expected {ITEM_PROPERTY} or {REVISION_PROPERTY}")
        owner = self.stack[-2] if len(self.stack) > 1 else None
        placed = self.stack[-1].tag == "properties" if self.stack else False
        if not placed or owner is None or owner.tag not in (*_SUITES, "testcase"):
            raise self.fail(name, "expected inside the properties of a testsuite or testcase")
        if name == REVISION_PROPERTY:
            owner.revisions.add(commit_id(self.path, name, value))
            return
        self.refs += 1
        if self.refs > _MAX_ENTRIES:
            raise self.fail(name, f"more than {_MAX_ENTRIES} values")
        if not owner.refs:
            self.named.append(owner)
        owner.refs[value] = None

    def revision(self, node: _Node | None, supplied: str | None) -> str | None:
        """Return the one revision stated for a test. Two different ones are refused."""
        found = {supplied} if supplied else set()
        while node is not None:
            found |= node.revisions
            node = node.parent
        if len(found) > 1:
            raise self.fail(REVISION_PROPERTY, "two different revisions apply to one test")
        return next(iter(found), None)


def commit_id(path: Path, field_name: str, value: str) -> str:
    """Validate a full commit ID. A short one could match more than one commit."""
    if not re.fullmatch(OID_PATTERN, lowered := value.lower()):
        raise TaskFileError(path, field_name, "expected a full Git commit SHA")
    return lowered


def _read(path: Path) -> str:
    try:
        with open_directory(path.parent) as fd:
            return read_text(path, _LIMIT_MIB, dir_fd=fd)
    except (OSError, ValueError):
        message = f"expected a regular UTF-8 file up to {_LIMIT_MIB} MiB, without symlinks"
        raise TaskFileError(path, "file", message) from None


def load_junit(
    path: Path, *, revision: str | None = None, startup_digest: str | None = None
) -> JUnitReport:
    """Read one file. ``revision`` is the person's; it holds only for the startup bytes."""
    data = _read(path).encode("utf-8")
    digest = sha256(data).hexdigest()
    if startup_digest is not None and startup_digest != digest:
        revision = None
    reader = _Reader(path)
    parser = expat.ParserCreate(encoding="utf-8")
    parser.StartDoctypeDeclHandler = reader.doctype
    parser.EntityDeclHandler = reader.doctype
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    try:
        parser.Parse(data, True)
    except expat.ExpatError as exc:
        raise TaskFileError(path, "xml", f"malformed XML at line {exc.lineno}") from None
    tests = tuple(
        JUnitTest(
            node.name,
            worst(node.results) if node.results else "unverified",
            reader.revision(node, revision),
            tuple(node.refs),
            node.tag == "testcase",
        )
        for node in reader.named
    )
    return JUnitReport(tests, reader.tests, digest)
