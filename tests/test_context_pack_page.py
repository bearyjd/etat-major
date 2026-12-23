"""The Planning page offers each task's context pack as text to copy."""

import time
from html import unescape

import pytest

from browser_support import Tab, launched, serving
from context_pack_support import full_workspace, pack
from etat_major import context_pack_html
from etat_major.cli import main
from etat_major.context_pack_html import MAX_PAGE_CHARS, ContextPacks
from etat_major.planning_html import render
from etat_major.planning_view import PlanningInputs, load_planning_view
from etat_major.web import create_app
from junit_support import case, suite, write
from snapshot_support import record, task
from test_context_pack import HOSTILE, hostile_workspace
from test_progress import History

LABEL = "Context pack for demo/0002"


@pytest.fixture
def root(tmp_path):
    return full_workspace(tmp_path / "workspace")


def view_of(root):
    return load_planning_view(PlanningInputs(root, "demo"))


def shown(html, label=LABEL):
    start = f'<textarea readonly aria-label="{label}">'
    return unescape(html.split(start, 1)[1].split("</textarea>", 1)[0])


def test_the_page_shows_the_text_the_command_prints(root, tmp_path, capsys):
    xml = write(tmp_path / "junit.xml", suite(case("covers", "feature:demo/0031#a1")))
    (tmp_path / "git").mkdir()
    history = History(tmp_path / "git")
    history.commit("feat: graph\n\nTask: demo/0002")
    supplied = {"repo": history.repo, "prs": history.prs, "junit": xml}
    html = render(load_planning_view(PlanningInputs(root, "demo", **supplied)))
    flags = [part for name, path in supplied.items() for part in (f"--{name}", path)]
    assert shown(html) == pack(capsys, root, *flags)
    assert shown(render(view_of(root))) == pack(capsys, root)
    assert "Nothing is sent, started or queued from here." in html


def test_the_pack_stays_out_of_project_json(root):
    from fastapi.testclient import TestClient

    with TestClient(create_app(view_of(root)), base_url="http://127.0.0.1") as client:
        page = client.get("/planning")
        assert "script-src" not in page.headers["content-security-policy"]
        assert LABEL in page.text and "Task context pack" not in client.get("/project.json").text


def test_hostile_text_stays_in_the_box(tmp_path):
    html = render(view_of(hostile_workspace(tmp_path / "w", HOSTILE)))
    assert "<script" not in html
    assert html.count("<textarea ") == html.count("</textarea>") == 2
    assert "# Task context pack" in shown(html)


def test_a_repeated_task_id_gets_no_pack(root):
    values = {"title": "t", "initiative": "i", "owner": "o", "status": "ready", "project": "demo"}
    record(root, "tasks/demo/0002-again.md", id="0002", **values)
    html = render(view_of(root))
    assert LABEL not in html and "No context pack: task reference is ambiguous." in html


def test_open_tasks_come_first_and_the_rest_name_the_command(root, monkeypatch):
    task(root, "0000", status="done", accepted_by="x", accepted_on="2026-12-01")
    monkeypatch.setattr(context_pack_html, "MAX_PACKS", 2)
    html = render(view_of(root))
    assert LABEL in html and "Context pack for demo/0000" not in html
    assert "etat-major task context task:demo/0000 --workspace WORKSPACE" in html


def test_packs_on_one_page_are_bounded(tmp_path):
    root = tmp_path / "w"
    for number in range(60):
        task(
            root,
            f"{number:04d}",
            title="word " * 400,
            body="word " * 400,
            acceptance=["w " * 600] * 20,
        )
    started = time.perf_counter()
    packs = view_of(root)._context_packs
    assert isinstance(packs, ContextPacks) and 0 < len(packs.texts) < 60
    assert sum(map(len, packs.texts.values())) <= MAX_PAGE_CHARS
    assert time.perf_counter() - started < 10


def refuse(*_):
    raise AssertionError("a pack was built")


def test_an_export_builds_no_pack(root, monkeypatch, capsys):
    monkeypatch.setattr(context_pack_html, "pack_text", refuse)
    for action in ("planning", "discover"):
        assert (
            main(["export", action, "--json", "--workspace", str(root), "--project", "demo"]) == 0
        )
    capsys.readouterr()
    with pytest.raises(AssertionError, match="a pack was built"):
        render(view_of(root))


def test_the_checking_work_of_one_page_is_bounded(tmp_path):
    root = tmp_path / "w"
    for number in range(20):
        items = [(f"x{number}y{item}-" + "sk-" * 700)[:1990] for item in range(60)]
        task(root, f"{number:04d}", title="t", acceptance=items)
    started = time.process_time()
    html = render(view_of(root))
    assert time.process_time() - started < 10
    # Each pack checks 60 fields of almost 2,000 characters and shows only "[redacted]".
    assert 0 < html.count('<details class="pack">') < 10
    assert "etat-major task context task:demo/0019 --workspace WORKSPACE" in html


@pytest.mark.parametrize("width", [360, 1280])
def test_an_open_pack_adds_no_sideways_scroll(tmp_path, width):
    root = hostile_workspace(tmp_path / "w", "W" * 300)
    with serving(create_app(view_of(root))) as origin, launched(tmp_path / "profile") as browser:
        tab = Tab(browser, width)
        tab.open(f"{origin}/planning")
        tab.wait("document.readyState === 'complete' && !!document.querySelector('.pack')")
        tab.run("document.querySelectorAll('details').forEach(d => { d.open = true })")
        assert tab.run("innerWidth") == width
        assert tab.run("document.querySelector('.pack textarea').offsetHeight") > 0
        assert tab.run("document.documentElement.scrollWidth") <= width
        assert tab.problems() == []
