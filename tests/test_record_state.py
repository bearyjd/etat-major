"""Which commit a workspace was read from, and whether its record files differ from it."""

import os

import pytest

from etat_major import record_state
from etat_major.record_state import UNKNOWN, load_record_state
from snapshot_support import commit, git, init, milestone, record, task


@pytest.fixture
def repo(tmp_path):
    """A workspace inside a repository that also holds unrelated files."""
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src/code.py").write_text("x = 1\n")
    milestone(root / "plan", "m1")
    task(root / "plan", "0001")
    init(root)
    return root


def test_clean_workspace_names_its_commit(repo):
    state = load_record_state(repo / "plan")
    assert state.revision == git(repo, "rev-parse", "HEAD")
    assert (state.date, state.changed) == ("2026-12-01", False)


def test_changes_outside_the_records_do_not_count(repo):
    (repo / "src/code.py").write_text("x = 2\n")
    (repo / "plan/notes.txt").write_text("scratch")
    (repo / "plan/tasks/demo/0001-x.md~").write_text("editor backup")
    assert load_record_state(repo / "plan").changed is False


def _edit(plan):
    milestone(plan, "m1", title="Edited")


def _add(plan):
    record(plan, "research/0001-x.md", id="0001")


def _delete(plan):
    (plan / "tasks/demo/0001-x.md").unlink()


def _stage_only(plan):
    path = plan / "milestones/demo/m1-x.md"
    old = path.read_bytes()
    path.write_text("staged")
    git(plan, "add", ".")
    path.write_bytes(old)


def _ignored(plan):
    (plan / ".gitignore").write_text("*.md\n")
    task(plan, "0002")


@pytest.mark.parametrize("change", [_edit, _add, _delete, _stage_only, _ignored])
def test_any_record_change_counts(repo, change):
    change(repo / "plan")
    state = load_record_state(repo / "plan")
    assert state.changed is True
    assert state.revision == git(repo, "rev-parse", "HEAD")


def test_an_uncommitted_workspace_has_no_revision(repo):
    milestone(repo / "new", "m1")
    state = load_record_state(repo / "new")
    assert (state.revision, state.date, state.changed) == (None, None, True)


def test_no_repository_no_commit_and_broken_metadata_are_unknown(tmp_path, repo):
    plain = tmp_path / "plain"
    milestone(plain, "m1")
    assert load_record_state(plain) == UNKNOWN
    git(plain, "init", "-q", "--template=")
    assert load_record_state(plain) == UNKNOWN
    (repo / ".git/HEAD").write_text("ref: refs/heads/absent\n")
    assert load_record_state(repo / "plan") == UNKNOWN
    (repo / ".git/config").write_text("[include]\npath = other\n")
    assert load_record_state(repo / "plan") == UNKNOWN


def test_a_symlinked_workspace_path_is_unknown(tmp_path, repo):
    (tmp_path / "link").symlink_to(repo)
    assert load_record_state(tmp_path / "link/plan") == UNKNOWN


def test_what_cannot_be_compared_is_unknown_not_clean(repo, monkeypatch):
    path = repo / "plan/milestones/demo/m1-x.md"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    state = load_record_state(repo / "plan")
    assert state.revision and state.changed is None  # Git may convert these line ends
    task(repo / "plan", "0002")
    assert load_record_state(repo / "plan").changed is True
    git(repo, "checkout", "-q", ".")
    (repo / "plan/tasks/demo/0002-x.md").unlink()
    monkeypatch.setattr(record_state, "_MAX_ENTRIES", 1)
    (repo / "plan/tasks/demo/a.txt").write_text("")
    assert load_record_state(repo / "plan").changed is None


def test_a_linked_worktree_is_read(tmp_path, repo):
    git(repo, "worktree", "add", "-q", str(tmp_path / "tree"))
    state = load_record_state(tmp_path / "tree/plan")
    assert state.revision and state.changed is False


def test_a_relative_workspace_path_is_found(repo, monkeypatch):
    monkeypatch.chdir(repo / "plan")
    assert load_record_state(record_state.Path(".")).changed is False


def test_a_hostile_repository_config_runs_nothing(repo, tmp_path):
    marker = tmp_path / "ran"
    program = tmp_path / "program"
    program.write_text(f"#!/bin/sh\ntouch {marker}\ncat\n")
    program.chmod(0o755)
    for key in ("core.fsmonitor", "filter.x.clean", "diff.external", "diff.x.textconv"):
        git(repo, "config", key, str(program))
    (repo / "plan/.gitattributes").write_text("*.md filter=x diff=x\n")
    milestone(repo / "plan", "m1", title="Edited")
    os.utime(repo / "plan/tasks/demo/0001-x.md", (1, 1))
    assert load_record_state(repo / "plan").changed is True
    assert not marker.exists()


def test_commit_dates_are_utc(repo):
    commit(repo, "2026-11-30T23:30:00-05:00")
    assert load_record_state(repo / "plan").date == "2026-12-01"
