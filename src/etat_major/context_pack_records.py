"""Look up the records and derived evidence that one task's context pack may show."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

from etat_major.acceptance_tests import ACCEPTANCE_TESTS_LABEL, AcceptanceTests, ItemTests
from etat_major.context_pack_text import RAW_LIMIT, Mode, Quote, quote
from etat_major.evidence import ProgressReport, TaskProgress
from etat_major.planning import Milestone
from etat_major.records import Feature, ResearchArtifact
from etat_major.refs import Ref
from etat_major.taskfile import Task
from etat_major.workspace import Workspace, feature_ref, linked_decisions

# As the Planning page labels them under Sources.
EVIDENCE_INPUTS = ("Local Git", "Pull requests", "Releases", ACCEPTANCE_TESTS_LABEL)


@dataclass(frozen=True)
class Entry:
    """A sentence of État-major, or the words that introduce one quoted record text."""

    label: str
    text: str | None = None
    mode: Mode = "prose"


@dataclass(frozen=True)
class PackSource:
    """What the packs of one project are built from: records and derived progress."""

    ws: Workspace
    report: ProgressReport
    tests: AcceptanceTests | None
    head: str | None
    inputs: tuple[tuple[str, str], ...]  # label and recorded, missing or invalid
    problems: bool


class PackIndex:
    """Look records up once for every pack of a project."""

    def __init__(self, source: PackSource) -> None:
        self.source = source
        self.ws = source.ws
        self.tasks: defaultdict[str, list[Task]] = defaultdict(list)
        for task in self.ws.tasks:
            self.tasks[f"{task.project}/{task.id}"].append(task)
        self.features: defaultdict[str, list[Feature]] = defaultdict(list)
        for feature in self.ws.features:
            for key in {f"{ref.project}/{ref.id}" for ref in feature.tasks}:
                self.features[key].append(feature)
        self.progress: Mapping[str, TaskProgress] = {row.key: row for row in source.report.tasks}
        self.states = {row.key: row.state for row in source.report.features}
        items = source.tests.items if source.tests is not None else ()
        self.tests: Mapping[tuple[str, str], ItemTests] = {(r.feature, r.item): r for r in items}
        self.checked = 0  # characters of record text that quote() had to check
        self._quotes: dict[tuple[str, Mode], Quote] = {}
        self.copies = Counter(
            [str(Ref("decision", d.id)) for d in self.ws.decisions]
            + [str(Ref("research", r.id)) for r in self.ws.research]
            + [str(feature_ref(f)) for f in self.ws.features]
            + [f"task:{task.project}/{task.id}" for task in self.ws.tasks]
            + [f"milestone:{project}/{m.id}" for project, m in self.ws.milestones]
        )

    def quote(self, text: str, mode: Mode) -> Quote:
        """Quote a record text once, because several tasks can share a feature."""
        if (text, mode) not in self._quotes:
            self.checked += min(len(text), RAW_LIMIT)
            self._quotes[text, mode] = quote(text, mode)
        return self._quotes[text, mode]

    def milestone(self, project: str, id_: str) -> Milestone | None:
        """Return the only milestone with this ID. Of several, none is picked."""
        found = [m for p, m in self.ws.milestones if (p, m.id) == (project, id_)]
        return found[0] if len(found) == 1 else None

    def research(self, id_: str) -> ResearchArtifact | None:
        """Return the only research record with this ID. Of several, none is picked."""
        return self.ws.get_research(id_) if self.copies[f"research:{id_}"] == 1 else None

    def task_state(self, task: Task) -> str | None:
        """Return the derived state, or None when it rests on an ID that records share."""
        key = f"{task.project}/{task.id}"
        rests_on = [key]
        if task.status not in ("done", "blocked"):  # those two never depend on other tasks
            rests_on += [f"{task.project}/{id_}" for id_ in task.depends_on]
        shared = any(self.copies[f"task:{other}"] > 1 for other in rests_on)
        return None if shared else self.progress[key].state

    def feature_state(self, feature: Feature) -> str | None:
        """Return the derived state, or None when it rests on an ID that records share."""
        rests_on = [str(feature_ref(feature)), *map(str, feature.tasks)]
        rests_on += [f"decision:{d.id}" for d in linked_decisions(self.ws, feature)]
        if any(self.copies[ref] > 1 for ref in rests_on):
            return None
        return self.states.get(f"{feature.project}/{feature.id}", "unverified")


class TaskRecords:
    """The records one pack may show: its task and the features of the project that list it."""

    def __init__(self, index: PackIndex, key: str) -> None:
        self.index = index
        self.key = key
        (self.task,) = index.tasks[key]
        self.ref = f"task:{key}"
        listed = index.features[key]
        self.features = [f for f in listed if f.project == self.task.project]
        self.outside = len(listed) - len(self.features)
        found = {id(d): d for f in self.features for d in linked_decisions(index.ws, f)}
        self.decisions = list(found.values())
        self.missing_decisions = list(
            dict.fromkeys(
                str(ref)
                for f in self.features
                for ref in f.decisions
                if index.ws.get_decision(ref.id) is None
            )
        )
