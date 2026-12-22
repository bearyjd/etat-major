"""The read-only portfolio page: every project of the workspace, one at a time."""

import re
from types import SimpleNamespace

import pytest

from etat_major import portfolio
from etat_major.discover_html import LIMIT
from etat_major.planning_roadmap import CheckpointRow, MilestoneRow
from etat_major.planning_view import PlanningInputs, load_planning_view, planning_payload
from etat_major.portfolio import BlockedTask, Portfolio, ProjectCard
from etat_major.portfolio_html import render
from etat_major.workspace import Issue
from test_planning_refresh import _status_timestamp
from test_planning_web import PRS, Page
from test_planning_web import client_for as client_for

HOSTILE = "<script>alert(1)</script><img src=x onerror=y>"


def _write(root, path, *lines, body=""):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(["---", *lines, "---", body]))
    return target


def _task(root, project, id_, *extra, status="ready", title="A task"):
    return _write(
        root,
        f"tasks/{project}/{id_}-task.md",
        f'id: "{id_}"',
        f"title: {title}",
        "initiative: demo",
        f"project: {project}",
        "owner: maintainer",
        f"status: {status}",
        *extra,
    )


def _milestone(
    root, project, id_, *checkpoints, horizon="now", title="A milestone", outcome="It works"
):
    steps = [f"  - {{id: {i}, title: {t}, proof: {p}}}" for i, t, p in checkpoints]
    return _write(
        root,
        f"milestones/{project}/{id_}-x.md",
        f"id: {id_}",
        f"title: {title}",
        f"horizon: {horizon}",
        f"outcome: {outcome}",
        *(["checkpoints:", *steps] if steps else []),
    )


def _vision(root, project, text):
    return _write(
        root, f"visions/{project}.md", f"project: {project}", f"vision: {text}", "goals: [g]"
    )


@pytest.fixture
def many(workspace_dir):
    """netlens (configured), alpha (healthy), empty (a vision only) and broken (invalid)."""
    root = workspace_dir
    _milestone(root, "netlens", "m4", ("c1", "Merged work", "pr"), ("c2", "Nothing yet", "release"))
    task = root / "tasks/netlens/0042-show-latency.md"
    task.write_text(task.read_text().replace("milestone: m3", "milestone: m4\ncheckpoint: c1"))
    _task(root, "netlens", "0050", status="blocked", title="Stuck by hand")
    _vision(root, "alpha", "Alpha helps people plan")
    _milestone(
        root, "alpha", "m1", ("c1", "Alpha merged", "pr"), ("c2", "Alpha accepted", "acceptance")
    )
    _milestone(root, "alpha", "m2", horizon="later", title="Alpha later")
    _task(root, "alpha", "0001", "milestone: m1", "checkpoint: c1", title="First")
    _task(root, "alpha", "0002", "depends_on: ['0001']", title="Waiting")
    accepted = ("milestone: m1", "checkpoint: c2", "accepted_by: a", "accepted_on: 2026-12-01")
    _task(root, "alpha", "0003", *accepted, status="done", title="Accepted")
    _vision(root, "empty", "Nothing is planned yet")
    _write(root, "features/broken/0001-x.md", "id: [", "nope")
    _write(root, "milestones/broken/m1-x.md", "id: m1", "horizon: someday")
    _write(root, "visions/broken.md", "project: other")
    return root


def _view(root, project="netlens", **options):
    return load_planning_view(PlanningInputs(root, project, portfolio=True, **options))


def _cards(html):
    found = re.findall(r'<article id="project-([^"]+)".*?</article>', html, re.S)
    whole = re.findall(r'(<article id="project-[^"]+".*?</article>)', html, re.S)
    return dict(zip(found, whole, strict=True))


def _checkpoint_items(html):
    """Each checkpoint line; the lookahead skips the list item of the milestone around it."""
    items = re.findall(r"<li>(?!<p>)(?:(?!<li>).)*?</li>", html)
    return [item for item in items if re.search(r"· (pr|release) ·", item)]


