"""Render one record's changes since its review, for the Discover and Planning pages."""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from etat_major.review_changes import ReviewChanges

_REASONS = {
    "no-repository": "The workspace is not in a Git repository that can be read.",
    "not-committed": "The {noun} is not in a commit yet.",
    "incomplete-history": "The commit that recorded the {noun} is outside this shallow history.",
    "unreadable": "The file or its Git history is missing, too large or cannot be read.",
    "ambiguous": "More than one file or commit matches the {noun}.",
    "limit": "The limit for reading Git history was reached.",
}
_BOX = "border-left:.3rem solid #945300;padding-left:.6rem"
_DIFF = "white-space:pre-wrap;overflow-wrap:anywhere;margin:.3rem 0;font-size:.875rem"


def _diff(changes: ReviewChanges, *, shown: bool) -> str:
    if not shown:
        return "<p>The diff is left out to keep the page small.</p>"
    more = ""
    if changes.omitted_lines:
        more = f"<p>{changes.omitted_lines} more diff lines are not shown.</p>"
    if not changes.diff:
        return more
    lines = escape("\n".join(changes.diff))
    return (
        f'<details><summary>Show what changed</summary><pre style="{_DIFF}">{lines}</pre>{more}'
        "<p>Links, paths and some well-known token formats are hidden on a best-effort basis, so "
        "a changed line can look the same on both sides. Other secrets, such as passwords, are "
        "shown as written: check the lines before you share them.</p></details>"
    )


def changes_section(changes: ReviewChanges | None, noun: str, *, diffs: bool | None = True) -> str:
    """Say what changed since the review; nothing for a record that nobody reviewed.

    ``diffs`` is False to leave out the diff text and None to leave out the whole section, both
    for a page that would grow too large. The page then says so.
    """
    if changes is None or diffs is None:
        return ""
    if changes.state == "unverified":
        reason = _REASONS[changes.reason or "unreadable"].format(noun=noun)
        return f"<p>Changes since the {noun}: unverified. {reason}</p>"
    commit = f"<code>{escape((changes.commit or '')[:12])}</code>"
    if changes.state == "unchanged":
        return f"<p>Unchanged since commit {commit} recorded the {noun}.</p>"
    edits = " Some of the edits are not committed." if changes.uncommitted else ""
    return (
        f'<div style="{_BOX}"><p><strong>Changed since commit {commit} recorded the {noun}.'
        f"</strong>{edits}</p>{_diff(changes, shown=diffs)}</div>"
    )
