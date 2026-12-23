"""Vision diagrams on the loopback Planning page: loading, markup, policy and shipped files."""

import hashlib
import json
import os
import re
import shutil
import tomllib
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import etat_major
from etat_major.planning_diagrams import (
    MAX_CHARACTERS,
    MAX_DIAGRAMS,
    MAX_KIB,
    MERMAID_PATH,
    load_diagrams,
)
from etat_major.planning_html import render
from etat_major.planning_view import PlanningInputs, load_planning_view, planning_payload
from etat_major.web import create_app

PACKAGE = Path(etat_major.__file__).parent
DEMO_DIAGRAMS = Path(__file__).parent / "fixtures" / "planning" / "diagrams"
VENDOR = PACKAGE / "vendor" / "mermaid"
MERMAID_SHA256 = "bf855332d909c8a5ec994c173e012110dea009ff1fc5d562cd736a76d4971bc5"
BASE_POLICY = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
DIAGRAM_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
    "base-uri 'none'; form-action 'none'"
)
FLOW = "flowchart LR\n  a --> b\n"


def write_vision(root, *names):
    lines = "".join(f"  - diagrams/{name}\n" for name in names)
    listed = f"diagrams:\n{lines}" if names else ""
    (root / "visions" / "netlens.md").write_text(
        f"---\nproject: netlens\nvision: See it\ngoals: [Show it]\n{listed}---\n"
    )


def write_diagram(root, name, text=FLOW):
    folder = root / "diagrams"
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(text)


@pytest.fixture
def diagram_workspace(workspace_dir):
    """The demo workspace, with the demo diagram listed in its vision."""
    shutil.copytree(DEMO_DIAGRAMS, workspace_dir / "diagrams")
    write_vision(workspace_dir, "latency-flow.mmd")
    return workspace_dir


def view_of(root):
    return load_planning_view(PlanningInputs(root, "netlens"))


def section(html):
    return html.split('<section id="diagrams"', 1)[1].split("</section>", 1)[0]


def client(root, **options):
    return TestClient(create_app(view_of(root), **options), base_url="http://127.0.0.1")


def test_demo_diagram_shows_its_escaped_source(diagram_workspace):
    html = render(view_of(diagram_workspace))
    source = (diagram_workspace / "diagrams" / "latency-flow.mmd").read_text()
    body = section(html)
    shown = re.search(r"<pre[^>]*><code>(.*?)</code></pre>", body, re.S).group(1)
    assert unescape(shown) == source
    assert "--&gt;" in shown
    assert "diagrams/latency-flow.mmd" in body
    assert "<details open>" in body
    assert '<a href="#diagrams">Diagrams</a>' in html
    scripts = re.findall(r"<script[^>]*>[^<]*</script>", html)
    assert scripts == [
        f'<script src="./{MERMAID_PATH}" defer></script>',
        '<script src="./assets/diagrams.js" defer></script>',
    ]


@pytest.mark.parametrize("route", ["/", "/planning"])
def test_only_the_page_with_diagrams_allows_its_own_scripts(diagram_workspace, route):
    with client(diagram_workspace) as http:
        policy = http.get(route).headers["content-security-policy"]
        others = ("/fleet", "/discover", "/understand", "/project.json")
        kept = {http.get(other).headers["content-security-policy"] for other in others}
    assert policy == DIAGRAM_POLICY
    assert "unsafe-eval" not in policy and "http" not in policy and "*" not in policy
    assert kept == {BASE_POLICY}


@pytest.mark.parametrize("listed", [(), ("gone.mmd",)])
def test_a_page_with_nothing_to_draw_keeps_the_policy_and_has_no_script(diagram_workspace, listed):
    write_vision(diagram_workspace, *listed)
    with client(diagram_workspace) as http:
        response = http.get("/")
    assert response.headers["content-security-policy"] == BASE_POLICY
    assert "<script" not in response.text
    assert ('id="diagrams"' in response.text) is bool(listed)


def test_a_workspace_without_a_vision_has_no_section(diagram_workspace):
    (diagram_workspace / "visions" / "netlens.md").unlink()
    assert 'id="diagrams"' not in render(view_of(diagram_workspace))


