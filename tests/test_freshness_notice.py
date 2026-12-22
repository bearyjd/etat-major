"""The Planning and Understand notice that compares recordings with the repository HEAD."""

from dataclasses import replace
from html import unescape
from pathlib import Path

import pytest

from etat_major import evidence_git, understand_html
from etat_major.freshness import freshness_notice
from etat_major.planning_html import render
from etat_major.planning_view import PlanningInputs, load_planning_view, planning_payload
from etat_major.understand import Artifact, revision_freshness
from test_planning_refresh import _refresh_href
from test_planning_web import GRAPH, Page
from test_planning_web import client_for as client_for
from test_planning_web import planning_workspace as planning_workspace
from test_progress import History

ROOT = Path(__file__).resolve().parents[1]
TRAIL = ROOT / "tests/fixtures/trail/wiring-kotlin.json"
PAGES = ("/planning", "/understand")
DIFFERS = "Recordings differ from the repository HEAD"
UNCOMPARED = "Recordings not compared with the repository HEAD"
FLOORPLAN_COMMAND = "etat-major floorplan refresh --copy disposable-copy --source pinned-floorplan"


@pytest.fixture
def history(tmp_path):
    root = tmp_path / "history"
    root.mkdir()
    return History(root)


def notice(html):
    """Return the notice as unescaped HTML, or an empty string."""
    parts = html.split('<aside id="recording-revisions"')
    assert len(parts) <= 2
    return unescape(parts[1].split("</aside>", 1)[0]) if len(parts) == 2 else ""


def flags(floorplan=None, trail=None, repo=None):
    result = ["--graph", GRAPH, "--trail", TRAIL]
    for flag, value in (
        ("--floorplan-revision", floorplan),
        ("--trail-revision", trail),
        ("--repo", repo),
    ):
        result += [flag, value] if value else []
    return result


@pytest.mark.parametrize("path", PAGES)
def test_matching_recordings_show_no_notice(client_for, planning_workspace, history, path):
    client = client_for(planning_workspace, *flags(history.base, history.base, history.repo))
    assert notice(client.get(path).text) == ""


@pytest.mark.parametrize("path", PAGES)
def test_differing_recording_names_revisions_facts_and_command(
    client_for, planning_workspace, history, path
):
    head = history.commit("Later work")
    client = client_for(planning_workspace, *flags(history.base, head, history.repo))
    text = notice(client.get(path).text)
    assert DIFFERS in text and UNCOMPARED not in text
    assert "Floorplan" in text and "Trail" not in text
    assert history.base in text and head in text
    assert "ownership coverage" in text and "architecture link states" in text
    assert FLOORPLAN_COMMAND in text and "--floorplan-revision" in text


def test_differing_trail_names_its_own_facts_and_runner(client_for, planning_workspace, history):
    head = history.commit("Later work")
    client = client_for(planning_workspace, *flags(head, history.base, history.repo))
    text = notice(client.get("/understand").text)
    assert "Trail" in text and "Floorplan" not in text
    assert "callers" in text and "source excerpts" in text
    assert "run_trail" in text and "docs/contracts/trail-adapter.md" in text
    assert "--trail-revision" in text


def test_named_commands_are_documented():
    assert FLOORPLAN_COMMAND in (ROOT / "docs/FLOORPLAN-RUNNER.md").read_text()
    assert "run_trail(" in (ROOT / "docs/contracts/trail-adapter.md").read_text()


@pytest.mark.parametrize("path", PAGES)
def test_unknown_revision_is_neither_fresh_nor_stale(client_for, planning_workspace, history, path):
    client = client_for(planning_workspace, *flags(None, None, history.repo))
    text = notice(client.get(path).text)
    assert UNCOMPARED in text and DIFFERS not in text
    assert "--floorplan-revision" in text and "--trail-revision" in text
    assert "fresh" not in text.lower() and "stale" not in text.lower()
    assert "out of date" not in text


@pytest.mark.parametrize("path", PAGES)
@pytest.mark.parametrize("repo", ["omitted", "absent", "no-commit"])
def test_missing_repository_is_unknown(
    client_for, planning_workspace, history, tmp_path, path, repo
):
    where = {"omitted": None, "absent": tmp_path / "gone", "no-commit": history.repo}[repo]
    if repo == "no-commit":
        history.git("symbolic-ref", "HEAD", "refs/heads/unborn")
    client = client_for(planning_workspace, *flags(history.base, history.base, where))
    text = notice(client.get(path).text)
    assert UNCOMPARED in text and DIFFERS not in text
    assert "--repo" in text and str(tmp_path) not in text
    assert "fresh" not in text.lower() and "stale" not in text.lower()


