"""Which source of a finding an agent may be asked to open, and what the prompt shows of it."""

import re
from ipaddress import ip_address
from typing import Literal
from urllib.parse import parse_qsl, unquote, urlsplit

from etat_major.records import Finding, ResearchArtifact
from etat_major.research_brief import _SENSITIVE_RUNS
from etat_major.text_safety import _TOKEN, safe

# open: the whole address is shown. withheld: it may be private, so only a person can confirm it.
# none: the project counts the finding as unsourced or superseded, so nothing can confirm it.
Access = Literal["open", "withheld", "none"]
_PRIVATE_NAME = re.compile(
    r"(?:^|\.)(?:localhost|local|localdomain|internal|intranet|lan|corp|home|private|arpa|ts\.net)$",
    re.I,
)
_SECRET_KEY = re.compile(
    r"token|secret|passw|signature|credential|^(?:sig|key|auth|session)$", re.I
)

# The general redaction check refuses every address, so an address has its own: the credential
# formats of that check (not its long-run rule, which matches ordinary page names) and email.
_SECRET_TEXT = re.compile("|".join((*_SENSITIVE_RUNS[:3], r"[\w.+-]+@[\w-]+\.")), re.I | re.X)


def _public_host(host: str) -> bool:
    try:
        return ip_address(host).is_global
    except ValueError:
        return "." in host and _PRIVATE_NAME.search(host.rstrip(".")) is None


def shown_source(source: str) -> str | None:
    """The address exactly as recorded, or None when any part of it may be private."""
    try:
        parts = urlsplit(source)
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        pairs += parse_qsl(parts.fragment, keep_blank_values=True)
        host = parts.hostname or ""
    except ValueError:
        return None
    private = (
        parts.scheme not in ("http", "https")
        or "@" in parts.netloc
        or re.search(r"[\\\s]", source) is not None
        or not _public_host(host)
        or any(
            _SECRET_KEY.search(key.replace("-", "_")) or key.endswith("_key") for key, _ in pairs
        )
        or any(p.search(text) for p in (_TOKEN, _SECRET_TEXT) for text in (source, unquote(source)))
    )
    return None if private or safe(source) != source else source


def access(research: ResearchArtifact, finding: Finding) -> Access:
    if research.status == "superseded" or research.is_unsourced(finding):
        return "none"
    return "open" if shown_source(finding.source or "") else "withheld"
