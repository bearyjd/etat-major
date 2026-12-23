"""Changes since the commit that recorded a review, read from real temporary repositories."""

import json
import os
import subprocess
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from etat_major import review_changes, review_history
from etat_major.cli import main
from etat_major.review_changes import load_review_changes
from etat_major.workspace import load_workspace

SCHEMAS = Path(__file__).parents[1] / "docs/contracts/schemas"
RESEARCH = """---
id: "0007"
title: Timeline
status: {status}
provenance: ai-generated
{review}sources:
  - url: https://example.org/a
    date: 2026-01-02
findings:
  - id: f1
    text: {text}
    source: https://example.org/a
    evidence: opinion
---
{body}
"""
REVIEWED = "reviewed_by: Ada Example\nreviewed_on: 2026-12-18\n"
DECISION = """---
id: "0003"
question: Which timeline?
status: {status}
{review}chosen: {chosen}
---
"""
FEATURE = """---
id: "0031"
project: demo
title: Timeline
status: idea
outcome: {outcome}
{review}---
"""
TASK = """---
id: "0041"
title: Draw it
initiative: i
project: demo
owner: human
status: {status}
{review}---
{body}
"""
NOTE = "research/0007-timeline.md"


def research(text="People want a timeline.", *, status="reviewed", review=REVIEWED, body="Body"):
    return RESEARCH.format(text=text, status=status, review=review, body=body)


