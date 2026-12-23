"""Find the wording of a milestone, its features and its tasks as a person approved it.

Only a Decision records an approval, and a Decision names features. So a feature's approved
version is the one in the commit that recorded the approval of a Decision linked to it in that
same commit. A milestone has no approval of its own. Its approved version, and that of its
tasks, is taken from the earliest such commit in which one of its approved features was in it,
so a later approval of another feature never hides an edit.

Everything is read from the history of HEAD. What cannot be read is a stated reason, not a guess.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from pydantic import BaseModel

from etat_major.evidence_git import GIT_ERRORS, _oids, _read, _resolve_commit
from etat_major.localfiles import entry_mode, open_directory
from etat_major.planning import Milestone
from etat_major.records import Decision, Feature
from etat_major.refs import Ref
from etat_major.renames import _open_repository
from etat_major.taskfile import Task, load_frontmatter_model
from etat_major.workspace import Workspace, feature_ref, linked_decisions

MAX_VERSIONS = 200  # commits that touch one Decision
MAX_READS = 4000  # Git calls for one comparison
_MAX_RECORD = 1024 * 1024
NO_HISTORY = "the workspace has no Git history that can be read"
SHALLOW = "the Git history is shallow, so the commit that recorded an approval is not known"
UNREADABLE = "an earlier version of a record could not be read, so its approval is not known"
NO_APPROVAL = "no commit records an approved Decision that was linked to this feature"
NO_FEATURE = "no feature of this milestone has an approved version in Git history"


class _Unreadable(Exception):
    """A past version exists but cannot be trusted. The message is one of the reasons above."""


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
    plan: Plan | None = None
    reason: str = NO_FEATURE


class _Commits:
    """Bounded reads of the record files in past commits."""

    def __init__(self, fd: int, prefix: PurePosixPath) -> None:
        self.fd, self.prefix, self.reads = fd, prefix, 0
        tip = _resolve_commit(fd, "HEAD")
        if tip is None:
            raise _Unreadable(NO_HISTORY)
        if self.git("rev-parse", "--is-shallow-repository") != "false\n":
            raise _Unreadable(SHALLOW)
        self.tip = tip
        self.order: dict[str, int] = {}
        self._files: dict[tuple[str, str], list[tuple[str, str]]] = {}

    def git(self, *args: str, limit: int = 16 * _MAX_RECORD) -> str:
        self.reads += 1
        if self.reads > MAX_READS:
            raise ValueError("too many Git reads")
        return _read(self.fd, args, limit=limit)

    def position(self, commit: str) -> int:
        """Return the place in topological order. The newest commit is 0."""
        if not self.order:
            rows = self.git("rev-list", "--topo-order", self.tip, "--").splitlines()
            self.order = {oid: index for index, oid in enumerate(rows)}
        return self.order[commit]

    def day(self, commit: str) -> str:
        options = ("--no-show-signature", "--no-patch", "--format=%ct")
        return (
            datetime.fromtimestamp(int(self.git("log", "-1", *options, commit, "--")), UTC)
            .date()
            .isoformat()
        )

    def files(self, commit: str, folder: str) -> list[tuple[str, str]]:
        """List the regular Markdown files below a record folder as (name, blob)."""
        if (commit, folder) not in self._files:
            rows = []
            path = f"{(self.prefix / folder).as_posix()}/"
            for entry in self.git("ls-tree", "-r", "-z", commit, "--", path).split("\0"):
                meta, _, name = entry.partition("\t")
                if name.endswith(".md"):
                    mode, _, rest = meta.partition(" ")
                    if mode not in ("100644", "100755"):
                        raise _Unreadable(UNREADABLE)
                    rows.append((name.rpartition("/")[2], rest.removeprefix("blob ")))
            _oids(oid for _, oid in rows)
            self._files[commit, folder] = rows
        return self._files[commit, folder]

    def parse[T: BaseModel](self, folder: str, name: str, blob: str, model: type[T]) -> T:
        try:
            text = self.git("cat-file", "blob", blob, limit=_MAX_RECORD)
            text.encode("utf-8")
            return load_frontmatter_model(
                Path(folder) / name,
                model,
                filename_prefix=True,
                include_body=model in (Milestone, Task),
                text=text.replace("\r\n", "\n").replace("\r", "\n"),
            )
        except ValueError:
            raise _Unreadable(UNREADABLE) from None

    def load[T: BaseModel](self, commit: str, folder: str, id_: str, model: type[T]) -> T | None:
        found = [row for row in self.files(commit, folder) if _record_id(row[0]) == id_]
        if not found:
            return None
        if len(found) > 1:
            raise _Unreadable(UNREADABLE)
        return self.parse(folder, *found[0], model)

    def load_all[T: BaseModel](
        self, commit: str, folder: str, model: type[T], keep: Callable[[T], bool]
    ) -> tuple[dict[str, T], int]:
        """Return the records that `keep` accepts, by ID, and how many could not be read."""
        rows, unreadable = {}, 0
        for name, blob in self.files(commit, folder):
            try:
                record = self.parse(folder, name, blob, model)
            except _Unreadable:
                unreadable += 1
                continue
            if keep(record):
                rows[record.id] = record
        return rows, unreadable

    def approvals(self, id_: str) -> list[tuple[str, Decision]]:
        """Return the commits that recorded an approval of one Decision, newest first.

        A new `decided_on` is a new approval. A rename or another edit is not.
        """
        folder = re.sub(r"([*?\[\]\\])", r"\\\1", (self.prefix / "decisions").as_posix())
        paths = [f":(glob){folder}/**/{id_}{end}" for end in ("-*.md", ".md")]
        rows = self.git("rev-list", "--parents", "--topo-order", self.tip, "--", *paths)
        commits = [row.split(" ") for row in rows.splitlines()]
        if len(commits) > MAX_VERSIONS:
            raise _Unreadable(UNREADABLE)
        versions = {oid: self.load(oid, "decisions", id_, Decision) for oid, *_ in commits}
        return [
            (oid, decision)
            for oid, *parents in commits
            if (decision := versions[oid]) is not None
            and decision.status == "approved"
            and not any(_same_approval(versions.get(parent), decision) for parent in parents)
        ]


def _same_approval(earlier: Decision | None, decision: Decision) -> bool:
    return (
        earlier is not None
        and earlier.status == "approved"
        and earlier.decided_on == decision.decided_on
    )


def _record_id(name: str) -> str:
    return name[: -len(".md")].split("-", 1)[0]


def _approved_feature(
    commits: _Commits,
    ref: Ref,
    decisions: tuple[Decision, ...],
    known: dict[str, list[tuple[str, Decision]] | None],
) -> Approved[Feature] | str:
    """Return the version in the newest approval that covers the feature, or the reason."""
    found: list[tuple[int, str, Decision, Feature]] = []
    for id_ in {decision.id for decision in decisions}:
        if id_ not in known:
            try:
                known[id_] = commits.approvals(id_)
            except _Unreadable:
                known[id_] = None
        # The unread version may hold a newer approval, so another one is not used instead.
        if (approvals := known[id_]) is None:
            return UNREADABLE
        for commit, decision in approvals:
            try:
                feature = commits.load(commit, f"features/{ref.project}", ref.id, Feature)
            except _Unreadable:
                return UNREADABLE
            linked = feature and (
                ref in decision.features or id_ in {link.id for link in feature.decisions}
            )
            if linked:
                found.append((commits.position(commit), commit, decision, feature))
                break
    if not found:
        return NO_APPROVAL
    _, commit, decision, feature = min(found, key=lambda row: (row[0], row[2].id))
    day = decision.decided_on.isoformat() if decision.decided_on else None
    where = (commit, commits.day(commit))
    return Approved(feature, Approval(f"decision:{decision.id}", str(ref), day, *where))


def _plan(
    commits: _Commits, project: str, id_: str, approved: dict[str, Approved[Feature]]
) -> Plan | str:
    target = Ref("milestone", id_, project=project)
    members = [row for row in approved.values() if target in row.record.milestones]
    members.sort(key=lambda row: commits.position(row.approval.commit), reverse=True)
    for row in members:
        commit = row.approval.commit
        try:
            milestone = commits.load(commit, f"milestones/{project}", id_, Milestone)
        except _Unreadable:
            return UNREADABLE
        if milestone is None:
            continue
        features, bad = commits.load_all(
            commit, f"features/{project}", Feature, lambda record: target in record.milestones
        )
        tasks, worse = commits.load_all(
            commit, f"tasks/{project}", Task, lambda record: record.milestone == id_
        )
        return Plan(milestone, row.approval, features, tasks, bad + worse)
    return NO_FEATURE


def _history(commits: _Commits, ws: Workspace, project: str, id_: str) -> History:
    approved: dict[str, Approved[Feature]] = {}
    reasons: dict[str, str] = {}
    known: dict[str, list[tuple[str, Decision]] | None] = {}
    for feature in ws.features:
        if feature.project == project:
            row = _approved_feature(
                commits, feature_ref(feature), linked_decisions(ws, feature), known
            )
            if isinstance(row, str):
                reasons[feature.id] = row
            else:
                approved[feature.id] = row
    plan = _plan(commits, project, id_, approved)
    if isinstance(plan, str):
        return History(commits.tip, approved, reasons, None, plan)
    return History(commits.tip, approved, reasons, plan, "")


def _repository(root: Path) -> Path | None:
    """Return the nearest folder at or above the workspace that holds Git metadata."""
    for folder in (root, *root.parents):
        try:
            with open_directory(folder) as fd:
                entry_mode(Path(".git"), fd)
            return folder
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            return None
    return None


def load_history(workspace: Path, ws: Workspace, project: str, milestone_id: str) -> History:
    """Read the approved versions, or say why there are none."""
    root = Path(os.path.abspath(workspace))
    repo = _repository(root)
    if repo is None:
        return History(reason=NO_HISTORY)
    try:
        with _open_repository(repo) as fd:
            commits = _Commits(fd, PurePosixPath(root.relative_to(repo).as_posix()))
            return _history(commits, ws, project, milestone_id)
    except _Unreadable as exc:
        return History(reason=str(exc))
    except (*GIT_ERRORS, KeyError, OverflowError):
        return History(reason=NO_HISTORY)
