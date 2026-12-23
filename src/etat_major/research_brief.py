"""Build a local Markdown prompt for manual research."""

import re
import stat
from collections import Counter
from html import escape
from pathlib import Path
from unicodedata import category, normalize

from etat_major.brief_sections import FEATURE_PLANNING, UX_CHECKLIST
from etat_major.brief_types import COMPARISON_QUESTIONS, MARKET_QUESTIONS
from etat_major.localfiles import directory_names, open_directory, write_new_text
from etat_major.planning import Vision, parse_vision
from etat_major.records import Feature, load_feature
from etat_major.refs import PROJECT_ID, Ref, RefError, parse_ref
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import public_text, safe_field
from etat_major.workspace import _DIRECTORY_LIMIT, Workspace, _entries, _IssueLog, load_workspace

_DIAGNOSTIC = Path("research brief")
# Matches of these shapes are short, or no two of them start in one run of characters.
_SENSITIVE_SHAPES = r"""
    # Absolute POSIX paths, drive-rooted paths, and UNC paths.
    (?<![\w/／∕])(?:[a-z]:[\\/／∕]|\\\\|~?[/／∕](?:[^\s)\]}>]|$))
    # Email addresses, DNS names, IP addresses, and common local host syntax.
    | (?<![\w.+%\-])[\w.+%\-]+@[\w\-]+
    | (?<![\w.。．｡-])(?!node[.。．｡]js(?![\w-]|[.。．｡][^\W_]))
        (?:[^\W_][\w-]*[.。．｡])+[^\W\d_]{2,}(?![\w-])
    | (?<!\d)(?:[0-9]{1,3}[.。．｡]){3}[0-9]{1,3}(?!\d)
    | (?<![\w:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![\w:])
    | \blocalhost\b
    | \bhost(?:name)?\s*[:=]\s*["']?[a-z0-9][\w-]*
    | \bssh\s+[a-z0-9][\w-]*
    # Bearer credentials, one common key format, and private key headers.
    | \bbearer\s+[a-z0-9_.~+/-]{8,}
    | \b(?:akia|asia)[a-z0-9]{16}\b
    | -----begin\s+(?:[a-z]+\s+)*private\s+key-----
"""
# Credential labels and common key formats. Each takes the rest of its run, so a match of the
# same pattern that starts inside another one adds nothing.
_SENSITIVE_RUNS = (
    r"""\b(?:api[-_ ]?key|access[-_ ]?key|client[-_ ]?secret|password|passwd|token|secret)
        \s*(?:["']\s*)?(?:[:=]|\bis\b)\s*["']?\S+""",
    r"\bsk[-_][a-z0-9_-]+",
    r"\b(?:gh[pousr]|github_pat|glpat|xox[baprs])[-_][a-z0-9_-]{8,}",
    r"\b[a-z0-9_+/=-]{32,}\b",
)
_SENSITIVE = re.compile("|".join((_SENSITIVE_SHAPES, *_SENSITIVE_RUNS)), re.I | re.X)
_TEMPLATE = """## Sources

Search Reddit, GitHub issues, and official documentation.

## Answer format

Repeat the following block for each finding, numbering headings from 1.
Use a full HTTP(S) source URL and a publication date in YYYY-MM-DD format when available.
Use one listed value for Kind and Evidence. Include conflicting views and their URLs
when available, and describe anything you could not verify.
If a detail is missing, do not invent threads or citations; write not found instead.
Use one line per field. Return the blocks without an introduction or code fences.

~~~text
### F<n>
Claim:
Source URL:
Date:
Kind: reddit|github-issue|docs|article|store-review|ux|other
Evidence: firsthand|author|secondhand|opinion|unverified
Conflicts:
Not verified:
~~~
"""


def _matches(path: Path, record_id: str) -> bool:
    return path.suffix == ".md" and path.stem.split("-", 1)[0] == record_id


