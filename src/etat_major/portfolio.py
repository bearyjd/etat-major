"""Collect every project of a workspace for the read-only portfolio page.

The configured project reuses the progress and roadmap of its Planning page. No evidence is
configured for the others, so theirs are derived from their records alone. Nothing is stored,
and no value compares or adds up projects. See docs/PORTFOLIO.md.
"""

from __future__ import annotations

import re
import stat
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from etat_major.components import MAX_PROJECT_ID_LENGTH
from etat_major.evidence import ArchitectureIndexes, derive_progress
from etat_major.evidence_git import EMPTY_GIT_EVIDENCE
from etat_major.localfiles import directory_names, entry_mode, open_directory
from etat_major.planning import Milestone, Vision, parse_vision
from etat_major.planning_issues import export_prose, planning_text, public_issue
from etat_major.planning_roadmap import MAX_ITEMS, MilestoneRow, Roadmap, build_roadmap
from etat_major.refs import PROJECT_ID
from etat_major.taskfile import Task, TaskFileError
from etat_major.workspace import Issue, Workspace

if TYPE_CHECKING:
    from etat_major.evidence import ProgressReport

MAX_PROJECTS = 50
MAX_ROWS = 20  # milestones, blocked tasks and record errors, each, per project
_MAX_NAMES = 2000
_RECORDS = ("features", "tasks", "milestones")
_REF_KINDS = ("feature", "task", "milestone")
_FILES = (("visions", ".md"), ("components", ".yaml"))
_HORIZONS = {"now": 0, "next": 1, "later": 2}


@dataclass(frozen=True)
class BlockedTask:
    id: str
    title: str
    explicit: bool
    blockers: tuple[tuple[str, str], ...]  # (task key, derived state or "missing")
    cut: bool = False  # a roadmap cap may hide more blockers


@dataclass(frozen=True)
class ProjectCard:
    id: str
    configured: bool
    vision: str | None
    vision_invalid: bool
    milestones: tuple[MilestoneRow, ...]
    omitted_milestones: int
    blocked: tuple[BlockedTask, ...]
    omitted_blocked: int
    errors: tuple[Issue, ...]
    omitted_errors: int


@dataclass(frozen=True)
class Portfolio:
    projects: tuple[ProjectCard, ...]
    omitted_projects: int
    unscoped_issues: int  # shared research and decisions, or files outside a project folder
    unlisted_names: int


@dataclass
class _ProjectRecords:
    tasks: list[Task] = field(default_factory=list)
    milestones: list[tuple[str, Milestone]] = field(default_factory=list)


def _is_project(name: str) -> bool:
    return len(name) <= MAX_PROJECT_ID_LENGTH and re.fullmatch(PROJECT_ID, name) is not None


def _issue_project(path: str) -> str | None:
    """Return the project an issue path or record reference belongs to."""
    head, _, rest = path.partition("/")
    if head not in _RECORDS:
        kind, _, rest = path.partition(":")
        if kind not in _REF_KINDS:
            return None
    project = rest.partition("/")[0]
    return project if _is_project(project) else None


class IssueLog:
    """Count the issues of every project, keeping the first ones of each."""

    def __init__(self) -> None:
        self.kept: defaultdict[str, list[Issue]] = defaultdict(list)
        self.counts: Counter[str] = Counter()
        self.unscoped = 0

    def record(self, issue: Issue, project: str | None = None) -> None:
        project = project or _issue_project(issue.path)
        if project is None:
            self.unscoped += 1
            return
        self.counts[project] += 1
        if len(self.kept[project]) < MAX_ROWS:
            self.kept[project].append(public_issue(issue))

    def observe(self, accept: Callable[[Issue], bool]) -> Callable[[Issue], bool]:
        """Record each issue, then let the Planning filter decide as before."""

        def observed(issue: Issue) -> bool:
            self.record(issue)
            return accept(issue)

        return observed


def _section_names(root_fd: int, section: str, suffix: str) -> tuple[list[str], bool]:
    """List the project names one section holds, and whether all of it could be read."""
    try:
        with open_directory(Path(section), root_fd) as fd:
            names = directory_names(fd, _MAX_NAMES)
            complete = len(names) <= _MAX_NAMES
            names = [n for n in names[:_MAX_NAMES] if not n.startswith(".")]
            if suffix:
                return [n.removesuffix(suffix) for n in names if n.endswith(suffix)], complete
            return [n for n in names if _is_directory(n, fd)], complete
    except FileNotFoundError:
        return [], True
    except OSError:
        return [], False


def _is_directory(name: str, fd: int) -> bool:
    try:
        return stat.S_ISDIR(entry_mode(Path(name), fd))
    except (OSError, ValueError):
        return False


def _list_projects(root_fd: int, log: IssueLog) -> tuple[set[str], int]:
    found: set[str] = set()
    for section in _RECORDS:  # load_workspace already reports a section it cannot read
        found.update(_section_names(root_fd, section, "")[0])
    for section, suffix in _FILES:
        names, complete = _section_names(root_fd, section, suffix)
        found.update(names)
        log.unscoped += not complete
    projects = {name for name in found if _is_project(name)}
    return projects, len(found - projects)


