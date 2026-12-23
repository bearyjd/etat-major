"""Show which recorded tests named each acceptance item, with their result and revision.

Everything here is derived from one supplied JUnit XML file and never stored. A passing test is
recorded evidence. It is not human acceptance and changes no task, feature or item state.
"""

from __future__ import annotations

import json
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from html import escape
from pathlib import Path
from typing import Literal

from etat_major.junit_xml import JUnitReport, JUnitTest, Result, commit_id, worst
from etat_major.planning_issues import planning_text
from etat_major.planning_markup import bullets, code, state
from etat_major.record_proposal import exported_acceptance
from etat_major.records import Feature
from etat_major.refs import RefError, parse_ref
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import safe

ACCEPTANCE_TESTS_LABEL = "Acceptance tests (JUnit XML)"
MAX_FEATURES = 100
MAX_ITEMS = 20
MAX_BYTES = 256 * 1024
# Tests per item, then unmatched names. A smaller pair is tried when over MAX_BYTES, and names
# that match nothing go first, so they never push out an item.
_LIMITS = ((20, 100), (20, 10), (3, 10), (3, 0), (0, 0))
_TEXT_LIMIT = 256

type Comparison = Literal["current", "other", "unknown"]
type ItemState = Literal[
    "passed", "failed", "skipped", "unverified", "other-revision", "unknown-revision", "unnamed"
]
type Reason = Literal[
    "malformed", "unknown-feature", "unknown-item", "repeated-item", "not-on-a-test"
]
_COMPARISONS = ("current", "unknown", "other")
_RESULTS = ("failed", "unverified", "skipped", "passed")
_KEPT_FIRST = (*_RESULTS, "unknown-revision", "other-revision", "unnamed")
_STATES = {
    "passed": "a test that names it passed at the current revision",
    "failed": "a test that names it failed at the current revision",
    "skipped": "a test that names it was skipped at the current revision",
    "unverified": "the item id is repeated in the records, or a result could not be read",
    "other-revision": "results exist only for another revision",
    "unknown-revision": "a result cannot be compared with the current revision",
    "unnamed": "no recorded test names it",
}
_REASONS = {
    "malformed": "not in the form feature:<project>/<id>#<item>",
    "unknown-feature": "no such feature in the records",
    "unknown-item": "the feature has no such acceptance item",
    "repeated-item": "the records repeat this feature or item id",
    "not-on-a-test": "named by a suite, not by a test",
}


@dataclass(frozen=True)
class RecordedTest:
    name: str
    result: Result
    revision: str | None
    comparison: Comparison


@dataclass(frozen=True)
class ItemTests:
    feature: str
    item: str
    state: ItemState
    tests: tuple[RecordedTest, ...] = ()
    omitted_tests: int = 0


@dataclass(frozen=True)
class UnmatchedName:
    ref: str
    test: str
    reason: Reason


@dataclass(frozen=True)
class AcceptanceTests:
    current_revision: str | None
    tests_read: int
    items: tuple[ItemTests, ...]
    unmatched: tuple[UnmatchedName, ...]
    other_projects: int
    complete: bool
    omitted: dict[str, int]


def _recorded(test: JUnitTest, current: str | None) -> RecordedTest:
    comparison: Comparison = "unknown"
    if test.revision and current:
        comparison = "current" if test.revision == current else "other"
    name = planning_text(test.name, limit=_TEXT_LIMIT)
    return RecordedTest(name, test.result, test.revision, comparison)


def _item_state(tests: Sequence[RecordedTest]) -> ItemState:
    """Only results at the current revision can give an item a result."""
    if not tests:
        return "unnamed"
    if results := [test.result for test in tests if test.comparison == "current"]:
        return worst(results)
    unknown = any(test.comparison == "unknown" for test in tests)
    return "unknown-revision" if unknown else "other-revision"


def _order(test: RecordedTest) -> tuple[int, int, str]:
    """Put current results first, worst first, so a cut list never hides a failure."""
    return _COMPARISONS.index(test.comparison), _RESULTS.index(test.result), test.name


