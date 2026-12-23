"""Remove personal data from imported request text. Best effort, not a privacy guarantee.

Email addresses, @handles, phone numbers and IPv4 addresses are replaced, then the usual
location and token redaction runs. What is not recognised is listed in
docs/contracts/research-decision-proposals.md, so the printed patch still has to be read.

A source URL is judged by narrower rules than text, so that numeric IDs in it survive.
"""

import re
from html import unescape
from unicodedata import category, normalize
from urllib.parse import unquote, urlsplit, urlunsplit

from etat_major.text_safety import public_text

# The lookbehind starts a match only at the start of a run, which also keeps it linear.
_EMAIL = re.compile(
    r"""(?i)(?<![^\s<>()\[\],;:"@])(?:mailto:)?
    (?:"[^"\r\n]{0,64}"|[^\s<>()\[\],;:"@]+?)
    (?:@|%40)(?:\[[^\]\s]{1,64}\]|[\w-]+(?:\.[\w-]+)*)""",
    re.VERBOSE,
)
# Dots inside a handle belong to it (`@jane.bsky.social`); a closing full stop does not.
_HANDLE = re.compile(r"(?<![\w@])@(?:[\w-]|(?<=[\w-])\.+(?=[\w-])){2,}")
_ADDRESS = re.compile(r"(?<!\d)(?<!\d\.)(?:\d{1,3}\.){3}\d{1,3}(?!\.?\d)")
_SEPARATORS = " .\\-/()\u2010-\u2015\u2212"
# A run of digits and separators; `_phone` decides whether it is a number.
_PHONE = re.compile(rf"(?<![\w+])\(?\+?\(?\d(?:\d|[{_SEPARATORS}]{{1,3}}(?=\d|\())*")
_DATES = re.compile(
    r"(?<!\d)((?:19|20)\d\d-\d\d-\d\d(?: \d\d(?=:))?|\d\d[./-]\d\d[./-](?:19|20)\d\d)(?!\d)"
)
_EDGES = " .-/\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
_MIN_DIGITS, _MIN_PLUS_DIGITS = 9, 7

_URL_EMAIL = re.compile(r"(?i)(?<![\w.+%'-])[\w.+%'-]+?(?:@|%40)[\w-]+(?:\.[\w-]+)*")
# In a URL only `+`, a leading 0 or the 3-3-4 layout mark a number; other digits are IDs.
_URL_PHONE = re.compile(
    r"(?<![\w.])\+\d[\d ().-]{6,}\d"
    r"|(?<![\w.+-])0(?:[ .-]?\d){8,14}(?!\w)"
    r"|(?<![\w.-])(?:\(\d{3}\) ?|\d{3}[ .-])\d{3}[ .-]\d{4}(?![\w-])"
)
_URL_IN_TEXT = re.compile(r"""(?i)(?<![\w.+-])(?!file:)[a-z][a-z0-9+.-]*://[^\s"'<>]+""")
_ENTITY = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|commat|period|plus);")
_BRACKETED = re.compile(r"<(\[redacted [a-z]+\])>")


def _character(match: re.Match[str]) -> str:
    """Decode an entity that stands for printable ASCII; angle brackets stay as written."""
    char = unescape(match[0])
    return char if " " <= char <= "~" and char not in "<>" else match[0]


def _number(chunk: str) -> str:
    core = chunk.strip(_EDGES)
    digits = sum(c.isdigit() for c in core)
    plus = core.startswith(("+", "(+"))
    if digits < (_MIN_PLUS_DIGITS if plus else _MIN_DIGITS):
        return chunk
    return chunk.replace(core, "[redacted phone]")


def _phone(match: re.Match[str]) -> str:
    """Redact the parts of a digit run that are numbers, keeping any dates in it."""
    parts = _DATES.split(match[0])
    return "".join(part if i % 2 else _number(part) for i, part in enumerate(parts))


def normalized(value: str) -> str:
    """Fold look-alike characters and drop invisible ones, so they cannot hide a match."""
    return "".join(c for c in normalize("NFKC", value) if category(c) != "Cf")


def redact_personal(value: str) -> str:
    value = _ENTITY.sub(_character, value)
    # A whole URL goes first: a placeholder inside one would leave its tail behind.
    value = _URL_IN_TEXT.sub("[redacted location]", value)
    value = _EMAIL.sub("[redacted email]", value)
    value = _HANDLE.sub("[redacted handle]", value)
    value = _ADDRESS.sub("[redacted address]", value)
    value = _PHONE.sub(_phone, value)
    return _BRACKETED.sub(r"\1", public_text(value))


def _clean(part: str) -> bool:
    decoded = normalized(unquote(unquote(part)))
    patterns = (_URL_EMAIL, _HANDLE, _URL_PHONE, _ADDRESS)
    return not any(p.search(decoded) for p in patterns) and public_text(decoded) == decoded


def redact_url(url: str) -> str | None:
    """Return the URL without a query or fragment that holds personal data, or None."""
    parts = urlsplit(url)
    path = normalized(unquote(unquote(f"{parts.netloc}{parts.path}")))
    if _URL_EMAIL.search(path) or _URL_PHONE.search(path):
        return None
    if _clean(parts.query) and _clean(parts.fragment):
        return url
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
