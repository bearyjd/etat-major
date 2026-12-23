"""Bounded reads of the record files in the past commits of a workspace."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from pydantic import BaseModel

from etat_major.evidence_git import _oids, _read, _resolve_commit
from etat_major.planning import Milestone
from etat_major.records import Decision
from etat_major.taskfile import Task, load_frontmatter_model

MAX_VERSIONS = 200  # commits that touch one Decision
MAX_READS = 4000  # Git calls for one comparison
_MAX_RECORD = 1024 * 1024
_NOT_A_FILE = ""  # in place of a blob: a link or a submodule where a record should be
NO_HISTORY = "the workspace has no Git history that can be read"
SHALLOW = "the Git history is shallow, so the commit that recorded an approval is not known"
TOO_LONG = "the Git history needs more reads than the limit, so its approvals are not known"


class NoHistory(Exception):
    """Nothing can be compared. The message is one of the reasons above."""


class Unreadable(Exception):
    """A past version of a record exists but cannot be trusted."""


@dataclass(frozen=True)
class Event:
    """A commit that recorded, or may have recorded, the approval of one Decision."""

    commit: str
    id: str
    decision: Decision | None  # None when this version cannot be read
    certain: bool


class Commits:
    def __init__(self, fd: int, prefix: PurePosixPath) -> None:
        self.fd, self.prefix, self.reads = fd, prefix, 0
        tip = _resolve_commit(fd, "HEAD")
        if tip is None:
            raise NoHistory(NO_HISTORY)
        if self.git("rev-parse", "--is-shallow-repository") != "false\n":
            raise NoHistory(SHALLOW)
        self.tip = tip
        self._bits: dict[str, int] = {}  # one bit for each commit to put in order
        self._before: dict[str, int] = {}  # the bits of its ancestors
        self._files: dict[tuple[str, str], list[tuple[str, str]]] = {}
        self._parsed: dict[tuple[str, str, str], BaseModel | None] = {}

    def git(self, *args: str, limit: int = 16 * _MAX_RECORD) -> str:
        self.reads += 1
        if self.reads > MAX_READS:
            raise NoHistory(TOO_LONG)
        return _read(self.fd, args, limit=limit)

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
        for row in self.git("rev-list", *options, self.tip, "--").splitlines():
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
        options = ("--no-show-signature", "--no-patch", "--format=%ct")
        return (
            datetime.fromtimestamp(int(self.git("log", "-1", *options, commit, "--")), UTC)
            .date()
            .isoformat()
        )

    def files(self, commit: str, folder: str) -> list[tuple[str, str]]:
        """List the Markdown files below a record folder as (name, blob)."""
        if (commit, folder) not in self._files:
            rows = []
            path = f"{(self.prefix / folder).as_posix()}/"
            for entry in self.git("ls-tree", "-r", "-z", commit, "--", path).split("\0"):
                meta, _, name = entry.partition("\t")
                if name.endswith(".md"):
                    mode, _, rest = meta.partition(" ")
                    regular = mode in ("100644", "100755")
                    blob = rest.removeprefix("blob ") if regular else _NOT_A_FILE
                    rows.append((name.rpartition("/")[2], blob))
            _oids(blob for _, blob in rows if blob != _NOT_A_FILE)
            self._files[commit, folder] = rows
        return self._files[commit, folder]

    def parse[T: BaseModel](self, folder: str, name: str, blob: str, model: type[T]) -> T:
        """Read one version. The same file in another commit is not read again."""
        key = (folder, name, blob)
        if key not in self._parsed:
            self._parsed[key] = self._parse(folder, name, blob, model)
        found = self._parsed[key]
        if not isinstance(found, model):
            raise Unreadable
        return found

    def _parse(self, folder: str, name: str, blob: str, model: type[BaseModel]) -> BaseModel | None:
        if blob == _NOT_A_FILE:
            return None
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
            return None

    def load[T: BaseModel](self, commit: str, folder: str, id_: str, model: type[T]) -> T | None:
        found = [row for row in self.files(commit, folder) if _record_id(row[0]) == id_]
        if not found:
            return None
        if len(found) > 1:
            raise Unreadable
        return self.parse(folder, *found[0], model)

    def load_all[T: BaseModel](
        self, commit: str, folder: str, model: type[T]
    ) -> dict[str, T | None]:
        """Return the records by ID. One that cannot be read, or is there twice, is None."""
        rows: dict[str, T | None] = {}
        for name, blob in self.files(commit, folder):
            id_ = _record_id(name)
            try:
                rows[id_] = None if id_ in rows else self.parse(folder, name, blob, model)
            except Unreadable:
                rows[id_] = None
        return rows

    def decision_ids(self) -> list[str]:
        """Return the ID of every Decision that any commit holds, deleted ones included."""
        path = f":(literal){(self.prefix / 'decisions').as_posix()}/"
        names = self.git(
            "log",
            "--no-show-signature",
            "--full-history",
            "--root",
            "--diff-merges=separate",
            "--no-renames",
            "--name-only",
            "-z",
            "--format=",
            self.tip,
            "--",
            path,
        ).split("\0")
        ids = {_record_id(name.rpartition("/")[2]) for name in names if name.endswith(".md")}
        return sorted(id_ for id_ in ids if re.fullmatch(r"[0-9]+", id_))

    def approvals(self, id_: str) -> list[Event]:
        """Return the commits that recorded an approval of one Decision, or may have.

        A new `decided_on` is a new approval. A rename or another edit is not. Right after a
        version that cannot be read, it is not known whether an approval is new.
        """
        folder = re.sub(r"([*?\[\]\\])", r"\\\1", (self.prefix / "decisions").as_posix())
        paths = [f":(glob){folder}/**/{id_}{end}" for end in ("-*.md", ".md")]
        options = ("--parents", "--topo-order", "--full-history", "--simplify-merges")
        rows = self.git("rev-list", *options, self.tip, "--", *paths).splitlines()
        commits = [row.split(" ") for row in rows]
        if len(commits) > MAX_VERSIONS:
            return [Event(oid, id_, None, False) for oid, *_ in commits]
        versions: dict[str, Decision | None] = {}
        events = []
        for oid, *_ in commits:
            try:
                versions[oid] = self.load(oid, "decisions", id_, Decision)
            except Unreadable:
                events.append(Event(oid, id_, None, False))
        unread = {event.commit for event in events}
        for oid, *parents in commits:
            decision = versions.get(oid)
            if decision is None or decision.status != "approved":
                continue
            if not any(_same_approval(versions.get(parent), decision) for parent in parents):
                events.append(Event(oid, id_, decision, unread.isdisjoint(parents)))
        return events


def _same_approval(earlier: Decision | None, decision: Decision) -> bool:
    return (
        earlier is not None
        and earlier.status == "approved"
        and earlier.decided_on == decision.decided_on
    )


def _record_id(name: str) -> str:
    return name[: -len(".md")].split("-", 1)[0]
