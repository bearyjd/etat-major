"""Show context packs on the Planning page as text to copy. The page runs no script for it."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from etat_major.context_pack import pack_text
from etat_major.context_pack_records import PackIndex, PackSource
from etat_major.planning_markup import code
from etat_major.taskfile import TaskFileError

MAX_PACKS = 50
MAX_PAGE_CHARS = 256 * 1024
PACK_STYLE = """
.pack textarea {
    display: block; width: 100%; min-height: 14rem; margin: .5rem 0;
    font: .875rem/1.4 ui-monospace, monospace;
}
"""


@dataclass(frozen=True)
class ContextPacks:
    """The packs of the tasks on the page. A task without one is left out or refused."""

    texts: dict[str, str]
    refused: dict[str, str]

    def task(self, key: str) -> str:
        """Return the pack of one task's article, or the way to get it."""
        if text := self.texts.get(key):
            # A read-only box, because the page has no copy button.
            return (
                f'<details class="pack"><summary>Context pack for {code(key)}</summary>'
                '<p class="meta">Read it before you copy it. Nothing is sent, started or '
                "queued from here.</p>"
                f'<textarea readonly aria-label="Context pack for {escape(key)}">'
                f"{escape(text)}</textarea></details>"
            )
        if key in self.refused:
            return f'<p class="meta">No context pack: {escape(self.refused[key])}.</p>'
        command = f"etat-major task context task:{key} --workspace WORKSPACE"
        return (
            '<p class="meta">Context pack left out to keep the page small. Run '
            f"{code(command)}.</p>"
        )


def pack_details(packs: ContextPacks | None, key: str) -> str:
    return packs.task(key) if packs is not None else ""


def build_packs(source: PackSource, project: str) -> ContextPacks:
    """Build packs for the project's tasks, open ones first, up to the page limits."""
    index = PackIndex(source)
    rows = [row for row in source.report.tasks if row.key.partition("/")[0] == project]
    rows.sort(key=lambda row: (row.state == "done", row.key))
    texts, refused, room = {}, {}, MAX_PAGE_CHARS
    for row in rows[:MAX_PACKS]:
        try:
            text = pack_text(index, row.key)
        except TaskFileError as exc:
            refused[row.key] = exc.message
            continue
        if len(text) > room:
            break
        room -= len(text)
        texts[row.key] = text
    return ContextPacks(texts, refused)
