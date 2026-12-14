"""The Discover page's research briefs, import command and review checklist."""

import json
import shutil
import time
from dataclasses import replace
from html import unescape

import pytest

from etat_major.discover_briefs import MAX_BRIEF_CHARS, MAX_BRIEFS, BriefRow, build_briefs
from etat_major.discover_html import render
from etat_major.discover_view import DiscoverView, FindingRow, ResearchRow, discover_payload
from etat_major.research_brief import write_brief
from etat_major.workspace import load_workspace
from test_planning_web import client_for as client_for
from test_planning_web import planning_workspace as planning_workspace

FEATURE = "features/netlens/0031-latency-graph.md"


def _shown_brief(html, label="Research brief for netlens/0031"):
    start = f'<textarea readonly aria-label="{label}">'
    return unescape(html.split(start, 1)[1].split("</textarea>", 1)[0])


def _features(workspace):
    return load_workspace(workspace).features


def _set_outcome(workspace, text):
    path = workspace / FEATURE
    lines = path.read_text().splitlines()
    lines = [f"outcome: {json.dumps(text)}" if x.startswith("outcome:") else x for x in lines]
    path.write_text("\n".join(lines) + "\n")


def test_page_brief_matches_the_cli_brief(planning_workspace, client_for, tmp_path):
    out = tmp_path / "brief.md"
    write_brief("feature:netlens/0031", planning_workspace, out)
    with client_for(planning_workspace) as client:
        html = client.get("/discover").text
    assert _shown_brief(html) == out.read_text()
    assert "<textarea readonly" in html


def test_only_the_served_projects_features_get_a_brief(workspace_dir):
    features = _features(workspace_dir)
    assert [row.feature for row in build_briefs(features, "netlens")[0]] == ["netlens/0031"]
    assert build_briefs(features, "other") == ((), 0)


def test_a_refused_brief_names_the_field_and_shows_no_text(workspace_dir):
    _set_outcome(workspace_dir, "see /srv/secret-place")
    (row,), _ = build_briefs(_features(workspace_dir), "netlens")
    assert row.text is None and row.refused == "outcome"
    html = render(DiscoverView((), (), briefs=(row,)))
    assert "secret-place" not in html and "<textarea" not in html and "outcome" in html


def test_an_oversized_brief_is_refused(workspace_dir):
    _set_outcome(workspace_dir, "word " * MAX_BRIEF_CHARS)
    (row,), _ = build_briefs(_features(workspace_dir), "netlens")
    assert row.text is None and row.refused == "size"


def test_briefs_are_capped(workspace_dir):
    (feature,) = _features(workspace_dir)
    many = tuple(feature.model_copy(update={"id": f"{n:04d}"}) for n in range(MAX_BRIEFS + 3))
    rows, omitted = build_briefs(many, "netlens")
    assert len(rows) == MAX_BRIEFS and omitted == 3


def test_markup_in_a_brief_cannot_leave_the_text_box():
    row = BriefRow("netlens/0031", "Title", "</textarea><script>x</script>", None)
    html = render(DiscoverView((), (), briefs=(row,)))
    assert "<script>" not in html and html.count("</textarea>") == 1
    assert _shown_brief(html) == row.text


def test_oversized_briefs_do_not_hide_the_records(workspace_dir, monkeypatch):
    from etat_major import discover_html

    (row,), _ = build_briefs(_features(workspace_dir), "netlens")
    big = replace(row, text="x" * 5000)
    monkeypatch.setattr(discover_html, "LIMIT", 4000)
    html = render(DiscoverView((), (), briefs=(big,)))
    assert "No decisions recorded." in html and "Briefs left out" in html


def test_the_import_command_has_placeholders_only(planning_workspace, client_for):
    with client_for(planning_workspace) as client:
        html = client.get("/discover").text
    assert "etat-major research import ANSWER.md --workspace WORKSPACE --id NNNN" in html
    assert str(planning_workspace) not in html


def _research(status):
    rows = (
        FindingRow("f1", "Claim", None, None, True),
        FindingRow("f2", "Claim", "https://example.org/t", None, False),
    )
    return ResearchRow("0001", "Title", status, "ai-generated", None, rows, 0, ())


def test_unreviewed_research_gets_a_checklist_naming_unsourced_findings():
    html = render(DiscoverView((_research("unreviewed"),), ()))
    assert "Before marking this reviewed" in html and "Unsourced: <code>f1</code>." in html


def test_reviewed_research_gets_no_checklist():
    assert "Before marking this reviewed" not in render(DiscoverView((_research("reviewed"),), ()))


def test_briefs_stay_out_of_the_export_and_project_json(planning_workspace, client_for):
    rows, _ = build_briefs(_features(planning_workspace), "netlens")
    payload = discover_payload(DiscoverView((), (), briefs=rows, omitted_briefs=1))
    assert not {"briefs", "omitted_briefs"} & set(payload)
    with client_for(planning_workspace) as client:
        assert "# Research brief" not in client.get("/project.json").text


@pytest.mark.parametrize("unit", ["㌖", "a.", "-", "+", "%"])
def test_hostile_feature_text_is_checked_quickly(workspace_dir, unit):
    (feature,) = _features(workspace_dir)
    hostile = feature.model_copy(update={"outcome": (unit * 8100)[:8100]})
    started = time.perf_counter()
    build_briefs((hostile,) * MAX_BRIEFS, "netlens")
    assert time.perf_counter() - started < 5


