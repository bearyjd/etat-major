"""Format untrusted values for plain-text output and diagnostics."""

import re
from collections.abc import Iterable
from unicodedata import category
from urllib.parse import urlsplit, urlunsplit

_ESCAPED_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp", "Co", "Cs", "Cn"})
_SPACING = re.compile(r"[ \t\r\n]+")


def is_control(char: str) -> bool:
    return category(char) in {"Cc", "Cf"}


_INVISIBLE_RANGES = (
    (0x034F, 0x034F),  # combining grapheme joiner
    (0x115F, 0x1160),  # Hangul choseong and jungseong fillers
    (0x17B4, 0x17B5),  # Khmer inherent vowels
    (0x180B, 0x180F),  # Mongolian free variation selectors and vowel separator
    (0x2800, 0x2800),  # braille blank
    (0x3164, 0x3164),  # Hangul filler
    (0xFE00, 0xFE0E),  # variation selectors (U+FE0F stays for emoji)
    (0xFFA0, 0xFFA0),  # halfwidth Hangul filler
    (0xE0100, 0xE01EF),  # variation selectors supplement
)


def is_invisible(char: str) -> bool:
    """Whether a character renders as nothing yet is not escaped by ``safe``."""
    if char != " " and category(char) == "Zs":
        return True  # NBSP, en/em spaces, ideographic space and the like
    codepoint = ord(char)
    return any(low <= codepoint <= high for low, high in _INVISIBLE_RANGES)


def _escape(char: str) -> str:
    if category(char) not in _ESCAPED_CATEGORIES:
        return char
    codepoint = ord(char)
    return rf"\u{codepoint:04x}" if codepoint <= 0xFFFF else rf"\U{codepoint:08x}"


def safe(value: object, *, limit: int | None = None) -> str:
    """Escape unsafe terminal characters and optionally bound the escaped output."""
    return _bounded(map(_escape, str(value)), limit)


def safe_field(value: str, *, multiline: bool = False, limit: int | None = None) -> str:
    """Escape a view or export field, handling line breaks. Never use for terminal output.

    A single-line field turns each spacing run that holds a tab, CR or LF into one
    space and trims it. A multiline field keeps line feeds and writes CRLF and CR as
    LF. Every other character is escaped as by ``safe``.
    """
    if not multiline:
        return safe(_one_line(value), limit=limit)
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    return _bounded((char if char == "\n" else _escape(char) for char in text), limit)


def _one_line(value: str) -> str:
    # Explicit characters only: str.split and \s would also swallow U+0085 and U+2028.
    joined = _SPACING.sub(lambda run: run[0] if not run[0].strip(" ") else " ", value)
    return joined.strip(" ")


def _bounded(escaped: Iterable[str], limit: int | None) -> str:
    if limit is None:
        return "".join(escaped)
    if limit <= 0:
        return ""
    parts, size = [], 0
    for part in escaped:
        if size + len(part) > limit:
            if size == limit:
                parts.pop()
            parts.append("…")
            break
        parts.append(part)
        size += len(part)
    return "".join(parts)


def bounded_repr(value: object) -> str:
    """Quote at most 80 source characters for display in a diagnostic."""
    if isinstance(value, str):
        return repr(value[:80]) + ("…" if len(value) > 80 else "")
    if value is not None and not isinstance(value, (bool, int, float)):
        return f"<{type(value).__name__[:78]}>"
    representation = repr(value)
    return representation[:80] + ("…" if len(representation) > 80 else "")


# These strings are free-form prose. Typed source URLs and HTTP route paths use their
# own contracts and bypass this filter.
_PRIVATE_LOCATION = re.compile(
    r"""(?ix)
    (?<![\w.+-])(?:[a-z][a-z0-9+.-]*://|[\w.+-]+@[\w.-]+:)
    [^\s"'<>]+
    | (?<![\w.+-])[\w.+-]+@(?!v?\d{1,3}(?:\.\d{1,3}){0,2}x?/)
        (?=[\w.-]*[a-z]|\d{1,3}(?:\.\d{1,3}){3}/)[\w.-]+/[^\s"'<>]*
    | (?<![^\W_])(?<!/)(?:[a-z]:[\\/]|\\\\|~(?:[a-z_][\w.-]*)?[\\/]
        |(?<!_)/|/(?=(?:home|users|root|srv|var|etc|opt|tmp|mnt|private|volumes)/))[^\s"'<>]+
    """
)

# Where an absolute or home path starts. Such a path may hold spaces, so its
# end is unknown and everything up to a closing quote or the line end goes.
# "//" and "/*" are left out so that source comments keep their text.
_PATH_START = re.compile(
    r"""(?ix)
    (?<![^\W_])(?<!/)(?:[a-z]:[\\/]|\\\\|~(?:[a-z_][\w.-]*)?[\\/]|file:(?=/)
        |(?<![_.)}*])/(?![/*])|/(?=(?:home|users|root|srv|var|etc|opt|tmp|mnt|private|volumes)/))
    [^\s"'<>]+
    """
)
_REST_OF_LINE = re.compile(r"[^\r\n]*")
# How far back an opening quote is looked for. Beyond it the whole line goes.
_OPENER_REACH = 256
_CLOSERS = {'"': '"', "'": "'", "`": "`", "<": ">"}

