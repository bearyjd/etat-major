"""Changes since a review: which records have an entry, and the bounded and redacted diff."""

import pytest

from etat_major import review_changes
from review_changes_support import CASES, NOTE, Repo, research


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path / "repo")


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