def test_lists_every_project_and_one_bad_project_hides_none(many, client_for):
    with client_for(many) as client:
        response = client.get("/portfolio")
    assert response.status_code == 200
    assert "default-src 'none'" in response.headers["content-security-policy"]
    cards = _cards(response.text)
    assert list(cards) == ["netlens", "alpha", "broken", "empty"]
    assert "Make network behavior visible during a scan" in cards["netlens"]
    assert "Alpha helps people plan" in cards["alpha"]
    assert cards["alpha"].index("<h4>Now</h4>") < cards["alpha"].index("<h4>Later</h4>")
    assert "Alpha later" in cards["alpha"] and "No record errors." in cards["alpha"]
    assert "Nothing is planned yet" in cards["empty"]
    for nothing in ("No milestones recorded.", "No blocked tasks.", "No record errors."):
        assert nothing in cards["empty"]
    for path in ("features/broken/0001-x.md", "milestones/broken/m1-x.md", "visions/broken.md"):
        assert path in cards["broken"]
        assert not any(path in cards[name] for name in ("netlens", "alpha", "empty"))
    assert "vision could not be read" in cards["broken"]
    assert "No milestones loaded." in cards["broken"]
    assert "No blocked tasks among the records that loaded." in cards["broken"]


def test_blocked_tasks_name_their_reason(many):
    cards = _cards(render(_view(many)))
    assert "Waiting" in cards["alpha"] and "Blocked by <code>alpha/0001</code>" in cards["alpha"]
    assert "Marked blocked in its record" in cards["netlens"]
    assert 'href="./planning#task-netlens-0050"' in cards["netlens"]
    assert "./planning#" not in cards["alpha"]


def test_configured_project_matches_its_planning_page(many, client_for):
    with client_for(many, "--prs", PRS) as client:
        planning = client.get("/planning").text
        card = _cards(client.get("/portfolio").text)["netlens"]
    section = planning.split('<section id="milestones">')[1].split("</section>")[0]
    expected = _checkpoint_items(section)
    assert len(expected) == 2
    assert _checkpoint_items(card) == expected
    assert 'data-state="proven"' in expected[0] and "<code>pr:" in expected[0]
    assert 'data-state="unverified"' in expected[1]
    articles = re.findall(r'<article id="task-netlens-(\d+)".*?</article>', planning, re.S)
    blocked = {
        id_
        for id_ in articles
        if '<p><span class="state" data-state="blocked">'
        in planning.split(f'<article id="task-netlens-{id_}"')[1].split("</article>")[0]
    }
    assert set(re.findall(r"#task-netlens-(\d+)", card)) == blocked == {"0050"}


def test_other_projects_read_unverified_and_say_why(many, tmp_path):
    # The recording names an alpha task, but it is the configured project's evidence.
    prs = tmp_path / "prs.json"
    prs.write_text(PRS.read_text().replace("netlens/0042", "alpha/0001"))
    html = render(_view(many, prs=prs))
    first, accepted = re.findall(r"<li>Alpha .*?</li>", _cards(html)["alpha"])
    assert 'data-state="unverified"' in first and "no recorded proof" in first
    # Acceptance is part of the task record, so it needs no evidence source.
    assert 'data-state="proven"' in accepted and "task:alpha/0003" in accepted
    assert "Evidence is not configured for this project" in _cards(html)["alpha"]
    assert "Evidence is not configured for this project" not in _cards(html)["netlens"]


def test_states_match_the_projects_own_planning_page(many):
    """Without evidence, alpha reads the same here as when it is the configured project."""
    here = {c.id: c for c in _view(many)._portfolio.projects}["alpha"]
    own = _view(many, "alpha")
    assert here.milestones == own.roadmap.milestones
    assert [t.id for t in here.blocked] == [t.id for t in own.tasks if t.state == "blocked"]


def test_no_score_total_script_or_wide_element(many):
    html = render(_view(many))
    main = html.split("<main>")[1]
    assert not re.search(r"\d+\s?%|\d+ (of|/) \d+", main)
    page = Page(html)
    assert {"script", "form", "progress", "meter", "table", "pre"}.isdisjoint(page.tags)
    assert len(page.ids) == len(set(page.ids))
    assert "not a ranking" in html
    assert "width=device-width" in html and "overflow-wrap: anywhere" in html


def test_project_and_row_caps_leave_a_notice(many, monkeypatch):
    monkeypatch.setattr(portfolio, "MAX_PROJECTS", 2)
    monkeypatch.setattr(portfolio, "MAX_ROWS", 1)
    _task(many, "alpha", "0004", "depends_on: ['0001']")
    _task(many, "alpha", "0005", "depends_on: ['0001']")
    _write(many, "features/alpha/0001-x.md", "id: [")
    _write(many, "features/alpha/0002-x.md", "id: [")
    html = render(_view(many))
    cards = _cards(html)
    assert list(cards) == ["netlens", "alpha"]
    assert "2 more projects not shown" in html
    assert "1 more milestone not shown" in cards["alpha"]
    assert "2 more blocked tasks not shown" in cards["alpha"]
    assert "1 more record error not shown" in cards["alpha"]
    assert "Alpha later" not in cards["alpha"]