class _Items:
    """The acceptance items in scope. An id is ambiguous when two items read the same."""

    def __init__(self, features: Iterable[Feature]) -> None:
        self.features: defaultdict[str, list[Feature]] = defaultdict(list)
        for feature in features:
            self.features[f"{feature.project}/{feature.id}"].append(feature)
        self.shown: Counter[tuple[str, str]] = Counter()
        self.raw: dict[tuple[str, str], str] = {}
        for key, rows in self.features.items():
            for entry in (entry for row in rows for entry in row.acceptance):
                shown = exported_acceptance(entry)[0]
                self.shown[key, shown] += 1
                self.raw[key, entry.id] = shown

    def ambiguous(self, key: str, shown: str) -> bool:
        return len(self.features[key]) > 1 or self.shown[key, shown] > 1

    def resolve(self, value: str) -> tuple[str, str] | Reason:
        head, _, item = value.partition("#")
        try:
            ref = parse_ref(head)
        except RefError:
            return "malformed"
        if ref.kind != "feature" or not item:
            return "malformed"
        key = f"{ref.project}/{ref.id}"
        if key not in self.features:
            return "unknown-feature"
        shown = self.raw.get((key, item))
        if shown is None:
            return "unknown-item"
        return "repeated-item" if self.ambiguous(key, shown) else (key, shown)


def _outside(value: str, project: str | None) -> bool:
    """Whether a well-formed name belongs to a project that this view does not show."""
    try:
        ref = parse_ref(value.partition("#")[0])
    except RefError:
        return False
    return project is not None and ref.project not in (None, project)


def match_tests(
    features: Iterable[Feature],
    report: JUnitReport,
    current: str | None,
    *,
    project: str | None = None,
    cut_to_size: bool = True,
) -> AcceptanceTests:
    """Join test names to authored items. With ``project``, other projects are only counted.

    A shown report is cut to ``MAX_BYTES``. Without ``cut_to_size`` only the counts are limited, so
    an item with a result keeps the tests that prove it.
    """
    items = _Items(row for row in features if project in (None, row.project))
    found: defaultdict[tuple[str, str], list[RecordedTest]] = defaultdict(list)
    unmatched: dict[UnmatchedName, None] = {}
    outside = 0
    for test in report.tests:
        recorded = _recorded(test, current)
        for value in test.refs:
            if _outside(value, project):
                outside += 1
                continue
            target = items.resolve(value) if test.on_test else "not-on-a-test"
            if isinstance(target, tuple):
                found[target].append(recorded)
            else:
                shown = planning_text(value, limit=_TEXT_LIMIT, prose=False)
                unmatched[UnmatchedName(shown, recorded.name, target)] = None
    facts = (current, report.tests_read, outside)
    return _bounded(items, found, tuple(unmatched), facts, cut_to_size=cut_to_size)


def _rows(
    items: _Items,
    found: dict[tuple[str, str], list[RecordedTest]],
    limit: int,
    omitted: Counter[str],
) -> Iterable[ItemTests]:
    keys = sorted(items.features)
    omitted["features"] += len(keys[MAX_FEATURES:])
    for key in keys[:MAX_FEATURES]:
        entries = [entry for row in items.features[key] for entry in row.acceptance]
        omitted["acceptance_items"] += len(entries[MAX_ITEMS:])
        for entry in entries[:MAX_ITEMS]:
            shown = exported_acceptance(entry)[0]
            if items.ambiguous(key, shown):
                yield ItemTests(key, shown, "unverified")
                continue
            tests = sorted(found.get((key, shown), ()), key=_order)
            cut = len(tests[limit:])
            omitted["tests"] += cut
            yield ItemTests(key, shown, _item_state(tests), tuple(tests[:limit]), cut)


def _fits(result: AcceptanceTests) -> bool:
    return len(json.dumps(asdict(result), indent=2)) <= MAX_BYTES


def _bounded(
    items: _Items,
    found: dict[tuple[str, str], list[RecordedTest]],
    unmatched: tuple[UnmatchedName, ...],
    facts: tuple[str | None, int, int],
    *,
    cut_to_size: bool,
) -> AcceptanceTests:
    current, tests_read, outside = facts

    def build(rows: Sequence[ItemTests], names: int, omitted: Counter[str]) -> AcceptanceTests:
        cut = dict(omitted + Counter(unmatched=len(unmatched[names:])))
        shown = unmatched[:names]
        return AcceptanceTests(current, tests_read, tuple(rows), shown, outside, not cut, cut)

    for limit, names in _LIMITS:
        omitted: Counter[str] = Counter()
        rows = tuple(_rows(items, found, limit, omitted))
        result = build(rows, names, omitted)
        if not cut_to_size or _fits(result):
            return result
    ranked = sorted(range(len(rows)), key=lambda index: _KEPT_FIRST.index(rows[index].state))

    def keep(count: int) -> AcceptanceTests:
        kept = [rows[index] for index in sorted(ranked[:count])]
        return build(kept, 0, omitted + Counter(acceptance_items=len(rows) - count))

    sizes = range(1, len(rows) + 1)
    return keep(bisect_left(sizes, True, key=lambda count: not _fits(keep(count))))


