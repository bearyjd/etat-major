"""Turn a list or export of feature requests into an unreviewed research record patch.

Nothing is written. Every request is a finding with `evidence: unverified`. One with a
URL and a date is sourced; any other is unsourced. Nothing is grouped or linked here.
"""

import re
from datetime import date
from pathlib import Path
from unicodedata import category
from urllib.parse import urlsplit

import yaml
from pydantic import ValidationError

from etat_major.proposal_input import new_file_patch, next_free_id, record_names, used_ids
from etat_major.records import Finding, Request, ResearchArtifact, Source
from etat_major.request_redaction import normalized, redact_personal, redact_url
from etat_major.request_rows import RawRequest, read_requests
from etat_major.taskfile import TaskFileError

MAX_REQUEST_TEXT = 500
MAX_ORIGIN = 120
# A date, or a timestamp whose date part is kept.
_DATE = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2})(?:[T ][0-9:.+ Z-]*(?:UTC)?)?")


def _line(path: Path, where: str, field: str, value: str, limit: int) -> str:
    """Return one line of redacted text, or refuse it."""
    value = re.sub(r"[ \t\r\n]+", " ", normalized(value)).strip()
    if any(category(c) in {"Cc", "Cs", "Co", "Cn", "Zl", "Zp"} for c in value):
        raise TaskFileError(path, field, f"{where}: unsafe characters are forbidden")
    value = redact_personal(value)
    if "<" in value or ">" in value:
        raise TaskFileError(path, field, f"{where}: angle brackets are forbidden")
    if len(value) > limit:
        raise TaskFileError(path, field, f"{where}: longer than {limit} characters")
    return value


def _date(path: Path, where: str, value: str) -> date | None:
    if not value:
        return None
    match = _DATE.fullmatch(value)
    try:
        return date.fromisoformat(match[1] if match else "")
    except ValueError:
        raise TaskFileError(path, "date", f"{where}: expected a YYYY-MM-DD date") from None


def _url(path: Path, where: str, value: str) -> str | None:
    if not value:
        return None
    try:
        parts = urlsplit(value)
        credentials = parts.username is not None or parts.password is not None
    except ValueError:
        raise TaskFileError(path, "url", f"{where}: invalid URL") from None
    if credentials:
        raise TaskFileError(path, "url", f"{where}: source URL must not contain credentials")
    if any(c.isspace() or c in "<>" or category(c)[0] == "C" for c in value):
        raise TaskFileError(path, "url", f"{where}: invalid URL")
    return redact_url(value)


def _finding(path: Path, number: int, row: RawRequest) -> Finding:
    text = _line(path, row.where, "text", row.text, MAX_REQUEST_TEXT)
    if not text:
        raise TaskFileError(path, "text", f"{row.where}: a request needs text")
    url = _url(path, row.where, row.url)
    origin = _line(path, row.where, "source", row.origin, MAX_ORIGIN) or None
    if row.url and url is None and origin is None:
        origin = "[redacted source]"
    when = _date(path, row.where, row.date)
    try:
        return Finding(
            id=f"f{number}",
            text=text,
            source=url,
            source_date_missing=True if url and not when else None,
            evidence="unverified",
            request=Request(origin=origin, requested_on=when),
        )
    except ValidationError:
        raise TaskFileError(path, "url", f"{row.where}: expected an HTTP(S) URL") from None


def _render(path: Path, record_id: str) -> str:
    findings = [_finding(path, n, row) for n, row in enumerate(read_requests(path), 1)]
    sources = {}
    for finding in findings:
        key = (finding.source, finding.request.requested_on)
        if all(key):
            sources[key] = Source(url=key[0], date=key[1])
    record = ResearchArtifact(
        id=record_id,
        title="Imported feature requests",
        status="unreviewed",
        provenance="human",
        sources=tuple(sources.values()),
        findings=tuple(findings),
    )
    fields = record.model_dump(mode="json", exclude_none=True)
    metadata = yaml.safe_dump(fields, sort_keys=False, allow_unicode=True)
    return f"---\n{metadata}---\n"


def request_patch(source: Path, workspace: Path, record_id: str | None) -> str:
    """Return the patch that adds the requests as one new record."""
    names = record_names(workspace, "research", source)
    if record_id is None:
        record_id = next_free_id(names)
    elif not re.fullmatch(r"[0-9]{4}", record_id):
        raise TaskFileError(source, "id", "expected four ASCII digits")
    elif record_id in used_ids(names):
        name = Path(f"{record_id}-feature-requests.md")
        raise TaskFileError(name, "id", "a research file with this ID already exists")
    text = _render(source, record_id)
    return new_file_patch(f"research/{record_id}-feature-requests.md", text)
