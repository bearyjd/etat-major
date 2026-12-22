"""Discover groups UX findings by the features whose records cite them."""

import json
import re
from html import unescape

import pytest

from etat_major import discover_html, discover_view
from etat_major.discover_html import render
from etat_major.discover_view import build_discover, discover_payload
from etat_major.planning_view import PlanningInputs, load_planning_view
from etat_major.workspace import load_workspace

URL = "https://example.org/ux"
HOSTILE = "<img src=x onerror=alert(1)></li><script>x</script> /srv/private/key"


def _research(
    root,
    id_="0001",
    findings=("f1",),
    *,
    text=None,
    undated=(),
    kind="ux",
    status="unreviewed",
    name="ux",
):
    folder = root / "research"
    folder.mkdir(exist_ok=True)
    rows = "".join(
        f"  - id: {f}\n    text: {json.dumps(text or f'Claim {id_} {f}')}\n    source: {URL}\n"
        f"    evidence: {'unverified' if f in undated else 'author'}\n"
        f"{'    source_date_missing: true' + chr(10) if f in undated else ''}"
        for f in findings
    )
    (folder / f"{id_}-{name}.md").write_text(
        f"---\nid: '{id_}'\ntitle: UX review\nstatus: {status}\nprovenance: ai-generated\n"
        f"sources:\n  - {{url: '{URL}', date: 2026-09-14, kind: {kind}, evidence: author}}\n"
        f"findings:\n{rows}---\n"
    )


def _feature(root, id_, *refs, project="example", title="Feature", extra=""):
    folder = root / "features" / project
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{id_}-feature.md").write_text(
        f"---\nid: '{id_}'\nproject: {project}\ntitle: {json.dumps(title)}\nstatus: proposed\n"
        f"research: {json.dumps(list(refs))}\n{extra}---\n"
    )


def _groups(html):
    """Return {heading text: group HTML} from the UX section."""
    section = html.split("<h2>UI and UX findings</h2>", 1)[1].split("</section>", 1)[0]
    parts = section.split("<h3>")[1:]
    return {
        " ".join(unescape(re.sub(r"<[^>]+>", "", part.split("</h3>")[0])).split()): part
        for part in parts
    }


def _page(root):
    return render(load_planning_view(PlanningInputs(root, "example"))._discover)


def test_a_finding_reference_links_only_that_finding(tmp_path):
    _research(tmp_path, findings=("f1", "f2"))
    _feature(tmp_path, "0010", "research:0001#f1", title="Scan")
    groups = _groups(_page(tmp_path))
    assert list(groups) == ["example/0010 · Scan", "Not linked to a feature"]
    linked, rest = groups.values()
    assert "Claim 0001 f1" in linked and "Claim 0001 f2" not in linked
    assert "Claim 0001 f2" in rest and "Claim 0001 f1" not in rest
    assert 'href="./planning#feature-example-0010"' in linked


def test_a_whole_record_reference_links_every_ux_finding_once(tmp_path):
    _research(tmp_path, findings=("f1", "f2"))
    _feature(tmp_path, "0010", "research:0001", "research:0001#f1")
    _feature(tmp_path, "0011", "research:0001#f2")
    first, second = _groups(_page(tmp_path)).values()
    assert first.count("Claim 0001 f1") == 1 and first.count("Claim 0001 f2") == 1
    assert "Claim 0001 f2" in second and "Claim 0001 f1" not in second


def test_no_link_is_guessed_from_the_text(tmp_path):
    _research(tmp_path, text="The Scan screen of feature example/0010 is slow")
    _feature(tmp_path, "0010", title="Scan screen")
    assert list(_groups(_page(tmp_path))) == ["Not linked to a feature"]


def test_a_link_from_another_project_is_not_called_unlinked(tmp_path):
    _research(tmp_path)
    _feature(tmp_path, "0010")
    _feature(tmp_path, "0099", "research:0001", project="other", title="Secret plan")
    html = _page(tmp_path)
    assert list(_groups(html)) == ["Linked only to features of other projects"]
    assert "Secret plan" not in html and "other/0099" not in html


