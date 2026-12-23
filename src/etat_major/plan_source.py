"""Read a Spec Kit or OpenSpec folder, bounded and without following symlinks.

Everything here is untrusted. A symlink, a special file, an oversized file, text that is
not UTF-8, control characters and Markdown that cannot be split are refused.
"""

import os
import re
import stat
from pathlib import Path
from unicodedata import category

from etat_major.localfiles import directory_names, open_relative_directory, read_text_kib
from etat_major.plan_markdown import Block, PlanSyntaxError, Section, flat, parse_sections
from etat_major.plan_private import announces_value, is_private, private_name, shown_path
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import public_text, safe

MAX_FILE_KIB = 256
MAX_TOTAL_KIB = 4096
MAX_ENTRIES = 2000
MAX_DEPTH = 8
MAX_TEXT = 1000
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def refusal(text: str, *, file_names: bool = True) -> str | None:
    """Say why text cannot be stored in a record field, or return None.

    With ``file_names`` off, the check is as strict as the one a research brief applies.
    """
    if not text.strip():
        return "it is empty"
    if len(text) > MAX_TEXT:
        return f"it is over {MAX_TEXT} characters"
    if safe(text) != text:
        return "it has control or formatting characters"
    if is_private(text, file_names=file_names):
        return "the redaction check found an address, absolute path or credential"
    return None


def storable_path(rel: str) -> bool:
    """Whether a source path can be written into a record as it is."""
    parts = rel.split("/")
    if not all(_NAME.fullmatch(part) for part in parts) or public_text(rel) != rel:
        return False
    return not any(private_name(part) for part in parts)


def _mark_after_labels(sections: list[Section]) -> list[Section]:
    """Mark each heading and block whose text comes right after a credential label.

    A heading may stand inside a list item, and the rest of that item still belongs to the
    section before it. The parts are therefore read by their place in the source.
    """
    parts = [part for section in sections for part in (section, *flat(section.blocks))]
    announced = False
    for part in sorted(parts, key=lambda part: part.place):
        text = part.text if isinstance(part, Block) else part.title
        box = part.checkbox if isinstance(part, Block) else None
        # An empty item, also one with a checkbox, or a code block does not end the label.
        if (box[1] if box else text).strip():
            part.after_label = announced
            announced = announces_value(text)
    return sections


class PlanFolder:
    """A plan's root folder, read through one open directory descriptor."""

    def __init__(self, path: Path, fd: int) -> None:
        self.path = path
        self.fd = fd
        self.read_bytes = 0
        self.seen = 0

    def error(self, rel: str, message: str) -> TaskFileError:
        return TaskFileError(self.path, "plan", f"{shown_path(rel, limit=200)}: {message}")

    def entries(self, rel: str) -> dict[str, str]:
        """Map each entry name to dir, file, symlink or other. Missing folders are refused."""
        try:
            with open_relative_directory(Path(rel), self.fd) as fd:
                names = directory_names(fd, MAX_ENTRIES, stop_at_limit=True)
                if len(names) > MAX_ENTRIES:
                    raise self.error(rel, f"folder exceeds {MAX_ENTRIES} entries")
                modes = {n: os.stat(n, dir_fd=fd, follow_symlinks=False).st_mode for n in names}
        except (OSError, ValueError) as exc:
            if isinstance(exc, TaskFileError):
                raise
            raise self.error(rel, "cannot read the folder, or it is a symlink") from None
        return {name: _kind(mode) for name, mode in modes.items()}

    def files(self, rel: str, depth: int = 0) -> list[str]:
        """List every file below a folder of the plan, refusing links and special files."""
        if depth > MAX_DEPTH:
            raise self.error(rel, f"folders are nested more than {MAX_DEPTH} deep")
        found = []
        for name, kind in self.entries(rel).items():
            child = f"{rel}/{name}"
            self.seen += 1
            if self.seen > MAX_ENTRIES:
                raise self.error(rel, f"the plan exceeds {MAX_ENTRIES} entries; use --only")
            if kind in ("symlink", "other"):
                raise self.error(child, "expected a regular file or folder, not a link")
            found += self.files(child, depth + 1) if kind == "dir" else [child]
        return found

    def sections(self, rel: str) -> list[Section]:
        """Read one Markdown file and split it into sections."""
        path = Path(rel)
        try:
            with open_relative_directory(path.parent, self.fd) as fd:
                text = read_text_kib(Path(path.name), MAX_FILE_KIB, dir_fd=fd)
        except (OSError, ValueError):
            message = f"cannot read a regular UTF-8 file up to {MAX_FILE_KIB} KiB"
            raise self.error(rel, message) from None
        self.read_bytes += len(text.encode())
        if self.read_bytes > MAX_TOTAL_KIB * 1024:
            raise self.error(rel, f"the plan exceeds {MAX_TOTAL_KIB} KiB of text; use --only")
        text = text.removeprefix("\ufeff")
        if any(category(char) == "Cc" and char not in "\n\t" for char in text):
            raise self.error(rel, "the file has control characters")
        try:
            return _mark_after_labels(parse_sections(text))
        except (PlanSyntaxError, RecursionError) as exc:
            detail = str(exc) if isinstance(exc, PlanSyntaxError) else "nested too deeply"
            raise self.error(rel, detail) from None


def _kind(mode: int) -> str:
    if stat.S_ISLNK(mode):
        return "symlink"
    if stat.S_ISDIR(mode):
        return "dir"
    return "file" if stat.S_ISREG(mode) else "other"
