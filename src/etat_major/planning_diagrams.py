"""Vision diagrams on the Planning page: bounded reads, escaped source and local drawing files."""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING

from etat_major.localfiles import entry_mode, open_directory, read_text_kib
from etat_major.planning import parse_vision
from etat_major.planning_markup import code
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import public_text, safe_field

if TYPE_CHECKING:
    from fastapi import FastAPI

MAX_KIB = 48  # of the file on disk
# Mermaid's limit for the text it gets, in UTF-16 units: `maxTextSize` in assets/diagrams.js.
MAX_CHARACTERS = 50_000
MAX_DIAGRAMS = 10
MERMAID_PATH = "assets/mermaid-13.0.0.min.js"
_LOADER_PATH = "assets/diagrams.js"
# The release in the name changes the address with every upgrade, so a browser may keep the file.
_CACHE = {MERMAID_PATH: {"Cache-Control": "private, max-age=31536000, immutable"}}
_ASSETS = {MERMAID_PATH: "vendor/mermaid/mermaid.min.js", _LOADER_PATH: "assets/diagrams.js"}
_CLOSING_TAG = re.compile(r"</(?=[a-z]+>)", re.IGNORECASE)
# Mermaid writes slanted shapes as id[/text/] and id[\text\]. Only a whole shape with no
# other slash in its text counts, so a longer path in the same place is still redacted.
_SLANTED = re.compile(
    r"(?<=\w)\[[\\/]((?:[^\\/\[\]]|<br ?/>)+)[\\/]\](?=\s|;|:::|<?--|<?==|<?-\.|$)", re.IGNORECASE
)
_HIDE = str.maketrans("/\\", "\x00\x01")
_SHOW = str.maketrans("\x00\x01", "/\\")

DIAGRAM_STYLE = """
figure { margin: 0 0 1.5rem; min-width: 0; }
.drawing { overflow: auto; contain: paint; background: #fffdf8; }
figure pre {
    margin: .5rem 0 0; padding: .8rem; overflow: auto; background: #eceee6; overflow-wrap: normal;
}
"""


@dataclass(frozen=True)
class Diagram:
    """One listed file: its public source, or the reason it cannot be shown."""

    path: str
    source: str = ""
    redacted: bool = False
    problem: str | None = None


@dataclass(frozen=True)
class Diagrams:
    vision: str
    rows: tuple[Diagram, ...] = ()
    omitted: int = 0
    problem: str | None = None

    @property
    def drawable(self) -> bool:
        return any(row.problem is None for row in self.rows)


def _hide_shape(match: re.Match[str]) -> str:
    shape, label = match[0], match[1]
    if public_text(f"{label}/", scp_remotes=True) != f"{label}/":
        return shape
    return shape[0] + shape[1].translate(_HIDE) + label + shape[-2].translate(_HIDE) + shape[-1]


def _public_line(line: str) -> str:
    """Redact the whole line at once, with Mermaid's own slashes out of the filter's sight."""
    if "\x00" in line or "\x01" in line:
        return public_text(line, scp_remotes=True)
    hidden = _CLOSING_TAG.sub(lambda tag: tag[0].translate(_HIDE), line)
    hidden = _SLANTED.sub(_hide_shape, hidden)
    return public_text(hidden, scp_remotes=True).translate(_SHOW)


def _public_source(text: str) -> tuple[str, bool]:
    """Redact like every other Planning field, one line at a time, keeping Mermaid's slashes."""
    lines = text.expandtabs(4).split("\n")
    cleaned = [_public_line(line) for line in lines]
    return safe_field("\n".join(cleaned), multiline=True), cleaned != lines


def _read(root_fd: int, name: str) -> Diagram:
    path = Path(name)
    try:
        with open_directory(path.parent, root_fd) as fd:
            text = read_text_kib(path, MAX_KIB, dir_fd=fd)
    except FileNotFoundError:
        return Diagram(name, problem="file not found")
    except UnicodeDecodeError:
        return Diagram(name, problem="not UTF-8 text")
    except ValueError as exc:
        return Diagram(name, problem=str(exc))
    except OSError:
        return Diagram(name, problem="cannot be opened without following a symlink")
    if not text.strip():
        return Diagram(name, problem="the file is empty")
    source, redacted = _public_source(text)
    # Tabs, escapes and redaction can make the text longer than the file.
    size = len(source.encode("utf-16-le", "surrogatepass")) // 2
    if size > MAX_CHARACTERS:
        detail = f"it has {size:,} characters once tabs, escapes and redactions are written out"
        return Diagram(name, problem=f"{detail}, and Mermaid draws at most {MAX_CHARACTERS:,}")
    return Diagram(name, source, redacted)


