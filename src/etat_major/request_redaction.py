"""Remove personal data from imported request text. Best effort, not a privacy guarantee.

Email addresses, @handles, phone numbers and IPv4 addresses are replaced, then the usual
location and token redaction runs. A person's name or a spelled-out address is not
recognised, so the printed patch still has to be read before it is applied.
"""

import re
from unicodedata import category, normalize
from urllib.parse import unquote, urlsplit, urlunsplit

from etat_major.text_safety import public_text

_EMAIL = re.compile(r"(?i)(?:mailto:)?[\w.+%'-]+?(?:@|%40)[\w-]+(?:\.[\w-]+)*")
_HANDLE = re.compile(r"(?<![\w@])@[\w-]{2,}")
_PHONE = re.compile(
    r"(?<![\w.])\+\d[\d ().-]{6,}\d"
    r"|(?<![\w.-])(?:\(\d{3}\) ?|\d{3}[ .-])\d{3}[ .-]\d{4}(?![\w-])"
)
_ADDRESS = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_PATTERNS = (
    ("[redacted email]", _EMAIL),
    ("[redacted handle]", _HANDLE),
    ("[redacted phone]", _PHONE),
    ("[redacted address]", _ADDRESS),
)
_BRACKETED = re.compile(r"<(\[redacted [a-z]+\])>")


def normalized(value: str) -> str:
    """Fold look-alike characters and drop invisible ones, so they cannot hide a match."""
    return "".join(c for c in normalize("NFKC", value) if category(c) != "Cf")


def redact_personal(value: str) -> str:
    for placeholder, pattern in _PATTERNS:
        value = pattern.sub(placeholder, value)
    return _BRACKETED.sub(r"\1", public_text(value))


def _clean(part: str) -> bool:
    decoded = normalized(unquote(unquote(part)))
    return redact_personal(decoded) == decoded


def redact_url(url: str) -> str | None:
    """Return the URL without a query or fragment that holds personal data, or None."""
    parts = urlsplit(url)
    path = normalized(unquote(unquote(f"{parts.netloc}{parts.path}")))
    if _EMAIL.search(path) or _PHONE.search(path):
        return None
    if _clean(parts.query) and _clean(parts.fragment):
        return url
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
