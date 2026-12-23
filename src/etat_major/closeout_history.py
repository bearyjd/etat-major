"""Find the wording of a milestone, its features and its tasks as a person approved it.

Only a Decision records an approval, and a Decision names features. So a feature's approved
version is the one in the newest commit that recorded the approval of a Decision linked to it in
that same commit. A milestone has no approval of its own. Its approved version, and that of its
tasks, is taken from the earliest such commit in which an approved feature was in it.

Newest and earliest mean that the commit contains, or is contained in, all the others. Approvals
on parallel branches have no such order, so then nothing is compared.

The approvals come from every Decision and feature file in the history of HEAD, not from the
files and links of today. So a later approval, a deleted feature or a removed link never moves
the milestone to a later version. What cannot be read is a stated reason, not a guess.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from etat_major.closeout_commits import Commits, Event, Unreadable
from etat_major.closeout_git import NO_HISTORY, GitReader, NoHistory
from etat_major.evidence_git import GIT_ERRORS
from etat_major.planning import Milestone
from etat_major.record_state import _repository
from etat_major.records import Feature
from etat_major.refs import Ref
from etat_major.renames import _open_repository
from etat_major.taskfile import Task
from etat_major.workspace import Workspace, linked_decisions

UNREADABLE = "an earlier version of a record could not be read, so its approval is not known"
PARALLEL = "approvals were recorded on parallel branches, so their order is not known"
NO_APPROVAL = (
    "no commit records the approval of a Decision while the Decision was linked to this feature "
    "and the feature file existed"
)
NO_PLAN = (
    "no commit records the approval of a feature while that feature was in this milestone "
    "and the milestone file existed"
)


@dataclass(frozen=True)
class Approval:
    decision: str
    feature: str
    decided_on: str | None
    commit: str
    committed_on: str


@dataclass(frozen=True)
class Approved[T]:
    record: T
    approval: Approval


@dataclass(frozen=True)
class Plan:
    """The milestone and what belonged to it, in the commit that `approval` names."""

    milestone: Milestone
    approval: Approval
    features: dict[str, Feature]
    tasks: dict[str, Task]
    # Files that are there but cannot be read, so nobody knows whether they belonged to it.
    unread_features: frozenset[str] = frozenset()
    unread_tasks: frozenset[str] = frozenset()


@dataclass(frozen=True)
class History:
    tip: str | None = None
    features: dict[str, Approved[Feature]] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)
    members: frozenset[str] = frozenset()  # in the milestone at any approval that covers them
    plan: Plan | None = None
    reason: str = NO_PLAN

    def feature_ids(self, current: Iterable[str]) -> list[str]:
        """Return the features to compare: planned, in the milestone now, or approved in it."""
        planned = self.plan.features if self.plan else {}
        return sorted(planned.keys() | set(current) | self.members)


@dataclass(frozen=True)
class _Seen:
    """One event, with the project's features in the same commit. An unreadable one is None."""

    event: Event
    features: dict[str, Feature | None]
    linked: frozenset[str]  # features linked to the Decision there, from either side


def _unread(records: Mapping[str, object | None]) -> frozenset[str]:
    return frozenset(key for key, record in records.items() if record is None)


