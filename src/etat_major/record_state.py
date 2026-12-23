"""Tell which commit a workspace was read from, and whether its records differ from it.

``git status`` can run filter programs that a repository names in its own config, so it is not
used. The files are hashed here and compared with the blob IDs that HEAD holds. Whatever cannot
be compared is unknown (None), never unchanged.
"""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from etat_major.evidence_git import load_committed_files
from etat_major.localfiles import directory_names, entry_mode, open_directory, read_bytes

RECORD_FOLDERS = (
    "components",
    "decisions",
    "diagrams",
    "features",
    "milestones",
    "research",
    "tasks",
    "visions",
)
_RECORD_SUFFIXES = (".md", ".mmd", ".yaml")
_MAX_ENTRIES = 2000  # per directory, as in the workspace loader
_MAX_DEPTH = 4
_MAX_FILE_MIB = 1


@dataclass(frozen=True)
class RecordState:
    revision: str | None
    date: str | None
    changed: bool | None


UNKNOWN = RecordState(None, None, None)


def _blob_id(data: bytes, like: str) -> str:
    """Return Git's object ID for a file, with the hash the repository uses."""
    content = b"blob %d\0" % len(data) + data
    if len(like) == 64:
        return hashlib.sha256(content).hexdigest()
    return hashlib.sha1(content, usedforsecurity=False).hexdigest()


@dataclass
class _Comparison:
    blobs: Mapping[str, str | None]
    seen: set[str] = field(default_factory=set)
    changed: bool = False
    unsure: bool = False  # a file could not be compared
    cut: bool = False  # a folder was not listed in full, so a missing file proves nothing

    def folder(self, path: PurePosixPath, parent_fd: int, depth: int = 0) -> None:
        try:
            with open_directory(Path(path.name), parent_fd) as fd:
                names = directory_names(fd, _MAX_ENTRIES)
                self.cut |= len(names) > _MAX_ENTRIES
                for name in names[:_MAX_ENTRIES]:
                    self._entry(path / name, fd, depth)
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            self.cut = True

    def _entry(self, path: PurePosixPath, fd: int, depth: int) -> None:
        mode = os.stat(path.name, dir_fd=fd, follow_symlinks=False).st_mode
        if stat.S_ISDIR(mode):
            if depth < _MAX_DEPTH:
                self.folder(path, fd, depth + 1)
            else:
                self.cut = True
            return
        key = path.as_posix()
        if key not in self.blobs:
            self.changed |= path.suffix in _RECORD_SUFFIXES
            return
        self.seen.add(key)
        self._compare(path, self.blobs[key], fd)

    def _compare(self, path: PurePosixPath, blob: str | None, fd: int) -> None:
        try:
            data = read_bytes(Path(path.name), _MAX_FILE_MIB, dir_fd=fd)
        except (OSError, ValueError):
            self.unsure = True
            return
        if blob is None:
            self.unsure = True
        elif _blob_id(data, blob) != blob:
            # Git may be set to convert line ends, and then this file is unchanged to Git.
            converted = _blob_id(data.replace(b"\r\n", b"\n"), blob) == blob
            self.unsure |= converted
            self.changed |= not converted

    def result(self) -> bool | None:
        missing = not self.cut and bool(self.blobs.keys() - self.seen)
        if self.changed or missing:
            return True
        return None if self.unsure or self.cut else False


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


def load_record_state(workspace: Path) -> RecordState:
    root = Path(os.path.abspath(workspace))
    repo = _repository(root)
    if repo is None:
        return UNKNOWN
    prefix = PurePosixPath(root.relative_to(repo).as_posix())
    folders = tuple((prefix / name).as_posix() for name in RECORD_FOLDERS)
    head = load_committed_files(repo, folders)
    if head is None:
        return UNKNOWN
    comparison = _Comparison(head.blobs, changed=head.staged)
    try:
        with open_directory(root) as fd:
            for folder in folders:
                comparison.folder(PurePosixPath(folder), fd)
    except (OSError, ValueError):
        return UNKNOWN
    if not head.blobs:  # HEAD holds none of these records, so it is not their source
        return RecordState(None, None, comparison.result() or None)
    return RecordState(head.oid, head.date, comparison.result())
