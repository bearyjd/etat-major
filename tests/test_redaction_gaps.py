"""Issue #48: location gaps and known token prefixes. All values are synthetic."""

import time

import pytest

from etat_major.planning_issues import planning_text
from etat_major.text_safety import public_text, redact_escaped_locations

R = "[redacted location]"

CASES = [
    ("~someone/.ssh", R),
    ("see ~some.one\\S1x", f"see {R}"),
    ("git@forge.example/org/repo", R),
    ("clone git@forge/org/repo now", f"clone {R} now"),
    ("build_/home/someone/k", f"build_{R}"),
    ("/Users/Some One/Client Work/x", R),
    ("in C:\\Program Files\\S1x today", f"in {R}"),
    ('open "/Users/Some One/x" then stop', f'open "{R}" then stop'),
    ("open '/Users/O'Brien Co/x' then stop", f"open '{R}' then stop"),
    ("run `~/My Files/x` first", f"run `{R}` first"),
    ("</srv/a b> ok", f"<{R}> ok"),
    ('"/Users/Some One/x', f'"{R}'),
    ("/srv/a b\nnext line", f"{R}\nnext line"),
    ("/srv/a b\r\nnext line", f"{R}\r\nnext line"),
    ("ghp_EXAMPLE", R),
    ("token=sk-ant-EXAMPLE", f"token={R}"),
    ("use github_pat_EXAMPLE_1 here", f"use {R} here"),
    ("key sk-EXAMPLEEXAMPLE1234.", f"key {R}."),
    ("glpat-EXAMPLE-1234 and xoxb-EXAMPLE-1234", f"{R} and {R}"),
    ("id AKIAEXAMPLEEXAMPLE12", f"id {R}"),
    ("MY_ghp_EXAMPLE", f"MY_{R}"),
]

KEPT = [
    "a task-list and a risk-assessment-for-everything",
    "sk-learn is a library",
    "the ghp_ prefix",
    "about ~5/10 done",
    "import @scope/package",
    "pin react@18/index",
    "mail someone@forge.example today",
    "and/or, 3 / 4",
]


@pytest.mark.parametrize(("value", "expected"), CASES)
def test_issue_48_gaps_are_redacted(value, expected):
    assert public_text(value) == expected
    assert public_text(public_text(value)) == expected


@pytest.mark.parametrize("value", KEPT)
def test_ordinary_prose_is_kept(value):
    assert public_text(value, scp_remotes=True) == value


def test_escaped_matching_does_not_swallow_following_lines():
    value = "see /srv/a b\nkept line\nalso kept"
    out = planning_text(value, multiline=True, match_escaped=True)
    assert out == f"see {R}\nkept line\nalso kept"


def test_tokens_are_redacted_when_only_the_escaped_form_shows_them():
    out = planning_text("ghp_\x00 and ghp_EXAMPLE", match_escaped=True)
    assert "EXAMPLE" not in out


@pytest.mark.parametrize(
    "line",
    ["x = 1  // keep this comment", "/** Keep this doc line. */", "/* keep */ val x = 1"],
)
def test_comment_markers_do_not_take_the_rest_of_the_line(line):
    shown = public_text(line, scp_remotes=True)
    assert shown.endswith(line.split(" ", 1)[1].split("keep")[-1])
    assert "keep" in shown.lower()


@pytest.mark.parametrize(
    "value",
    [
        "web/src/__tests__/App.test.js and more",
        "pkg/__init__/x.py and more",
        "use sk-estimator_pipeline_wrapper",
        "sk-learn-compatible-estimators",
        "ghr_runner_name",
        "icon@2x/foo",
        "pkg@v1.2/dist",
    ],
)
def test_identifiers_and_relative_paths_are_kept(value):
    assert public_text(value, scp_remotes=True) == value


def test_file_urls_with_spaces_and_long_key_ids_are_fully_redacted():
    assert public_text("file:///Users/Some One/Client Work/x") == R
    assert public_text("AKIAEXAMPLEEXAMPLE123456") == R


@pytest.mark.parametrize("value", ["<" + ">/a" * 40_000, '"/a",' * 40_000, "/a " * 40_000])
def test_long_hostile_lines_are_redacted_quickly(value):
    started = time.perf_counter()
    public_text(value, scp_remotes=True)
    redact_escaped_locations(value)
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize("unit", ["sk-", "sk-a-", "ghp_", "a@v1."])
def test_repeated_prefixes_are_scanned_quickly(unit):
    started = time.perf_counter()
    public_text(unit * 40_000, scp_remotes=True)
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize(
    "value",
    ["deploy@1box/srv/x", "git@10.0.0.5/team/x", "jane@v2.corp.lan/share"],
)
def test_remotes_on_hosts_starting_with_a_digit_are_redacted(value):
    assert public_text(value) == R


@pytest.mark.parametrize("tail", ["_", "_x", ""])
def test_long_github_tokens_followed_by_an_underscore_are_redacted(tail):
    assert public_text(f"key ghp_abcdefghij1234567890{tail} here").startswith(f"key {R}")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("run ./gradlew test now", f"run .{R} test now"),
        ("run ../tools/x.sh --flag", f"run ..{R} --flag"),
        ("(a)/2; return total;", f"(a){R} return total;"),
        ("${ROOT}/conf and set X", f"${{ROOT}}{R} and set X"),
        ("see **/build.gradle for more", f"see **{R} for more"),
    ],
)
def test_relative_paths_do_not_take_the_rest_of_the_line(value, expected):
    assert public_text(value) == expected