def test_refresh_follows_the_files_and_their_policy(diagram_workspace):
    write_vision(diagram_workspace)
    with client(diagram_workspace, reload=lambda: view_of(diagram_workspace)) as http:
        first = http.get("/")
        href = re.search(r'href="\.(/refresh[^"]*)"', first.text).group(1)
        assert first.headers["content-security-policy"] == BASE_POLICY
        write_vision(diagram_workspace, "new.mmd")
        write_diagram(diagram_workspace, "new.mmd")
        added = http.get(href)
        assert added.headers["content-security-policy"] == DIAGRAM_POLICY
        assert added.headers["referrer-policy"] == "no-referrer"
        assert "diagrams/new.mmd" in added.text
        write_vision(diagram_workspace)
        assert http.get(href).headers["content-security-policy"] == BASE_POLICY


def _with_portfolio(root):
    return load_planning_view(PlanningInputs(root, "netlens", portfolio=True))


def test_the_portfolio_never_allows_scripts(diagram_workspace):
    """Both pages come from one snapshot, but only Planning draws, before and after an update."""
    write_vision(diagram_workspace)

    def reload():
        return _with_portfolio(diagram_workspace)

    with TestClient(create_app(reload(), reload=reload), base_url="http://127.0.0.1") as http:
        first = http.get("/portfolio")
        href = re.search(r'href="\.(/portfolio-refresh[^"]*)"', first.text).group(1)
        assert http.get("/planning").headers["content-security-policy"] == BASE_POLICY
        write_vision(diagram_workspace, "latency-flow.mmd")
        for page in (first, http.get(href), http.get("/portfolio")):
            assert page.status_code == 200
            assert page.headers["content-security-policy"] == BASE_POLICY
            assert "<script" not in page.text and "latency-flow" not in page.text
        planning = http.get("/planning")
        exported = http.get("/project.json").text
    assert planning.headers["content-security-policy"] == DIAGRAM_POLICY
    assert 'href="./portfolio"' in planning.text and 'href="#diagrams"' in planning.text
    assert "latency-flow" not in exported and "portfolio" not in exported


def test_an_unusable_vision_is_named_on_planning_and_portfolio(diagram_workspace):
    def reload():
        return _with_portfolio(diagram_workspace)

    with TestClient(create_app(reload(), reload=reload), base_url="http://127.0.0.1") as http:
        href = re.search(r'href="\.(/refresh[^"]*)"', http.get("/").text).group(1)
        (diagram_workspace / "visions" / "netlens.md").write_text("---\nproject: other\n---\n")
        planning = http.get(href)
        portfolio = http.get("/portfolio").text
    assert "Snapshot updated" in planning.text
    assert "visions/netlens.md</code> cannot be read" in section(planning.text)
    assert planning.headers["content-security-policy"] == BASE_POLICY
    assert "The vision could not be read. See the record errors." in portfolio


def test_the_json_export_does_not_change(diagram_workspace):
    with_diagram = planning_payload(view_of(diagram_workspace))
    write_vision(diagram_workspace)
    assert json.dumps(with_diagram) == json.dumps(planning_payload(view_of(diagram_workspace)))


def test_diagrams_and_missing_checkpoint_links_share_the_page(diagram_workspace):
    folder = diagram_workspace / "milestones" / "netlens"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "m90-bare.md").write_text(
        "---\nid: m90\ntitle: Bare milestone\nhorizon: now\noutcome: One\n---\n"
    )
    view = view_of(diagram_workspace)
    html = render(view)
    order = [html.index(f'<section id="{name}"') for name in ("diagrams", "checkpoint-links")]
    assert order == sorted(order)
    assert "Bare milestone" in html[order[1] :] and "diagrams/latency-flow.mmd" in section(html)
    assert not [name for name in planning_payload(view) if name.startswith("_")]
    with client(diagram_workspace) as http:
        assert http.get("/").headers["content-security-policy"] == DIAGRAM_POLICY


def _missing(root):
    pass


def _oversized(root):
    write_diagram(root, "bad.mmd", "%" * (MAX_KIB * 1024 + 1))


def _symlink(root):
    write_diagram(root, "private.txt", "PRIVATE-CONTENT")
    (root / "diagrams" / "bad.mmd").symlink_to(root / "diagrams" / "private.txt")


