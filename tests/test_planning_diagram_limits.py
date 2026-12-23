"""Mermaid's character limit and the caching of its script on the Planning page."""

import hashlib
from pathlib import Path

import pytest

from etat_major.planning_diagrams import MAX_CHARACTERS, MAX_KIB, MERMAID_PATH, load_diagrams
from etat_major.planning_html import render
from test_planning_diagrams import (
    BASE_POLICY,
    FLOW,
    MERMAID_SHA256,
    PACKAGE,
    client,
    section,
    view_of,
    write_diagram,
    write_vision,
)
from test_planning_diagrams import diagram_workspace as diagram_workspace


def sized(length, line):
    """A drawable diagram whose processed text has exactly this many UTF-16 units."""
    processed = line.expandtabs(4).replace("\u200b", r"\u200b")
    room = length - len(FLOW)
    size = len(processed.encode("utf-16-le")) // 2
    return FLOW + line * (room // size) + "%" * (room % size)


GROWING = {"tabs": "\t\t\t\t%% x\n", "escapes": "%% \u200b\u200b\u200b\n"}


@pytest.mark.parametrize("line", GROWING.values(), ids=GROWING)
def test_the_limit_counts_the_text_that_mermaid_gets(diagram_workspace, line):
    at, over = sized(MAX_CHARACTERS, line), sized(MAX_CHARACTERS + 1, line)
    assert max(len(at.encode()), len(over.encode())) < MAX_KIB * 1024
    write_diagram(diagram_workspace, "at.mmd", at)
    write_diagram(diagram_workspace, "over.mmd", over)
    write_vision(diagram_workspace, "at.mmd", "over.mmd")
    first, second = load_diagrams(diagram_workspace, "netlens").rows
    assert first.problem is None and len(first.source) == MAX_CHARACTERS
    assert second.source == "" and "50,001 characters" in second.problem
    body = section(render(view_of(diagram_workspace)))
    assert body.count("<figure") == 1
    assert "<code>diagrams/over.mmd</code> cannot be shown: " in body
    assert "Mermaid draws at most 50,000" in body


def test_the_limit_counts_utf16_units_as_a_browser_does(diagram_workspace):
    line = "\t" * 8 + "%% \U0001f600\n"
    write_diagram(diagram_workspace, "latency-flow.mmd", sized(MAX_CHARACTERS + 1, line))
    [row] = load_diagrams(diagram_workspace, "netlens").rows
    assert "50,001 characters" in row.problem


def test_the_loader_and_the_server_use_one_limit():
    loader = (PACKAGE / "assets" / "diagrams.js").read_text()
    assert f"maxTextSize: {MAX_CHARACTERS}," in loader


def test_only_the_version_named_script_may_be_cached(diagram_workspace):
    pages = ("/", "/planning", "/fleet", "/discover", "/understand", "/project.json")
    with client(diagram_workspace) as http:
        mermaid = http.get(f"/{MERMAID_PATH}")
        others = {path: http.get(path) for path in (*pages, "/assets/diagrams.js")}
    # The name holds the release, so an upgrade changes the address and cannot meet an old copy.
    assert mermaid.headers["cache-control"] == "private, max-age=31536000, immutable"
    assert mermaid.headers["content-security-policy"] == BASE_POLICY
    assert mermaid.headers["x-content-type-options"] == "nosniff"
    for path, response in others.items():
        assert response.headers["cache-control"] == "no-store", path
        assert response.headers["x-content-type-options"] == "nosniff"


def test_the_script_is_read_once_and_stays_the_release_it_is_named_after(
    diagram_workspace, monkeypatch
):
    reads = []
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda path: reads.append(path.name) or real(path))
    with client(diagram_workspace) as http:
        for _ in range(3):
            http.get(f"/{MERMAID_PATH}")
        assert reads.count("mermaid.min.js") == 1
        # Files replaced under a running server never appear under the old release's name.
        monkeypatch.setattr(Path, "read_bytes", lambda path: b"another release")
        body = http.get(f"/{MERMAID_PATH}").content
    assert hashlib.sha256(body).hexdigest() == MERMAID_SHA256
