"""Quote untrusted record text for a context pack: redacted, escaped and bounded.

A quoted line always starts with ``>``, so record text can never read as a line that
État-major wrote.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from html import escape
from typing import Literal
from unicodedata import category, normalize

from etat_major.planning_issues import planning_text
from etat_major.research_brief import _SENSITIVE_RUNS, _SENSITIVE_SHAPES
from etat_major.text_safety import (
    _TOKEN,
    public_source_url,
    public_text,
    redact_escaped_locations,
    safe_field,
)

MAX_FIELD = 1000
MAX_REF = 128
RAW_LIMIT = 2 * MAX_FIELD
_SHAPES = re.compile(_SENSITIVE_SHAPES, re.I | re.X)
_RUNS = tuple(re.compile(pattern, re.I | re.X) for pattern in _SENSITIVE_RUNS)
_REDACTED = "[redacted]"
_REST_REDACTED = "[redacted to the end of this text]"
# The brief check reads `cli.py` as a host name and a long lowercase path as a key. Those two
# shapes stay readable. Extensions that are also country domains need a name without a dot.
_FILE_NAME = re.compile(
    r"(?i:[\w-]+\.(?:cc|md|py|rs|sh)"
    r"|[\w.-]+\.(?:cfg|cpp|cs|css|csv|gradle|html|ini|java|js|json|jsx|kt|kts|lock|mmd|php|rb"
    r"|sql|svg|swift|toml|ts|tsx|txt|vue|xml|yaml|yml))"
)
_LONG_NAME = re.compile(r"[_/-]*[a-z]+(?:[_/-]+[a-z]+)+")
_LONG_WORD = re.compile(r"[a-z]{30}")  # no word of a name; it can be a key
_CREDENTIAL_PREFIX = re.compile(r"(?i)(?:sk|gh[pousr]|github_pat|glpat|xox[baprs])[-_]")
# These words announce a credential, whose value can be anywhere after them, also on a later
# line. The brief check needs the separator right after the word; `password`: and
# password.old: count here too.
_LABEL = re.compile(
    r"(?i)(?:pass(?:word|wd|phrase|code)|pwd|token|secret|credential|bearer"
    r"|(?:api|access|private)[-_/\s]*key)"
)
_NAME_REST = re.compile(r"[\w.-]*")
_LABEL_ENDS = re.compile(r"""[\w.-]*["'`*)\]]*\s*(?:[:=]|is\b)""")
# A match with one of these can be followed by the private part, so the rest of the line goes.
_OPEN_ENDED = re.compile(r"[\s:=/\\／∕]")
_VALUE_NEXT = re.compile(r"\s*(?:[:=]|is\b)")
_VALUE_IN_WORD = re.compile(r"\S*[:=]")
_WORD_REST = re.compile(r"\S*")
_LINE_REST = re.compile(r"[^\n]*")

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
    if _CREDENTIAL_PREFIX.match(found):
        return False
    if _FILE_NAME.fullmatch(found):
        return True
    if _LABEL.search(found) or _LONG_WORD.search(found):
        return False
    return bool(_LONG_NAME.fullmatch(found))


def _private_matches(
    value: str, ordinary: Callable[[re.Match[str]], bool] = _is_ordinary
) -> list[re.Match[str]]:
    """Return what the research briefs refuse, including matches that start inside another.

    Only the shapes are searched again from inside a match. Doing that for the runs would take
    quadratic time on a long one.
    """
    found = [match for pattern in _RUNS for match in pattern.finditer(value)]
    at = 0
    while match := _SHAPES.search(value, at):
        found.append(match)
        at = match.start() + 1
    return sorted((match for match in found if not ordinary(match)), key=re.Match.start)


def _labelled_start(value: str) -> int | None:
    """Return where the first credential word starts that a separator or ``is`` follows."""
    checked = 0
    for label in _LABEL.finditer(value):
        if label.end() <= checked:
            continue  # an earlier word of the same name has the same end
        if _LABEL_ENDS.match(value, label.end()):
            return label.start()
        checked = _NAME_REST.match(value, label.end()).end()
    return None


def _before_credential(value: str) -> str:
    """Return the text up to the first credential label, or all of it when there is none."""
    labelled = _labelled_start(value)
    starts = [labelled] if labelled is not None else []
    named = (match.start() for match in _private_matches(value) if _LABEL.search(match[0]))
    return value[: min([*starts, next(named, len(value))])]


def _redact_matches(value: str) -> str:
    parts, start = [], 0  # everything before start is handled
    for match in _private_matches(value):
        end = match.end()
        if match.start() >= start:
            parts += [value[start : match.start()], _REDACTED]
        elif end <= start and value[start : start + 1] in ("", "\n"):
            continue  # the rest of this line is gone already
        if _OPEN_ENDED.search(match[0]) or _VALUE_NEXT.match(value, end):
            start = max(start, _LINE_REST.match(value, end).end())
        elif end >= start:  # else an earlier match has taken the rest of this word
            rest = _LINE_REST if _VALUE_IN_WORD.match(value, end) else _WORD_REST
            start = rest.match(value, end).end()
    return "".join([*parts, value[start:]])


def _normalized(value: str) -> str:
    return "".join(char for char in normalize("NFKC", value) if category(char) != "Cf")


def _public_prose(value: str) -> str | None:
    """Redact what the research briefs refuse. Return None when some of it cannot be cut out."""
    kept, plain = _before_credential(value), _normalized(value)
    if _normalized(kept) != _before_credential(plain):
        return None  # a label only shows once look-alike or invisible characters are resolved
    public = _redact_matches(redact_escaped_locations(public_text(kept, scp_remotes=True)))
    for text in (public, _normalized(public)):
        if any(_private_matches(text)) or public_text(text, scp_remotes=True) != text:
            return None
    return public if kept == value else public + _REST_REDACTED


def _shorten(value: str) -> str:
    """Bound the work on a long value without cutting a word, which could hide a secret."""
    if len(value) <= RAW_LIMIT:
        return value
    head = value[:RAW_LIMIT]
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
