"""Compare each reviewed record with its text in the commit that recorded the review.

Nothing is stored and nothing is judged: a change after a review is shown, not undone. Whatever
Git cannot answer is ``unverified`` with a reason, never ``unchanged``.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from html import escape
from pathlib import Path
from typing import Literal

from etat_major.localfiles import (
    directory_names,
    entry_mode,
    open_directory,
    open_relative_directory,
    read_text_kib,
)
from etat_major.planning_issues import planning_text
from etat_major.records import DECIDED_STATUSES, Decision, Feature, ResearchArtifact
from etat_major.renames import open_repository
from etat_major.review_history import (
    MAX_RECORD_KIB,
    BudgetSpent,
    GitReader,
    HistoryUnknown,
    Reason,
    ReviewWalk,
    record_id,
)
from etat_major.taskfile import Task, split_frontmatter
from etat_major.workspace import Workspace

# Shared by every record of one page load or export: each view first gets an equal share, and what
# is left then goes to the records that a share did not reach. The Paseo plugin stops an export
# after 20 s.
MAX_GIT_CALLS = 1000
MAX_GIT_SECONDS = 8.0
MAX_DIFF_LINES = 40  # per record
MAX_LINE = 256
MAX_DIFF_BYTES = 64 * 1024  # for all records of one view
_MAX_COMPARED = 400  # lines per side, after the shared start and end are set aside
_MAX_ENTRIES = 2000  # per directory, as in the workspace loader

type Record = ResearchArtifact | Decision | Feature | Task
type _Values = tuple[str | None, ...]  # a review's fields, in the order they were asked for


@dataclass(frozen=True)
class ReviewChanges:
    """What happened to a reviewed record since the commit that recorded the review."""

    state: Literal["changed", "unchanged", "unverified"]
    reason: Reason | None = None  # only when unverified
    commit: str | None = None  # the commit that recorded the review
    uncommitted: bool = False  # the file differs from HEAD
    diff: tuple[str, ...] = ()  # best-effort redaction; starts with "@@", "-" or "+"
    omitted_lines: int = 0


@dataclass(frozen=True)
class _Reviewed:
    key: str
    ident: str
    folder: tuple[str, ...]
    fields: tuple[str, ...]


def _reviewed(record: Record) -> _Reviewed | None:
    """Describe the review a record holds, or None when nobody recorded one."""
    ident = record.id
    if isinstance(record, ResearchArtifact):
        if record.status == "reviewed":
            fields = ("status", "reviewed_by", "reviewed_on")
            return _Reviewed(f"research/{ident}", ident, ("research",), fields)
    elif isinstance(record, Decision):
        if record.status in DECIDED_STATUSES:
            fields = ("status", "decided_by", "decided_on")
            return _Reviewed(f"decision/{ident}", ident, ("decisions",), fields)
    elif record.accepted_by is not None:
        kind = "feature" if isinstance(record, Feature) else "task"
        fields = ("accepted_by", "accepted_on")
        folder = (f"{kind}s", record.project)
        return _Reviewed(f"{kind}/{record.project}/{ident}", ident, folder, fields)
    return None


def changes_for(record: Record, changes: dict[str, ReviewChanges]) -> ReviewChanges | None:
    reviewed = _reviewed(record)
    return changes.get(reviewed.key) if reviewed else None


def _field_values(text: str, fields: tuple[str, ...]) -> _Values:
    try:
        meta, _ = split_frontmatter(text, Path("record.md"))
    except ValueError:
        raise HistoryUnknown("unreadable") from None
    values = (meta.get(name) for name in fields)
    # Other YAML types are never valid here, and printing a nested one could be costly.
    return tuple(str(v) if isinstance(v, str | date) else v and type(v).__name__ for v in values)


def _public_line(sign: str, line: str) -> str:
    return sign + planning_text(line, limit=MAX_LINE, multiline=True, match_escaped=True)


def _diff_lines(old: list[str], new: list[str], offset: int) -> Iterator[tuple[str, str]]:
    for tag, a, b, c, d in SequenceMatcher(None, old, new).get_opcodes():
        if tag == "equal":
            continue
        spans = [
            f"{offset + start + (stop > start)}" + ("" if stop - start == 1 else f",{stop - start}")
            for start, stop in ((a, b), (c, d))
        ]
        yield "", f"@@ -{spans[0]} +{spans[1]} @@"
        yield from (("-", line) for line in old[a:b])
        yield from (("+", line) for line in new[c:d])


def _changed_middle(old: list[str], new: list[str]) -> tuple[int, list[str], list[str]]:
    """Set aside the lines both texts start and end with."""
    shortest = min(len(old), len(new))
    start = next((i for i in range(shortest) if old[i] != new[i]), shortest)
    room = shortest - start
    end = next((i for i in range(room) if old[-1 - i] != new[-1 - i]), room)
    return start, old[start : len(old) - end], new[start : len(new) - end]


@dataclass
class _DiffRoom:
    """Hand out one view's diff text, so many edited records cannot flood a page."""

    left: int

    def diff(self, old: str, new: str) -> tuple[tuple[str, ...], int]:
        start, before, after = _changed_middle(old.split("\n"), new.split("\n"))
        if max(len(before), len(after)) > _MAX_COMPARED:
            return (), len(before) + len(after)
        rows = list(_diff_lines(before, after, start))
        shown: list[str] = []
        for sign, line in rows[:MAX_DIFF_LINES]:
            text = _public_line(sign, line)
            # Count the larger of the JSON and HTML forms, because both are sent.
            self.left -= max(len(json.dumps(text)), len(escape(text).encode()))
            if self.left < 0:
                break
            shown.append(text)
        return tuple(shown), len(rows) - len(shown)