def _select_file(project: Path, fd: int, record_id: str) -> Path:
    issues = _IssueLog()
    matches = []
    for path, mode in _entries(project, project, fd, issues):
        if _matches(path, record_id):
            if not stat.S_ISREG(mode):
                raise TaskFileError(_diagnostic_name(path), "file", "expected a regular file")
            matches.append(path)
    for issue in issues.issues:
        path = Path(issue.path)
        if issue.path == "." or _matches(path, record_id):
            raise TaskFileError(_diagnostic_name(path), "file", issue.message)
    if issues.omitted:
        raise TaskFileError(_DIAGNOSTIC, "feature", "too many invalid feature entries")
    if len(matches) != 1:
        detail = "unknown feature" if not matches else "feature reference is ambiguous"
        raise TaskFileError(_DIAGNOSTIC, "feature", detail)
    return matches[0]


def _contains_sensitive(value: str, *, prose: bool = False) -> bool:
    normalized = "".join(c for c in normalize("NFKC", value) if category(c) != "Cf")
    if _SENSITIVE.search(value) or _SENSITIVE.search(normalized):
        return True
    return prose and (
        public_text(value, scp_remotes=True) != value
        or public_text(normalized, scp_remotes=True) != normalized
    )


def ambiguous_feature_ids(workspace: Path, project: str, expected: set[str]) -> frozenset[str]:
    """Check filename prefixes before capped diagnostics or parse failures can hide duplicates."""
    if not expected:
        return frozenset()
    try:
        with (
            open_directory(workspace) as root_fd,
            open_directory(Path("features"), root_fd) as features_fd,
            open_directory(Path(project), features_fd) as project_fd,
        ):
            names = directory_names(project_fd, _DIRECTORY_LIMIT, stop_at_limit=True)
    except (OSError, ValueError):
        return frozenset(expected)
    if len(names) > _DIRECTORY_LIMIT:
        return frozenset(expected)
    counts = Counter(
        Path(name).stem.split("-", 1)[0] for name in names if Path(name).suffix == ".md"
    )
    return frozenset(id_ for id_ in expected if counts[id_] != 1)


def _diagnostic_name(path: Path) -> Path:
    # Dots in the extension are expected. Check the caller-controlled stem.
    return _DIAGNOSTIC if _contains_sensitive(path.stem) else path


def _load_feature(workspace: Path, ref: Ref) -> tuple[Path, Feature]:
    project = Path(ref.project or "")
    with (
        open_directory(workspace) as root_fd,
        open_directory(Path("features"), root_fd) as features_fd,
        open_directory(project, features_fd) as project_fd,
    ):
        path = _select_file(project, project_fd, ref.id)
        try:
            feature = load_feature(path, dir_fd=project_fd)
        except TaskFileError as exc:
            field = exc.field or "file"
            if _contains_sensitive(field):
                field = "frontmatter"
            raise TaskFileError(_diagnostic_name(path), field, "invalid feature record") from None
    if feature.project != ref.project:
        raise TaskFileError(_diagnostic_name(path), "project", "does not match its directory")
    return path, feature


def _checked(path: Path, field: str, value: str) -> str:
    # One line per value: a line break would start new Markdown structure in the brief.
    line = safe_field(value)
    if _contains_sensitive(value, prose=True) or _contains_sensitive(line, prose=True):
        raise TaskFileError(
            _diagnostic_name(path), field, "redaction check found sensitive content in brief"
        )
    return escape(line, quote=False)


def _render(path: Path, feature: Feature) -> str:
    context = [
        "# Research brief",
        "",
        "## Project context",
        "",
        f"- Project: {_checked(path, 'project', feature.project)}",
        f"- Feature: {_checked(path, 'title', feature.title)}",
    ]
    if feature.problem is not None:
        context.append(f"- Problem: {_checked(path, 'problem', feature.problem)}")
    if feature.outcome is not None:
        context.append(f"- Desired outcome: {_checked(path, 'outcome', feature.outcome)}")

    questions = list(feature.research_questions)
    if not feature.research_questions:
        if feature.problem:
            questions.append(f"What approaches address this problem? {feature.problem}")
        if feature.outcome:
            questions.append(f"What evidence shows this outcome is achievable? {feature.outcome}")
    if not questions:
        questions.append(f"What approaches exist for {feature.title}?")
    bullets = [f"- {_checked(path, 'research_questions', q)}" for q in questions]
    return "\n".join([*context, "", "## Questions", "", *bullets, "", FEATURE_PLANNING, _TEMPLATE])


