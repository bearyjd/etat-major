"""The read-only task dependency view on the Planning page."""

import json
import re
from html import unescape

import pytest

from etat_major.planning_html import render
from etat_major.planning_view import PlanningInputs, load_planning_view, planning_payload
from etat_major.web import create_app

ACCEPTED = "accepted_by: alice\naccepted_on: 2026-11-21\n"


def _write(root, task_id, *depends_on, status="ready", title="Example"):
    folder = root / "tasks" / "example"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{task_id}-task.md").write_text(
        f"---\nid: '{task_id}'\ntitle: {title!r}\ninitiative: demo\nproject: example\n"
        f"owner: alice\nstatus: {status}\ndepends_on: {list(depends_on)!r}\n"
        f"{ACCEPTED if status == 'done' else ''}---\n"
    )


def _view(root, project="example"):
    return load_planning_view(PlanningInputs(root, project))


def _text(html):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def _article(html, task_id, project="example"):
    return html.split(f'<article id="task-{project}-{task_id}"', 1)[1].split("</article>", 1)[0]


def _section(html):
    return html.split('<section id="dependencies" class="panel">', 1)[1].split("</section>", 1)[0]


def _order(html):
    return re.findall(r'<li id="dependency-example-(\w+)">', _section(html))


def test_demo_dependencies_link_both_ways(workspace_dir):
    html = render(_view(workspace_dir, "netlens"))
    later, earlier = (_article(html, task_id, "netlens") for task_id in ("0042", "0041"))
    assert '<a href="#task-netlens-0041">netlens/0041</a>' in later
    assert "Depends on netlens/0041 done" in _text(later)
    assert '<a href="#task-netlens-0042">netlens/0042</a>' in earlier
    assert "Needed by netlens/0042 ready" in _text(earlier)
    assert "Blocked by" not in html
    section = _section(html)
    assert section.index('"dependency-netlens-0041"') < section.index('"dependency-netlens-0042"')
    assert '<a href="#dependencies">Dependencies</a>' in html


def test_demo_shows_dependencies_beside_architecture_links(workspace_dir):
    html = render(_view(workspace_dir, "netlens"))
    assert "<h4>Architecture</h4>" in html
    assert re.findall(r'<li id="dependency-([^"]+)">', _section(html)) == [
        "netlens-0041",
        "netlens-0042",
    ]
    for selector in ('.state[data-state="gap"]', '.state[data-state="existing"]', "ul, ol {"):
        assert selector in html
    ids = re.findall(r' id="([^"]*)"', html)
    assert len(ids) == len(set(ids))


def test_only_unmet_dependencies_block_a_task(tmp_path):
    _write(tmp_path, "0001", status="done")
    _write(tmp_path, "0002")
    _write(tmp_path, "0003", "0001", "0002", "0099")
    html = render(_view(tmp_path))
    text = _text(_article(html, "0003"))
    assert "Depends on example/0001 done example/0002 ready example/0099 missing" in text
    assert "Blocked by example/0002 ready example/0099 missing" in text
    assert "Blocked by example/0002 ready example/0099 missing" in _text(_section(html)).replace(
        " ,", ""
    )
    assert "#task-example-0099" not in html
    assert "unknown task id" in html  # existing validation still reports it


def test_done_task_is_not_reported_as_blocked(tmp_path):
    _write(tmp_path, "0001")
    _write(tmp_path, "0002", "0001", status="done")
    html = render(_view(tmp_path))
    assert "Depends on example/0001 ready" in _text(_article(html, "0002"))
    assert "Blocked by" not in html


def test_explicit_block_is_distinguished_from_dependencies(tmp_path):
    _write(tmp_path, "0001", status="done")
    _write(tmp_path, "0002", "0001", status="blocked")
    text = _text(_article(render(_view(tmp_path)), "0002"))
    assert "Marked blocked in its record" in text
    assert "Blocked by" not in text


def test_project_section_is_in_dependency_order(tmp_path):
    _write(tmp_path, "0001", "0003")
    _write(tmp_path, "0002", "0001")
    _write(tmp_path, "0003")
    _write(tmp_path, "0004")
    assert _order(render(_view(tmp_path))) == ["0003", "0001", "0002"]


