"""Compare a milestone as approved with the records now and the recorded evidence.

`delivered` needs recorded evidence and `deferred` needs a postponed Decision. Everything else
is `unverified`. Wording and delivery are separate: evidence names an item by its ID, so it does
not say which wording was tested or accepted. Nothing here is stored.
"""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import zip_longest
from typing import Literal

from etat_major.acceptance_tests import AcceptanceTests, ItemTests
from etat_major.closeout_commits import _record_id
from etat_major.closeout_history import UNREADABLE, Approval, History
from etat_major.evidence import FeatureProgress, ProgressReport, TaskProgress
from etat_major.milestone_proposal import milestone_revision
from etat_major.planning import Checkpoint, Milestone
from etat_major.planning_issues import planning_text
from etat_major.planning_roadmap import _checkpoint_row, _safe_ref
from etat_major.record_proposal import exported_acceptance, record_revision
from etat_major.records import Feature
from etat_major.refs import Ref
from etat_major.taskfile import Task
from etat_major.workspace import Workspace, linked_decisions

MAX_RECORDS = 100  # features, and tasks
MAX_ITEMS = 20  # acceptance items per record, and evidence per line
TEXT_LIMIT = 1000

type Wording = Literal["unchanged", "changed", "added", "removed", "no-approved-version"]
type Delivery = Literal["delivered", "deferred", "unverified"]
type Scope = Literal["planned", "added", "dropped", "left", "unknown"]
type Claim = tuple[Delivery, tuple[str, ...]]
_OPEN: Claim = ("unverified", ())
UNREADABLE_NOW = "workspace errors may hide this record now, so nothing is compared"


@dataclass(frozen=True)
class Line:
    """One authored field: the approved text beside the text now."""

    name: str
    wording: Wording
    approved: str | None
    now: str | None
    delivery: Delivery | None = None  # None where the field is not something to deliver
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class RecordCloseout:
    ref: str
    scope: Scope
    approval: Approval | None
    reason: str | None  # why nothing is compared
    state: str | None  # the derived state Planning shows
    delivery: Delivery | None
    evidence: tuple[str, ...]
    revision: str | None  # None when the record no longer exists or cannot be read
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class Closeout:
    milestone: str
    history_revision: str | None
    evidence_revision: str | None
    records: tuple[RecordCloseout, ...]
    # Without a row: unreadable in the approved commit, so they may have been in the milestone.
    unreadable_approved: tuple[str, ...] = ()
    omitted: dict[str, int] = field(default_factory=dict)


def _shown(value: str | None) -> str | None:
    return None if value is None else planning_text(value, limit=TEXT_LIMIT, match_escaped=True)


def _line(
    name: str, approved: str | None, now: str | None, *, known: bool, claim: Claim | None = None
) -> Line:
    """Compare the full text, then shorten and clean it for display."""
    wording: Wording = "changed"
    if not known:
        wording = "no-approved-version"
    elif approved == now:
        wording = "unchanged"
    elif approved is None:
        wording = "added"
    elif now is None:
        wording = "removed"
    delivery, evidence = claim or (None, ())
    return Line(name, wording, _shown(approved), _shown(now), delivery, evidence)


def _fields(old: object, new: object, names: Sequence[str], *, known: bool) -> list[Line]:
    """Compare simple fields. One that is empty on both sides is left out."""

    def text(record: object, name: str) -> str | None:
        value = getattr(record, name, None)
        return str(value) if value else None

    rows = ((name, text(old, name), text(new, name)) for name in names)
    return [_line(name, a, b, known=known) for name, a, b in rows if a or b]


def _items(record: Feature | None) -> dict[str, str]:
    """Return acceptance text by shown ID. A repeated ID gets a number, so none is lost."""
    seen: Counter[str] = Counter()
    rows = {}
    for entry in record.acceptance if record else ():
        shown = exported_acceptance(entry)[0]
        seen[shown] += 1
        rows[shown if seen[shown] == 1 else f"{shown} ({seen[shown]})"] = entry.text
    return rows