def _repository(root: Path) -> Path:
    """Return the nearest folder at or above the workspace that holds Git metadata."""
    for folder in (root, *root.parents):
        try:
            with open_directory(folder) as fd:
                entry_mode(Path(".git"), fd)
            return folder
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            break
    raise HistoryUnknown("no-repository")


@dataclass
class _Comparison:
    git: GitReader
    head: str
    repo_fd: int
    root_fd: int
    prefix: tuple[str, ...]  # the workspace's folder inside the repository
    names: dict[tuple[str, ...], list[str]] = field(default_factory=dict)
    values: dict[tuple[str, tuple[str, ...]], _Values | None] = field(default_factory=dict)

    def _fields(self, text: str, fields: tuple[str, ...]) -> _Values:
        """Parse each text once, because history can hold one large text many times."""
        key = (text, fields)
        if key not in self.values:
            try:
                self.values[key] = _field_values(text, fields)
            except HistoryUnknown:
                self.values[key] = None
        if (found := self.values[key]) is None:
            raise HistoryUnknown("unreadable")
        return found

    def _current(self, reviewed: _Reviewed) -> tuple[str, str]:
        """Return the record's file name and text, read from the workspace."""
        try:
            with open_relative_directory(Path(*reviewed.folder), self.root_fd) as fd:
                if reviewed.folder not in self.names:
                    self.names[reviewed.folder] = directory_names(fd, _MAX_ENTRIES)
                names = [n for n in self.names[reviewed.folder] if record_id(n) == reviewed.ident]
                if len(names) != 1:
                    raise HistoryUnknown("ambiguous" if names else "unreadable")
                return names[0], read_text_kib(Path(names[0]), MAX_RECORD_KIB, dir_fd=fd)
        except HistoryUnknown:
            raise
        except (OSError, ValueError):
            raise HistoryUnknown("unreadable") from None

    def _committed(self, reviewed: _Reviewed, name: str) -> tuple[str, str]:
        """Return the record's path and text in HEAD, also when its file was just renamed."""
        folder = "/".join((*self.prefix, *reviewed.folder)) + "/"
        path = folder + name
        text = self.git.text(self.head, path)
        if text is None:
            files = self.git.files(self.head, folder)
            same = [p for p in files if record_id(p.rsplit("/", 1)[-1]) == reviewed.ident]
            if len(same) != 1:
                raise HistoryUnknown("ambiguous" if same else "not-committed")
            path, text = same[0], self.git.text(self.head, same[0])
        return path, text or ""

    def _on_disk(self, path: str) -> bool:
        *folders, name = path.split("/")
        try:
            with open_relative_directory(Path(*folders), self.repo_fd) as fd:
                entry_mode(Path(name), fd)
        except (OSError, ValueError):
            return False
        return True

    def compare(self, reviewed: _Reviewed, room: _DiffRoom) -> ReviewChanges:
        name, current = self._current(reviewed)
        path, committed = self._committed(reviewed, name)
        recorded = self._fields(current, reviewed.fields)

        def holds_review(text: str) -> bool:
            return self._fields(text, reviewed.fields) == recorded

        if not holds_review(committed):
            raise HistoryUnknown("not-committed")
        walk = ReviewWalk(self.git, reviewed.folder, holds_review, self._on_disk)
        baseline = walk.baseline(self.head, path)
        uncommitted = current != committed
        if baseline.text == current:
            return ReviewChanges("unchanged", commit=baseline.commit, uncommitted=uncommitted)
        diff, omitted = room.diff(baseline.text, current)
        return ReviewChanges("changed", None, baseline.commit, uncommitted, diff, omitted)