def _binary(root):
    (root / "diagrams").mkdir(exist_ok=True)
    (root / "diagrams" / "bad.mmd").write_bytes(b"\xff\xfePRIVATE-CONTENT")


def _directory(root):
    (root / "diagrams" / "bad.mmd").mkdir(parents=True)


def _fifo(root):
    os.mkfifo(root / "diagrams" / "bad.mmd")


def _empty(root):
    write_diagram(root, "bad.mmd", " \n")


@pytest.mark.parametrize(
    ("prepare", "reason"),
    [
        (_missing, "file not found"),
        (_oversized, f"file exceeds the {MAX_KIB} KiB limit"),
        (_symlink, "symlink"),
        (_binary, "not UTF-8 text"),
        (_directory, "expected a regular file"),
        (_fifo, "expected a regular file"),
        (_empty, "empty"),
    ],
)
def test_an_unusable_file_shows_a_message_naming_it(diagram_workspace, prepare, reason):
    prepare(diagram_workspace)
    write_vision(diagram_workspace, "bad.mmd", "latency-flow.mmd")
    html = render(view_of(diagram_workspace))
    message = re.search(r"<p>([^<]*<code>diagrams/bad\.mmd</code>[^<]*)</p>", section(html))
    assert message and reason in message.group(1)
    assert "PRIVATE-CONTENT" not in html
    assert str(diagram_workspace) not in html
    assert "Scan a host" in html  # the other diagram still shows


def test_a_symlinked_diagrams_folder_is_not_followed(diagram_workspace, tmp_path):
    outside = tmp_path / "outside"
    (diagram_workspace / "diagrams").rename(outside)
    (diagram_workspace / "diagrams").symlink_to(outside, target_is_directory=True)
    html = render(view_of(diagram_workspace))
    assert "Scan a host" not in html
    assert "diagrams/latency-flow.mmd" in section(html) and "symlink" in section(html)


@pytest.mark.parametrize("break_it", ["frontmatter", "symlink"])
def test_an_unusable_vision_is_named(diagram_workspace, break_it):
    vision = diagram_workspace / "visions" / "netlens.md"
    if break_it == "frontmatter":
        vision.write_text("---\nproject: netlens\ndiagrams: [../private.mmd]\n---\n")
    else:
        vision.rename(diagram_workspace / "elsewhere.md")
        vision.symlink_to(diagram_workspace / "elsewhere.md")
    html = render(view_of(diagram_workspace))
    assert "<code>visions/netlens.md</code> cannot be read" in section(html)
    assert "<script" not in html and "private.mmd" not in html


def test_hostile_source_is_escaped_text(diagram_workspace):
    hostile = (
        "flowchart LR\n"
        '  a["</code></pre></details><script>alert(1)</script><img src=x onerror=alert(2)>"]\n'
        "\tb\u202e\x07\n"
    )
    write_diagram(diagram_workspace, "latency-flow.mmd", hostile)
    html = render(view_of(diagram_workspace))
    assert html.count("<script") == 2  # only the two local files
    assert "<img" not in html and "&lt;script&gt;alert(1)" in html
    assert "\u202e" not in html and "\x07" not in html
    assert r"\u202e" in html and r"\u0007" in html
    assert "    b" in html  # a tab becomes spaces, not an escape
    assert html.count("</section>") == html.count("<section")


def test_locations_are_redacted_and_shapes_are_kept(diagram_workspace):
    kept = "flowchart LR\n  a[/Input/] --> b[\\Output\\]\n  b --> c[/Top\\]\n  c --> d[<b>x</b>]\n"
    write_diagram(diagram_workspace, "latency-flow.mmd", kept)
    [diagram] = load_diagrams(diagram_workspace, "netlens").rows
    assert diagram.source == kept and not diagram.redacted
    private = (
        "flowchart LR\n  a[/home/alice/x/] --> b[https://host.invalid/x]\n"
        "  c[\\\\server\\share] --> d[ghp_" + "a" * 36 + "]\n"
    )
    write_diagram(diagram_workspace, "latency-flow.mmd", private)
    [diagram] = load_diagrams(diagram_workspace, "netlens").rows
    assert diagram.redacted
    for secret in ("alice", "host.invalid", "server", "ghp_"):
        assert secret not in diagram.source
    assert "were redacted" in section(render(view_of(diagram_workspace)))