def test_configured_project_survives_the_project_cap(many, monkeypatch):
    monkeypatch.setattr(portfolio, "MAX_PROJECTS", 1)
    _vision(many, "aaa", "First by name")
    assert [c.id for c in _view(many)._portfolio.projects] == ["netlens"]


def test_page_stays_under_the_size_limit_and_small_projects_stay_whole(workspace_dir):
    for index in range(portfolio.MAX_PROJECTS + 5):
        name = f"p{index:02}"
        _vision(workspace_dir, name, "'" + '"&' * 300 + "'")
        if index < 6:
            steps = [(f"c{n}", "'" + "<&" * 120 + "'", "pr") for n in range(20)]
            for row in range(20):
                _milestone(workspace_dir, name, f"m{row}", *steps)
            _write(workspace_dir, f"features/{name}/0001-x.md", "id: [")
    view = _view(workspace_dir)
    html = render(view)
    assert len(html.encode()) < LIMIT
    cards = _cards(html)
    assert len(cards) == portfolio.MAX_PROJECTS
    assert "6 more projects not shown" in html
    assert "left out to keep the page small" in cards["p00"]
    assert "features/p00/0001-x.md" in cards["p00"]
    assert "left out to keep the page small" not in cards["p20"]
    assert "left out to keep the page small" not in cards["netlens"]


def test_worst_case_cards_fit_and_keep_their_error_count():
    wide = "'" * 256
    steps = tuple(CheckpointRow("c", wide, "pr", "proven", ("pr:1",) * 20) for _ in range(20))
    milestone = MilestoneRow("x/m1", wide, "now", wide, None, (), (), steps)
    blocker = BlockedTask("x/1", wide, True, (("x/2", "ready"),) * 20)
    issue = Issue(wide, wide[:80], wide * 2)
    cards = tuple(
        ProjectCard(
            f"{index:0128}", index == 0, wide, False, (milestone,) * 20, 9,
            (blocker,) * 20, 9, (issue,) * 20, 9,
        )
        for index in range(portfolio.MAX_PROJECTS)
    )  # fmt: skip
    view = SimpleNamespace(project="x", _portfolio=Portfolio(cards, 1950, 9, 9))
    html = render(view)
    assert len(html.encode()) < LIMIT
    found = _cards(html)
    assert len(found) == portfolio.MAX_PROJECTS
    assert all("29 record errors" in card or "Record errors" in card for card in found.values())
    assert "1950 more projects not shown" in html


def test_a_long_blocker_list_says_it_may_be_cut(many):
    ids = [f"{n:04}" for n in range(100, 125)]
    for id_ in ids:
        _task(many, "alpha", id_)
    _task(many, "alpha", "0200", f"depends_on: {ids}")
    assert "and possibly more" in _cards(render(_view(many)))["alpha"]


def test_hostile_text_is_escaped_and_private_paths_are_redacted(many):
    quoted = f"'{HOSTILE} /home/someone/private \u202e'"
    _vision(many, "alpha", quoted)
    _milestone(many, "alpha", "m1", ("c1", quoted, "pr"), title=quoted, outcome=quoted)
    _task(many, "alpha", "0002", "depends_on: ['0001']", title=quoted)
    _write(many, "tasks/alpha/<img src=x>.md", "id: [")
    _write(many, "tasks/alpha/0009-x.md", f"{quoted}: 1")
    _write(many, "tasks/<b>bad/0001-x.md", "id: [")
    _write(many, "visions/<b>bad.md", "id: [")
    html = render(_view(many))
    assert {"script", "img", "b"}.isdisjoint(Page(html).tags)
    assert "&lt;script&gt;" in html
    assert "/home/someone" not in html and "\u202e" not in html
    assert str(many) not in html
    assert "1 folder or file name is not a project identifier" in html


def test_error_messages_are_escaped_and_redacted(many):
    # An invalid reference is quoted in the error message, so record text reaches it.
    bad = f"'{HOSTILE} /home/someone/private'"
    lines = ('id: "0001"', "project: alpha", "title: x", "status: idea", f"decisions: [{bad}]")
    _write(many, "features/alpha/0001-x.md", *lines)
    card = _cards(render(_view(many)))["alpha"]
    assert "<h4>Record errors</h4>" in card and "features/alpha/0001-x.md" in card
    assert "[redacted location]" in card
    assert "&lt;script&gt;alert(1)" in card
    assert {"script", "img"}.isdisjoint(Page(card).tags)
    assert "/home/someone" not in card


