"""Read a pasted list, CSV export or JSON export into raw request rows, all bounded."""

import csv
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path

from etat_major.localfiles import open_directory, read_text
from etat_major.roadmap_preview import _unique_object
from etat_major.taskfile import TaskFileError

MAX_REQUESTS = 50  # the Discover page and export show this many findings of one record
MAX_RAW = 2000
_BULLET = re.compile(r"^\s*(?:[-*+]|[0-9]{1,4}[.)])(?:\s+|$)")
# Column or key names, most specific first. A "source" may be a URL or a plain name.
_TEXT = ("title", "request", "summary", "text")
_URL = ("url", "link")
_ORIGIN = ("source",)
_DATE = ("date", "created_at", "createdat", "created")


@dataclass(frozen=True)
class RawRequest:
    where: str  # "line 3" or "item 3", for error messages
    text: str
    url: str
    origin: str
    date: str


def _raw(path: Path, where: str, text: str, url: str, origin: str, date: str) -> RawRequest:
    values = [value.strip() for value in (text, url, origin, date)]
    if any(len(value) > MAX_RAW for value in values):
        raise TaskFileError(path, "request", f"{where}: a value is too long")
    if not values[1] and re.match(r"(?i)https?://", values[2]):
        values[1], values[2] = values[2], ""
    return RawRequest(where, *values)


def _pasted(path: Path, text: str) -> list[RawRequest]:
    rows = []
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        parts = _BULLET.sub("", line).split("|")
        if len(parts) > 3:
            raise TaskFileError(path, "request", f"line {number}: expected text | source | date")
        body, source, date = (*parts, "", "")[:3]
        rows.append(_raw(path, f"line {number}", body, "", source, date))
        if len(rows) > MAX_REQUESTS:
            break
    return rows


def _picked(path: Path, where: str, record: dict) -> RawRequest:
    def pick(names: tuple[str, ...]) -> str:
        for name in names:
            value = record.get(name)
            if value not in (None, ""):
                if not isinstance(value, str):
                    raise TaskFileError(path, "request", f"{where}: {name} must be text")
                return value
        return ""

    return _raw(path, where, pick(_TEXT), pick(_URL), pick(_ORIGIN), pick(_DATE))


def _require_text_column(path: Path, names: list[str]) -> None:
    if len(set(names)) != len(names):
        raise TaskFileError(path, "header", "a column or key is repeated")
    if not set(names) & set(_TEXT):
        raise TaskFileError(path, "header", "expected a title, request, summary or text column")


def _csv(path: Path, text: str) -> list[RawRequest]:
    reader = csv.reader(io.StringIO(text), strict=True)
    rows: list[RawRequest] = []
    try:
        header = [name.strip().lower() for name in next(reader, [])]
        if not header:
            return rows
        _require_text_column(path, header)
        for cells in reader:
            if not any(cell.strip() for cell in cells):
                continue
            where = f"line {reader.line_num}"
            if len(cells) != len(header):
                raise TaskFileError(path, "request", f"{where}: expected {len(header)} cells")
            rows.append(_picked(path, where, dict(zip(header, cells, strict=True))))
            if len(rows) > MAX_REQUESTS:
                break
    except csv.Error:
        raise TaskFileError(path, "csv", f"invalid CSV at line {reader.line_num}") from None
    return rows


def _json(path: Path, text: str) -> list[RawRequest]:
    try:
        data = json.loads(text, object_pairs_hook=_unique_object)
    except json.JSONDecodeError as exc:
        raise TaskFileError(path, "json", f"invalid JSON at line {exc.lineno}") from None
    except (RecursionError, ValueError):
        raise TaskFileError(path, "json", "invalid JSON or duplicate key") from None
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise TaskFileError(path, "json", "expected an array of objects")
    rows = []
    for number, item in enumerate(data[: MAX_REQUESTS + 1], 1):
        _require_text_column(path, [key.lower() for key in item])
        record = {key.lower(): value for key, value in item.items()}
        rows.append(_picked(path, f"item {number}", record))
    return rows


def read_requests(path: Path) -> list[RawRequest]:
    """Return 1 to 50 rows; the format follows the suffix: .csv, .json, else a list."""
    try:
        with open_directory(path.parent) as fd:
            text = read_text(path, 1, dir_fd=fd).removeprefix("\ufeff")
    except (OSError, ValueError) as exc:
        detail = exc.strerror if isinstance(exc, OSError) else "not UTF-8 text up to 1 MiB"
        raise TaskFileError(path, "file", detail or "cannot read requests") from None
    reader = {".csv": _csv, ".json": _json}.get(path.suffix.lower(), _pasted)
    rows = reader(path, text)
    if not rows:
        raise TaskFileError(path, "request", "expected at least one request")
    if len(rows) > MAX_REQUESTS:
        raise TaskFileError(path, "request", f"more than {MAX_REQUESTS} requests; split the file")
    return rows
