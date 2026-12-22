"""One page notice comparing supplied recordings with the repository HEAD."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from etat_major.planning_issues import planning_text
from etat_major.planning_markup import bullets, code
from etat_major.understand import revision_freshness

if TYPE_CHECKING:
    from etat_major.understand import Artifact, Understand

_BOX = "border-left:.3rem solid #945300;padding-left:.8rem;margin:1rem 0"


@dataclass(frozen=True)
class _Recording:
    facts: str
    rebuild: str
    flag: str


# Both rebuild texts name a documented step that a person runs; nothing here runs them.
_RECORDINGS = {
    "Floorplan": _Recording(
        "file list, ownership coverage and architecture link states",
        "run "
        + code("etat-major floorplan refresh --copy disposable-copy --source pinned-floorplan")
        + " (see docs/FLOORPLAN-RUNNER.md)",
        "--floorplan-revision",
    ),
    "Trail": _Recording(
        "files, symbols, callers and callees, source excerpts, ownership coverage "
        "and architecture link states",
        "call " + code("run_trail()") + " as shown in docs/contracts/trail-adapter.md",
        "--trail-revision",
    ),
}


def _revision(value: str) -> str:
    return code(planning_text(value))


def _differing(artifact: Artifact) -> str:
    known = _RECORDINGS[artifact.label]
    return (
        f"{artifact.label}: recorded at {_revision(artifact.revision or '')}. "
        f"May be out of date: {known.facts}. To refresh it, {known.rebuild}, then restart "
        f"{code('etat-major serve')} with the new commit in {code(known.flag)}."
    )


def _uncompared(artifact: Artifact, head: str | None) -> str:
    reasons = []
    if not artifact.revision:
        flag = code(_RECORDINGS[artifact.label].flag)
        reasons.append(f"its revision is unknown (set {flag} at startup)")
    if not head:
        reasons.append(f"no HEAD was read (set {code('--repo')} to a readable repository)")
    return f"{artifact.label}: {' and '.join(reasons)}."


def freshness_notice(view: Understand | None) -> str:
    """Return the notice, or an empty string when every usable recording matches HEAD."""
    if view is None:
        return ""
    head = view.head
    differing, uncompared = [], []
    for artifact in view.artifacts:
        if artifact.status != "present":
            continue
        state = revision_freshness(artifact.revision, head)
        if state == "stale":
            differing.append(_differing(artifact))
        elif state == "unknown":
            uncompared.append(_uncompared(artifact, head))
    parts = []
    if differing:
        parts.append(
            "<h2>Recordings differ from the repository HEAD</h2>"
            f"<p>HEAD was {_revision(head or '')} when this snapshot was loaded.</p>"
            + bullets(differing)
        )
    if uncompared:
        parts.append(
            "<p>Recordings not compared with the repository HEAD:</p>" + bullets(uncompared)
        )
    if not parts:
        return ""
    return (
        '<aside id="recording-revisions" aria-label="Recordings and repository HEAD" '
        f'style="{_BOX}">' + "".join(parts) + "</aside>"
    )
