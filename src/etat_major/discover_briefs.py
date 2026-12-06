"""Research briefs shown on the Discover page. Nothing is written or sent."""

from dataclasses import dataclass
from unicodedata import normalize

from etat_major.planning_issues import planning_text
from etat_major.records import Feature
from etat_major.research_brief import brief_text
from etat_major.taskfile import TaskFileError

MAX_BRIEFS = 20
MAX_BRIEF_CHARS = 8 * 1024


@dataclass(frozen=True)
class BriefRow:
    feature: str
    title: str  # empty unless the brief passed its check
    text: str | None  # None when refused
    refused: str | None  # the field the check refused, "size" or "ambiguous"


def _source_size(feature: Feature) -> int:
    values = (feature.title, feature.problem, feature.outcome, *feature.research_questions)
    # Measured as the check reads it: some characters normalise into several.
    return sum(len(normalize("NFKC", value)) for value in values if value)


def _row(feature: Feature, ambiguous: bool) -> BriefRow:
    key = f"{feature.project}/{feature.id}"
    if ambiguous:
        return BriefRow(key, "", None, "ambiguous")
    # Sized before rendering, so huge records never reach the redaction patterns.
    if _source_size(feature) > MAX_BRIEF_CHARS:
        return BriefRow(key, "", None, "size")
    try:
        text = brief_text(feature)
    except TaskFileError as exc:
        return BriefRow(key, "", None, exc.field or "file")
    if len(text) > MAX_BRIEF_CHARS:
        return BriefRow(key, "", None, "size")
    return BriefRow(key, planning_text(feature.title, match_escaped=True), text, None)


def build_briefs(
    features: tuple[Feature, ...], project: str, duplicated: frozenset[str] = frozenset()
) -> tuple[tuple[BriefRow, ...], int]:
    """Return the project's brief rows and how many features were left out.

    ``duplicated`` holds feature refs that several records share.
    """
    own = [feature for feature in features if feature.project == project]
    rows = tuple(_row(f, f"feature:{f.project}/{f.id}" in duplicated) for f in own[:MAX_BRIEFS])
    return rows, max(0, len(own) - MAX_BRIEFS)