def _refs(*rungs: Iterable[str] | str) -> tuple[str, ...]:
    found = dict.fromkeys(ref for rung in rungs if not isinstance(rung, str) for ref in rung)
    return tuple(map(_safe_ref, found))[:MAX_ITEMS]


class _Comparison:
    def __init__(
        self, ws: Workspace, project: str, id_: str, progress: ProgressReport, history: History
    ) -> None:
        self.ws, self.project, self.id, self.history = ws, project, id_, history
        self.ref = Ref("milestone", id_, project=project)
        self.tasks = {row.key: row for row in progress.tasks}
        self.features = {row.key: row for row in progress.features}
        self.tests = _tests(progress.acceptance_tests)
        self.omitted: Counter[str] = Counter()
        rows = [row for row in ws.features if row.project == project]
        self.current_features = {row.id for row in rows if self.ref in row.milestones}
        tasks = [row for row in ws.tasks if row.project == project]
        self.current_tasks = {row.id for row in tasks if row.milestone == id_}

    def _limit[T](self, rows: Sequence[T], cap: int, kind: str) -> Sequence[T]:
        self.omitted[kind] += len(rows[cap:])
        return rows[:cap]

    def _unreadable_now(self, folder: str, id_: str) -> bool:
        """Say whether a record that did not load may still be there. A deleted one is not."""
        if self.ws.omitted_issues:
            return True
        for issue in self.ws.issues:
            top, _, rest = issue.path.partition("/")
            project, _, name = rest.partition("/")
            if top == folder and project in ("", self.project):
                if not name or _record_id(name) == id_:
                    return True
        return False

    def _scope(self, *, planned: bool, current: bool, unread: bool) -> Scope:
        """`unread` means that one of the two versions is there but cannot be read."""
        if unread or self.history.plan is None:
            return "unknown"
        if planned:
            return "planned" if current else "dropped"
        return "added" if current else "left"

    def milestone(self, now: Milestone) -> RecordCloseout:
        plan = self.history.plan
        old, known = (plan.milestone if plan else None), plan is not None
        names = ("title", "outcome", "horizon", "target_date", "body")
        lines = _fields(old, now, names, known=known)
        before = {step.id: step for step in old.checkpoints} if old else {}
        after = {step.id: step for step in now.checkpoints}
        for id_ in dict.fromkeys((*before, *after)):
            a, b = before.get(id_), after.get(id_)
            texts = (f"{step.title} (proof: {step.proof})" if step else None for step in (a, b))
            claim = self._checkpoint(b) if b else _OPEN
            lines.append(_line(f"checkpoint {id_}", *texts, known=known, claim=claim))
        return RecordCloseout(
            str(self.ref),
            "planned" if plan else "unknown",
            plan.approval if plan else None,
            None if plan else self.history.reason,
            None,
            None,
            (),
            milestone_revision(now),
            tuple(lines),
        )

    def _checkpoint(self, step: Checkpoint) -> Claim:
        """Use the state Planning derives from the tasks that name the checkpoint."""
        linked = [
            self.tasks[key]
            for task in self.ws.tasks
            if (task.project, task.milestone, task.checkpoint) == (self.project, self.id, step.id)
            and (key := f"{task.project}/{task.id}") in self.tasks
        ]
        row = _checkpoint_row(step, linked, self.omitted)
        return ("delivered", row.proofs) if row.state == "proven" else _OPEN

    def _feature_ids(self) -> list[str]:
        planned = self.history.plan.features if self.history.plan else {}
        return sorted(planned.keys() | self.current_features | self.history.members)

    def feature_rows(self) -> list[RecordCloseout]:
        now = {row.id: row for row in self.ws.features if row.project == self.project}
        planned = self.history.plan.features if self.history.plan else {}
        current = self.current_features
        return [
            self._feature(id_, now.get(id_), planned=id_ in planned, current=id_ in current)
            for id_ in self._limit(self._feature_ids(), MAX_RECORDS, "features")
        ]

    def _feature(
        self, id_: str, now: Feature | None, *, planned: bool, current: bool
    ) -> RecordCloseout:
        approved = self.history.features.get(id_)
        old, approval = (approved.record, approved.approval) if approved else (None, None)
        known = approval is not None
        key = f"{self.project}/{id_}"
        plan = self.history.plan
        lost = now is None and self._unreadable_now("features", id_)
        unread = lost or (plan is not None and id_ in plan.unread_features)
        progress = self.features.get(key)
        claim = self._feature_claim(now, progress)
        lines = _fields(old, now, ("title", "problem", "outcome"), known=known)
        before, after = _items(old), _items(now)
        names = list(dict.fromkeys((*before, *after)))
        for name in self._limit(names, MAX_ITEMS, "acceptance_items"):
            item = self._item(key, name, claim) if name in after else _OPEN
            texts = (before.get(name), after.get(name))
            lines.append(_line(f"acceptance {name}", *texts, known=known, claim=item))
        reason = None if known else self.history.reasons.get(id_, self.history.reason)
        return RecordCloseout(
            f"feature:{key}",
            self._scope(planned=planned, current=current, unread=unread),
            approval,
            UNREADABLE_NOW if lost else reason,
            progress.state if progress else None,
            *claim,
            record_revision(now) if now else None,
            () if lost else tuple(lines),
        )

    def _feature_claim(self, now: Feature | None, progress: FeatureProgress | None) -> Claim:
        if now is None or progress is None:
            return _OPEN
        if progress.state == "postponed":
            rows = (d for d in linked_decisions(self.ws, now) if d.status == "postponed")
            return "deferred", tuple(sorted(f"decision:{row.id}" for row in rows))[:MAX_ITEMS]
        tasks = [self.tasks[key].evidence for key in progress.tasks if key in self.tasks]
        rungs = [rung for row in tasks for rung in (row.accepted, row.shipped, row.merged)]
        refs = _refs(progress.acceptance, *rungs)
        delivered = progress.state in ("verified", "released") and bool(refs)
        return ("delivered" if delivered else "unverified"), refs

    def _item(self, key: str, name: str, feature: Claim) -> Claim:
        """A person's acceptance covers the feature, so an item needs a test that names it."""
        row = self.tests.get((key, name))
        if row and row.state == "passed":
            passed = (t for t in row.tests if (t.comparison, t.result) == ("current", "passed"))
            return "delivered", tuple(f"test:{t.name}" for t in passed)
        return feature if feature[0] == "deferred" else _OPEN

    def _task_ids(self) -> list[str]:
        planned = self.history.plan.tasks if self.history.plan else {}
        return sorted(planned.keys() | self.current_tasks)

    def task_rows(self) -> list[RecordCloseout]:
        now = {row.id: row for row in self.ws.tasks if row.project == self.project}
        planned = self.history.plan.tasks if self.history.plan else {}
        current = self.current_tasks
        ids = self._limit(self._task_ids(), MAX_RECORDS, "tasks")
        return [self._task(id_, planned.get(id_), now.get(id_), id_ in current) for id_ in ids]

    def _task(self, id_: str, old: Task | None, now: Task | None, current: bool) -> RecordCloseout:
        plan, known = self.history.plan, old is not None
        key = f"{self.project}/{id_}"
        lines = _fields(old, now, ("title", "body"), known=known)
        pairs = _paired(old.acceptance if old else (), now.acceptance if now else ())
        for index, (a, b) in enumerate(self._limit(pairs, MAX_ITEMS, "acceptance_items"), start=1):
            lines.append(_line(f"acceptance {index}", a, b, known=known))
        progress = self.tasks.get(key) if now else None
        lost = now is None and self._unreadable_now("tasks", id_)
        unread = plan is not None and id_ in plan.unread_tasks
        reason = self.history.reason if plan is None else "it was not in the approved plan"
        reason = UNREADABLE if unread else reason
        return RecordCloseout(
            f"task:{key}",
            self._scope(planned=known, current=current, unread=lost or unread),
            plan.approval if plan and known else None,
            UNREADABLE_NOW if lost else None if known else reason,
            progress.state if progress else None,
            *_task_claim(progress),
            record_revision(now) if now else None,
            () if lost else tuple(lines),
        )

    def unreadable_approved(self) -> tuple[str, ...]:
        """Name the unreadable records of the approved commit that have no row of their own."""
        plan = self.history.plan
        if plan is None:
            return ()
        features = sorted(plan.unread_features.difference(self._feature_ids()))
        tasks = sorted(plan.unread_tasks.difference(self._task_ids()))
        rows = [*(("feature", id_) for id_ in features), *(("task", id_) for id_ in tasks)]
        kept = self._limit(rows, MAX_RECORDS, "unreadable_approved_records")
        # An ID comes from a file name here, and no record vouches for it.
        return tuple(
            f"{kind}:{self.project}/{planning_text(id_, limit=TEXT_LIMIT)}" for kind, id_ in kept
        )


