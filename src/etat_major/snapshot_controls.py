"""Render the update link and the snapshot time shared by the loopback pages."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

_UPDATE_STYLE = """
.snapshot-controls { display: flex; align-items: center; flex-wrap: wrap; gap: .5rem 1rem; }
.snapshot-controls .meta { margin: 0; }
.update { display: inline-block; background: #135754; color: #fffdf8; border-radius: .25rem;
    padding: .3rem .7rem; text-decoration: none; }
.update:focus-visible { outline: 2px solid #135754; outline-offset: 2px; }
"""


@dataclass(frozen=True)
class SnapshotStatus:
    timestamp: str
    message: str
    token: str


def update_style(status: SnapshotStatus | None) -> str:
    return _UPDATE_STYLE if status is not None else ""


def update_control(status: SnapshotStatus | None, href: str, label: str) -> str:
    if status is None:
        return ""
    message = escape(status.message)
    timestamp = escape(status.timestamp)
    target = f"{href}?token={escape(status.token)}"
    return (
        '<div class="snapshot-controls">'
        f'<a class="update" href="{target}">{label}</a>'
        f'<p class="meta" role="status">{message} <time>{timestamp}</time></p></div>'
    )