def test_source_and_review_labels_stay_on_grouped_findings(tmp_path):
    _research(tmp_path, findings=("f1", "f2"), undated=("f2",))
    _feature(tmp_path, "0010", "research:0001")
    [group] = _groups(_page(tmp_path)).values()
    dated, undated = group.split('href="#research-0001"')[1:]
    for entry in (dated, undated):
        assert ">unreviewed<" in entry and ">ai-generated<" in entry
    assert ">sourced<" in dated and f"{URL} · 2026-09-14" in dated
    assert ">unsourced<" in undated and "no dated source" in undated


def test_other_kinds_are_not_grouped(tmp_path):
    _research(tmp_path, kind="docs")
    _feature(tmp_path, "0010", "research:0001")
    assert "UI and UX findings" not in _page(tmp_path)


@pytest.mark.parametrize("other_kind", ["docs", "ux"])
@pytest.mark.parametrize("linked", [True, False])
def test_records_sharing_an_id_keep_their_own_finding_and_labels(tmp_path, other_kind, linked):
    _research(tmp_path, text="Claim A", name="a")
    _research(tmp_path, text="Claim B", name="b", kind=other_kind, status="reviewed")
    _feature(tmp_path, "0010", *(["research:0001"] if linked else []))
    [group] = _groups(_page(tmp_path)).values()
    entries = group.split('href="#research-0001"')[1:]
    assert len(entries) == (2 if other_kind == "ux" else 1)
    assert "Claim A" in entries[0] and ">unreviewed<" in entries[0]
    assert ">reviewed<" not in entries[0]
    if other_kind == "ux":
        assert "Claim B" in entries[1] and ">reviewed<" in entries[1]
    else:
        assert "Claim B" not in group


def test_hostile_text_is_escaped_and_redacted(tmp_path):
    _research(tmp_path, text=HOSTILE)
    _feature(tmp_path, "0010", "research:0001", title=HOSTILE)
    html = _page(tmp_path)
    section = html.split("<h2>UI and UX findings</h2>", 1)[1].split("</section>", 1)[0]
    assert section.count("&lt;img src=x") == 2
    assert "<img" not in html and "<script" not in html and "/srv/private" not in section


def test_the_cap_covers_repeated_entries_and_hidden_records(tmp_path, monkeypatch):
    monkeypatch.setattr(discover_view, "MAX_UX_FINDINGS", 3)
    monkeypatch.setattr(discover_view, "MAX_RESEARCH", 1)
    _research(tmp_path, findings=("f1", "f2"))
    _research(tmp_path, "0002")
    for id_ in ("0010", "0011"):
        _feature(tmp_path, id_, "research:0001")
    html = _page(tmp_path)
    assert sum(g.count("Claim 0001") for g in _groups(html).values()) == 3
    assert "2 more UX entries omitted" in html


def test_a_page_without_room_says_the_group_was_left_out(tmp_path, monkeypatch):
    _research(tmp_path, findings=[f"f{n}" for n in range(30)])
    view = build_discover(load_workspace(tmp_path))
    monkeypatch.setattr(discover_html, "LIMIT", len(render(view).encode()) - 3000)
    html = render(view)
    assert "Claim 0001 f1" in html and "Not linked to a feature" not in html
    assert "UX groups left out to keep the page small" in html


@pytest.mark.parametrize("linked", [True, False])
def test_the_export_has_no_groups(tmp_path, linked):
    _research(tmp_path)
    _feature(tmp_path, "0010", *(["research:0001#f1"] if linked else []))
    payload = discover_payload(build_discover(load_workspace(tmp_path)))
    assert set(payload) == {
        *("schema", "version", "research", "decisions", "omitted_research"),
        *("omitted_decisions", "issue_count", "query"),
    }
    [research] = payload["research"]
    assert research["features"] == (["example/0010"] if linked else [])
