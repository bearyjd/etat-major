"""Which source of a finding an agent may be asked to open, and what the prompt shows of it.

The check is best effort. A doubtful address is withheld: then only the person can confirm it.
"""

import re
from ipaddress import ip_address
from typing import Literal
from urllib.parse import unquote, urlsplit

from etat_major.records import Finding, ResearchArtifact
from etat_major.research_brief import _SENSITIVE_RUNS
from etat_major.text_safety import _TOKEN, safe

# open: the whole address is shown. withheld: it may be private, so only a person can confirm it.
# undated: the address is shown, but the finding stays unsourced until a person opens the page.
# none: the finding has no address or its research is superseded, so nothing can confirm it.
Access = Literal["open", "withheld", "undated", "none"]
MAX_ADDRESS = 4096  # also keeps the patterns below fast
_PRIVATE_NAME = re.compile(
    r"""(?x)
    (?:^|\.)(?:internal|intranet|intra|corp|lan|localdomain)(?:\.|$)
    | (?:^|\.)(?:localhost|local|home|private|arpa|test|invalid|box|onion)$
    | (?:^|\.)(?:ts\.net|nip\.io|sslip\.io)$
    | (?:^|[.-])\d{1,3}(?:[.-]\d{1,3}){3}(?:[.-]|$)   # an IP address inside a name
    """
)
_PUBLIC_END = re.compile(r"\.(?:[^\W\d_]{2,}|xn--[a-z0-9-]+)$")
_ADDRESS = re.compile(r"([a-z][a-z0-9+.-]*):/+([^/?#&\s]*)", re.I)
# A key and its value in a query, a fragment, path parameters or an address inside an address.
_PAIR = re.compile(r"[;&?#]([^=;&?#/]+)=([^;&#]*)")
_SECRET_KEY = re.compile(
    r"(?:access|auth|api|id|refresh|session|csrf|secret|security|share|user|x)?[_.-]?token$"
    r"|secret|passw|signature|credential|jwt|sess(?:ion)?_?id|saml|ticket$|(?:api|access|subscription|private)[_.-]?key"
    r"|(?:^|[_.-])(?:pass|pwd|sid|sig|invite|otp)$",
    re.I,
)
# Names that are also ordinary words. They count when the value looks made up by a machine.
_DOUBTFUL_KEY = re.compile(r"(?:^|[_.-])(?:key|code|auth|session|token|share|hash)$", re.I)
_MACHINE_VALUE = re.compile(
    r"(?=\D*\d)(?=[^a-zA-Z]*[a-zA-Z])\S{6,}|(?=[^a-z]*[a-z])(?=[^A-Z]*[A-Z])\S{12,}|\d{12,}"
)
_SECRET_TEXT = re.compile(
    r"""(?ix)
    \beyJ[\w-]{8,}\.[\w-]+
    | \bAIza[\w-]{30,}
    | \b[prs]k_(?:live|test)_\w+
    | //hooks\.slack\.com/ | /api/webhooks/
    | (?<![\d.])(?:10|127|169\.254|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2,3}(?![\d.])
    | [\w-]\.(?:internal|intranet|corp|lan|local)(?![\w-])
    | [\w.+-]+@(?:[\w-]+\.)+[a-z]{2,}(?![\w-])
    """
)


# The labelled and vendor credential formats of the general redaction check.
_CREDENTIAL = re.compile("|".join((_SENSITIVE_RUNS[0], _SENSITIVE_RUNS[2])), re.I | re.X)


def _public_host(netloc: str) -> bool:
    if "@" in netloc or "%" in netloc:
        return False
    host = re.sub("[。．｡]", ".", urlsplit(f"//{netloc}").hostname or "").rstrip(".")
    try:
        return ip_address(host).is_global
    except ValueError:
        # Browsers also read 127.1 and 0x7f.0.0.1 as numbers, so a name must end in letters.
        return _PUBLIC_END.search(host) is not None and _PRIVATE_NAME.search(host) is None


def _decoded(source: str) -> str | None:
    """The address with every layer of percent-encoding removed, or None when it has too many."""
    for _ in range(4):
        text = unquote(source)
        if text == source:
            return text
        source = text
    return None


def _secret_pair(key: str, value: str) -> bool:
    key = key.strip().removesuffix("[]")
    if _SECRET_KEY.search(key):
        return True
    return bool(_DOUBTFUL_KEY.search(key) and _MACHINE_VALUE.fullmatch(value))


def shown_source(source: str) -> str | None:
    """The address exactly as recorded, or None when any part of it may be private."""
    text = _decoded(source) if len(source) <= MAX_ADDRESS else None
    if text is None or re.search(r"[\\\s]", source) or safe(source) != source:
        return None
    try:
        parts = urlsplit(source)
        hosts = [(parts.scheme, parts.netloc), *_ADDRESS.findall(text)]
        public = all(s.lower() in ("http", "https") and _public_host(h) for s, h in hosts)
    except ValueError:
        return None
    secret = any(p.search(text) for p in (_TOKEN, _CREDENTIAL, _SECRET_TEXT))
    if not public or secret or any(_secret_pair(k, v) for k, v in _PAIR.findall(text)):
        return None
    return source


def access(research: ResearchArtifact, finding: Finding) -> Access:
    if research.status == "superseded" or finding.source is None:
        return "none"
    if shown_source(finding.source) is None:
        return "withheld"
    return "undated" if research.is_unsourced(finding) else "open"
