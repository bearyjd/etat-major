"""A reviewed feature or task whose file moved to another project folder keeps its review."""

import pytest

from review_changes_support import FEATURE, TASK, Repo

ACCEPTED = "accepted_by: Ada\naccepted_on: 2026-12-18\n"
SHORT = "Readers can export the full timeline as a calendar file and share it with anyone."
REVERSED = (
    "Only administrators may view a timeline; exporting, sharing and any anonymous access "
    "are removed, and earlier exports are deleted without notice to the people who made them."
)
OLD = "features/old/0031-t.md"
NEW = "features/demo/0031-t.md"
KEY = "feature/demo/0031"


def feature(outcome=SHORT, project="demo", ident="0031", review=ACCEPTED):
    text = FEATURE.format(outcome=outcome, review=review)
    return text.replace("project: demo", f"project: {project}").replace("0031", ident)


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path / "repo")


def remove(repo, name):
    (repo.workspace / name).unlink()


def test_large_edit_in_the_commit_that_renames_the_project_is_a_change(repo):
    accepted = repo.commit(OLD, feature(project="old"))
    remove(repo, OLD)
    moved = repo.commit(NEW, feature(REVERSED))
    assert "R" not in repo.git("show", "--format=", "--name-status", "-M", moved)
    changes = repo.changes(KEY)
    assert (changes.state, changes.commit) == ("changed", accepted)
    assert f"+outcome: {REVERSED}" in changes.diff


def test_task_moved_to_another_project_with_a_large_edit_is_a_change(repo):
    text = TASK.format(status="done", review=ACCEPTED, body="Short")
    accepted = repo.commit("tasks/old/0041-t.md", text.replace("project: demo", "project: old"))
    remove(repo, "tasks/old/0041-t.md")
    body = "\n".join(f"New line {n}" for n in range(60))
    repo.commit("tasks/demo/0041-t.md", TASK.format(status="done", review=ACCEPTED, body=body))
    changes = repo.changes("task/demo/0041")
    assert (changes.state, changes.commit) == ("changed", accepted)


@pytest.mark.parametrize("first", ["add", "remove"])
def test_project_move_split_over_two_commits_is_unverified(repo, first):
    repo.commit(OLD, feature(project="old"))
    if first == "remove":
        remove(repo, OLD)
        repo.commit()
    repo.commit(NEW, feature(REVERSED))
    if first == "add":
        remove(repo, OLD)
        repo.commit()
    changes = repo.changes(KEY)
    assert (changes.state, changes.reason, changes.commit) == ("unverified", "ambiguous", None)


def test_project_move_with_the_old_file_still_committed_is_unverified(repo):
    repo.commit(OLD, feature(project="old"))
    repo.commit(NEW, feature(REVERSED))
    remove(repo, OLD)
    assert repo.changes(KEY).reason == "ambiguous"


def test_several_possible_earlier_projects_are_unverified(repo):
    for project in ("old", "older"):
        repo.commit(f"features/{project}/0031-t.md", feature(project=project))
    for project in ("old", "older"):
        remove(repo, f"features/{project}/0031-t.md")
    repo.commit(NEW, feature(REVERSED))
    assert repo.changes(KEY).reason == "ambiguous"


def test_a_similar_record_does_not_replace_the_same_id_in_the_old_project(repo):
    repo.commit(OLD, feature(project="old"))
    repo.commit("features/old/0032-u.md", feature(REVERSED, "old", "0032"))
    remove(repo, OLD)
    remove(repo, "features/old/0032-u.md")
    repo.commit(NEW, feature(REVERSED))
    assert repo.changes(KEY).reason == "ambiguous"


def test_a_removed_record_without_the_review_is_not_an_earlier_name(repo):
    repo.commit(OLD, feature(project="old", review=""))
    remove(repo, OLD)
    accepted = repo.commit(NEW, feature(REVERSED))
    changes = repo.changes(KEY)
    assert (changes.state, changes.commit) == ("unchanged", accepted)


def test_the_same_id_and_review_in_a_project_still_in_use_is_another_record(repo):
    repo.commit("features/other/0031-t.md", feature(project="other"))
    accepted = repo.commit(NEW, feature(REVERSED))
    changes = repo.changes(KEY)
    assert (changes.state, changes.commit) == ("unchanged", accepted)


def test_moving_a_workspace_with_two_projects_keeps_both_reviews(tmp_path):
    repo = Repo(tmp_path / "repo", "one")
    repo.commit("features/other/0031-t.md", feature(project="other"))
    accepted = repo.commit(NEW, feature())
    repo.git("mv", "one", "two")
    repo.workspace = repo.root / "two"
    repo.commit()
    changes = repo.changes(KEY)
    assert (changes.state, changes.commit) == ("unchanged", accepted)


def test_new_id_with_a_large_edit_in_one_commit_is_unverified(repo):
    repo.commit("features/demo/0030-a.md", feature(ident="0030"))
    remove(repo, "features/demo/0030-a.md")
    moved = repo.commit(NEW, feature(f"{REVERSED} {REVERSED}"))
    assert "R" not in repo.git("show", "--format=", "--name-status", "-M", moved)
    assert repo.changes(KEY).reason == "ambiguous"