class Repo:
    def __init__(self, root, workspace="."):
        self.root = root
        self.workspace = root / workspace
        self.workspace.mkdir(parents=True)
        self.git("init", "-q", "--template=", "-b", "main")
        self.write("tasks/demo/0040-seed.md", TASK.format(status="draft", review="", body="x"))
        self.clock = 1_790_000_000

    def git(self, *args):
        stamp = f"{getattr(self, 'clock', 0)} +0000"
        env = {
            "PATH": os.defpath,
            "HOME": "/nonexistent",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_DATE": stamp,
            "GIT_COMMITTER_DATE": stamp,
        }
        command = ["git", "-c", "user.name=T", "-c", "user.email=t", *args]
        done = subprocess.run(  # noqa: S603 - local test repository only
            command, cwd=self.root, env=env, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def write(self, name, text):
        path = self.workspace / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith("0040-seed.md"):
            text = text.replace('"0041"', '"0040"')
        path.write_text(text, encoding="utf-8")

    def commit(self, name=None, text=None):
        if name:
            self.write(name, text)
        self.clock += 60
        self.git("add", "-A")
        self.git("commit", "-qm", "c", "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def changes(self, key="research/0007", workspace=None):
        root = workspace or self.workspace
        return load_review_changes(root, load_workspace(root), "demo").get(key)


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path / "repo")


def test_edit_after_review_shows_the_diff_since_the_recording_commit(repo):
    repo.commit(NOTE, research(status="unreviewed", review=""))
    reviewed = repo.commit(NOTE, research())
    repo.commit(NOTE, research("People want a calendar."))
    changes = repo.changes()
    assert (changes.state, changes.commit, changes.uncommitted) == ("changed", reviewed, False)
    assert changes.diff == (
        "@@ -13 +13 @@",
        "-    text: People want a timeline.",
        "+    text: People want a calendar.",
    )
    assert changes.omitted_lines == 0


def test_unchanged_record_says_so(repo):
    repo.commit(NOTE, research(status="unreviewed", review=""))
    reviewed = repo.commit(NOTE, research())
    repo.commit("README.md", "other")
    changes = repo.changes()
    assert (changes.state, changes.commit, changes.diff) == ("unchanged", reviewed, ())


def test_uncommitted_edit_is_a_change_and_is_labelled(repo):
    reviewed = repo.commit(NOTE, research())
    repo.write(NOTE, research(body="Edited"))
    changes = repo.changes()
    assert (changes.state, changes.commit, changes.uncommitted) == ("changed", reviewed, True)
    assert changes.diff[1:] == ("-Body", "+Edited")


def test_file_deleted_and_restored_with_an_edit(repo):
    reviewed = repo.commit(NOTE, research())
    (repo.workspace / NOTE).unlink()
    repo.commit()
    repo.commit(NOTE, research("Edited."))
    changes = repo.changes()
    assert (changes.state, changes.commit) == ("changed", reviewed)


def test_uncommitted_review_is_unverified(repo):
    repo.commit(NOTE, research(status="unreviewed", review=""))
    repo.write(NOTE, research())
    changes = repo.changes()
    assert (changes.state, changes.reason) == ("unverified", "not-committed")


def test_untracked_record_is_unverified(repo):
    repo.commit()
    repo.write(NOTE, research())
    assert repo.changes().reason == "not-committed"


@pytest.mark.parametrize("rewrite", [False, True], ids=["pure", "with-large-edit"])
@pytest.mark.parametrize("committed", [True, False], ids=["committed", "uncommitted"])
def test_rename_keeps_the_review_commit(repo, rewrite, committed):
    reviewed = repo.commit(NOTE, research())
    text = research("New.", body="\n".join(f"line {n}" for n in range(80))) if rewrite else None
    (repo.workspace / NOTE).rename(repo.workspace / "research/0007-renamed.md")
    if text:
        repo.write("research/0007-renamed.md", text)
    if committed:
        repo.commit()
    changes = repo.changes()
    assert changes.commit == reviewed
    assert changes.state == ("changed" if rewrite else "unchanged")


def test_moving_the_whole_workspace_keeps_the_review_commit(tmp_path):
    repo = Repo(tmp_path / "repo", "old")
    reviewed = repo.commit(NOTE, research())
    repo.git("mv", "old", "new")
    repo.workspace = repo.root / "new"
    repo.commit(NOTE, research("Edited."))
    changes = repo.changes()
    assert (changes.state, changes.commit) == ("changed", reviewed)


def test_review_recorded_again_later_is_the_new_baseline(repo):
    repo.commit(NOTE, research())
    repo.commit(NOTE, research("Edited."))
    again = repo.commit(NOTE, research("Edited.", review=REVIEWED.replace("-18", "-20")))
    changes = repo.changes()
    assert (changes.state, changes.commit) == ("unchanged", again)


def test_review_withdrawn_and_recorded_again_with_the_same_fields(repo):
    repo.commit(NOTE, research())
    repo.commit(NOTE, research("Edited.", status="unreviewed"))
    again = repo.commit(NOTE, research("Edited."))
    assert repo.changes().commit == again


def test_edits_on_both_sides_of_a_merge_are_seen(repo):
    repo.commit(NOTE, research(status="unreviewed", review="", body="a\n\n\n\n\n\nb"))
    repo.git("switch", "-qc", "side")
    reviewed = repo.commit(NOTE, research(body="a\n\n\n\n\n\nb"))
    repo.git("switch", "-q", "main")
    repo.commit(NOTE, research(status="unreviewed", review="", body="a\n\n\n\n\n\nmain edit"))
    repo.git("merge", "-q", "--no-edit", "side")
    changes = repo.changes()
    assert (changes.state, changes.commit) == ("changed", reviewed)
    assert changes.diff[1:] == ("-b", "+main edit")


def test_rename_on_the_other_side_of_a_merge_does_not_hide_an_edit(repo):
    repo.commit(NOTE, research(status="unreviewed", review=""))
    repo.git("switch", "-qc", "side")
    reviewed = repo.commit(NOTE, research())
    repo.commit(NOTE, research("Edited after review."))
    repo.git("switch", "-q", "main")
    repo.git("mv", NOTE, "research/0007-renamed.md")
    repo.commit()
    repo.git("merge", "-q", "--no-edit", "side")
    changes = repo.changes()
    assert (changes.state, changes.commit) == ("changed", reviewed)


def test_two_commits_recording_the_same_review_are_unverified(repo):
    repo.commit(NOTE, research(status="unreviewed", review="", body="a\n\n\n\n\nb"))
    repo.git("switch", "-qc", "side")
    repo.commit(NOTE, research(body="a\n\n\n\n\nside"))
    repo.git("switch", "-q", "main")
    repo.commit(NOTE, research(body="main\n\n\n\n\nb"))
    repo.git("merge", "-q", "--no-edit", "side")
    changes = repo.changes()
    assert (changes.state, changes.reason) == ("unverified", "ambiguous")


def _clone(repo, target, depth):
    source = f"file://{repo.root}"
    repo.git("clone", "-q", "--template=", f"--depth={depth}", source, str(target))
    return target


def test_shallow_history_is_unverified_unless_it_holds_the_review(repo, tmp_path):
    repo.commit(NOTE, research(status="unreviewed", review=""))
    reviewed = repo.commit(NOTE, research())
    repo.commit("README.md", "other")
    for depth in (1, 2):
        changes = repo.changes(workspace=_clone(repo, tmp_path / f"d{depth}", depth))
        assert (changes.state, changes.reason) == ("unverified", "incomplete-history")
        assert changes.commit is None
    assert repo.changes(workspace=_clone(repo, tmp_path / "d3", 3)).commit == reviewed


def test_missing_objects_are_unverified(repo):
    reviewed = repo.commit(NOTE, research())
    repo.commit(NOTE, research("Edited."))
    blob = repo.git("rev-parse", f"{reviewed}:{NOTE}")
    (repo.root / ".git/objects" / blob[:2] / blob[2:]).unlink()
    changes = repo.changes()
    assert (changes.state, changes.reason) == ("unverified", "unreadable")


def test_no_repository_is_unverified(repo, tmp_path):
    repo.write(NOTE, research())
    (repo.root / ".git").rename(tmp_path / "gone")
    changes = repo.changes()
    assert (changes.state, changes.reason) == ("unverified", "no-repository")


def test_repository_without_commits_is_unverified(repo):
    repo.write(NOTE, research())
    assert repo.changes().state == "unverified"


def test_an_unreadable_version_after_the_review_is_unverified(repo):
    repo.commit(NOTE, research())
    repo.commit(NOTE, "<<<<<<< broken\n")
    repo.commit(NOTE, research("Edited."))
    assert repo.changes().reason == "unreadable"


def test_linked_worktree_and_nested_workspace(tmp_path):
    repo = Repo(tmp_path / "repo", "docs/intent")
    reviewed = repo.commit(NOTE, research())
    repo.git("worktree", "add", "-q", "-b", "other", str(tmp_path / "linked"))
    changes = repo.changes(workspace=tmp_path / "linked/docs/intent")
    assert (changes.state, changes.commit) == ("unchanged", reviewed)


CASES = [
    (
        "decision/0003",
        "decisions/0003-timeline.md",
        lambda text, on: DECISION.format(
            chosen=text,
            status="approved" if on else "proposed",
            review="decided_by: human\ndecided_on: 2026-12-18\n" if on else "",
        ),
    ),
    (
        "feature/demo/0031",
        "features/demo/0031-timeline.md",
        lambda text, on: FEATURE.format(
            outcome=text, review="accepted_by: Ada\naccepted_on: 2026-12-18\n" if on else ""
        ),
    ),
    (
        "task/demo/0041",
        "tasks/demo/0041-draw.md",
        lambda text, on: TASK.format(
            body=text,
            status="done" if on else "ready",
            review="accepted_by: Ada\naccepted_on: 2026-12-18\n" if on else "",
        ),
    ),
]


@pytest.mark.parametrize(("key", "path", "record"), CASES, ids=["decision", "feature", "task"])
def test_every_reviewed_kind(repo, key, path, record):
    repo.commit(path, record("one", False))
    assert repo.changes(key) is None
    reviewed = repo.commit(path, record("one", True))
    assert repo.changes(key).state == "unchanged"
    repo.commit(path, record("two", True))
    changes = repo.changes(key)
    assert (changes.state, changes.commit) == ("changed", reviewed)
    assert any(line.startswith("+") and "two" in line for line in changes.diff)


@pytest.mark.parametrize("status", ["unreviewed", "superseded"])
def test_record_nobody_reviewed_has_no_entry(repo, status):
    repo.commit(NOTE, research(status=status, review=""))
    assert repo.changes() is None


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


def test_hostile_repository_config_runs_nothing(repo, tmp_path):
    marker = tmp_path / "marker"
    script = tmp_path / "run.sh"
    script.write_text(f"#!/bin/sh\ntouch '{marker}'\ncat\n")
    script.chmod(0o755)
    repo.commit(".gitattributes", "*.md diff=x filter=x\n")
    repo.commit(NOTE, research())
    repo.git("mv", NOTE, "research/0007-b.md")
    repo.commit("research/0007-b.md", research("Edited."))
    for key in (
        "core.fsmonitor",
        "diff.external",
        "diff.x.command",
        "diff.x.textconv",
        "filter.x.smudge",
        "filter.x.clean",
        "core.pager",
    ):
        repo.git("config", key, str(script))
    marker.unlink(missing_ok=True)
    assert repo.changes().state == "changed"
    assert not marker.exists()


def test_git_calls_are_capped(repo, monkeypatch):
    repo.commit(NOTE, research())
    monkeypatch.setattr(review_changes, "MAX_GIT_CALLS", 3)
    calls = []
    real = review_history.read_git
    monkeypatch.setattr(
        review_history, "read_git", lambda *a, **k: calls.append(a) or real(*a, **k)
    )
    changes = repo.changes()
    assert (changes.state, changes.reason) == ("unverified", "limit")
    assert len(calls) == 3


def test_git_time_is_capped(repo, monkeypatch):
    repo.commit(NOTE, research())
    monkeypatch.setattr(review_changes, "MAX_GIT_SECONDS", 0)
    assert repo.changes().reason == "limit"


def test_walk_through_later_edits_is_capped(repo, monkeypatch):
    repo.commit(NOTE, research())
    for number in range(4):
        repo.commit(NOTE, research(f"Edit {number}."))
    monkeypatch.setattr(review_history, "MAX_VERSIONS", 3)
    assert repo.changes().reason == "limit"


def test_diff_is_bounded_in_lines_width_and_total(repo, monkeypatch):
    repo.commit(NOTE, research())
    repo.write(NOTE, research(body="\n".join("x" * 1000 for _ in range(200))))
    changes = repo.changes()
    assert len(changes.diff) == review_changes.MAX_DIFF_LINES
    assert max(map(len, changes.diff)) <= review_changes.MAX_LINE + 1
    assert changes.omitted_lines > 100
    monkeypatch.setattr(review_changes, "MAX_DIFF_BYTES", 600)
    assert len(repo.changes().diff) < 5
    repo.write(NOTE, research(body="\n".join(map(str, range(5000)))))
    changes = repo.changes()
    assert (changes.state, changes.diff) == ("changed", ())
    assert changes.omitted_lines >= 5000


def test_diff_is_redacted_and_controls_are_escaped(repo):
    repo.commit(NOTE, research())
    secret = "ghp_" + "a1B2" * 9
    body = f"{secret} at /home/ada/private notes\n\x1b[31mred\u202e\nhttps://u:p@host.example/x"
    repo.write(NOTE, research(body=body))
    text = "\n".join(repo.changes().diff)
    for hidden in (secret, "/home/ada", "host.example", "\x1b", "\u202e"):
        assert hidden not in text
    assert "[redacted location]" in text


HOSTILE = "<script>alert(1)</script><img src=x onerror=alert(1)>&lt;"


def _pages(repo):
    from etat_major import discover_html, planning_html
    from etat_major.planning_view import PlanningInputs, load_planning_view

    view = load_planning_view(PlanningInputs(repo.workspace, "demo"))
    return discover_html.render(view._discover), planning_html.render(view)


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
