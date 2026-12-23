"""Find the wording of a milestone, its features and its tasks as a person approved it.

Only a Decision records an approval, and a Decision names features. So a feature's approved
version is the one in the newest commit that recorded the approval of a Decision linked to it in
that same commit. A milestone has no approval of its own. Its approved version, and that of its
tasks, is taken from the earliest such commit in which an approved feature was in it.

The approvals come from every Decision and feature file in the history of HEAD, not from the
files and links of today. So a later approval, a deleted feature or a removed link never moves
the milestone to a later version. What cannot be read is a stated reason, not a guess.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from etat_major.closeout_commits import NO_HISTORY, Commits, Event, NoHistory, Unreadable
from etat_major.evidence_git import GIT_ERRORS
from etat_major.planning import Milestone
from etat_major.record_state import _repository
from etat_major.records import Feature
from etat_major.refs import Ref
from etat_major.renames import _open_repository
from etat_major.taskfile import Task
from etat_major.workspace import Workspace, linked_decisions

UNREADABLE = "an earlier version of a record could not be read, so its approval is not known"
NO_APPROVAL = "no commit records an approved Decision that was linked to this feature"
NO_FEATURE = "no feature of this milestone has an approved version in Git history"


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
    unreadable: int = 0


@dataclass(frozen=True)
class History:
    tip: str | None = None
    features: dict[str, Approved[Feature]] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)
    members: frozenset[str] = frozenset()  # in the milestone at any approval that covers them
    plan: Plan | None = None
    reason: str = NO_FEATURE


@dataclass(frozen=True)
class _Seen:
    """One event, with the project's features in the same commit. An unreadable one is None."""

    event: Event
    features: dict[str, Feature | None]
    linked: frozenset[str]  # features linked to the Decision there, from either side


class _Approvals:
    def __init__(self, commits: Commits, ws: Workspace, project: str, id_: str) -> None:
        self.commits, self.project, self.id = commits, project, id_
        self.target = Ref("milestone", id_, project=project)
        events = [event for key in commits.decision_ids() for event in commits.approvals(key)]
        # Newest first. In one commit, a certain approval comes before an uncertain one.
        events.sort(key=lambda row: (commits.position(row.commit), not row.certain, row.id))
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
        for row in self.rows:
            if id_ not in row.features:
                continue
            feature, event = row.features[id_], row.event
            if id_ in row.linked and feature and event.certain:
                return Approved(feature, self._approval(event, id_))
            # The unread version may hold a newer approval, so an older one is not used instead.
            unread = feature is None or event.decision is None
            if id_ in row.linked or (unread and (event.id, id_) in self.pairs):
                return UNREADABLE
        return UNREADABLE if self.unread else NO_APPROVAL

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
        oldest = sorted(
            self.rows,
            key=lambda row: (-self.commits.position(row.event.commit), not row.event.certain),
        )
        for row in oldest:
            members = self.members(row)
            covered = sorted(row.linked & members.keys())
            possible = None in row.features.values() or (row.event.decision is None and members)
            if not covered and not possible:
                continue
            folder = f"milestones/{self.project}"
            try:
                milestone = self.commits.load(row.event.commit, folder, self.id, Milestone)
            except Unreadable:
                return UNREADABLE
            if milestone is None:
                continue
            if not covered or not row.event.certain:
                return UNREADABLE
            return self._plan(milestone, self._approval(row.event, covered[0]), row)
        return UNREADABLE if self.unread else NO_FEATURE

    def _plan(self, milestone: Milestone, approval: Approval, row: _Seen) -> Plan:
        tasks = self.commits.load_all(approval.commit, f"tasks/{self.project}", Task)
        return Plan(
            milestone,
            approval,
            self.members(row),
            {key: task for key, task in tasks.items() if task and task.milestone == self.id},
            sum(item is None for item in (*row.features.values(), *tasks.values())),
        )


def _history(commits: Commits, ws: Workspace, project: str, id_: str) -> History:
    found = _Approvals(commits, ws, project, id_)
    plan = found.plan()
    members = {key for row in found.rows for key in row.linked & found.members(row).keys()}
    ids = members | {row.id for row in ws.features if row.project == project}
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
            commits = Commits(fd, PurePosixPath(root.relative_to(repo).as_posix()))
            return _history(commits, ws, project, milestone_id)
    except NoHistory as exc:
        return History(reason=str(exc))
    except (*GIT_ERRORS, KeyError, OverflowError):
        return History(reason=NO_HISTORY)
