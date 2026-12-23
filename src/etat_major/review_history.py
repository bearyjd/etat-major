"""Find the commit that recorded a review by walking one record's local Git history.

A record's review fields (who, when, status) are its own text, so the commit that recorded the
review is the oldest one from which every later version still holds the same fields. Anything that
stops that walk, or another file that already held the same review, raises ``HistoryUnknown``: the
caller must report it, never read it as "unchanged".
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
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


class BudgetSpent(HistoryUnknown):
    """The shared calls or seconds ran out, which says nothing about the history itself."""

    def __init__(self) -> None:
        super().__init__("limit")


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


@dataclass(frozen=True)
class Entry:
    """One text a commit gave a file."""

    commit: str
    path: str
    blob: str


@dataclass
class GitReader:
    """Run read-only Git commands within one shared budget of calls and seconds."""

    fd: int
    calls: int
    seconds: float
    _blobs: dict[str, str] = field(default_factory=dict)
    _entries_of: dict[tuple[str, str], list[Entry] | Reason] = field(default_factory=dict)
    _listings: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)
    _whole: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        self._deadline = monotonic() + self.seconds
        self.share(1)

    def share(self, parts: int) -> None:
        """Allow only one of ``parts`` equal shares of what is left, until the next call."""
        now = monotonic()
        self._kept_calls = self.calls - self.calls // parts
        self._stop = now + (self._deadline - now) / parts

    @property
    def spent(self) -> bool:
        """Say whether the whole budget is gone, not only the current share."""
        return self.calls <= 0 or monotonic() >= self._deadline

    def time_left(self) -> float:
        """Return the seconds left. Cached answers check it too, as their callers do work."""
        left = self._stop - monotonic()
        if left <= 0:
            raise BudgetSpent
        return left

    def run(self, *args: str, limit: int = _MAX_OUTPUT) -> bytes:
        left = self.time_left()
        if self.calls <= self._kept_calls:
            raise BudgetSpent
        self.calls -= 1
        try:
            return read_git(self.fd, args, limit, timeout=left)
        except ValueError:
            late = monotonic() >= self._stop
            raise (BudgetSpent() if late else HistoryUnknown("unreadable")) from None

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

    def holds(self, commit: str, path: str) -> bool:
        """Say whether a commit holds a file, listing each folder once."""
        self.time_left()
        folder = path.rpartition("/")[0] + "/"
        if (commit, folder) not in self._listings:
            self._listings[commit, folder] = self.files(commit, folder)
        return path in self._listings[commit, folder]

    def text(self, commit: str, path: str) -> str | None:
        """Return the file's text in a commit, or None when the commit does not hold the file."""
        blob = self.files(commit, path).get(path)
        return None if blob is None else self.blob_text(blob)

    def blob_text(self, blob: str) -> str:
        self.time_left()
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

    def require_whole_history(self, commit: str) -> None:
        """Refuse a history that was cut off anywhere, because the missing part may matter."""
        if commit in self._whole:
            return
        args = ("rev-list", "--max-parents=0", "--header", commit, "--")
        # Message lines are indented, so only a cut-off commit's header starts a line like this.
        if any(line.startswith("parent ") for line in self._lines(*args)):
            raise HistoryUnknown("incomplete-history")
        self._whole.add(commit)

    def kind_entries(self, commit: str, folder: tuple[str, ...]) -> list[Entry]:
        """Return every text the history gave a record of this kind, in any project or workspace.

        A listing that failed is remembered too, because every record of the kind asks for it.
        """
        pattern = "/".join((folder[0], *("*" for _ in folder[1:]), "*.md"))
        key = (commit, pattern)
        if key not in self._entries_of:
            options = ("--full-history", "--no-follow", "--root", "-m", "-z", "--no-renames")
            output = ("--raw", "--no-abbrev", "--no-ext-diff", "--no-textconv", "--format=%H")
            spec = f":(glob)**/{pattern}"
            try:
                fields = iter(self._lines("log", *options, *output, commit, "--", spec, end="\0"))
                self._entries_of[key] = list(self._entries(fields))
            except BudgetSpent:
                raise
            except HistoryUnknown as exc:
                self._entries_of[key] = exc.reason
        if isinstance(found := self._entries_of[key], str):
            raise HistoryUnknown(found)
        return found

    @staticmethod
    def _entries(fields: Iterator[str]) -> Iterator[Entry]:
        commit = ""
        for item in map(str.strip, fields):
            if not item.startswith(":"):
                commit = _oid(item)
                continue
            path = next(fields, "")
            _, mode, _, blob, _ = item.split(" ")
            if mode in _REGULAR:
                yield Entry(commit, path, _oid(blob))

    def descendants(self, commit: str, head: str) -> set[str]:
        return set(self._lines("rev-list", "--ancestry-path", f"{commit}..{head}", "--"))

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


