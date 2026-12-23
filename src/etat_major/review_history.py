"""Find the commit that recorded a review by walking one record's local Git history.

A record's review fields (who, when, status) are its own text, so the commit that recorded the
review is the oldest one from which every later version still holds the same fields. Anything that
stops that walk raises ``HistoryUnknown``: the caller must report it, never read it as "unchanged".
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from time import monotonic
from typing import Literal

from etat_major.evidence_records import OID_PATTERN
from etat_major.renames import read_git

type Reason = Literal[
    "no-repository", "not-committed", "incomplete-history", "unreadable", "ambiguous", "limit"
]

MAX_VERSIONS = 200
MAX_RECORD_KIB = 256
_MAX_OUTPUT = 4 * 1024 * 1024
_OID = re.compile(OID_PATTERN)
_REGULAR = ("100644", "100755")


class HistoryUnknown(ValueError):
    """The history cannot answer; ``reason`` says why."""

    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Version:
    commit: str
    path: str
    text: str


def record_id(name: str) -> str | None:
    """Return the ID that a record's file name starts with."""
    return name.split("-", 1)[0].removesuffix(".md") if name.endswith(".md") else None


def _oid(value: str) -> str:
    if not _OID.fullmatch(value):
        raise HistoryUnknown("unreadable")
    return value


@dataclass
class GitReader:
    """Run read-only Git commands within one shared budget of calls and seconds."""

    fd: int
    calls: int
    seconds: float
    _blobs: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._deadline = monotonic() + self.seconds

    def run(self, *args: str, limit: int = _MAX_OUTPUT) -> bytes:
        left = self._deadline - monotonic()
        if self.calls <= 0 or left <= 0:
            raise HistoryUnknown("limit")
        self.calls -= 1
        try:
            return read_git(self.fd, args, limit, timeout=left)
        except ValueError:
            late = monotonic() >= self._deadline
            raise HistoryUnknown("limit" if late else "unreadable") from None

    def _lines(self, *args: str, end: str = "\n") -> list[str]:
        output = self.run(*args).decode("utf-8", errors="surrogateescape")
        return output.split(end)[:-1]

    def head(self) -> str:
        args = ("rev-parse", "--verify", "--end-of-options", "HEAD^{commit}")
        return _oid("".join(self._lines(*args)))

    def files(self, commit: str, path: str) -> dict[str, str]:
        """Map file paths to blob IDs for one file, or for a folder's own files with ``path/``."""
        args = ("--literal-pathspecs", "ls-tree", "-z", commit, "--", path)
        found = {}
        for entry in self._lines(*args, end="\0"):
            meta, _, name = entry.partition("\t")
            mode, _, rest = meta.partition(" ")
            if mode in _REGULAR:
                found[name] = _oid(rest.removeprefix("blob "))
            elif name == path:
                raise HistoryUnknown("unreadable")
        return found

    def text(self, commit: str, path: str) -> str | None:
        """Return the file's text in a commit, or None when the commit does not hold the file."""
        blob = self.files(commit, path).get(path)
        if blob is None:
            return None
        if blob not in self._blobs:
            data = self.run("cat-file", "blob", blob, limit=MAX_RECORD_KIB * 1024)
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                raise HistoryUnknown("unreadable") from None
            self._blobs[blob] = text.replace("\r\n", "\n").replace("\r", "\n")
        return self._blobs[blob]

    def versions(self, commit: str, path: str) -> dict[str, list[str]]:
        """Map each commit that changed the file, newest first, to its parents among them."""
        args = ("rev-list", "--parents", f"--max-count={MAX_VERSIONS}", commit, "--", path)
        rows = [line.split(" ") for line in self._lines("--literal-pathspecs", *args)]
        return {_oid(oid): list(map(_oid, parents)) for oid, *parents in rows}

    def parents(self, commit: str) -> list[str]:
        """Return a commit's parents, refusing one whose history was cut off (a shallow clone)."""
        args = ("rev-list", "--parents", "--header", "--max-count=1", commit, "--")
        first, *lines = self.run(*args).decode("utf-8", errors="replace").split("\n")
        known = first.split(" ")[1:]
        header = lines[: lines.index("")] if "" in lines else lines
        stored = [line.removeprefix("parent ") for line in header if line.startswith("parent ")]
        if known != stored:
            raise HistoryUnknown("incomplete-history")
        return list(map(_oid, stored))

    def changed_names(self, parent: str, commit: str) -> tuple[set[str], dict[str, str | None]]:
        """Return the paths a commit added and the paths it removed, with any detected new name."""
        options = ("-r", "-z", "-M", "-l400", "--name-status", "--diff-filter=ADR")
        safety = ("--no-ext-diff", "--no-textconv", "--ignore-submodules=all")
        fields = iter(self._lines("diff-tree", *options, *safety, parent, commit, "--", end="\0"))
        added, removed = set(), {}
        for status in fields:
            path = next(fields, "")
            if status == "A":
                added.add(path)
            elif status == "D":
                removed[path] = None
            else:
                removed[path] = new = next(fields, "")
                added.add(new)
        return added, removed