@pytest.mark.parametrize(
    "line",
    [
        "a[/data/alice/key.db/] --> b",
        "a[/run/alice/key]",
        "a[/workspace/alice\\]",
        "a[\\\\media\\alice\\disk\\]",
        "a[/c/Users/alice/x]",
        'a["see [/workspace/alice/notes]"] --> b',
        "%% copied from [/data/alice/key]",
        "%% kept in [/alice/]",
        "a[/api/alice]",
        "a[/data</b>alice/key/]",
        "a[/data/]alice/key]",
        "a[/In/] --> b[/data/x</i> alice key/]",
        "a[/alice@nas/]",
        "a[/nas:alice/]",
        "a[/In/] \x00 b[/data/alice/]",
    ],
)
def test_a_path_in_a_slanted_label_is_redacted(diagram_workspace, line):
    write_diagram(diagram_workspace, "latency-flow.mmd", f"flowchart LR\n  {line}\n")
    html = section(render(view_of(diagram_workspace)))
    assert "alice" not in html
    assert "[redacted location]" in html and "were redacted" in html


@pytest.mark.parametrize(
    "line",
    [
        "a[/Two words/] --> b[\\Step: one/]",
        "a[/In<br/>and <b>out</b>/]",
        'a[/"Quoted"/]',
        "a[/In/]-->b[/Out/]:::hot",
    ],
)
def test_slanted_labels_without_a_path_are_kept(diagram_workspace, line):
    write_diagram(diagram_workspace, "latency-flow.mmd", f"flowchart LR\n  {line}\n")
    [diagram] = load_diagrams(diagram_workspace, "netlens").rows
    assert line in diagram.source and not diagram.redacted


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


def test_only_the_first_diagrams_are_shown_and_the_rest_counted(diagram_workspace):
    names = [f"d{number:02}.mmd" for number in range(MAX_DIAGRAMS + 3)]
    for name in names:
        write_diagram(diagram_workspace, name)
    write_vision(diagram_workspace, names[0], *names)
    body = section(render(view_of(diagram_workspace)))
    assert body.count("<figure") == MAX_DIAGRAMS
    assert "3 more diagrams" in body


def test_assets_are_served_as_shipped_and_read_only(diagram_workspace):
    with client(diagram_workspace) as http:
        mermaid = http.get(f"/{MERMAID_PATH}")
        loader = http.get("/assets/diagrams.js")
        assert hashlib.sha256(mermaid.content).hexdigest() == MERMAID_SHA256
        for response in (mermaid, loader):
            assert response.headers["content-type"].startswith("text/javascript")
            assert response.headers["x-content-type-options"] == "nosniff"
            assert response.headers["content-security-policy"] == BASE_POLICY
        assert http.post("/assets/diagrams.js").status_code == 405
        assert http.get("/assets/../web.py").status_code == 404
        assert http.get("/assets/%2e%2e/web.py").status_code == 404
        outside = http.get("/assets/diagrams.js", headers={"Host": "outside.invalid"})
        assert outside.status_code == 400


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


def test_the_vendored_release_is_pinned_with_its_license():
    source = tomllib.loads((VENDOR / "SOURCE.toml").read_text())
    data = (VENDOR / "mermaid.min.js").read_bytes()
    assert hashlib.sha256(data).hexdigest() == source["sha256"] == MERMAID_SHA256
    assert source["version"] == "13.0.0" and source["version"] in MERMAID_PATH
    assert source["license"] == "MIT"
    assert source["url"] == "https://registry.npmjs.org/mermaid/-/mermaid-13.0.0.tgz"
    assert source["repository"] == "https://github.com/mermaid-js/mermaid"
    assert "Permission is hereby granted, free of charge" in (VENDOR / "LICENSE").read_text()
    assert "BSD 3-Clause" in (VENDOR / "THIRD_PARTY_NOTICES").read_text()
    names = {path.name for path in VENDOR.iterdir()}
    assert names == {"LICENSE", "SOURCE.toml", "THIRD_PARTY_NOTICES", "mermaid.min.js"}


def test_the_loader_asks_for_strict_mode_and_never_writes_html():
    loader = (PACKAGE / "assets" / "diagrams.js").read_text()
    assert 'securityLevel: "strict"' in loader
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert sink not in loader
