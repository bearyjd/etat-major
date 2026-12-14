"""Rewrite only the changed top-level keys of a record's YAML frontmatter.

Every other line, including comments, flow lists and quoting, stays as written, so a
proposal patch shows just the change. The result is parsed again and compared with the
intended values, so a rewrite that did not mean what was asked is refused.
"""

import re
from pathlib import Path
from typing import Any

import yaml

from etat_major.taskfile import TaskFileError, split_frontmatter

_OPEN = re.compile(r"\A---[ \t]*\n")
_CLOSE = re.compile(r"^---[ \t]*(?:\n|\Z)", re.MULTILINE)


def _block(key: str, value: Any) -> list[str]:
    dumped = yaml.safe_dump(
        {key: value}, sort_keys=False, allow_unicode=False, width=2**20, default_flow_style=False
    )
    return dumped.splitlines(keepends=True)


def _continues(lines: list[str], index: int) -> bool:
    """Whether the next line after a column-zero comment still belongs to the block."""
    for line in lines[index + 1 :]:
        if line.strip() == "" or line.startswith("#"):
            continue
        return line[0] in " \t" or line.startswith("- ")
    return False


def _span(lines: list[str], key: str) -> tuple[int, int] | None:
    """Return the line range of a top-level key and its nested lines."""
    start = next(
        (i for i, line in enumerate(lines) if re.match(rf"{re.escape(key)}[ \t]*:", line)), None
    )
    if start is None:
        return None
    end = start + 1
    while end < len(lines):
        line = lines[end]
        if line.strip() == "" or line[0] in " \t" or line.startswith("- "):
            end += 1
        elif line.startswith("#") and _continues(lines, end):
            end += 1
        else:
            break
    # Blank lines after the block belong to what follows it.
    while end > start + 1 and lines[end - 1].strip() == "":
        end -= 1
    return start, end


def edit_frontmatter(text: str, path: Path, changes: dict[str, Any]) -> str:
    """Return the text with `changes` applied; a value of None removes the key."""
    opening = _OPEN.match(text)
    if opening is None:
        raise TaskFileError(path, "frontmatter", "expected LF line endings and frontmatter")
    closing = _CLOSE.search(text, opening.end())
    if closing is None:
        raise TaskFileError(path, "frontmatter", "missing or unclosed YAML frontmatter")
    lines = text[opening.end() : closing.start()].splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    for key, value in changes.items():
        span = _span(lines, key)
        new = [] if value is None else _block(key, value)
        if span is not None:
            # Keep the list indentation the file already uses.
            old = next(
                (ln for ln in lines[span[0] + 1 : span[1]] if ln.strip().startswith("- ")), ""
            )
            indent = old[: len(old) - len(old.lstrip())]
            if indent:
                new = [new[0], *(indent + ln for ln in new[1:])]
        if span is None:
            lines.extend(new)
        else:
            lines[span[0] : span[1]] = new
    result = text[: opening.end()] + "".join(lines) + text[closing.start() :]
    before, _ = split_frontmatter(text, path)
    after, _ = split_frontmatter(result, path)
    expected = {k: v for k, v in {**before, **changes}.items() if v is not None}
    if after != expected:
        raise TaskFileError(path, "frontmatter", "could not apply the change safely")
    return result