class _Approvals:
    def __init__(self, commits: Commits, ws: Workspace, project: str, id_: str) -> None:
        self.commits, self.project, self.id = commits, project, id_
        self.target = Ref("milestone", id_, project=project)
        events = commits.approvals()
        commits.relate(event.commit for event in events)
        commits.read(f"features/{project}", (event.commit for event in events))
        # In one commit, a certain approval comes before an uncertain one.
        events.sort(key=lambda event: (not event.certain, event.id))
        self.rows = [self._seen(event) for event in events]
        self.unread = any(event.decision is None for event in events)
        # What any readable version links, to judge the versions that cannot be read.
        self.pairs = {(row.event.id, key) for row in self.rows for key in row.linked}
        for feature in ws.features:
            if feature.project == project:
                self.pairs |= {(d.id, feature.id) for d in linked_decisions(ws, feature)}

    def _seen(self, event: Event) -> _Seen:
        rows = self.commits.load_all(event.commit, f"features/{self.project}", Feature)
        refs = event.decision.features if event.decision else ()
        named = {ref.id for ref in refs if ref.project == self.project}
        linked = {
            key
            for key, row in rows.items()
            if key in named or (row and event.id in {link.id for link in row.decisions})
        }
        return _Seen(event, rows, frozenset(linked))

    def feature(self, id_: str) -> Approved[Feature] | str:
        """Return the version in the newest approval that covers the feature, or the reason."""
        found: dict[str, list[_Seen]] = {}
        for row in self.rows:
            if id_ in row.features and self._may_cover(row, id_):
                found.setdefault(row.event.commit, []).append(row)
        if not found:
            unread = self.unread or any(id_ in _unread(row.features) for row in self.rows)
            return UNREADABLE if unread else NO_APPROVAL
        rows = [found[oid][0] for oid in self.commits.newest(found)]
        approved = [
            Approved(feature, self._approval(row.event, id_))
            for row in rows
            if id_ in row.linked and row.event.certain and (feature := row.features[id_])
        ]
        # An unread version may hold a newer approval, so an older one is not used instead.
        if len(approved) < len(rows):
            return UNREADABLE
        return approved[0] if len(approved) == 1 else PARALLEL

    def _may_cover(self, row: _Seen, id_: str) -> bool:
        unread = row.features[id_] is None or row.event.decision is None
        return id_ in row.linked or (unread and (row.event.id, id_) in self.pairs)

    def _approval(self, event: Event, id_: str) -> Approval:
        decision = event.decision
        day = decision.decided_on.isoformat() if decision and decision.decided_on else None
        ref = str(Ref("feature", id_, project=self.project))
        where = (event.commit, self.commits.day(event.commit))
        return Approval(f"decision:{event.id}", ref, day, *where)

    def members(self, row: _Seen) -> dict[str, Feature]:
        found = row.features.items()
        return {key: item for key, item in found if item and self.target in item.milestones}

    def plan(self) -> Plan | str:
        """Return the milestone in the earliest approval that covers a feature in it.

        If an earlier commit may hold such an approval but cannot be read, return the reason and
        not a later version, because that would hide the edits in between.
        """
        found: dict[str, list[_Seen]] = {}
        for row in self.rows:
            members = self.members(row)
            possible = None in row.features.values() or (row.event.decision is None and members)
            if row.linked & members.keys() or possible:
                found.setdefault(row.event.commit, []).append(row)
        # Read together, because any number of approvals can come before the milestone file.
        self.commits.read(f"milestones/{self.project}", found)
        while found:
            first = self.commits.oldest(found)
            try:
                milestones = {oid: self._milestone(oid) for oid in first}
            except Unreadable:
                return UNREADABLE
            absent = [oid for oid, milestone in milestones.items() if milestone is None]
            if not absent:
                self.commits.read(f"tasks/{self.project}", first)
                rows = [self._plan(row, found[oid]) for oid, row in milestones.items() if row]
                plans = [plan for plan in rows if plan]
                if len(plans) < len(first):
                    return UNREADABLE
                return plans[0] if len(plans) == 1 else PARALLEL
            for oid in absent:
                del found[oid]
        return UNREADABLE if self.unread else NO_PLAN

    def _milestone(self, commit: str) -> Milestone | None:
        return self.commits.load(commit, f"milestones/{self.project}", self.id, Milestone)

    def _plan(self, milestone: Milestone, rows: list[_Seen]) -> Plan | None:
        """Return the plan in one commit, or None if no approval in it is certain."""
        for row in rows:
            members = self.members(row)
            covered = sorted(row.linked & members.keys())
            if not covered or not row.event.certain:
                continue
            tasks = self.commits.load_all(row.event.commit, f"tasks/{self.project}", Task)
            return Plan(
                milestone,
                self._approval(row.event, covered[0]),
                members,
                {key: task for key, task in tasks.items() if task and task.milestone == self.id},
                _unread(row.features),
                _unread(tasks),
            )
        return None


def _history(commits: Commits, ws: Workspace, project: str, id_: str) -> History:
    found = _Approvals(commits, ws, project, id_)
    plan = found.plan()
    members = {key for row in found.rows for key in row.linked & found.members(row).keys()}
    # Only the features that the comparison lists, not every feature of the project.
    ids = members | {row.id for row in ws.features if found.target in row.milestones}
    if isinstance(plan, Plan):
        ids |= plan.features.keys()
    rows = {key: found.feature(key) for key in sorted(ids)}
    return History(
        commits.tip,
        {key: row for key, row in rows.items() if not isinstance(row, str)},
        {key: row for key, row in rows.items() if isinstance(row, str)},
        frozenset(members),
        None if isinstance(plan, str) else plan,
        plan if isinstance(plan, str) else "",
    )


def load_history(workspace: Path, ws: Workspace, project: str, milestone_id: str) -> History:
    """Read the approved versions, or say why there are none."""
    root = Path(os.path.abspath(workspace))
    repo = _repository(root)
    if repo is None:
        return History(reason=NO_HISTORY)
    try:
        with _open_repository(repo) as fd:
            commits = Commits(GitReader(fd), PurePosixPath(root.relative_to(repo).as_posix()))
            return _history(commits, ws, project, milestone_id)
    except NoHistory as exc:
        return History(reason=str(exc))
    except (*GIT_ERRORS, KeyError, OverflowError):
        return History(reason=NO_HISTORY)
