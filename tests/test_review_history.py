"""Finding the commit that recorded a review, in real temporary repositories."""

import pytest

from etat_major import review_changes, review_history
from etat_major.renames import open_repository
from review_changes_support import NOTE, REVIEWED, TASK, Repo, research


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


def test_cut_off_history_is_unverified(repo, tmp_path):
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


def test_a_text_repeated_in_history_is_parsed_once(repo, monkeypatch):
    old = "research/0007-old.md"
    for _ in range(8):
        repo.commit(old, research(review=REVIEWED.replace("Ada", "Bob")))
        (repo.root / old).unlink()
        repo.commit()
    reviewed = repo.commit(NOTE, research())
    parsed = []
    real = review_changes.split_frontmatter
    monkeypatch.setattr(
        review_changes, "split_frontmatter", lambda *a: parsed.append(a[0]) or real(*a)
    )
    changes = repo.changes()
    assert (changes.state, changes.commit) == ("unchanged", reviewed)
    assert len(parsed) == len(set(parsed)) == 2


def test_cached_answers_stop_when_the_time_is_up(repo, monkeypatch):
    head = repo.commit(NOTE, research())
    with open_repository(repo.root) as fd:
        git = review_history.GitReader(fd, calls=10, seconds=60)
        blob = git.files(head, NOTE)[NOTE]
        assert git.blob_text(blob) == research()
        assert git.holds(head, NOTE)
        late = review_history.monotonic() + 61
        monkeypatch.setattr(review_history, "monotonic", lambda: late)
        for ask in (lambda: git.blob_text(blob), lambda: git.holds(head, NOTE)):
            with pytest.raises(review_history.HistoryUnknown) as stopped:
                ask()
            assert stopped.value.reason == "limit"


def test_walk_through_later_edits_is_capped(repo, monkeypatch):
    repo.commit(NOTE, research())
    for number in range(4):
        repo.commit(NOTE, research(f"Edit {number}."))
    monkeypatch.setattr(review_history, "MAX_VERSIONS", 3)
    assert repo.changes().reason == "limit"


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


RENAMED = "research/0007-renamed.md"


def _split_rename(repo, first, last=RENAMED, folder="."):
    """Rename the reviewed record with an edit, as two commits in either order."""
    old = repo.root / folder / NOTE
    if first == "remove":
        old.unlink()
        repo.commit()
    repo.commit(last, research("Reversed conclusion."))
    if first == "add":
        old.unlink()
        repo.commit()


@pytest.mark.parametrize("first", ["remove", "add"])
def test_rename_split_over_two_commits_is_unverified(repo, first):
    repo.commit(NOTE, research())
    _split_rename(repo, first)
    changes = repo.changes()
    assert (changes.state, changes.reason, changes.commit) == ("unverified", "ambiguous", None)


def test_split_rename_with_the_old_file_still_committed_is_unverified(repo):
    repo.commit(NOTE, research())
    repo.commit(RENAMED, research("Reversed conclusion."))
    (repo.workspace / NOTE).unlink()
    assert repo.changes().reason == "ambiguous"


@pytest.mark.parametrize("first", ["remove", "add"])
def test_workspace_move_split_over_two_commits_is_unverified(tmp_path, first):
    repo = Repo(tmp_path / "repo", "old")
    repo.commit(NOTE, research())
    repo.workspace = repo.root / "new"
    _split_rename(repo, first, NOTE, "old")
    assert repo.changes().reason == "ambiguous"


def test_split_rename_older_than_the_review_does_not_matter(repo):
    draft = research(status="unreviewed", review="")
    repo.commit(NOTE, draft)
    repo.commit(NOTE, "<<<<<<< broken\n")
    (repo.workspace / NOTE).unlink()
    repo.commit()
    repo.commit(RENAMED, draft)
    reviewed = repo.commit(RENAMED, research())
    changes = repo.changes()
    assert (changes.state, changes.commit) == ("unchanged", reviewed)


def test_the_same_review_in_another_workspace_is_another_record(tmp_path):
    repo = Repo(tmp_path / "repo", "one")
    repo.commit(NOTE, research())
    repo.workspace = repo.root / "two"
    repo.write("tasks/demo/0040-seed.md", TASK.format(status="draft", review="", body="x"))
    reviewed = repo.commit(NOTE, research())
    changes = repo.changes()
    assert (changes.state, changes.commit) == ("unchanged", reviewed)


def test_split_rename_cut_off_by_a_shallow_clone_is_unverified(repo, tmp_path):
    repo.commit(NOTE, research())
    _split_rename(repo, "remove")
    changes = repo.changes(workspace=_clone(repo, tmp_path / "shallow", 2))
    assert (changes.state, changes.reason) == ("unverified", "incomplete-history")


def test_repository_settings_do_not_hide_a_split_rename(repo):
    repo.commit(NOTE, research())
    _split_rename(repo, "remove")
    repo.git("config", "log.showRoot", "false")
    repo.git("config", "log.follow", "true")
    assert repo.changes().reason == "ambiguous"