def brief_text(feature: Feature) -> str:
    """Return the checked brief for a loaded Feature without writing anything."""
    return _render(_DIAGNOSTIC, feature)


_PROJECT_QUESTIONS = f"""## Competitor research

Compare products serving the same users or jobs. Search official product documentation,
release notes, public roadmaps, issue trackers, and user discussions. Explain why each
product is comparable. Prefix claims with Shipped, Publicly announced, User requested,
or Inferred. Treat an inferred competitor roadmap as a hypothesis. Cite the evidence
behind it and state what could disprove it. Do not infer absence from a missing mention.

## UI, UX and workflow review

Compare how the same products handle the core flows and screens. Prefer platform design
guidelines, accessibility standards and published usability research. Use Kind: ux for these
findings. Name the screen or flow, what works, what breaks and who reports it. Label each
claim Shipped, Publicly announced, User requested or Inferred. Do not present a style
preference as a best practice without a source.

{UX_CHECKLIST}
## Approaches

Before proposing features, offer two or three approaches to the roadmap, each with its
trade-offs and what would make it wrong. A person picks one. Do not pick for them.

## Clarifying questions

List at most five questions whose answers would change the roadmap. Keep them in their
own section. They are not part of the findings and are not imported.

## Feature and roadmap proposals

Return research findings in one response section using the exact Answer format below.
Keep the following in a separate section so only findings are pasted into the importer:

- Propose features that address evidenced user needs, then brainstorm original ideas.
  For each, state the user problem, expected outcome, supporting finding numbers or
  hypothesis, and dependencies. Check existing features and earlier decisions first.
- Draft Now, Next, and Later milestones. Assign proposed features to each milestone,
  state a measurable outcome, acceptance checks and checkpoints, and explain the sequencing.
  Give a prioritization rationale for the order (for example reach, impact, confidence and
  effort) with the sources behind it. It is a stated argument, not a stored score.
  Identify open decisions and assumptions. Avoid inventing dates or commitments.
- Return one separate JSON object with exactly two arrays, "milestones" and "features".
  A milestone has id (lowercase letters and digits), title, horizon (now, next, or later),
  and outcome, plus optional checkpoints: objects with id, title and proof, where proof
  is one of commit, pr, check, release or acceptance. A checkpoint names the step and the
  kind of evidence that would close it, never a status or an estimate. Omit target_date
  unless a date is provided. A feature has id (four digits
  in quotes), title, problem, outcome, milestones (references like milestone:PROJECT/m4),
  and acceptance (objects with id and text). Use unique provisional IDs.
  Leave out the project, status, and any human approval fields. The maintainer can
  add research references such as research:NNNN#f1 after importing the findings.
  Keep the JSON separate from any explanation and leave adoption for human review.
"""


# The comparison answer adds one optional line at the end of each finding block.
_COMPARISON_TEMPLATE = _TEMPLATE.replace("Not verified:\n", "Not verified:\nCapability:\n")
DEFAULT_BRIEF = "competitor"
_PROJECT_BRIEFS = {
    DEFAULT_BRIEF: ("competitor research and roadmap", _PROJECT_QUESTIONS, _TEMPLATE),
    "comparison": ("feature comparison", COMPARISON_QUESTIONS, _COMPARISON_TEMPLATE),
    "market": ("market research", MARKET_QUESTIONS, _TEMPLATE),
}
BRIEF_TYPES = tuple(_PROJECT_BRIEFS)


def _project_vision(workspace: Path, project: str) -> Vision:
    path = Path("visions") / f"{project}.md"
    try:
        with open_directory(workspace) as root_fd, open_directory(path.parent, root_fd) as fd:
            return parse_vision(path, dir_fd=fd)
    except TaskFileError as exc:
        raise TaskFileError(path, "vision", "invalid vision record") from exc
    except (OSError, ValueError):
        raise TaskFileError(path, "vision", "cannot open project vision") from None


def _context_value(field: str, value: str) -> str:
    if len(value) > 1000:
        raise TaskFileError(_DIAGNOSTIC, field, "project brief field exceeds 1000 characters")
    return _checked(_DIAGNOSTIC, field, value)