def _load_visions(root_fd: int, projects: Iterable[str], log: IssueLog) -> dict[str, Vision | None]:
    """Load each listed vision; None marks one that exists but cannot be used."""
    visions: dict[str, Vision | None] = {}
    try:
        with open_directory(Path("visions"), root_fd) as fd:
            for project in projects:
                path = Path("visions") / f"{project}.md"
                try:
                    entry_mode(path, fd)
                    visions[project] = parse_vision(path, dir_fd=fd)
                except FileNotFoundError:
                    continue
                except TaskFileError as exc:
                    issue = Issue(path.as_posix(), exc.field_name, exc.message)
                except ValueError as exc:
                    issue = Issue(path.as_posix(), "file", str(exc))
                except OSError:
                    issue = Issue(path.as_posix(), "file", "cannot read file")
                else:
                    continue
                visions[project] = None
                log.record(issue, project)
    except OSError:
        pass  # missing, or already counted by _list_projects
    return visions


def _blocked(report: ProgressReport, roadmap: Roadmap, tasks: list[Task]) -> list[BlockedTask]:
    titles = {f"{task.project}/{task.id}": task.title for task in tasks}
    states = {row.key: row.state for row in report.tasks if row.key in titles}
    details = {row.id: row for row in roadmap.task_details}
    rows = []
    for key in sorted(key for key, state in states.items() if state == "blocked"):
        detail = details.get(key)
        blockers = tuple(
            (row.id, states.get(row.id, "missing")) for row in (detail.blockers if detail else ())
        )
        explicit = detail is not None and detail.explicitly_blocked
        cut = len(blockers) >= MAX_ITEMS and bool(roadmap.omitted.get("references"))
        title = planning_text(titles[key], limit=256)
        rows.append(BlockedTask(key, title, explicit, blockers, cut))
    return rows


def _derive(
    ws: Workspace, project: str, records: _ProjectRecords
) -> tuple[ProgressReport, Roadmap]:
    """Derive one project's states from its records, with no evidence source."""
    own = replace(
        ws,
        features=(),
        issues=(),
        warnings=(),
        omitted_issues=0,
        tasks=tuple(records.tasks),
        milestones=tuple(records.milestones),
    )
    report = derive_progress(own, EMPTY_GIT_EVIDENCE, (), (), None, ArchitectureIndexes())
    return report, build_roadmap(own, project, report)


def _card(
    project: str,
    records: _ProjectRecords,
    derived: tuple[ProgressReport, Roadmap],
    visions: dict[str, Vision | None],
    log: IssueLog,
    *,
    configured: bool,
) -> ProjectCard:
    report, roadmap = derived
    vision = visions.get(project)
    milestones = sorted(roadmap.milestones, key=lambda row: (_HORIZONS[row.horizon], row.id))
    left_out = roadmap.omitted.get("milestones", 0)
    blocked = _blocked(report, roadmap, records.tasks)
    errors = tuple(log.kept.get(project, ()))
    return ProjectCard(
        project,
        configured,
        export_prose(vision.vision) if vision else None,
        project in visions and vision is None,
        tuple(milestones[:MAX_ROWS]),
        left_out + max(0, len(milestones) - MAX_ROWS),
        tuple(blocked[:MAX_ROWS]),
        max(0, len(blocked) - MAX_ROWS),
        errors,
        log.counts[project] - len(errors),
    )


def build_portfolio(
    root: Path,
    inventory: Workspace,
    configured: str,
    derived: tuple[ProgressReport, Roadmap],
    log: IssueLog,
) -> Portfolio:
    """Describe every project; ``derived`` is what the configured project's Planning shows."""
    records: defaultdict[str, _ProjectRecords] = defaultdict(_ProjectRecords)
    for task in inventory.tasks:
        records[task.project].tasks.append(task)
    for project, milestone in inventory.milestones:
        records[project].milestones.append((project, milestone))
    projects, unlisted = set(log.counts), 0
    projects.update(name for name in records if _is_project(name))
    visions: dict[str, Vision | None] = {}
    others: list[str] = []
    try:
        with open_directory(root) as fd:
            listed, unlisted = _list_projects(fd, log)
            others = sorted((projects | listed) - {configured})
            shown = [configured, *others][:MAX_PROJECTS]
            visions = _load_visions(fd, shown, log)
    except OSError:
        log.unscoped += 1
        others = sorted(projects - {configured})
        shown = [configured, *others][:MAX_PROJECTS]
    cards = tuple(
        _card(
            name,
            records[name],
            derived if name == configured else _derive(inventory, name, records[name]),
            visions,
            log,
            configured=name == configured,
        )
        for name in shown
    )
    return Portfolio(cards, 1 + len(others) - len(shown), log.unscoped, unlisted)