def test_differing_and_unknown_are_listed_apart(client_for, planning_workspace, history):
    head = history.commit("Later work")
    client = client_for(planning_workspace, *flags(history.base, None, history.repo))
    text = notice(client.get("/planning").text)
    differs, uncompared = text.split(UNCOMPARED)
    assert head in differs and "Floorplan" in differs and "Trail" not in differs
    assert "Trail" in uncompared and "Floorplan" not in uncompared


def test_no_recording_shows_no_notice(client_for, planning_workspace, history, tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{}")
    client = client_for(
        planning_workspace, "--repo", history.repo, "--trail", broken, "--trail-revision", "b" * 40
    )
    assert all(notice(client.get(path).text) == "" for path in PAGES)


def test_update_compares_again_and_drops_replaced_revision(
    client_for, planning_workspace, history, tmp_path
):
    trail = tmp_path / "wiring.json"
    trail.write_bytes(TRAIL.read_bytes())
    client = client_for(
        planning_workspace,
        *("--trail", trail, "--trail-revision", history.base, "--repo", history.repo),
    )
    page = client.get("/planning").text
    href = _refresh_href(page, "planning")
    assert notice(page) == ""
    head = history.commit("Later work")
    assert notice(client.get("/planning").text) == ""
    updated = notice(client.get(href).text)
    assert DIFFERS in updated and head in updated
    trail.write_text(trail.read_text() + " ")
    replaced = notice(client.get(href).text)
    assert UNCOMPARED in replaced and DIFFERS not in replaced


def test_source_label_says_what_it_compares(client_for, planning_workspace, history):
    head = history.commit("Later work")
    client = client_for(
        planning_workspace,
        *flags(history.base, history.base, history.repo),
        *("--source-revision", history.base),
    )
    page = client.get("/understand").text
    assert page.count("present · fresh") == 2 and head in notice(page)
    assert "compare with the source revision, not with HEAD" in page


def test_json_export_is_unchanged(planning_workspace, history):
    history.commit("Later work")
    inputs = PlanningInputs(planning_workspace, "netlens", trail=TRAIL, repo=history.repo)
    plain = load_planning_view(inputs)
    behind = load_planning_view(replace(inputs, trail_revision=history.base))
    assert DIFFERS in render(behind)
    assert planning_payload(behind) == planning_payload(plain)
    assert "head" not in planning_payload(behind)


def test_head_comes_from_the_existing_git_read(planning_workspace, history, monkeypatch):
    calls = []
    read = evidence_git._read

    def counted(fd, args, **kwargs):
        calls.append(args)
        return read(fd, args, **kwargs)

    monkeypatch.setattr(evidence_git, "_read", counted)
    git = evidence_git.load_git(history.repo, (), (), frozenset())
    assert git.head == history.base
    assert sum("HEAD^{commit}" in args for args in calls) == 1
    assert [args[0] for args in calls] == [
        "for-each-ref",
        "rev-parse",
        "rev-list",
        "log",
        "rev-parse",
        "ls-tree",
    ]


def test_hostile_text_is_escaped(planning_workspace):
    hostile = '"><script>alert(1)</script>\x1b[31m\u202e' + "x" * 5000
    view = load_planning_view(PlanningInputs(planning_workspace, "netlens", trail=TRAIL))
    artifacts = tuple(
        Artifact(label, "present", "unknown", hostile, "d") for label in ("Floorplan", "Trail")
    )
    inspect = replace(view._understand, artifacts=artifacts, head=hostile[::-1])
    text = freshness_notice(inspect)
    assert "Recordings differ" in text
    assert "<script" not in text and "\x1b" not in text and "\u202e" not in text
    assert "&lt;script&gt;" in text and len(text.encode()) < 8192
    page = render(replace(view, _understand=inspect))
    assert "script" not in Page(page).tags


def test_capped_understand_page_keeps_the_notice(
    client_for, planning_workspace, history, monkeypatch
):
    history.commit("Later work")
    client = client_for(planning_workspace, *flags(history.base, history.base, history.repo))
    full = len(client.get("/understand").content)
    monkeypatch.setattr(understand_html, "LIMIT", full)
    html = client.get("/understand").text
    assert "Display truncated" in html and DIFFERS in html
    assert len(html.encode()) < full


@pytest.mark.parametrize(
    ("recorded", "head", "expected"),
    [("a", "a", "fresh"), ("a", "b", "stale"), (None, "a", "unknown"), ("a", None, "unknown")],
)
def test_one_shared_comparison(recorded, head, expected):
    assert revision_freshness(recorded, head) == expected


def test_old_view_has_no_notice():
    assert freshness_notice(None) == ""
