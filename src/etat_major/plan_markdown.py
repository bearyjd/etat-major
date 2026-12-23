"""Split plan Markdown into headed sections and count for every block in them.

Only block structure is parsed. A block that no field takes stays unused, so the import
can list it. Nothing is rendered, and no link or image is resolved.
"""

import re
from dataclasses import dataclass, field

from markdown_it import MarkdownIt
from markdown_it.token import Token

_MAX_NESTING = 40
_CHECKBOX = re.compile(r"\[\s*(?:([^\]\s])\s*)?\](?![(\[])\s*(.*)", re.DOTALL)
_SPACES = re.compile(r"[ \t\n]+")


class PlanSyntaxError(ValueError):
    """The text cannot be split into sections without losing content."""


@dataclass(eq=False)
class Block:
    """A paragraph, list item, code block or HTML block, with its first source line."""

    kind: str  # text, item, code or html
    line: int
    text: str = ""
    children: list["Block"] = field(default_factory=list)
    used: bool = False
    after_label: bool = False  # the text before it announces a credential
    place: int = 0  # where its text stands in the source, counted in tokens

    @property
    def checkbox(self) -> tuple[str, str] | None:
        """The mark in the box and the text after it, for a task-list item."""
        match = _CHECKBOX.match(self.text) if self.kind == "item" else None
        return (match[1] or "", match[2]) if match else None


@dataclass(eq=False)
class Section:
    level: int
    title: str
    line: int
    parent: "Section | None" = None
    blocks: list[Block] = field(default_factory=list)
    kept: bool = False  # whether a record holds the title
    after_label: bool = False  # the title may be a credential, so it is not printed
    place: int = 0  # where its title stands in the source, counted in tokens

    def lineage(self) -> list["Section"]:
        """This section and the ones that contain it, innermost first."""
        found, section = [], self
        while section is not None:
            found.append(section)
            section = section.parent
        return found


def one_line(text: str) -> str:
    return _SPACES.sub(" ", text).strip(" ")


def full_text(block: Block, own: str | None = None) -> str:
    """Join an item with its plain sub-items. Sub-items with a checkbox stand alone."""
    parts = [one_line(block.text if own is None else own)]
    parts += [full_text(child) for child in block.children if child.checkbox is None]
    return " - ".join(part for part in parts if part)


def follows_label(block: Block) -> bool:
    """Whether any text that ``full_text`` joins comes right after a credential label."""
    joined = (child for child in block.children if child.checkbox is None)
    return block.after_label or any(follows_label(child) for child in joined)


def use(block: Block) -> None:
    """Mark a block and the sub-items that ``full_text`` joins into it as handled."""
    block.used = True
    for child in block.children:
        if child.checkbox is None:
            use(child)


def flat(blocks: list[Block]) -> list[Block]:
    """Every block in source order, sub-items included."""
    found, stack = [], blocks[::-1]
    while stack:
        block = stack.pop()
        found.append(block)
        stack.extend(reversed(block.children))
    return found


def _tokens(text: str) -> list[Token]:
    # References and underlined headings are left as plain text, so neither can vanish.
    md = MarkdownIt("commonmark", {"maxNesting": _MAX_NESTING})
    md.disable(["reference", "lheading"])
    md.core.ruler.enableOnly(["normalize", "block"])
    tokens = md.parse(text)
    if any(token.level >= _MAX_NESTING - 1 for token in tokens):
        raise PlanSyntaxError("lists or quotes are nested too deeply")
    return tokens


def _check_fence(token: Token, lines: list[str]) -> None:
    start, end = token.map or [0, 0]
    # The closing line may stand in a quote. It holds only the fence character.
    closing = lines[end - 1].strip(" \t>")
    if end - start < 2 or len(closing) < len(token.markup) or closing.strip(token.markup[0]):
        raise PlanSyntaxError(f"code fence on line {start + 1} is not closed")


def _open(sections: list[Section], level: int, line: int) -> Section:
    parent = next((s for s in sections[-1].lineage() if s.level < level), None)
    section = Section(level, "", line, parent)
    sections.append(section)
    return section


def parse_sections(text: str) -> list[Section]:
    """Return the sections in source order. The first one holds text before any heading."""
    lines = text.split("\n")
    sections = [Section(0, "", 1)]
    items: list[Block] = []
    heading = False
    for place, token in enumerate(_tokens(text)):
        line = token.map[0] + 1 if token.map else 0
        blocks = items[-1].children if items else sections[-1].blocks
        if token.type == "heading_open":
            _open(sections, int(token.tag[1:]), line)
            heading = True
        elif token.type == "heading_close":
            heading = False
        elif token.type == "list_item_open":
            items.append(Block("item", line))
            blocks.append(items[-1])
        elif token.type == "list_item_close":
            items.pop()
        elif token.type == "inline" and heading:
            sections[-1].title, sections[-1].place = one_line(token.content), place
        elif token.type == "inline" and items and not (items[-1].text or items[-1].children):
            items[-1].text, items[-1].place = token.content, place
        elif token.type == "inline":
            blocks.append(Block("text", line, token.content, place=place))
        elif token.type in ("fence", "code_block", "html_block"):
            if token.type == "fence":
                _check_fence(token, lines)
            # Code inside an item is listed with its section and never joined into a field.
            sections[-1].blocks.append(Block("html" if "html" in token.type else "code", line))
    return sections