def _unverified(records: list[_Reviewed], reason: Reason) -> dict[str, ReviewChanges]:
    return {record.key: ReviewChanges("unverified", reason) for record in records}


def _compare_view(
    comparison: _Comparison,
    records: list[_Reviewed],
    room: _DiffRoom,
    found: dict[str, ReviewChanges],
) -> list[_Reviewed]:
    """Record a result for each record, and return those that the budget did not reach."""
    unread = []
    for record in records:
        try:
            found[record.key] = comparison.compare(record, room)
        except HistoryUnknown as exc:
            found |= _unverified([record], exc.reason)
            if isinstance(exc, BudgetSpent):
                unread.append(record)
    return unread


def _compare_all(root: Path, views: tuple[list[_Reviewed], ...]) -> dict[str, ReviewChanges]:
    repo = _repository(root)
    found: dict[str, ReviewChanges] = {}
    with (
        open_repository(repo) as fd,
        open_directory(repo) as repo_fd,
        open_directory(root) as root_fd,
    ):
        git = GitReader(fd, MAX_GIT_CALLS, MAX_GIT_SECONDS)
        comparison = _Comparison(git, git.head(), repo_fd, root_fd, root.relative_to(repo).parts)
        waiting = [(records, _DiffRoom(MAX_DIFF_BYTES)) for records in views if records]
        unread = []
        for index, (records, room) in enumerate(waiting):
            git.share(len(waiting) - index)
            unread.append((_compare_view(comparison, records, room, found), room))
        git.share(1)
        for records, room in unread:
            if records and not git.spent:
                _compare_view(comparison, records, room, found)
    return found


def load_review_changes(workspace: Path, ws: Workspace, project: str) -> dict[str, ReviewChanges]:
    """Return an entry for each reviewed record that Discover or the project's Planning shows."""
    from etat_major.discover_view import MAX_DECISIONS, MAX_RESEARCH  # it imports this module

    discover = (*ws.decisions[:MAX_DECISIONS], *ws.research[:MAX_RESEARCH])
    planning = [r for r in (*ws.features, *ws.tasks) if r.project == project]
    views = tuple(
        [reviewed for record in records if (reviewed := _reviewed(record))]
        for records in (discover, planning)
    )
    everything = [record for records in views for record in records]
    if not everything:
        return {}
    try:
        return _compare_all(Path(os.path.abspath(workspace)), views)
    except HistoryUnknown as exc:
        return _unverified(everything, exc.reason)
    except (OSError, ValueError):
        return _unverified(everything, "unreadable")