def _project_inventory(ws: Workspace, project: str, ambiguous: frozenset[str]) -> list[str]:
    features = [feature for feature in ws.features if feature.project == project]
    linked = {ref.id for feature in features for ref in feature.decisions}
    backlinks = {ref.id for feature in ws.features for ref in feature.decisions}
    decisions = [
        decision
        for decision in ws.decisions
        if decision.id in linked
        or (not decision.features and decision.id not in backlinks)
        or any(ref.project == project for ref in decision.features)
    ]
    milestones = [milestone for owner, milestone in ws.milestones if owner == project]
    named_features = [feature for feature in features if feature.id not in ambiguous]
    omitted = ["Feature entries with ambiguous file IDs were omitted."] if ambiguous else []
    return [
        "## Existing project features",
        *(f"- [{f.status}] {_context_value('title', f.title)}" for f in named_features[:20]),
        *omitted,
        "## Earlier decisions (including unscoped workspace decisions)",
        *(f"- [{d.status}] {_context_value('question', d.question)}" for d in decisions[:20]),
        "## Existing project milestones",
        *(f"- [{m.horizon}] {_context_value('title', m.title)}" for m in milestones[:20]),
        "Up to 20 records per section. Check the full local inventory before adoption.",
    ]


def project_brief_text(
    workspace: Path,
    project: str,
    ws: Workspace | None = None,
    *,
    ambiguous: frozenset[str] | None = None,
    brief_type: str = DEFAULT_BRIEF,
) -> str:
    if brief_type not in _PROJECT_BRIEFS:
        raise TaskFileError(_DIAGNOSTIC, "type", f"expected one of {', '.join(BRIEF_TYPES)}")
    title, questions, template = _PROJECT_BRIEFS[brief_type]
    if len(project) > 128 or not re.fullmatch(PROJECT_ID, project) or _contains_sensitive(project):
        raise TaskFileError(_DIAGNOSTIC, "project", "expected a safe project identifier")
    vision = _project_vision(workspace, project)
    try:
        if ws is None:
            ws = load_workspace(workspace)
    except TaskFileError:
        raise TaskFileError(_DIAGNOSTIC, "workspace", "cannot load workspace") from None
    if ambiguous is None:
        expected = {feature.id for feature in ws.features if feature.project == project}
        ambiguous = ambiguous_feature_ids(workspace, project, expected)
    context = [
        f"# Project {title} brief",
        f"Project: {_context_value('project', project)}",
        f"Vision: {_context_value('vision', vision.vision)}",
        *(f"- Goal: {_context_value('goals', goal)}" for goal in vision.goals[:20]),
        *_project_inventory(ws, project, ambiguous),
    ]
    return "\n\n".join([*context, questions, template])


def write_brief(reference: str, workspace: Path, out: Path, brief_type: str | None = None) -> None:
    """Write a new brief after checking the selected context for sensitive content."""
    if reference.startswith("project:"):
        project = reference.removeprefix("project:")
        brief = project_brief_text(workspace, project, brief_type=brief_type or DEFAULT_BRIEF)
    elif brief_type is not None:
        raise TaskFileError(_DIAGNOSTIC, "type", "applies only to a project:<project> brief")
    else:
        brief = _feature_brief(reference, workspace)
    _write_brief(out, brief)


def _feature_brief(reference: str, workspace: Path) -> str:
    try:
        ref = parse_ref(reference)
    except RefError:
        raise TaskFileError(_DIAGNOSTIC, "feature", "expected a feature reference") from None
    if ref.kind != "feature":
        raise TaskFileError(_DIAGNOSTIC, "feature", "expected a feature reference")
    try:
        path, feature = _load_feature(workspace, ref)
    except TaskFileError:
        raise
    except (OSError, ValueError):
        raise TaskFileError(_DIAGNOSTIC, "feature", "cannot open feature directory") from None
    return _render(path, feature)


def _write_brief(out: Path, brief: str) -> None:
    try:
        write_new_text(out, brief)
    except FileExistsError:
        raise TaskFileError(_diagnostic_name(out), "out", "brief output already exists") from None
    except (OSError, ValueError) as exc:
        detail = exc.strerror if isinstance(exc, OSError) else str(exc)
        raise TaskFileError(_diagnostic_name(out), "out", detail or "cannot create brief") from None