def supplied_revision(command: str, junit: Path | None, revision: str | None) -> str | None:
    """Validate the revision a person passed next to the file."""
    if revision is None:
        return None
    if junit is None:
        raise TaskFileError(Path(command), "junit-revision", "expected together with --junit")
    return commit_id(Path(command), "junit-revision", revision)


def _omissions(found: AcceptanceTests) -> str:
    counts = (f"{count} {kind.replace('_', ' ')}" for kind, count in sorted(found.omitted.items()))
    return ", ".join(counts)


def _where(test: RecordedTest) -> str:
    if test.revision is None:
        return "revision unknown"
    known = {"current": "current", "other": "not the current revision"}
    return f"at {test.revision} ({known.get(test.comparison, 'current revision unknown')})"


def tests_text(found: AcceptanceTests) -> list[str]:
    """Return the terminal lines of the progress report."""
    lines = [
        f"acceptance tests  current revision {found.current_revision or 'unknown'}",
        "  a pass is recorded test evidence, not human acceptance",
    ]
    for row in found.items:
        lines.append(f"  feature:{row.feature}#{row.item}  {row.state}")
        lines += [f"    {test.result}  {_where(test)}  {test.name}" for test in row.tests]
        if row.omitted_tests:
            lines.append(f"    {row.omitted_tests} more tests not shown")
    lines += [
        f"  not matched  {row.ref or '(empty)'}  {_REASONS[row.reason]}  {row.test}"
        for row in found.unmatched
    ]
    if found.omitted:
        lines.append(f"  not shown  {_omissions(found)}")
    return [safe(line) for line in lines]


def _item_html(row: ItemTests, texts: dict[tuple[str, str], str]) -> str:
    repeated = row.state == "unverified" and not row.tests
    text = "" if repeated else texts.get((row.feature, row.item), "")
    head = f"{code(f'feature:{row.feature}#{row.item}')} {state(row.state)}"
    tests = [
        f"{state(test.result)} {escape(_where(test))} · {code(test.name)}" for test in row.tests
    ]
    if row.omitted_tests:
        tests.append(f"{row.omitted_tests} more tests not shown")
    return head + (f"<br>{escape(text)}" if text else "") + (bullets(tests) if tests else "")


def acceptance_tests_section(
    found: AcceptanceTests | None, texts: dict[tuple[str, str], str]
) -> str:
    """Render the evidence per item, or nothing when no file was supplied."""
    if found is None:
        return ""
    current = code(found.current_revision) if found.current_revision else "unknown"
    used = {row.state for row in found.items}
    legend = [f"{state(name)} {text}" for name, text in _STATES.items() if name in used]
    parts = [
        '<section id="acceptance-tests"><h2>Acceptance test evidence</h2>'
        '<p class="meta">Read from the supplied JUnit XML file and never stored. A pass is '
        "recorded test evidence. It is not human acceptance and changes no task or feature "
        f"state.</p><p>Current revision {current}. Tests in the file: {found.tests_read}.</p>",
        bullets(legend) + bullets([_item_html(row, texts) for row in found.items])
        if found.items
        else "<p>No acceptance items to show.</p>",
    ]
    if found.unmatched:
        rows = [
            f"{code(row.ref) if row.ref else '(empty)'} · {escape(_REASONS[row.reason])} · "
            f"{code(row.test)}"
            for row in found.unmatched
        ]
        parts.append("<h3>Names that match no item</h3>" + bullets(rows))
    if found.other_projects:
        parts.append(f"<p>Names of items in other projects: {found.other_projects}.</p>")
    if found.omitted:
        parts.append(f"<p>Not shown: {escape(_omissions(found))}.</p>")
    return "".join(parts) + "</section>"