def _folder(path: str) -> str:
    return path.rpartition("/")[0]


def _name_id(path: str) -> str | None:
    return record_id(path.rpartition("/")[2])


@dataclass
class ReviewWalk:
    """Walk back from a commit while the record still holds the same review fields."""

    git: GitReader
    folder: tuple[str, ...]  # the record's folder inside the workspace, such as ("research",)
    holds_review: Callable[[str], bool]
    on_disk: Callable[[str], bool]  # whether the checkout still has a file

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
        self.git.require_whole_history(commit)
        names = {path, *(name for _, name in seen)}
        if self._reviewed_elsewhere(commit, path, names, found[0]):
            raise HistoryUnknown("ambiguous")
        return found[0]

    def _reviewed_elsewhere(self, head: str, own: str, names: set[str], found: Version) -> bool:
        """Say whether another file already held this review, as when a rename took two commits.

        ``names`` are the paths the walk followed from ``own``, the record's path in ``head``. The
        other file may have been in another project or workspace folder. Texts that came after
        ``found`` are copies of it, and a file still in use in another folder is another record.
        """
        ids = {_name_id(name) for name in names}
        folders = {_folder(own), _folder(found.path)}
        others = [
            entry
            for entry in self.git.kind_entries(head, self.folder)
            if entry.path != found.path
            and _name_id(entry.path) in ids
            and not self._another_record(head, entry.path, own, folders)
        ]
        if not others:
            return False
        later = self.git.descendants(found.commit, head)
        for entry in others:
            if entry.commit in later:
                continue
            text = self.git.blob_text(entry.blob)
            try:
                if self.holds_review(text):
                    return True
            except HistoryUnknown:
                continue  # a text without readable fields records no review
        return False

    def _another_record(self, head: str, path: str, own: str, folders: set[str]) -> bool:
        """Say whether a file in another folder is still in use, there or in the own workspace.

        The second place matters when the whole workspace moved along with that file.
        """
        depth = len(self.folder) + 1
        moved = "/".join((*own.split("/")[:-depth], *path.split("/")[-depth:]))
        return any(
            _folder(name) not in folders and self.git.holds(head, name) and self.on_disk(name)
            for name in dict.fromkeys((path, moved))
        )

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
            old = self._earlier_name(parent, path, removed) if path in added else None
            if old is not None and self._holds(parent, old):
                found.append((parent, old))
        return found

    def _earlier_name(self, parent: str, path: str, removed: dict[str, str | None]) -> str | None:
        """Name the file a commit renamed to ``path``: by record ID first, then by similarity.

        The same ID in the same project wins. Any other file counts only with the same review, and
        only when it is the one possible earlier name.
        """
        depth = len(self.folder) + 1
        kind = [old for old in removed if old.split("/")[-depth:][0] == self.folder[0]]
        same_id = [old for old in kind if _name_id(old) == _name_id(path)]
        tail = path.split("/")[-depth:-1]
        if same := [old for old in same_id if old.split("/")[-depth:-1] == tail]:
            possible = same
        else:
            similar = [old for old, new in removed.items() if new == path]
            names = dict.fromkeys((*same_id, *similar))
            possible = [old for old in names if self._holds(parent, old)]
            if not possible and any(self._holds(parent, old) for old in kind if old not in names):
                raise HistoryUnknown("ambiguous")  # perhaps renamed with a new ID and a large edit
        if len(possible) > 1:
            raise HistoryUnknown("ambiguous")
        return possible[0] if possible else None
