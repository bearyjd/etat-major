"""The shareable snapshot: only chosen milestones, in one file that loads nothing."""

import json
import re
from datetime import UTC, datetime
from html.parser import HTMLParser

import pytest

from etat_major import roadmap_snapshot
from etat_major.cli import main
from etat_major.planning_view import PlanningInputs, load_planning_view
from etat_major.roadmap_snapshot import SnapshotInputs, build_snapshot
from snapshot_support import (
    arguments,
    commit,
    export,
    feature,
    git,
    init,
    milestone,
    record,
    task,
    visible,
)

OID = "a" * 40


class Parsed(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags, self.attributes, self.comments = [], [], []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes += [(tag, *pair) for pair in attrs]

    def handle_comment(self, data):
        self.comments.append(data)


@pytest.fixture
def demo(tmp_path):
    root = tmp_path / "workspace"
    milestone(
        root,
        "m1",
        target_date="2027-03-01",
        checkpoints=[
            {"id": "c1", "title": "Work merged", "proof": "pr"},
            {"id": "c2", "title": "Person agrees", "proof": "acceptance"},
        ],
    )
    milestone(root, "m2", horizon="later")
    task(root, "0001", milestone="m1", checkpoint="c1")
    done = {"status": "done", "accepted_by": "ann", "accepted_on": "2026-12-01"}
    task(root, "0002", milestone="m1", checkpoint="c2", **done)
    task(root, "0003", milestone="m1", depends_on=["0001"])
    task(root, "0004", milestone="m2")
    feature(root, "0001", milestones=["milestone:demo/m1"], tasks=["task:demo/0001"])
    feature(root, "0002", milestones=["milestone:demo/m2"])
    return root


def _prs(tmp_path):
    path = tmp_path / "prs.json"
    row = {
        "number": 7,
        "title": "ZQX pull request title",
        "body": "Task: demo/0001",
        "state": "MERGED",
        "isDraft": False,
        "mergedAt": "2026-12-01T00:00:00Z",
        "headRefName": "zqx-branch",
        "headRefOid": OID,
        "mergeCommit": {"oid": "b" * 40},
        "reviewDecision": "APPROVED",
        "statusCheckRollup": [],
    }
    path.write_text(json.dumps([row]))
    return path


def test_shows_only_the_chosen_milestone_and_its_rows(demo, capsys):
    text = visible(export(capsys, demo, "m1"))
    for shown in ("Title m1", "Outcome m1", "2027-03-01", "Work merged", "Person agrees"):
        assert shown in text
    for shown in ("Task 0001", "Task 0002", "Task 0003", "Feature 0001"):
        assert shown in text
    for hidden in ("m2", "Task 0004", "Feature 0002"):
        assert hidden not in text


def test_several_milestones_are_grouped_by_horizon(demo, capsys):
    text = visible(export(capsys, demo, "m2", "m1", "m1"))
    assert text.index("Now") < text.index("Title m1") < text.index("Later")
    assert text.index("Later") < text.index("Title m2")
    assert text.count("Title m1") == 1


def test_a_milestone_of_another_project_is_not_counted_as_hidden(demo, capsys):
    milestone(demo, "m1", project="other")
    refs = ["milestone:demo/m2", "milestone:other/m1"]
    feature(demo, "0003", milestones=refs)
    inputs = SnapshotInputs(demo, "demo", ("m1", "m2"))
    first, second = build_snapshot(inputs).milestones
    assert (first.omitted_features, second.omitted_features) == (0, 0)
    assert [item.id for item in second.features] == ["demo/0002", "demo/0003"]
    assert "not shown" not in visible(export(capsys, demo, "m1", "m2"))


def _plant(root):
    """Fill every field that nobody picked with ZQX, and keep the workspace valid."""
    record(
        root,
        "research/0001-x.md",
        "ZQX research body",
        id="0001",
        title="ZQX research title",
        question="ZQX research question",
        provenance="ai-generated",
        status="reviewed",
        reviewed_by="ZQX reviewer",
        reviewed_on="2019-03-07",
        sources=[{"url": "https://zqx.example.invalid/zqx", "date": "2019-03-07"}],
        findings=[{"id": "zqx1", "text": "ZQX finding", "evidence": "unverified"}],
    )
    record(
        root,
        "decisions/0001-x.md",
        "ZQX decision body",
        id="0001",
        question="ZQX decision question",
        status="approved",
        decided_on="2019-03-07",
        decided_by="human",
        chosen="ZQX choice",
        alternatives=[{"option": "ZQX option", "why_not": "ZQX reason"}],
        rationale="ZQX rationale",
        evidence=["research:0001#zqx1"],
        features=["feature:demo/0001"],
    )
    feature(
        root,
        "0001",
        body="ZQX feature body <!-- ZQX comment -->",
        problem="ZQX problem",
        outcome="ZQX feature outcome",
        milestones=["milestone:demo/m1", "milestone:demo/m2"],
        research=["research:0001#zqx1"],
        decisions=["decision:0001"],
        tasks=["task:demo/0001", "task:demo/0004", "task:zqxother/0001"],
        acceptance=[{"id": "zqx1", "text": "ZQX feature criterion"}],
        architecture=[{"ref": "fp:f:src/zqx.py", "relation": "new"}],
        accepted_by="ZQX feature acceptor",
        accepted_on="2019-03-07",
    )
    accepted = {"status": "done", "accepted_by": "ZQX acceptor", "accepted_on": "2019-03-07"}
    task(
        root,
        "0001",
        body="ZQX task body",
        milestone="m1",
        checkpoint="c1",
        initiative="zqx-initiative",
        owner="ZQX owner",
        acceptance=["ZQX task criterion"],
        evidence=[{"kind": "pr", "ref": "ZQX evidence"}],
        targets=["fp:f:src/zqx.py"],
        depends_on=["0004"],
        **accepted,
    )
    task(root, "0004", title="ZQX unpicked task", milestone="m2")
    task(root, "0005", title="ZQX loose task")
    feature(root, "0002", title="ZQX unpicked feature", milestones=["milestone:demo/m2"])
    steps = [{"id": "zqx", "title": "ZQX unpicked step", "proof": "pr"}]
    milestone(root, "m2", title="ZQX title", outcome="ZQX outcome", checkpoints=steps)
    milestone(root, "zqx9", project="zqxother", title="ZQX other project")
    task(root, "0001", project="zqxother", title="ZQX other task")
    path = root / "milestones/demo/m1-x.md"
    path.write_text(path.read_text() + "ZQX milestone body")
    record(root, "visions/demo.md", "ZQX", project="demo", vision="ZQX vision", goals=["ZQX goal"])


def test_nothing_unpicked_is_in_the_file(demo, tmp_path, capsys):
    _plant(demo)
    init(demo)
    assert main(["workspace", "validate", "--workspace", str(demo)]) == 0
    capsys.readouterr()
    assert main([*arguments(demo, "m1"), "--prs", str(_prs(tmp_path)), "--repo", str(demo)]) == 0
    out, err = capsys.readouterr()
    assert "Title m1" in out and "Task 0001" in out and "Feature 0001" in out
    for text in (out, err):
        assert "zqx" not in text.lower()
        for private in ("2019-03-07", "0004", "0005", str(tmp_path), "pr:7", "pull/7", "a" * 12):
            assert private not in text
    page = Parsed(out)
    assert page.comments == []
    assert {name for _, name, _ in page.attributes} <= {
        "lang", "charset", "name", "content", "http-equiv", "class", "data-state",
    }  # fmt: skip


def test_errors_and_warnings_name_nothing_unpicked(demo, tmp_path, capsys):
    _plant(demo)
    for path in ("tasks/demo/0009-zqx.md", "decisions/0009-zqx.md", "milestones/demo/m9-zqx.md"):
        (demo / path).write_text("---\nid: ZQX\nZQXKEY: ZQX\n---\nZQX")
    assert main(arguments(demo, "m1")) == 0
    out, err = capsys.readouterr()
    assert "may be incomplete" in out and "may be incomplete" in err
    assert "zqx" not in (out + err).lower()
    broken = tmp_path / "bad.json"
    broken.write_text('[{"number": "ZQX", "ZQX": 1}]')
    for tail in (["--milestone", "m9"], ["--milestone", "m404"], ["--prs", str(broken)]):
        assert main([*arguments(demo, "m1"), *tail]) == 2
        out, err = capsys.readouterr()
        assert out == "" and err.startswith("error: ")
        assert "zqx" not in err.lower() and str(tmp_path) not in err


def test_loads_nothing_and_holds_no_script(demo, capsys):
    html = export(capsys, demo, "m1", "m2")
    page = Parsed(html)
    assert html.startswith("<!doctype html>")
    banned = {"script", "link", "img", "iframe", "object", "embed", "form", "a", "base", "svg"}
    assert not banned & set(page.tags)
    assert not [name for _, name, _ in page.attributes if name in ("src", "href", "style")]
    assert not [name for _, name, _ in page.attributes if name.startswith("on")]
    policy = next(value for _, name, value in page.attributes if "default-src" in (value or ""))
    assert "default-src 'none'" in policy and "script-src" not in policy
    assert not re.search(r"url\(|@import|https?:|//", html)


HOSTILE = "</title></style><script>alert(1)</script><img src=x onerror='y'>\"&amp;<!-- \u202e"


def test_hostile_text_stays_text(demo, capsys):
    steps = [{"id": "c1", "title": HOSTILE, "proof": "pr"}]
    milestone(demo, "m1", title=HOSTILE, outcome=HOSTILE + "\nsecond line", checkpoints=steps)
    task(demo, "0001", title=HOSTILE, milestone="m1", checkpoint="c1")
    feature(demo, "0001", title=HOSTILE, milestones=["milestone:demo/m1"])
    plain = Parsed(export(capsys, demo, "m2"))
    html = export(capsys, demo, "m1")
    page = Parsed(html)
    assert "script" not in page.tags and "img" not in page.tags and page.comments == []
    assert {name for _, name, _ in page.attributes} == {name for _, name, _ in plain.attributes}
    assert visible(html).count("<script>alert(1)") == 5
    assert "\u202e" not in html and "\\u202e" in html


def test_any_language_survives_any_output_encoding(demo, capsys):
    milestone(demo, "m1", title="Écran à réparer 漢字")
    html = export(capsys, demo, "m1")
    assert html.isascii() and "Écran à réparer 漢字" in visible(html)


def test_private_locations_are_redacted(demo, capsys):
    milestone(demo, "m1", title="See /home/someone/plan", outcome="https://internal.invalid/x")
    html = export(capsys, demo, "m1")
    assert "someone" not in html and "internal.invalid" not in html
    assert "[redacted location]" in html


def test_states_match_the_planning_page(demo, tmp_path, capsys):
    prs = _prs(tmp_path)
    view = load_planning_view(PlanningInputs(demo, "demo", prs=prs))
    expected = {row.title: row.state for row in (*view.tasks, *view.features)}
    row = next(row for row in view.roadmap.milestones if row.id == "demo/m1")
    expected |= {step.title: step.state for step in row.checkpoints}
    html = export(capsys, demo, "m1", extra=("--prs", prs))
    shown = dict(re.findall(r'<li>([^<]+) .*?data-state="([^"]+)"', html))
    assert shown == {name: expected[name] for name in shown} and len(shown) == 6
    assert shown["Work merged"] == "proven" and shown["Task 0001"] == "review"
    assert shown["Task 0003"] == "blocked" and shown["Task 0002"] == "done"
    without = export(capsys, demo, "m1")
    shown = dict(re.findall(r'<li>([^<]+) .*?data-state="([^"]+)"', without))
    assert shown["Work merged"] == "unverified" and shown["Person agrees"] == "proven"
    for text in (html, without):
        assert "%" not in text


def test_shows_revision_dates_and_uncommitted_changes(demo, capsys):
    text = visible(export(capsys, demo, "m1"))
    for name in ("Source revision", "Revision date", "Uncommitted changes"):
        assert f"{name} unverified" in text
    assert f"Exported on {datetime.now(UTC).date().isoformat()}" in text
    git(demo, "init", "-q", "--template=")
    head = commit(demo, "2026-11-30T23:30:00-05:00")
    text = visible(export(capsys, demo, "m1"))
    assert f"Source revision {head}" in text
    assert "Revision date 2026-12-01" in text and "Uncommitted changes no" in text
    task(demo, "0005")
    text = visible(export(capsys, demo, "m1"))
    assert f"Source revision {head}" in text and "Uncommitted changes yes" in text


def test_a_workspace_that_changes_while_it_is_read_is_unverified(demo, monkeypatch):
    init(demo)
    load = roadmap_snapshot.load_workspace

    def racing(*args, **options):
        found = load(*args, **options)
        task(demo, "0001", title="Changed", milestone="m1")
        commit(demo)
        return found

    monkeypatch.setattr(roadmap_snapshot, "load_workspace", racing)
    snapshot = build_snapshot(SnapshotInputs(demo, "demo", ("m1",)))
    assert snapshot.state.revision is None and snapshot.state.changed is None


def test_writes_a_new_file_only(demo, tmp_path, capsys):
    out = tmp_path / "share.html"
    command = [*arguments(demo, "m1"), "--out", str(out)]
    before = sorted(tmp_path.rglob("*"))
    assert main(command) == 0
    assert capsys.readouterr().out == ""
    assert sorted(tmp_path.rglob("*")) == sorted([*before, out])
    saved = out.read_text(encoding="utf-8")
    assert "Title m1" in saved
    out.write_text("mine")
    assert main(command) == 2
    assert "already exists" in capsys.readouterr().err
    assert out.read_text() == "mine"


def test_refuses_symlinks_in_the_output_path(demo, tmp_path, capsys):
    target, folder = tmp_path / "target.html", tmp_path / "folder"
    folder.mkdir()
    (tmp_path / "dangling.html").symlink_to(target)
    (tmp_path / "linked").symlink_to(folder)
    for out in (tmp_path / "dangling.html", tmp_path / "linked/share.html", folder):
        assert main([*arguments(demo, "m1"), "--out", str(out)]) == 2
        assert str(tmp_path) not in capsys.readouterr().err
    assert not target.exists() and list(folder.iterdir()) == []


def test_an_export_writes_nothing_by_default(demo, capsys):
    before = {path: path.stat().st_mtime_ns for path in demo.rglob("*")}
    export(capsys, demo, "m1")
    assert {path: path.stat().st_mtime_ns for path in demo.rglob("*")} == before


@pytest.mark.parametrize(
    "picks", [("M1",), ("../m1",), ("m1/x",), ("<b>",), ("a" * 129,), ("m404",)]
)
def test_refuses_a_missing_or_unknown_choice(demo, capsys, picks):
    assert main(arguments(demo, *picks)) == 2
    out, err = capsys.readouterr()
    assert out == "" and "Traceback" not in err and "Title" not in err


def test_a_choice_is_required(demo, capsys):
    with pytest.raises(SystemExit) as stopped:
        main(arguments(demo))
    out, err = capsys.readouterr()
    assert stopped.value.code == 2 and out == "" and "--milestone" in err


def test_refuses_another_projects_milestone_and_a_bad_project(demo, capsys):
    milestone(demo, "m7", project="other")
    assert main(arguments(demo, "m7")) == 2
    assert main(arguments(demo, "m1", project="../demo")) == 2
    assert main(arguments(demo / "absent", "m1")) == 2
    assert capsys.readouterr().out == ""


def test_long_lists_are_cut_and_counted(demo, capsys):
    for number in range(100, 125):
        task(demo, str(number), milestone="m2")
    text = visible(export(capsys, demo, "m2"))
    assert text.count("Task ") == 20 and "6 more tasks not shown" in text
    assert "more task" not in visible(export(capsys, demo, "m1"))


def test_a_snapshot_over_the_size_cap_is_refused(demo, capsys, monkeypatch):
    monkeypatch.setattr(roadmap_snapshot, "LIMIT", 1000)
    assert main(arguments(demo, "m1")) == 2
    out, err = capsys.readouterr()
    assert out == "" and "choose fewer milestones" in err


def test_roadmap_over_its_size_cap_is_refused(demo, capsys, monkeypatch):
    monkeypatch.setattr("etat_major.planning_roadmap.MAX_BYTES", 10)
    assert main(arguments(demo, "m1")) == 2
    assert "choose fewer milestones" in capsys.readouterr().err


def test_unpicked_records_do_not_use_up_the_size_cap(demo, capsys):
    acceptance = [{"id": f"a{number}", "text": "x" * 250} for number in range(20)]
    for number in range(1000, 1130):
        feature(demo, str(number), acceptance=acceptance)
    text = visible(export(capsys, demo, "m1"))
    # An invalid record would be dropped with this note, and would prove nothing here.
    assert "Title m1" in text and "may be incomplete" not in text
