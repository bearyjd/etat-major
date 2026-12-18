"""Shared input and output helpers for the read-only proposal commands.

A proposal is a bounded JSON file; the command prints a patch and writes nothing.
"""

import json
import re
from difflib import unified_diff
from pathlib import Path

from etat_major.localfiles import directory_names, open_directory, read_text_kib
from etat_major.research_brief import _contains_sensitive
from etat_major.roadmap_preview import _unique_object
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import safe
from etat_major.workspace import _DIRECTORY_LIMIT

MAX_TEXT = 1000
MAX_ENTRIES = 20


def read_proposal(path: Path, schema: str, required: set[str], optional: set[str]) -> dict:
    """Read a JSON object of at most 64 KiB with exactly the allowed top-level keys."""
    try:
        with open_directory(path.parent) as fd:
            text = read_text_kib(path, 64, dir_fd=fd)
    except (OSError, ValueError):
        raise TaskFileError(path, "file", "cannot read a regular JSON file up to 64 KiB") from None
    try:
        data = json.loads(text, object_pairs_hook=_unique_object)
    except json.JSONDecodeError as exc:
        raise TaskFileError(path, "json", f"invalid JSON at line {exc.lineno}") from None
    except (RecursionError, ValueError):
        raise TaskFileError(path, "json", "invalid JSON or duplicate key") from None
    if not isinstance(data, dict) or not required <= data.keys() <= required | optional:
        names = ", ".join(sorted(required))
        raise TaskFileError(path, "json", f"expected an object with {names}")
    if data["schema"] != schema:
        raise TaskFileError(path, "schema", f"expected {schema}")
    return data


def text_value(path: Path, field: str, value: object, *, prose: bool = True) -> str:
    """Return single-line safe text that passes the redaction check."""
    if (
        not isinstance(value, str)
        or len(value) > MAX_TEXT
        or not value.strip()
        or safe(value) != value
    ):
        raise TaskFileError(path, field, "expected single-line text up to 1000 characters")
    if _contains_sensitive(value, prose=prose):
        raise TaskFileError(path, field, "redaction check found sensitive content")
    return value


def object_list(
    path: Path, field: str, value: object, required: set[str], optional: set[str] = frozenset()
) -> list[dict]:
    """Return 1 to 20 objects that have the required keys and no keys beyond the optional."""
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_ENTRIES:
        raise TaskFileError(path, field, f"expected 1 to {MAX_ENTRIES} entries")
    for item in value:
        if not isinstance(item, dict) or not required <= item.keys() <= required | optional:
            raise TaskFileError(path, field, f"expected entries with {', '.join(sorted(required))}")
    return value


def record_names(workspace: Path, collection: str, source: Path) -> list[str]:
    """List the Markdown file names of a flat collection directory, bounded."""
    try:
        with open_directory(workspace) as root:
            try:
                with open_directory(Path(collection), root) as fd:
                    names = directory_names(fd, _DIRECTORY_LIMIT, stop_at_limit=True)
            except FileNotFoundError:
                return []
    except (OSError, ValueError):
        raise TaskFileError(source, collection, "cannot inspect the directory") from None
    if len(names) > _DIRECTORY_LIMIT:
        raise TaskFileError(source, collection, "directory exceeds the entry limit")
    return [name for name in names if name.endswith(".md")]


def used_ids(names: list[str]) -> set[str]:
    return {name[:-3].split("-", 1)[0] for name in names}


def next_free_id(names: list[str]) -> str:
    """Return the four-digit ID after the highest numeric prefix in use."""
    numbers = [int(i) for i in used_ids(names) if re.fullmatch(r"[0-9]{1,9}", i)]
    return f"{max(numbers, default=0) + 1:04d}"


def new_file_patch(target: str, text: str) -> str:
    """Render a patch that creates one file."""
    lines = unified_diff([], text.splitlines(keepends=True), "/dev/null", f"b/{target}")
    return f"diff --git a/{target} b/{target}\nnew file mode 100644\n" + "".join(lines)


def edit_patch(target: str, before: str, after: str) -> str:
    """Render a patch that changes one existing file."""
    lines = unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        f"a/{target}",
        f"b/{target}",
    )
    return f"diff --git a/{target} b/{target}\n" + "".join(lines)