def _task_claim(progress: TaskProgress | None) -> Claim:
    """Only recorded human acceptance delivers a task. Merged work is listed as evidence."""
    if progress is None:
        return _OPEN
    row = progress.evidence
    refs = _refs(row.accepted, row.shipped, row.merged, row.tested)
    return ("unverified" if row.accepted == "unverified" else "delivered"), refs


def _tests(found: AcceptanceTests | None) -> dict[tuple[str, str], ItemTests]:
    return {(row.feature, row.item): row for row in found.items} if found else {}


def _paired(old: Sequence[str], new: Sequence[str]) -> list[tuple[str | None, str | None]]:
    """Line up two checklists without IDs, so an inserted item does not shift the rest.

    Repeats are numbered, so an item has at most one partner and long lists stay cheap.
    """
    places = {key: place for place, key in enumerate(_numbered(new))}
    same = [(at, places[key]) for at, key in enumerate(_numbered(old)) if key in places]
    rows: list[tuple[str | None, str | None]] = []
    left = right = 0
    for at, place in _in_order(same):
        rows += zip_longest(old[left:at], new[right:place])
        rows.append((old[at], new[place]))
        left, right = at + 1, place + 1
    return [*rows, *zip_longest(old[left:], new[right:])]


def _numbered(items: Sequence[str]) -> Iterator[tuple[str, int]]:
    seen: Counter[str] = Counter()
    for item in items:
        seen[item] += 1
        yield item, seen[item]


def _in_order(pairs: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """Return the longest run of pairs whose second place rises too, in O(n log n)."""
    ends: list[int] = []  # the lowest last place of a run of each length
    last: list[int] = []  # the index of the pair that ends that run
    before: list[int | None] = []
    for index, (_, place) in enumerate(pairs):
        length = bisect_left(ends, place)
        before.append(last[length - 1] if length else None)
        ends[length : length + 1] = [place]
        last[length : length + 1] = [index]
    found = []
    step = last[-1] if last else None
    while step is not None:
        found.append(pairs[step])
        step = before[step]
    return found[::-1]


def compare(
    ws: Workspace,
    project: str,
    milestone: Milestone,
    progress: ProgressReport,
    history: History,
    evidence_revision: str | None = None,
) -> Closeout:
    """Build the comparison. `evidence_revision` is the HEAD the evidence was read at."""
    work = _Comparison(ws, project, milestone.id, progress, history)
    records = (work.milestone(milestone), *work.feature_rows(), *work.task_rows())
    unreadable = work.unreadable_approved()
    return Closeout(
        str(work.ref),
        history.tip,
        evidence_revision,
        records,
        unreadable,
        {kind: count for kind, count in sorted(work.omitted.items()) if count},
    )
