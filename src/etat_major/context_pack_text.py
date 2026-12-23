"""Quote untrusted record text for a context pack: redacted, escaped and bounded.

A quoted line always starts with ``>``, so record text can never read as a line that
État-major wrote.
"""

import re
from dataclasses import dataclass
from html import escape
from typing import Literal

from etat_major.planning_issues import planning_text
from etat_major.research_brief import _SENSITIVE, _contains_sensitive
from etat_major.text_safety import (
    _TOKEN,
    public_source_url,
    public_text,
    redact_escaped_locations,
    safe_field,
)

MAX_FIELD = 1000
MAX_REF = 128
_RAW_LIMIT = 2 * MAX_FIELD
_REDACTED = "[redacted]"
# The brief check reads `cli.py` as a host name and a long lowercase path as a key. Those two
# shapes stay readable. Extensions that are also country domains need a name without a dot.
_ORDINARY = re.compile(
    r"(?i:[\w-]+\.(?:cc|md|py|rs|sh)"
    r"|[\w.-]+\.(?:cfg|cpp|cs|css|csv|gradle|html|ini|java|js|json|jsx|kt|kts|lock|mmd|php|rb"
    r"|sql|svg|swift|toml|ts|tsx|txt|vue|xml|yaml|yml))"
    r"|[a-z]+(?:[_/-]+[a-z]+)+"
)
_CREDENTIAL_PREFIX = re.compile(r"(?i)(?:sk|gh[pousr]|github_pat|glpat|xox[baprs])[-_]")
# A match with one of these can be followed by the private part, so the rest of the line goes.
_OPEN_ENDED = re.compile(r"[\s:=/\\／∕]")
_WORD_REST = re.compile(r"\S*")

type Mode = Literal["prose", "ref", "url"]


@dataclass(frozen=True)
class Quote:
    lines: str  # empty when the text was withheld
    cut: bool = False


def shown_ref(ref: object) -> str:
    """Return a record reference or ID for use inside one of État-major's own lines."""
    return planning_text(str(ref), limit=MAX_REF, prose=False)


def _is_ordinary(match: re.Match[str]) -> bool:
    found = match[0]
    return bool(_ORDINARY.fullmatch(found)) and not _CREDENTIAL_PREFIX.match(found)


def _redact_line(line: str) -> str:
    parts, start = [], 0
    for match in _SENSITIVE.finditer(line):
        if match.start() < start or _is_ordinary(match):
            continue
        parts += [line[start : match.start()], _REDACTED]
        if _OPEN_ENDED.search(match[0]):
            return "".join(parts)
        start = _WORD_REST.match(line, match.end()).end()
    return "".join([*parts, line[start:]])


def _public_prose(value: str) -> str | None:
    """Redact what the research briefs refuse. Return None when some of it cannot be cut out."""
    public = redact_escaped_locations(public_text(value, scp_remotes=True))
    public = "\n".join(map(_redact_line, public.split("\n")))
    masked = _SENSITIVE.sub(lambda match: "name" if _is_ordinary(match) else match[0], public)
    return None if _contains_sensitive(masked, prose=True) else public


def _shorten(value: str) -> str:
    """Bound the work on a long value without cutting a word, which could hide a secret."""
    if len(value) <= _RAW_LIMIT:
        return value
    head = value[:_RAW_LIMIT]
    end = max(head.rfind(" "), head.rfind("\n"))
    return head[:end] if end > 0 else ""


def _public(value: str, mode: Mode) -> str | None:
    if mode == "url":
        url = public_source_url(value)
        return None if url is None or _TOKEN.search(url) else url
    if mode == "ref":  # built from checked references, whose colons are not remote names
        return public_text(value)
    return _public_prose(value)


def quote(value: str, mode: Mode = "prose") -> Quote:
    """Return the text as Markdown quote lines, or no lines when it is withheld."""
    head = _shorten(value.replace("\r\n", "\n").replace("\r", "\n"))
    public = _public(head, mode)
    if public is None or (value.strip() and not head.strip()):
        return Quote("")
    text = safe_field(public, multiline=mode == "prose").strip()
    cut = len(text) > MAX_FIELD or len(head) < len(value.rstrip())
    if len(text) > MAX_FIELD:
        text = text[:MAX_FIELD]
    text += "…" if cut else ""
    lines = escape(text, quote=False).split("\n")
    return Quote("\n".join(f"> {line}".rstrip() for line in lines), cut)