def load_diagrams(workspace: Path, project: str) -> Diagrams | None:
    """Read the diagrams a project's vision lists, or return None when it has no vision."""
    path = Path("visions") / f"{project}.md"
    vision_name = path.as_posix()
    try:
        with open_directory(workspace) as root_fd:
            with open_directory(path.parent, root_fd) as fd:
                entry_mode(path, fd)
                names = tuple(dict.fromkeys(parse_vision(path, dir_fd=fd).diagrams))
            rows = tuple(_read(root_fd, name) for name in names[:MAX_DIAGRAMS])
    except FileNotFoundError:
        return None
    except TaskFileError as exc:
        return Diagrams(vision_name, problem=f"invalid field {exc.field_name}")
    except (OSError, ValueError):
        return Diagrams(vision_name, problem="expected a regular file without symlinks")
    return Diagrams(vision_name, rows, len(names) - len(rows))


def _figure(row: Diagram) -> str:
    if row.problem is not None:
        return f"<p>{code(row.path)} cannot be shown: {escape(row.problem)}</p>"
    note = (
        '<p class="meta">Locations or tokens in this source were redacted, '
        "which can keep it from being drawn.</p>"
        if row.redacted
        else ""
    )
    return (
        f"<figure data-diagram><figcaption>{code(row.path)}</figcaption>"
        '<p class="meta" role="status"></p><div class="drawing"></div>'
        f"{note}<details open><summary>Diagram source</summary>"
        f'<pre tabindex="0">{code(row.source)}</pre></details></figure>'
    )


def diagrams_section(diagrams: Diagrams | None) -> str:
    """Render the section, with the scripts only when there is something to draw."""
    if diagrams is None or not (diagrams.rows or diagrams.problem):
        return ""
    body = "".join(map(_figure, diagrams.rows))
    if diagrams.problem:
        body = f"<p>{code(diagrams.vision)} cannot be read: {escape(diagrams.problem)}</p>"
    if diagrams.omitted:
        noun = "diagram" if diagrams.omitted == 1 else "diagrams"
        body += (
            f"<p>{diagrams.omitted} more {noun} listed in {code(diagrams.vision)}. "
            f"This page shows the first {MAX_DIAGRAMS}.</p>"
        )
    scripts = "".join(f'<script src="./{path}" defer></script>' for path in _ASSETS)
    return (
        f'<section id="diagrams" class="panel"><h2>Diagrams</h2>{body}</section>'
        f"{scripts if diagrams.drawable else ''}"
    )


def page_headers(diagrams: Diagrams | None, headers: dict[str, str]) -> dict[str, str]:
    """Allow scripts from this server, only for a page that has a diagram to draw.

    ``'self'`` is the narrowest source that works here. A path would name one host, and the
    page is also served through a proxy prefix. A nonce would repeat, because one rendered
    snapshot answers many requests. Every other response is ``nosniff`` and not a script.
    Styles need no change: the policy already allows the inline styles that Mermaid writes.
    """
    if diagrams is None or not diagrams.drawable:
        return headers
    name = "Content-Security-Policy"
    policy = headers[name].replace("default-src 'none';", "default-src 'none'; script-src 'self';")
    return {**headers, name: policy}


def register(app: FastAPI, headers: dict[str, str]) -> None:
    """Serve the two packaged scripts, and nothing else, by exact path.

    Both are read here, once, so files replaced under a running server cannot reach a browser
    under this release's name.
    """
    from fastapi import Response

    def serve(path: str, resource: str):
        response = Response(
            files("etat_major").joinpath(resource).read_bytes(),
            media_type="text/javascript",
            headers={**headers, **_CACHE.get(path, {})},
        )
        return lambda: response

    for path, resource in _ASSETS.items():
        app.get(f"/{path}")(serve(path, resource))