def _earlier_name(path: str, folder: tuple[str, ...], removed: dict[str, str | None]) -> str | None:
    """Name the file a commit renamed to ``path``: by record ID first, then by similarity."""

    def identity(name: str) -> tuple[tuple[str, ...], str | None]:
        *folders, last = name.split("/")
        return tuple(folders[-len(folder) :]), record_id(last)

    same = [old for old in removed if identity(old) == identity(path)]
    if len(same) > 1:
        raise HistoryUnknown("ambiguous")
    return same[0] if same else next((old for old, new in removed.items() if new == path), None)


@dataclass
class ReviewWalk:
    """Walk back from a commit while the record still holds the same review fields."""

    git: GitReader
    folder: tuple[str, ...]  # the record's folder inside the workspace, such as ("research",)
    holds_review: Callable[[str], bool]

    def baseline(self, commit: str, path: str) -> Version:
        """Return the version in the one commit that recorded the review."""
        found: list[Version] = []
        starts, seen = [(commit, path)], set()
        while starts:
            start, name = starts.pop()
            versions = self.git.versions(start, name)
            queue = [next(iter(versions), start)]
            while queue:
                oid = queue.pop()
                if (oid, name) in seen:
                    continue
                seen.add((oid, name))
                if oid not in versions:
                    raise HistoryUnknown("limit")
                if older := self._older(versions, oid, name):
                    queue += older
                elif renamed := self._before_rename(oid, name):
                    starts += renamed
                else:
                    found.append(Version(oid, name, self.git.text(oid, name) or ""))
        if len(found) != 1:
            raise HistoryUnknown("ambiguous")
        return found[0]

    def _older(self, versions: dict[str, list[str]], commit: str, path: str) -> list[str]:
        """Return the earlier versions with the same review, looking past a deleted file."""
        found, seen, pending = [], set(), list(versions[commit])
        while pending:
            parent = pending.pop()
            if parent in seen:
                continue
            seen.add(parent)
            text = self.git.text(parent, path)
            if text is not None:
                found += [parent] if self.holds_review(text) else []
            elif parent in versions:
                pending += versions[parent]
            else:
                raise HistoryUnknown("limit")
        return found

    def _holds(self, commit: str, path: str) -> bool:
        text = self.git.text(commit, path)
        return text is not None and self.holds_review(text)

    def _before_rename(self, commit: str, path: str) -> list[tuple[str, str]]:
        """Return the parents that hold the same review under an earlier file name."""
        found = []
        for parent in self.git.parents(commit):
            added, removed = self.git.changed_names(parent, commit)
            old = _earlier_name(path, self.folder, removed) if path in added else None
            if old is not None and self._holds(parent, old):
                found.append((parent, old))
        return found
