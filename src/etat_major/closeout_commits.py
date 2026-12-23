"""Bounded reads of the record files in the past commits of a workspace."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from pydantic import BaseModel

from etat_major.closeout_git import GitReader, Listing, NoHistory
from etat_major.evidence_git import _oids
from etat_major.planning import Milestone
from etat_major.records import Decision
from etat_major.taskfile import Task, load_frontmatter_model

MAX_VERSIONS = 200  # commits that change one Decision
_DECISIONS = "decisions"
_SIMPLIFIED = ("--parents", "--topo-order", "--full-history", "--simplify-merges")
SHALLOW = "the Git history is shallow, so the commit that recorded an approval is not known"

type Rows = list[tuple[str, tuple[str, ...]]]  # commits with their parents, newest first


class Unreadable(Exception):
    """A past version of a record exists but cannot be trusted."""


@dataclass(frozen=True)
class Event:
    """A commit that recorded, or may have recorded, the approval of one Decision."""

    commit: str
    id: str
    decision: Decision | None  # None when this version cannot be read
    certain: bool


@dataclass(frozen=True)
class _Commit:
    tree: str
    time: int
    parents: tuple[str, ...]  # the nearest earlier commits that changed a Decision


class Commits:
    """The commits that changed a Decision. Only they can record an approval."""

    def __init__(self, git: GitReader, prefix: PurePosixPath) -> None:
        self.git, self.prefix = git, prefix
        self.tip = git.git("rev-parse", "--verify", "--end-of-options", "HEAD^{commit}").strip()
        _oids([self.tip])
        if git.git("rev-parse", "--is-shallow-repository") != "false\n":
            raise NoHistory(SHALLOW)
        self._bits: dict[str, int] = {}  # one bit for each commit to put in order
        self._before: dict[str, int] = {}  # the bits of its ancestors
        self._listings: dict[tuple[str, str], Listing] = {}  # by commit and folder
        self._parsed: dict[tuple[str, str, str], BaseModel | None] = {}
        self._rows = self._changes()
        # Git leaves out a parent that another parent contains, so real merges are asked for.
        spec = self._spec(_DECISIONS)
        options = ("--min-parents=2", "--full-history", self.tip, "--", spec)
        self._merges = set(git.git("rev-list", *options).splitlines())
        self._merges |= {oid for oid, row in self._rows.items() if len(row.parents) > 1}

    def _spec(self, folder: str) -> str:
        return f":(literal){(self.prefix / folder).as_posix()}/"

    def _changes(self) -> dict[str, _Commit]:
        options = (*_SIMPLIFIED, "--format=%T %ct", self.tip, "--", self._spec(_DECISIONS))
        lines = self.git.git("rev-list", *options).splitlines()
        rows = {}
        for head, body in zip(lines[::2], lines[1::2], strict=True):
            _, oid, *parents = head.split(" ")
            tree, time = body.split(" ")
            rows[oid] = _Commit(tree, int(time), tuple(parents))
        _oids([*rows, *(row.tree for row in rows.values())])
        return rows

    def relate(self, commits: Iterable[str]) -> None:
        """Find which of these commits contain each other. `oldest` and `newest` need it.

        Only ancestry counts. Dates can be set to anything, and the place of parallel branches
        in a log depends on how they were merged.
        """
        self._bits = {oid: 1 << index for index, oid in enumerate(dict.fromkeys(commits))}
        if len(self._bits) < 2:
            self._before = dict.fromkeys(self._bits, 0)
            return
        before: dict[str, int] = {}
        options = ("--topo-order", "--reverse", "--parents")
        for row in self.git.git("rev-list", *options, self.tip, "--").splitlines():
            self.git.time_left()
            oid, *parents = row.split(" ")
            before[oid] = 0
            for parent in parents:
                before[oid] |= before[parent] | self._bits.get(parent, 0)
        self._before = {oid: before[oid] for oid in self._bits}

    def oldest(self, commits: Iterable[str]) -> list[str]:
        """Return the commits that contain none of the others. Several have no known order."""
        rows = list(commits)
        given = sum(self._bits[oid] for oid in rows)
        return [oid for oid in rows if not self._before[oid] & given]

    def newest(self, commits: Iterable[str]) -> list[str]:
        """Return the commits that none of the others contains. Several have no known order."""
        rows = list(commits)
        contained = 0
        for oid in rows:
            contained |= self._before[oid]
        return [oid for oid in rows if not self._bits[oid] & contained]

    def day(self, commit: str) -> str:
        return datetime.fromtimestamp(self._rows[commit].time, UTC).date().isoformat()

    def read(self, folder: str, commits: Iterable[str]) -> None:
        """Read the records of a folder in all these commits together, with few Git calls."""
        new = {oid for oid in commits if (oid, folder) not in self._listings}
        if not new:
            return
        # In history order, neighbours differ little. In any other order the output can multiply.
        trees = [row.tree for oid, row in reversed(self._rows.items()) if oid in new]
        found = self.git.listing(trees, (self.prefix / folder).as_posix())
        self._listings |= dict.fromkeys(((oid, folder) for oid in new), found)
        self.git.fetch(found.blobs())

    def _parse(
        self, folder: str, files: tuple[tuple[str, str | None], ...], model: type[BaseModel]
    ) -> BaseModel:
        """Parse one version. The same file in another commit is not parsed again."""
        if len(files) != 1 or files[0][1] is None:
            raise Unreadable
        name, blob = files[0]
        key = (folder, name, blob)
        if key not in self._parsed:
            try:
                self._parsed[key] = load_frontmatter_model(
                    Path(folder) / name,
                    model,
                    filename_prefix=True,
                    include_body=model in (Milestone, Task),
                    text=self.git.text(blob),
                )
            except ValueError:
                self._parsed[key] = None
        if (found := self._parsed[key]) is None:
            raise Unreadable
        return found

    def load[T: BaseModel](self, commit: str, folder: str, id_: str, model: type[T]) -> T | None:
        self.read(folder, [commit])
        files = self._listings[commit, folder].files(self._rows[commit].tree, id_)
        if not files:
            return None
        found = self._parse(folder, files, model)
        if not isinstance(found, model):
            raise Unreadable
        return found

    def load_all[T: BaseModel](
        self, commit: str, folder: str, model: type[T]
    ) -> dict[str, T | None]:
        """Return the records by ID. One that cannot be read, or is there twice, is None."""
        self.git.time_left()
        self.read(folder, [commit])
        listing, tree = self._listings[commit, folder], self._rows[commit].tree
        rows: dict[str, T | None] = {}
        for id_ in listing.ids():
            if listing.files(tree, id_):
                try:
                    rows[id_] = self.load(commit, folder, id_, model)
                except Unreadable:
                    rows[id_] = None
        return rows

    def approvals(self) -> list[Event]:
        """Return the commits that recorded an approval of any Decision, or may have.

        That includes Decisions deleted since.
        """
        if not self._rows:
            return []
        self.read(_DECISIONS, self._rows)
        listing = self._listings[next(iter(self._rows)), _DECISIONS]
        changes: dict[str, Rows] = {}
        for oid, row in self._rows.items():
            self.git.time_left()
            trees = [self._rows[parent].tree for parent in row.parents]
            before = [listing.differing(tree, row.tree) for tree in trees]
            if not trees:
                before = [{id_ for id_ in listing.ids() if listing.files(row.tree, id_)}]
            for id_ in set().union(*before):
                changes.setdefault(id_, []).append((oid, row.parents))
        ids = [id_ for id_ in sorted(changes) if re.fullmatch(r"[0-9]+", id_)]
        return [event for id_ in ids for event in self._approvals(id_, changes[id_])]

    def _version(self, commit: str, id_: str) -> tuple[Decision | None, bool]:
        """Return a Decision in one commit, and whether it is there but cannot be read."""
        try:
            return self.load(commit, _DECISIONS, id_, Decision), False
        except Unreadable:
            return None, True

    def _approvals(self, id_: str, commits: Rows) -> list[Event]:
        """Return the approvals of one Decision, given the commits that changed it.

        A new `decided_on` is a new approval. A rename or another edit is not. Right after a
        version that cannot be read, it is not known whether an approval is new.
        """
        commits = [row for row in commits if not self._took_over(id_, *row)]
        if self._needs_git(id_, commits):
            commits = self._simplified(id_)
        if len(commits) > MAX_VERSIONS:
            return [Event(oid, id_, None, False) for oid, _ in commits]
        events = []
        for oid, parents in commits:
            decision, unread = self._version(oid, id_)
            if unread:
                events.append(Event(oid, id_, None, False))
            if decision is None or decision.status != "approved":
                continue
            earlier = [self._version(parent, id_) for parent in parents]
            if not any(_same_approval(row, decision) for row, _ in earlier):
                certain = not any(unread for _, unread in earlier)
                events.append(Event(oid, id_, decision, certain))
        return events

    def _took_over(self, id_: str, commit: str, parents: tuple[str, ...]) -> bool:
        """Say whether a merge has the version of a remaining parent, so it records nothing new.

        Every merge of a branch without the Decision is one, so their number has no meaning.
        """
        if commit not in self._merges:
            return False
        listing = self._listings[commit, _DECISIONS]
        now = listing.files(self._rows[commit].tree, id_)
        return any(listing.files(self._rows[parent].tree, id_) == now for parent in parents)

    def _needs_git(self, id_: str, changes: Rows) -> bool:
        """Say whether only Git's history of this one Decision tells which parents count.

        That is so after a merge that gave it a version of its own, or went back to one. With a
        version that cannot be read, any merge may matter, also one that took it over.
        """
        if len(changes) > MAX_VERSIONS or any(oid in self._merges for oid, _ in changes):
            return True
        return bool(self._merges) and any(self._version(oid, id_)[1] for oid, _ in changes)

    def _simplified(self, id_: str) -> Rows:
        folder = re.sub(r"([*?\[\]\\])", r"\\\1", (self.prefix / _DECISIONS).as_posix())
        paths = [f":(glob){folder}/**/{id_}{end}" for end in ("-*.md", ".md")]
        rows = self.git.git("rev-list", *_SIMPLIFIED, self.tip, "--", *paths).splitlines()
        return [(oid, tuple(parents)) for oid, *parents in (row.split(" ") for row in rows)]


def _same_approval(earlier: Decision | None, decision: Decision) -> bool:
    return (
        earlier is not None
        and earlier.status == "approved"
        and earlier.decided_on == decision.decided_on
    )
