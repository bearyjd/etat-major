"""Render task dependencies from the bounded roadmap and the derived board states."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from heapq import heapify, heappop, heappush
from html import escape
from typing import TYPE_CHECKING

from etat_major.planning_markup import anchor, bullets, code, link, state
from etat_major.planning_roadmap import MAX_ITEMS

if TYPE_CHECKING:
    from etat_major.planning_roadmap import TaskDetail
    from etat_major.planning_view import PlanningView, TaskRow

_INCOMPLETE = (
    '<p class="meta">Some records are over the size limits, so dependencies may be incomplete.</p>'
)
_UNORDERED = (
    "<h3>No order</h3>"
    '<p class="meta">These tasks are in a dependency cycle or depend on one. See Sources.</p>'
)


def dependency_order(
    links: Mapping[str, Iterable[str]],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return tasks after their dependencies, then those a cycle leaves without an order."""
    waiting = {key: {target for target in links[key] if target in links} for key in links}
    dependents: defaultdict[str, list[str]] = defaultdict(list)
    for key, targets in waiting.items():
        for target in targets:
            dependents[target].append(key)
    ready = [key for key, targets in waiting.items() if not targets]
    heapify(ready)
    ordered = []
    while ready:
        key = heappop(ready)
        ordered.append(key)
        for dependent in dependents[key]:
            waiting[dependent].discard(key)
            if not waiting[dependent]:
                heappush(ready, dependent)
    return tuple(ordered), tuple(sorted(links.keys() - set(ordered)))


class DependencyView:
    """Both directions of the project's declared dependencies; nothing here is stored."""

    def __init__(self, view: PlanningView) -> None:
        roadmap = view.roadmap
        self.rows = {row.id: row for row in view.tasks}
        self.details = {row.id: row for row in roadmap.task_details} if roadmap else {}
        self.dependents: defaultdict[str, list[str]] = defaultdict(list)
        for key, detail in self.details.items():
            for target in detail.depends_on:
                self.dependents[target].append(key)
        self.cut = bool(roadmap and roadmap.omitted.get("references"))
        self.incomplete = any(map(self._is_incomplete, self.rows))

    @property
    def has_content(self) -> bool:
        return self.incomplete or bool(self.dependents)

    def _is_incomplete(self, key: str) -> bool:
        """Say whether a size cap may hide a dependency of this task.

        The roadmap counts omitted references for milestones too, so look at the task itself.
        """
        detail = self.details.get(key)
        if detail is None:
            return True
        unexplained = (
            self.rows[key].state == "blocked"
            and not detail.blockers
            and not detail.explicitly_blocked
        )
        return self.cut and (len(detail.depends_on) >= MAX_ITEMS or unexplained)

    def _entry(self, key: str) -> str:
        row = self.rows.get(key)
        if row is None:
            return f"{code(key)} {state('missing')}"
        return f"{link('task', key, key)} {state(row.state)}"

    def _entries(self, keys: Iterable[str]) -> list[str]:
        return [self._entry(key) for key in keys]

    def _blocked_by(self, detail: TaskDetail) -> list[str]:
        return self._entries(blocker.id for blocker in detail.blockers)

    def task(self, key: str) -> str:
        """Return the dependency lines of one task's article."""
        parts = []
        if detail := self.details.get(key):
            if detail.depends_on:
                parts.append("<p>Depends on</p>" + bullets(self._entries(detail.depends_on)))
            if blockers := self._blocked_by(detail):
                parts.append("<p>Blocked by</p>" + bullets(blockers))
            if detail.explicitly_blocked:
                parts.append("<p>Marked blocked in its record</p>")
        if dependents := self.dependents.get(key):
            parts.append("<p>Needed by</p>" + bullets(self._entries(dependents)))
        return "".join(parts) + (_INCOMPLETE if self._is_incomplete(key) else "")

    def _item(self, row: TaskRow) -> str:
        detail = self.details[row.id]
        lines = [f"{link('task', row.id, row.id)} {escape(row.title)} {state(row.state)}"]
        if detail.depends_on:
            lines.append("Depends on " + ", ".join(self._entries(detail.depends_on)))
        if blockers := self._blocked_by(detail):
            lines.append("Blocked by " + ", ".join(blockers))
        return f'<li id="{anchor("dependency", row.id)}">{"<br>".join(lines)}</li>'

    def section(self) -> str:
        """Return the project list, dependencies first, or nothing when there are none."""
        if not self.has_content:
            return ""
        links = {
            key: detail.depends_on
            for key, detail in self.details.items()
            if key in self.rows and (detail.depends_on or key in self.dependents)
        }
        ordered, unordered = (
            "".join(self._item(self.rows[key]) for key in keys) for keys in dependency_order(links)
        )
        note = (
            '<p class="meta">Tasks come after the tasks they depend on. Derived, never stored.</p>'
        )
        return (
            '<section id="dependencies" class="panel"><h2>Dependencies</h2>'
            f"{note}{_INCOMPLETE if self.incomplete else ''}"
            f"{f'<ol>{ordered}</ol>' if ordered else ''}"
            f"{f'{_UNORDERED}<ul>{unordered}</ul>' if unordered else ''}</section>"
        )