# Best effort for well-known credential prefixes. This is not secret scanning.
_TOKEN = re.compile(
    r"""(?x)
    (?<![^\W_])
    (?:
        gh[pousr]_(?:[A-Za-z0-9]{20,}|[A-Za-z0-9]{4,}(?!_?[A-Za-z0-9]))
        | (?:github_pat_|sk-ant-)[A-Za-z0-9_-]{4,}
        | (?:glpat-|xox[abprs]-)[A-Za-z0-9_-]{8,}
        | sk-(?:proj-)?(?=[A-Za-z_-]{0,64}[0-9])[A-Za-z0-9_-]{16,}
        | AKIA[0-9A-Z]{16,}
    )
    """
)


_SCP_REMOTE = re.compile(
    r"""(?ix)
    (?<![\w./+-])(?:[\w.+-]+@)?
    (?:
        (?:[\w-]+\.)+[\w-]+: | \[[0-9a-f:.]+\]:
        | [\w-]+:(?=[^\s"'<>:]*/|[^\s"'<>:]*\.git(?:$|[\s"'<>),.;]))
    )
    [^\s"'<>:]+
    """
)


_REDACTED = "[redacted location]"
# Matching existing placeholders keeps one whole when another span cuts into it.
_PLACEHOLDER = re.compile(re.escape(_REDACTED))


def _spans(value: str, patterns: tuple[re.Pattern[str], ...]) -> list[tuple[int, int]]:
    return [match.span() for pattern in patterns for match in pattern.finditer(value)]


def _path_end(value: str, start: int, seen: int) -> int:
    """Return where a path starting at ``start``, known to reach ``seen``, ends.

    That is its closing quote, else the line end. A quote followed by a letter or
    digit is read as part of the name, as in ``O'Brien``.
    """
    opened, floor = start - 1, max(-1, start - _OPENER_REACH)
    while opened > floor and value[opened] not in " \t\r\n" and value[opened] not in _CLOSERS:
        opened -= 1
    closer = _CLOSERS.get(value[opened]) if opened > floor else None
    if closer:
        # Stop at whichever comes first, so a long line is not rescanned per path.
        found = re.compile(rf"{re.escape(closer)}(?!\w)|[\r\n]").search(value, start)
        return max(seen, found.start()) if found else max(seen, len(value))
    return _REST_OF_LINE.match(value, seen).end()


def _path_spans(value: str) -> list[tuple[int, int]]:
    """Cover each path, including a scheme-less one after ``host:``."""
    spans, covered = [], 0
    for match in _PATH_START.finditer(value):
        if match.start() >= covered:
            covered = _path_end(value, match.start(), match.end())
            spans.append((match.start(), covered))
    return spans


def _redact(value: str, spans: list[tuple[int, int]]) -> str:
    """Replace each run of overlapping or touching spans with one placeholder."""
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    parts, kept_from = [], 0
    for start, end in merged:
        parts += [value[kept_from:start], _REDACTED]
        kept_from = end
    return "".join([*parts, value[kept_from:]])


def public_text(value: str, *, scp_remotes: bool = False) -> str:
    # Every pattern reads the original text, never another pattern's placeholder.
    patterns = (_PLACEHOLDER, _PRIVATE_LOCATION, _TOKEN)
    found = _spans(value, (*patterns, _SCP_REMOTE) if scp_remotes else patterns)
    return _redact(value, found + _path_spans(value))


def redact_escaped_locations(value: str) -> str:
    """Also redact what reads as one location once ``safe`` has escaped the value.

    An escape such as ``\\u000a`` joins the words around it. Matches found in that
    form are mapped back by position, so the value itself is never rewritten.
    """
    parts = [_escape(char) for char in value]
    owner = [index for index, part in enumerate(parts) for _ in part]
    found = _spans("".join(parts), (_PLACEHOLDER, _PRIVATE_LOCATION, _SCP_REMOTE, _TOKEN))
    spans = [(owner[start], owner[end - 1] + 1) for start, end in found]
    # A path ends on the original line holding its last match, never on a later one.
    covered = 0
    for match in _PATH_START.finditer("".join(parts)):
        start, seen = owner[match.start()], owner[match.end() - 1] + 1
        if seen > covered:
            covered = _path_end(value, start, seen)
            spans.append((start, covered))
    return _redact(value, spans)


def public_source_url(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    authority = parts.netloc.rsplit("@", 1)[-1]
    if not authority or "\\" in authority:
        return None
    return safe(urlunsplit((parts.scheme, authority, parts.path, "", "")))
