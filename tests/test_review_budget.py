"""How Discover and Planning share one load's Git budget for changes since a review."""

import pytest

from etat_major import discover_view, review_changes, review_history
from etat_major.renames import open_repository
from etat_major.review_changes import load_review_changes
from etat_major.workspace import load_workspace
from review_changes_support import CASES, Repo, research

RECORDS = 12
PLANNED = ("feature/demo/0031", "task/demo/0041")


def _write_research(repo, count):
    for number in range(1, count + 1):
        text = research().replace('"0007"', f'"{number:04}"')
        repo.write(f"research/{number:04}-timeline.md", text)


def _load(repo):
    return load_review_changes(repo.workspace, load_workspace(repo.workspace), "demo")


@pytest.fixture
def repo(tmp_path):
    """Reviewed research that costs more than half a small budget, and two accepted records."""
    repo = Repo(tmp_path / "repo")
    _write_research(repo, RECORDS)
    for _, path, record in CASES[1:]:
        repo.write(path, record("one", True))
    repo.commit()
    return repo


@pytest.fixture
def calls(monkeypatch):
    made = []
    real = review_history.read_git
    monkeypatch.setattr(
        review_history, "read_git", lambda *a, **k: made.append(a[1]) or real(*a, **k)
    )
    return made


def _assert_honest(found):
    """Every record has an entry, and one that was not read never says unchanged."""
    assert len(found) == RECORDS + len(PLANNED)
    for changes in found.values():
        if changes.state == "unverified":
            assert (changes.reason, changes.commit) == ("limit", None)
        else:
            assert changes.state == "unchanged" and changes.commit


def _compared(found, kind):
    return [key for key, row in found.items() if key.startswith(kind) and row.commit]


def test_many_reviewed_records_leave_planning_its_share_of_calls(repo, calls, monkeypatch):
    found = _load(repo)
    assert len(_compared(found, "")) == RECORDS + len(PLANNED)
    needed = len(calls)
    calls.clear()
    limit = needed * 2 // 3
    monkeypatch.setattr(review_changes, "MAX_GIT_CALLS", limit)
    found = _load(repo)
    _assert_honest(found)
    assert [found[key].state for key in PLANNED] == ["unchanged"] * 2
    assert len(calls) <= limit
    # What Planning did not need went back to Discover.
    assert RECORDS // 2 <= len(_compared(found, "research/")) < RECORDS


def test_a_slow_history_leaves_planning_its_share_of_seconds(repo, monkeypatch):
    clock = [0.0]
    real = review_history.read_git

    def slow(fd, args, limit, *, timeout):
        clock[0] += min(0.2, timeout)
        if timeout < 0.2:
            raise ValueError("timed out")
        return real(fd, args, limit, timeout=60)

    monkeypatch.setattr(review_history, "monotonic", lambda: clock[0])
    monkeypatch.setattr(review_history, "read_git", slow)
    found = _load(repo)
    _assert_honest(found)
    assert [found[key].state for key in PLANNED] == ["unchanged"] * 2
    assert 0 < len(_compared(found, "research/")) < RECORDS
    assert clock[0] <= review_changes.MAX_GIT_SECONDS + 1e-6


def test_planning_alone_may_use_the_whole_budget(tmp_path, calls, monkeypatch):
    repo = Repo(tmp_path / "alone")
    _, path, record = CASES[1]
    repo.commit(path, record("one", True))
    assert _load(repo)[PLANNED[0]].state == "unchanged"
    monkeypatch.setattr(review_changes, "MAX_GIT_CALLS", len(calls))
    assert _load(repo)[PLANNED[0]].state == "unchanged"


@pytest.mark.parametrize("name", ["MAX_RESEARCH", "MAX_DECISIONS"])
def test_records_discover_leaves_out_are_not_compared(tmp_path, monkeypatch, name):
    monkeypatch.setattr(discover_view, name, 1)
    repo = Repo(tmp_path / "hidden")
    if name == "MAX_RESEARCH":
        _write_research(repo, 2)
    else:
        for number in ("0001", "0003"):
            text = CASES[0][2]("one", True).replace('"0003"', f'"{number}"')
            repo.write(f"decisions/{number}-timeline.md", text)
    repo.commit()
    ws = load_workspace(repo.workspace)
    found = _load(repo)
    shown = discover_view.build_discover(ws, reviews=found)
    rows = shown.research or shown.decisions
    assert len(rows) == 1 and rows[0].review_changes.state == "unchanged"
    assert len(found) == 1


def _failing_log(monkeypatch):
    made = []
    real = review_history.read_git

    def read(fd, args, limit, **options):
        made.append(args)
        if args[0] == "log":
            raise ValueError("Git output exceeds the limit")
        return real(fd, args, limit, **options)

    monkeypatch.setattr(review_history, "read_git", read)
    return made


def test_a_failed_listing_is_read_once_and_stays_unverified(repo, monkeypatch):
    made = _failing_log(monkeypatch)
    found = _load(repo)
    assert {(row.state, row.reason) for row in found.values()} == {("unverified", "unreadable")}
    listings = [args[-1] for args in made if args[0] == "log"]
    assert len(listings) == len(set(listings)) == 3  # research, features and tasks


def test_a_listing_refused_by_the_budget_is_read_again(repo):
    """A share that ran out says nothing about the history, so it is not remembered."""
    head = repo.git("rev-parse", "HEAD")
    with open_repository(repo.root) as fd:
        git = review_history.GitReader(fd, calls=1, seconds=60)
        git.share(2)
        with pytest.raises(review_history.HistoryUnknown) as stopped:
            git.kind_entries(head, ("research",))
        assert stopped.value.reason == "limit"
        git.share(1)
        assert len(git.kind_entries(head, ("research",))) == RECORDS