def test_symlinks_are_not_followed(many, tmp_path):
    outside = tmp_path / "outside"
    _write(outside, "m1-x.md", "id: m1", "title: Outside secret", "horizon: now", "outcome: x")
    (many / "milestones" / "linked").symlink_to(outside, target_is_directory=True)
    vision = _vision(tmp_path, "sly", "Outside secret")
    (many / "visions" / "sly.md").symlink_to(vision)
    html = render(_view(many))
    cards = _cards(html)
    assert "Outside secret" not in html
    assert "symlink" in cards["linked"] and "symlink" in cards["sly"]


def test_shared_and_unscoped_problems_are_counted_without_names(many):
    _write(many, "decisions/0099-private-name.md", "id: [")
    _write(many, "tasks/loose.md", "id: [")
    html = render(_view(many))
    assert "2 problems are in shared or misplaced records" in html
    assert "private-name" not in html and "loose.md" not in html
    assert len(_cards(html)) == 4


def test_unreadable_vision_folder_is_reported(many, tmp_path):
    (many / "visions").rename(tmp_path / "moved")
    (many / "visions").symlink_to(tmp_path / "moved", target_is_directory=True)
    html = render(_view(many))
    assert "1 problem is in shared or misplaced records" in html
    assert "Alpha helps people plan" not in html and "alpha" in _cards(html)


def _refresh_href(html):
    return next(h for h in Page(html).hrefs if h.startswith("./portfolio-refresh?token="))[1:]


def test_refresh_follows_the_snapshot_model(many, client_for):
    with client_for(many) as client:
        initial = client.get("/portfolio").text
        refresh = _refresh_href(initial)
        assert ">Update Portfolio</a>" in initial
        _vision(many, "alpha", "Alpha changed")
        assert "Alpha changed" not in client.get("/portfolio").text
        assert client.get("/portfolio-refresh").status_code == 403
        assert client.get("/portfolio-refresh?token=wrong").status_code == 403
        updated = client.get(refresh)
        assert updated.headers["referrer-policy"] == "no-referrer"
        assert "Alpha changed" in updated.text and "Snapshot updated" in updated.text
        assert "Alpha changed" in client.get("/portfolio").text
        assert client.post("/portfolio").status_code == 405

        # A bad record in another project is shown and does not refuse the update.
        _write(many, "tasks/empty/0001-x.md", "id: [")
        assert "tasks/empty/0001-x.md" in _cards(client.get(refresh).text)["empty"]

        # A bad record in the configured project keeps the whole previous snapshot.
        kept = client.get("/portfolio").text
        _write(many, "tasks/netlens/0099-x.md", "id: [")
        _vision(many, "alpha", "Alpha changed again")
        failed = client.get(refresh).text
        assert "Showing the previous snapshot. New record errors were found." in failed
        assert "Alpha changed again" not in failed
        assert _status_timestamp(failed) == _status_timestamp(kept)
        assert "Showing the previous snapshot" in client.get("/planning").text


def test_a_vision_that_becomes_unreadable_does_not_refuse_the_update(many, client_for):
    """The Planning snapshot does not check visions, so its refusal rule leaves them out."""
    with client_for(many) as client:
        refresh = _refresh_href(client.get("/portfolio").text)
        _write(many, "visions/netlens.md", "project: wrong")
        updated = client.get(refresh).text
    card = _cards(updated)["netlens"]
    assert "Snapshot updated" in updated
    assert "The vision could not be read. See the record errors." in card
    assert "visions/netlens.md" in card


def test_planning_links_here_and_exports_do_not_carry_the_portfolio(many, client_for):
    with client_for(many) as client:
        assert "./portfolio" in Page(client.get("/planning").text).hrefs
        assert "alpha" not in client.get("/project.json").text
    view = load_planning_view(PlanningInputs(many, "netlens"))
    assert view._portfolio is None
    assert planning_payload(view) == planning_payload(_view(many))


def test_portfolio_is_unavailable_without_a_snapshot(many):
    from fastapi.testclient import TestClient

    from etat_major.web import create_app

    view = load_planning_view(PlanningInputs(many, "netlens"))
    with TestClient(create_app(view), base_url="http://127.0.0.1") as client:
        assert client.get("/portfolio").status_code == 404
        assert "./portfolio" not in Page(client.get("/planning").text).hrefs
