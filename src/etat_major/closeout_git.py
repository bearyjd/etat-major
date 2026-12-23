"""Bounded, batched reads of a workspace's Git history for the closeout comparison.

One reader has one budget of calls, bytes and seconds. Git gets only object IDs that Git printed
and that were checked, on standard input. Past a limit ``NoHistory`` is raised, so a partial read
is never compared.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from time import monotonic

from etat_major.evidence_git import GIT_ERRORS, _oids
from etat_major.renames import OutputTooLarge, _git_result

MAX_READS = 4000  # Git calls for one comparison
MAX_SECONDS = 60  # for all calls of one comparison together, and the work between them
MAX_BYTES = 128 * 1024 * 1024  # record versions and tree listings read for one comparison
MAX_BATCH = 16 * 1024 * 1024  # record versions read in one call
_MAX_OUTPUT = 16 * 1024 * 1024
_MAX_RECORD = 1024 * 1024
_MAX_HEADER = 256  # one header line and line break of `cat-file --batch`
_REGULAR = ("100644", "100755")
_DIED = 128  # Git's exit status after an error such as a damaged object
_EMPTY_TREES = {  # Git knows these without storing them; the key is the length of an object ID
    40: "4b825dc642cb6eb9a060e54bf8d69288fbee4904",
    64: "6ef19b41225c5369f1c104d45d8d85efa9b057b53b14b4b9b939dd74decc5321",
}
_PAIR = re.compile(r"([0-9a-f]+ [0-9a-f]+)\n")
NO_HISTORY = "the workspace has no Git history that can be read"
TOO_LONG = (
    "the Git history needs more reads, more output or more time than the limit, "
    "so its approvals are not known"
)

# The files of one record in one tree, as (name, blob). A blob is None for a link or a submodule.
type Files = tuple[tuple[str, str | None], ...]


class NoHistory(Exception):
    """Nothing can be compared. The message is one of the stated reasons."""


def record_id(name: str) -> str:
    return name[: -len(".md")].split("-", 1)[0]


@dataclass
class Listing:
    """The Markdown files of one folder in a row of trees, stored as the changes between them."""

    places: dict[str, int]  # tree -> its place in the row
    changed: list[set[str]]  # the record IDs that differ from the tree one place earlier
    _at: dict[str, list[int]] = field(default_factory=dict)
    _files: dict[str, list[Files]] = field(default_factory=dict)
    _known: dict[Files, Files] = field(default_factory=dict)  # one copy of each, to save memory

    def put(self, place: int, id_: str, files: Files) -> None:
        self.changed[place].add(id_)
        self._at.setdefault(id_, []).append(place)
        self._files.setdefault(id_, []).append(self._known.setdefault(files, files))

    def ids(self) -> list[str]:
        """Return the ID of every record that any of the trees holds."""
        return sorted(self._at)

    def files(self, tree: str, id_: str) -> Files:
        index = bisect_right(self._at.get(id_, ()), self.places[tree])
        return self._files[id_][index - 1] if index else ()

    def blobs(self) -> Iterator[str]:
        rows = (files for versions in self._files.values() for files in versions)
        return (blob for files in rows for _, blob in files if blob)

    def differing(self, tree: str, other: str) -> set[str]:
        """Return the IDs whose files differ between two of the trees."""
        low, high = sorted((self.places[tree], self.places[other]))
        found = set().union(*self.changed[low + 1 : high + 1])
        if high - low < 2:
            return found
        return {id_ for id_ in found if self.files(tree, id_) != self.files(other, id_)}


class GitReader:
    def __init__(self, fd: int) -> None:
        self.fd, self.reads, self.bytes = fd, 0, 0
        self._deadline = monotonic() + MAX_SECONDS
        self._blobs: dict[str, bytes | None] = {}  # None when it cannot be read

    def time_left(self) -> float:
        """Return the seconds left. Work between the calls checks it too."""
        left = self._deadline - monotonic()
        if left <= 0:
            raise NoHistory(TOO_LONG)
        return left

    def _run(
        self,
        args: tuple[str, ...],
        limit: int,
        lines: Iterable[str],
        exit_codes: tuple[int, ...] = (0,),
    ) -> tuple[bytes, int]:
        left = self.time_left()
        self.reads += 1
        if self.reads > MAX_READS:
            raise NoHistory(TOO_LONG)
        given = "".join(f"{line}\n" for line in lines).encode("ascii")
        try:
            return _git_result(
                self.fd, args, limit, exit_codes=exit_codes, timeout=left, stdin=given
            )
        except GIT_ERRORS:
            self.time_left()  # a call cut off by the time limit is not an unreadable history
            raise

    def git(self, *args: str, lines: Iterable[str] = ()) -> str:
        try:
            return self._text(args, lines)
        except OutputTooLarge:
            raise NoHistory(TOO_LONG) from None

    def _text(self, args: tuple[str, ...], lines: Iterable[str]) -> str:
        output, _ = self._run(args, _MAX_OUTPUT, lines)
        return output.decode("utf-8", errors="surrogateescape")

    def listing(self, trees: Iterable[str], path: str) -> Listing:
        """List the Markdown files below a folder in many commits' trees with one call.

        Git prints what differs between neighbours, so similar trees must be next to each other.
        """
        rows = list(dict.fromkeys(trees))
        empty = _EMPTY_TREES[len(rows[0])]
        rows = [empty, *(tree for tree in rows if tree != empty)]
        found = Listing({tree: place for place, tree in enumerate(rows)}, [set() for _ in rows])
        pairs = [f"{old} {new}" for old, new in zip(rows, rows[1:], strict=False)]
        if pairs:
            self._list(pairs, path, found)
        return found

    def _list(self, pairs: Sequence[str], path: str, found: Listing) -> None:
        options = ("--stdin", "-r", "-z", "--raw", "--no-abbrev", "--no-renames")
        safety = ("--no-ext-diff", "--no-textconv", "--ignore-submodules=none")
        spec = f":(literal){path}/"
        fields = self._fields(("diff-tree", *options, *safety, "--", spec), pairs)
        now: dict[str, dict[str, str | None]] = {}  # ID -> path -> blob
        place, touched = 0, set()
        for item in fields:
            while pair := _PAIR.match(item):
                self._put(found, place, touched, now)
                if place == len(pairs) or pair[1] != pairs[place]:
                    raise ValueError("unexpected Git tree output")
                place, touched, item = place + 1, set(), item[pair.end() :]
            if not item:
                continue
            name = next(fields, "")
            if not name.endswith(".md"):
                continue
            _, mode, _, blob, status = item.split(" ")
            id_ = record_id(name.rpartition("/")[2])
            touched.add(id_)
            files = now.setdefault(id_, {})
            if status == "D":
                files.pop(name, None)
            else:
                files[name] = blob if mode in _REGULAR else None
        self._put(found, place, touched, now)
        if place != len(pairs):
            raise ValueError("incomplete Git tree output")
        _oids(found.blobs())

    def _fields(self, args: tuple[str, ...], pairs: Sequence[str]) -> Iterator[str]:
        """Yield what Git prints for the pairs. Output too large for one call is read in parts."""
        try:
            output = self._text(args, pairs)
        except OutputTooLarge:
            if len(pairs) == 1:
                raise NoHistory(TOO_LONG) from None
            half = len(pairs) // 2
            yield from self._fields(args, pairs[:half])
            yield from self._fields(args, pairs[half:])
            return
        self._count(len(output))
        yield from output.split("\0")

    def _count(self, size: int) -> None:
        self.bytes += size
        if self.bytes > MAX_BYTES:
            raise NoHistory(TOO_LONG)

    def _put(
        self,
        found: Listing,
        place: int,
        touched: set[str],
        now: dict[str, dict[str, str | None]],
    ) -> None:
        self.time_left()
        for id_ in touched:
            rows = sorted(now[id_].items())
            found.put(place, id_, tuple((name.rpartition("/")[2], blob) for name, blob in rows))

    def fetch(self, blobs: Iterable[str]) -> None:
        """Read many record versions with few calls. One that is too large is not read."""
        wanted = [blob for blob in dict.fromkeys(blobs) if blob not in self._blobs]
        if not wanted:
            return
        rows = self.git("cat-file", "--batch-check", lines=wanted).splitlines()
        batch, size = [], 0
        for blob, row in zip(wanted, rows, strict=True):
            oid, kind, *rest = row.split(" ")
            if oid != blob:
                raise ValueError("unexpected Git object output")
            self._blobs[blob] = None
            if kind != "blob" or int(rest[0]) > _MAX_RECORD:
                continue
            if batch and size + int(rest[0]) > MAX_BATCH:
                self._read(batch, size)
                batch, size = [], 0
            batch.append((blob, int(rest[0])))
            size += int(rest[0])
        if batch:
            self._read(batch, size)

    def _read(self, batch: Sequence[tuple[str, int]], size: int) -> None:
        self._count(size)
        while batch:
            # Git stops at a version that is damaged. It stays unread, and the rest is asked again.
            batch = batch[self._read_some(batch) + 1 :]

    def _read_some(self, batch: Sequence[tuple[str, int]]) -> int:
        """Read versions up to the first damaged one, and return how many were read."""
        limit = sum(length + _MAX_HEADER for _, length in batch)
        lines = (blob for blob, _ in batch)
        data, status = self._run(("cat-file", "--batch"), limit, lines, (0, _DIED))
        start = 0
        for index, (blob, length) in enumerate(batch):
            head = f"{blob} blob {length}\n".encode("ascii")
            body = start + len(head)
            if data[start:body] != head or data[body + length : body + length + 1] != b"\n":
                if status == _DIED:
                    return index
                raise ValueError("unexpected Git object output")
            self._blobs[blob] = data[body : body + length]
            start = body + length + 1
        return len(batch)

    def text(self, blob: str) -> str:
        """Return one record version, or raise ValueError if it cannot be read."""
        self.time_left()
        self.fetch([blob])
        data = self._blobs[blob]
        if data is None:
            raise ValueError("cannot read this version")
        return data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