@pytest.mark.parametrize("members", [("0001",), ("0001", "0002")])
def test_cycles_render_once_without_an_order(tmp_path, members):
    for index, member in enumerate(members):
        _write(tmp_path, member, members[(index + 1) % len(members)])
    _write(tmp_path, "0003", members[0])
    _write(tmp_path, "0004")
    _write(tmp_path, "0005", "0004")
    html = render(_view(tmp_path))
    assert _order(html) == ["0004", "0005", *members, "0003"]
    assert "No order" in _section(html)
    assert _section(html).index("No order") > _section(html).index('"dependency-example-0005"')
    assert "dependency cycle among task ids" in html


def test_dependency_view_escapes_hostile_titles(tmp_path):
    hostile = '<script>alert(1)</script><a href="https://x.invalid/">" onclick=x'
    _write(tmp_path, "0001", title=hostile)
    _write(tmp_path, "0002", "0001", title=hostile)
    html = render(_view(tmp_path))
    section = _section(html)
    assert "&lt;script&gt;" in section
    for markup in ("<script", "https://x.invalid", '" onclick'):
        assert markup not in html
    assert all(href.startswith("#task-") for href in re.findall(r'href="([^"]*)"', section))


def test_no_dependencies_adds_no_section(tmp_path):
    _write(tmp_path, "0001")
    html = render(_view(tmp_path))
    assert 'id="dependencies"' not in html
    assert "#dependencies" not in html


def test_large_chain_keeps_the_roadmap_caps_and_says_so(tmp_path):
    for number in range(130):
        _write(tmp_path, f"{number:04}", *([f"{number - 1:04}"] if number else []))
    html = render(_view(tmp_path))
    assert len(_order(html)) == 100
    assert "may be incomplete" in _section(html)
    assert "may be incomplete" in _article(html, "0129")


def test_blocker_past_the_dependency_cap_is_still_named(tmp_path):
    for number in range(25):
        _write(tmp_path, f"{number:04}", status="ready" if number == 24 else "done")
    _write(tmp_path, "0030", *(f"{number:04}" for number in range(25)))
    article = _article(render(_view(tmp_path)), "0030")
    assert "Blocked by example/0024 ready" in _text(article)
    assert "may be incomplete" in article


def test_oversized_roadmap_is_not_shown_as_no_dependencies(tmp_path, monkeypatch):
    monkeypatch.setattr("etat_major.planning_roadmap.MAX_BYTES", 10)
    _write(tmp_path, "0001")
    _write(tmp_path, "0002", "0001")
    html = render(_view(tmp_path))
    assert "may be incomplete" in _section(html)
    assert "may be incomplete" in _article(html, "0002")


def test_long_milestone_is_not_reported_as_missing_dependencies(tmp_path):
    for number in range(25):
        _write(tmp_path, f"{number:04}")
        path = tmp_path / "tasks" / "example" / f"{number:04}-task.md"
        path.write_text(path.read_text().replace("owner:", "milestone: m1\nowner:"))
    folder = tmp_path / "milestones" / "example"
    folder.mkdir(parents=True)
    (folder / "m1.md").write_text("---\nid: m1\ntitle: First\nhorizon: now\noutcome: Works\n---\n")
    view = _view(tmp_path)
    assert view.issues == () and view.roadmap.omitted == {"references": 5}
    html = render(view)
    assert "may be incomplete" not in html
    assert 'id="dependencies"' not in html


def test_page_keeps_its_policy_and_the_export_its_keys(tmp_path):
    from fastapi.testclient import TestClient

    _write(tmp_path, "0001")
    _write(tmp_path, "0002", "0001")
    view = _view(tmp_path)
    with TestClient(create_app(view), base_url="http://127.0.0.1") as client:
        response = client.get("/")
        assert client.get("/project.json").json() == json.loads(json.dumps(planning_payload(view)))
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert "<script" not in response.text and " style=" not in response.text
    assert set(planning_payload(view)["tasks"][0]) == {"id", "title", "state", "evidence"}
