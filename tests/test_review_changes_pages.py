"""Changes since a review on the loopback pages and in the JSON exports."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from etat_major.cli import main
from review_changes_support import CASES, HOSTILE, NOTE, Repo, research

SCHEMAS = Path(__file__).parents[1] / "docs/contracts/schemas"


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path / "repo")


def _export(repo, view, capsys):
    args = ["export", view, "--json", "--workspace", str(repo.workspace), "--project", "demo"]
    assert main(args) == 0
    payload = json.loads(capsys.readouterr().out)
    schema = json.loads((SCHEMAS / f"{view}.schema.json").read_text())
    assert [e.message for e in Draft202012Validator(schema).iter_errors(payload)] == []
    return payload


def test_exports_add_one_optional_key(repo, capsys):
    repo.commit(NOTE, research(status="unreviewed", review=""))
    for _, path, record in CASES:
        repo.commit(path, record("one", False))
    found, plan = _export(repo, "discover", capsys), _export(repo, "planning", capsys)
    rows = [*found["research"], *found["decisions"], *plan["features"], *plan["tasks"]]
    assert len(rows) == 5
    assert not any("review_changes" in row for row in rows)
    old_keys = [set(row) for row in rows]
    repo.commit(NOTE, research())
    for _, path, record in CASES:
        repo.commit(path, record("one", True))
    for _, path, record in CASES:
        repo.write(path, record("two", True))
    found, plan = _export(repo, "discover", capsys), _export(repo, "planning", capsys)
    rows = [*found["research"], *found["decisions"], *plan["features"], *plan["tasks"]]
    added = [set(row) - keys for row, keys in zip(rows, old_keys, strict=True)]
    assert added == [{"review_changes"}] * 3 + [set(), {"review_changes"}]  # task 0040 is a draft
    assert found["research"][0]["review_changes"]["state"] == "unchanged"
    assert found["decisions"][0]["review_changes"]["uncommitted"] is True


def test_nothing_is_written(repo, capsys):
    repo.commit(NOTE, research())
    repo.write(NOTE, research("Edited."))

    def files():
        return {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in repo.root.rglob("*")}

    before = files()
    _export(repo, "discover", capsys)
    assert files() == before


def _pages(repo):
    from etat_major import discover_html, planning_html
    from etat_major.planning_view import PlanningInputs, load_planning_view

    view = load_planning_view(PlanningInputs(repo.workspace, "demo"))
    return discover_html.render(view._discover), planning_html.render(view)


def test_pages_say_that_redaction_is_best_effort(repo):
    key, path, record = CASES[-1]
    repo.commit(NOTE, research())
    repo.commit(path, record("one", True))
    repo.write(NOTE, research(body="password: hunter2"))
    repo.write(path, record("password: hunter2", True))
    assert any("password: hunter2" in line for line in repo.changes(key).diff)
    for page in _pages(repo):
        assert "password: hunter2" in page  # shown as written, so the page must not deny it
        assert "Other secrets, such as passwords, are shown as written" in page
        assert "credentials are hidden" not in page


def test_pages_show_state_diff_and_reason(repo):
    reviewed = repo.commit(NOTE, research())
    for _, path, record in CASES:
        repo.commit(path, record("one", True))
    for _, path, record in CASES:
        repo.write(path, record(HOSTILE if path.startswith("tasks") else "two", True))
    discover, planning = _pages(repo)
    assert f"Unchanged since commit <code>{reviewed[:12]}</code> recorded the review." in discover
    assert "recorded the decision.</strong> Some of the edits are not committed." in discover
    assert "+chosen: two" in discover
    assert planning.count("recorded the acceptance.</strong>") == 2
    assert "+outcome: two" in planning
    assert "<script>alert" not in planning
    assert "<img" not in planning
    assert "+&lt;script&gt;alert(1)" in planning


def test_pages_say_unverified_and_stay_silent_without_a_review(repo, tmp_path):
    repo.write(NOTE, research())
    (repo.root / ".git").rename(tmp_path / "gone")
    discover, planning = _pages(repo)
    assert "Changes since the review: unverified. The workspace is not in a Git" in discover
    assert "since" not in planning.partition("<main>")[2]
    repo.write(NOTE, research(status="unreviewed", review=""))
    assert "hanges since" not in _pages(repo)[0]


def test_diffs_give_way_before_records_on_a_full_discover_page(repo, monkeypatch):
    from etat_major import discover_html

    repo.commit(NOTE, research())
    repo.commit(CASES[1][1], CASES[1][2]("one", False))
    repo.write(NOTE, research(body="\n".join("changed line" for _ in range(30))))
    full = _pages(repo)[0]
    monkeypatch.setattr(discover_html, "LIMIT", len(full.encode()))
    small = _pages(repo)[0]
    assert "+changed line" not in small
    assert "The diff is left out" in small
    assert "Changed since commit" in small
    assert 'aria-label="Research brief for demo/0031"' in small


def test_a_page_without_room_says_changes_are_left_out(repo, monkeypatch):
    from etat_major import discover_html

    repo.commit(NOTE, research())
    view = _view(repo)._discover
    monkeypatch.setattr(discover_html, "LIMIT", 0)
    sizes = []
    monkeypatch.setattr(
        discover_html, "_research", lambda row, **kw: sizes.append(kw["diffs"]) or ""
    )
    assert "Display truncated" in discover_html.render(view)
    assert sizes == [True, False, False, False, False, None]
    assert "may have changed" in discover_html._NO_CHANGES


def _view(repo):
    from etat_major.planning_view import PlanningInputs, load_planning_view

    return load_planning_view(PlanningInputs(repo.workspace, "demo"))


@pytest.mark.parametrize("width", [360, 1280])
def test_pages_do_not_scroll_sideways(repo, tmp_path, width):
    pytest.importorskip("fastapi")
    from browser_support import Tab, launched, serving
    from etat_major.web import create_app

    long = "w" * 240 + HOSTILE
    repo.commit(NOTE, research())
    repo.write(NOTE, research(body=long))
    for _, path, record in CASES:
        repo.commit(path, record("one", True))
        repo.write(path, record(long, True))
    with (
        serving(create_app(_view(repo))) as origin,
        launched(tmp_path / "profile") as browser,
    ):
        tab = Tab(browser, width)
        for page in ("discover", "planning"):
            tab.open(f"{origin}/{page}")
            tab.wait(f"location.pathname === '/{page}' && document.readyState === 'complete'")
            tab.run("document.querySelectorAll('details').forEach((one) => { one.open = true })")
            assert tab.run("document.querySelectorAll('pre').length") == 2
            assert tab.run("document.documentElement.scrollWidth <= innerWidth")