def test_checklist_ids_are_redacted_and_bounded():
    rows = tuple(
        FindingRow(name, "Claim", None, None, True)
        for name in ["ghp_" + "a1" * 18, "x" * 300_000, *(f"f{n}" for n in range(60))]
    )
    research = replace(_research("unreviewed"), findings=rows, omitted_findings=3)
    html = render(DiscoverView((research,), ()))
    assert "ghp_" not in html and "x" * 100 not in html and len(html) < 30_000
    assert "more unsourced" in html and "not checked" in html
    assert "<code>f1</code>" in html


def test_checklists_and_briefs_give_way_before_the_records(workspace_dir, monkeypatch):
    from etat_major import discover_html

    view = DiscoverView((_research("unreviewed"),), ())
    plain = len(render(DiscoverView((_research("reviewed"),), ())).encode())
    monkeypatch.setattr(discover_html, "LIMIT", plain + 100)
    html = render(view)
    assert "Display truncated" not in html and "Before marking" not in html


def test_features_alone_link_discover(planning_workspace, client_for):
    shutil.rmtree(planning_workspace / "decisions")
    shutil.rmtree(planning_workspace / "research")
    with client_for(planning_workspace) as client:
        assert 'href="./discover"' in client.get("/planning").text


def test_duplicated_feature_ids_get_no_brief(planning_workspace, client_for):
    path = planning_workspace / FEATURE
    path.with_name("0031-again.md").write_text(path.read_text())
    with client_for(planning_workspace) as client:
        html = client.get("/discover").text
    assert 'aria-label="Research brief for netlens/0031"' not in html and "ambiguous" in html


def test_a_refused_title_is_not_shown(workspace_dir):
    (feature,) = _features(workspace_dir)
    hostile = feature.model_copy(update={"title": "password: hunter2"})
    (row,), _ = build_briefs((hostile,), "netlens")
    assert row.refused == "title" and "hunter2" not in row.title


def test_discover_shows_project_research_brief_without_exporting_it(
    planning_workspace, client_for, tmp_path
):
    out = tmp_path / "brief.md"
    write_brief("project:netlens", planning_workspace, out)
    with client_for(planning_workspace) as client:
        html = client.get("/discover").text
        assert _shown_brief(html, "Project competitor research brief") == out.read_text()
        assert "Now, Next, and Later" in html
        assert "Project competitor research" not in client.get("/project.json").text


def test_credential_label_with_long_whitespace_is_checked_quickly(workspace_dir):
    (feature,) = _features(workspace_dir)
    text = "token" + " " * 8000 + "unlabelled"
    hostile = feature.model_copy(update={"outcome": text})
    started = time.perf_counter()
    build_briefs((hostile,) * MAX_BRIEFS, "netlens")
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize("malformed", [False, True])
def test_discover_refuses_ambiguous_brief_beyond_diagnostic_cap(
    planning_workspace,
    client_for,
    malformed,
):
    feature = planning_workspace / FEATURE
    for index in range(200):
        feature.with_name(f"00-{index:03d}.md").write_text("invalid")
    feature.with_name("0031-again.md").write_text("invalid" if malformed else feature.read_text())
    with client_for(planning_workspace) as client:
        html = client.get("/discover").text
    assert 'aria-label="Research brief for netlens/0031"' not in html
    assert "ambiguous" in html


def test_project_brief_excludes_other_project_decision_backlinks(
    planning_workspace, client_for, tmp_path
):
    feature = planning_workspace / FEATURE
    other = feature.parent.with_name("other")
    other.mkdir()
    (other / feature.name).write_text(
        feature.read_text()
        .replace("project: netlens", "project: other")
        .replace("decision:0012", "decision:0090")
    )
    (planning_workspace / "decisions/0090-other.md").write_text(
        "---\nid: '0090'\nstatus: proposed\nquestion: Other project question\n---\n"
    )
    out = tmp_path / "brief.md"
    write_brief("project:netlens", planning_workspace, out)
    assert "Other project question" not in out.read_text()
    with client_for(planning_workspace) as client:
        html = client.get("/discover").text
    assert "Other project question" not in _shown_brief(html, "Project competitor research brief")


def test_the_demo_feature_brief_fits_the_cap(workspace_dir):
    (row,), _ = build_briefs(_features(workspace_dir), "netlens")
    assert row.refused is None and len(row.text) < MAX_BRIEF_CHARS


def test_a_source_the_added_sections_push_over_the_cap_is_refused_for_size(workspace_dir):
    # About 3,500 characters of plain words: no secret-like value, and small enough
    # that the brief fits the cap only without the planning sections.
    _set_outcome(workspace_dir, ("word " * 700).strip())
    (row,), _ = build_briefs(_features(workspace_dir), "netlens")
    assert row.text is None and row.refused == "size"


def test_a_source_just_under_the_cap_is_briefed(workspace_dir):
    _set_outcome(workspace_dir, ("word " * 500).strip())
    (row,), _ = build_briefs(_features(workspace_dir), "netlens")
    assert row.refused is None and 7000 < len(row.text) <= MAX_BRIEF_CHARS


def test_a_page_of_full_size_briefs_is_rendered_not_dropped(workspace_dir):
    (feature,) = _features(workspace_dir)
    big = feature.model_copy(update={"outcome": ("word " * 500).strip()})
    (best,), _ = build_briefs((big,), "netlens")
    assert best.text is not None
    rows = tuple(replace(best, feature=f"netlens/{n:04d}") for n in range(MAX_BRIEFS))
    html = render(DiscoverView((), (), briefs=rows, omitted_briefs=0))
    assert "Briefs left out" not in html
    assert html.count("<textarea") == MAX_BRIEFS
