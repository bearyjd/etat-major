"""The Planning page shows each feature's architecture links with the states ``trace`` computes."""

import json
from html.parser import HTMLParser

import pytest

from etat_major.cli import main
from test_planning_web import COMPONENTS, FIXTURES, GRAPH, PROJECT
from test_planning_web import client_for as client_for
from test_planning_web import planning_workspace as planning_workspace

TRAIL = FIXTURES / "trail" / "wiring-kotlin.json"
SYMBOL = (
    "core/scan/src/main/kotlin/com/ventouxlabs/netlens/core/scan/engine/"
    "SsdpScanner.kt#SsdpScannerImpl"
)
LINKS = (
    ("fp:f:app/build.gradle.kts", "new"),
    ("fp:f:app/src/net/Latency.kt", "new"),
    ("fp:f:app/build.gradle.kts", "modifies"),
    ("fp:f:app/src/net/Gone.kt", "uses"),
    ("component:netlens/core.network", "new"),
    ("component:netlens/gone", "modifies"),
    (f"trail:{SYMBOL}", "new"),
    (f"trail:{SYMBOL}", "uses"),
    ("trail:app/src/Missing.kt#Missing.run", "uses"),
)
NOTE = "not progress"


class ArchitectureItems(HTMLParser):
    """Collect (ref, relation, state) from the architecture lists of the page."""

    def __init__(self, html):
        super().__init__()
        self.rows = []
        self.depth = 0
        self.in_ref = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "li" and "data-relation" in attrs:
            self.rows.append(["", attrs["data-relation"], None])
            self.depth = 1
        elif self.depth and tag == "code":
            self.in_ref = True
        elif self.depth and "data-state" in attrs:
            self.rows[-1][2] = attrs["data-state"]

    def handle_endtag(self, tag):
        if tag == "li":
            self.depth = 0
        if tag == "code":
            self.in_ref = False

    def handle_data(self, data):
        if self.in_ref:
            self.rows[-1][0] += data


def _items(html):
    return sorted(map(tuple, ArchitectureItems(html).rows))


def _set_links(workspace, links):
    feature = next((workspace / "features" / PROJECT).glob("*.md"))
    head = feature.read_text().split("architecture:\n")[0]
    body = "".join(f"  - ref: '{ref}'\n    relation: {relation}\n" for ref, relation in links)
    feature.write_text(f"{head}architecture:\n{body}---\n")


def _trace(capsys, workspace, *flags):
    args = ["trace", "feature:netlens/0031", "--workspace", str(workspace), "--format", "json"]
    main([*args, *map(str, flags)])
    rows = json.loads(capsys.readouterr().out)["data"]["architecture"]
    return sorted((row["ref"], row["relation"], row["state"]) for row in rows)


@pytest.mark.parametrize(
    "flags",
    [
        (),
        ("--components", COMPONENTS),
        ("--graph", GRAPH),
        ("--trail", TRAIL),
        ("--components", COMPONENTS, "--graph", GRAPH, "--trail", TRAIL),
    ],
)
def test_page_states_equal_trace(planning_workspace, client_for, capsys, flags):
    (planning_workspace / "components" / COMPONENTS.name).unlink()
    _set_links(planning_workspace, LINKS)
    expected = _trace(capsys, planning_workspace, *flags)
    with client_for(planning_workspace, *flags) as client:
        assert _items(client.get("/").text) == expected
    states = {state for *_, state in expected}
    if not flags:
        assert states == {"unverified"}
    if len(flags) == 6:
        assert states == {"built", "gap", "existing", "stale"}


def test_page_groups_planned_and_existing_targets(planning_workspace, client_for):
    _set_links(planning_workspace, LINKS)
    with client_for(planning_workspace, "--graph", GRAPH) as client:
        page = client.get("/").text
    planned, touched = page.index("Planned (new)"), page.index("Existing code (modifies, uses)")
    assert planned < page.index("app/src/net/Latency.kt") < touched
    assert touched < page.index("app/src/net/Gone.kt")


def test_existing_is_never_shown_as_progress(planning_workspace, client_for):
    _set_links(planning_workspace, [("component:netlens/core.network", "modifies")])
    with client_for(planning_workspace) as client:
        page = client.get("/").text
        feature = client.get("/project.json").json()["features"][0]
    assert NOTE in page
    assert feature["architecture"][0]["state"] == "existing"
    assert feature["state"] == "planned"
    article = page.split('<article id="feature-netlens-0031"', 1)[1].split("</article>")[0]
    assert article.count('data-state="existing"') == 1
    assert article.index("Architecture") < article.index('data-state="existing"')


def test_note_is_absent_without_architecture_links(planning_workspace, client_for):
    feature = next((planning_workspace / "features" / PROJECT).glob("*.md"))
    feature.write_text(feature.read_text().split("architecture:\n")[0] + "---\n")
    with client_for(planning_workspace) as client:
        assert NOTE not in client.get("/").text


def test_long_link_lists_are_capped_with_omitted_states(planning_workspace, client_for):
    links = [(f"fp:f:src/File{index:03d}.kt", "new") for index in range(23)]
    _set_links(planning_workspace, [*links, ("fp:f:src/Gone.kt", "uses")])
    with client_for(planning_workspace, "--graph", GRAPH) as client:
        page = client.get("/").text
        exported = client.get("/project.json").json()["features"][0]["architecture"]
    assert len(_items(page)) == 20
    assert "4 more links not shown: 3 gap, 1 stale" in page
    assert len(exported) == 24


def test_links_to_other_projects_are_counted_not_named(planning_workspace, client_for):
    _set_links(planning_workspace, [("component:other/secret", "uses"), LINKS[0]])
    with client_for(planning_workspace) as client:
        page, raw = client.get("/").text, client.get("/project.json").text
    assert "1 link to another project not shown" in page
    assert "other/secret" not in page + raw
    assert "secret" not in page + raw


def test_only_foreign_links_still_show_the_count(planning_workspace, client_for):
    _set_links(planning_workspace, [("component:other/a", "uses"), ("component:other/b", "new")])
    with client_for(planning_workspace) as client:
        assert "2 links to other projects not shown" in client.get("/").text


def test_hostile_architecture_text_is_escaped(planning_workspace, client_for):
    model = planning_workspace / "components" / COMPONENTS.name
    text = model.read_text().replace("label: core/network", "label: '<img src=x>\"&'")
    model.write_text(text)
    symbol = "trail:app/src/A.kt#<script>alert(1)</script>"
    _set_links(planning_workspace, [("component:netlens/core.network", "uses"), (symbol, "new")])
    with client_for(planning_workspace) as client:
        page = client.get("/").text
    assert "<img" not in page and "<script" not in page
    assert "&lt;img src=x&gt;" in page


def test_planning_export_shape_is_unchanged(planning_workspace, client_for):
    _set_links(planning_workspace, [LINKS[0], ("component:other/a", "uses")])
    with client_for(planning_workspace) as client:
        payload = client.get("/project.json").json()
    assert not [key for key in payload if key.startswith("_")]
    assert payload["features"][0]["architecture"] == [
        {
            "ref": LINKS[0][0],
            "relation": "new",
            "state": "unverified",
            "provenance": "human",
            "target": None,
        }
    ]
