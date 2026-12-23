"""`research requests propose` groups duplicates and links requests, as a patch only."""

import pytest

from etat_major.records import load_feature, load_research
from patch_support import apply_patch
from request_support import FEATURE, LIST, imported, proposal, propose, snapshot, write

REF = "research:0008#f{}".format
FEATURE_REF = "feature:netlens/0031"


@pytest.fixture
def workspace(workspace_dir, tmp_path, capsys):
    imported(workspace_dir, write(tmp_path, "r.txt", LIST), capsys)
    return workspace_dir


def _group(target, *members):
    return [{"same_as": REF(target), "requests": [REF(m) for m in members]}]


def _link(*requests, feature=FEATURE_REF):
    return {"feature": feature, "requests": [REF(r) for r in requests]}


def test_group_and_link_are_one_patch_that_writes_nothing(workspace, tmp_path, capsys):
    before = snapshot(workspace)
    path = proposal(tmp_path, duplicates=_group(1, 2), link=_link(1, 3))
    assert propose(workspace, path) == 0
    patch = capsys.readouterr().out
    assert snapshot(workspace) == before
    apply_patch(workspace, patch)
    findings = load_research(workspace / "research/0008-feature-requests.md").findings
    assert [f.request.same_as for f in findings] == [None, REF(1), None, None]
    refs = [str(r) for r in load_feature(workspace / FEATURE).research]
    assert refs[-2:] == [REF(1), REF(3)]
    assert REF(2) not in refs and REF(4) not in refs


def test_group_alone_does_not_touch_the_feature(workspace, tmp_path, capsys):
    assert propose(workspace, proposal(tmp_path, duplicates=_group(1, 2))) == 0
    assert "features/" not in capsys.readouterr().out


REFUSED = [
    {},
    {"duplicates": []},
    {"duplicates": _group(1, 1)},
    {"duplicates": _group(1, 9)},
    {"duplicates": _group(9, 1)},
    {"duplicates": _group(1, 2, 2)},
    {"duplicates": _group(1, 2) + _group(2, 3)},
    {"duplicates": _group(1, 2) + _group(3, 1)},
    {"duplicates": _group(1, 2) + _group(3, 2)},
    {"duplicates": [{"same_as": "research:0007#f1", "requests": [REF(1)]}]},
    {"duplicates": [{"same_as": "research:0008", "requests": [REF(1)]}]},
    {"duplicates": [{"same_as": 3, "requests": [REF(1)]}]},
    {"link": _link(9)},
    {"link": _link(1, 1)},
    {"link": _link(1, feature="feature:netlens/9999")},
    {"link": _link(1, feature="feature:../x/1")},
    {"link": {"feature": FEATURE_REF, "requests": []}},
    {"link": {"feature": FEATURE_REF, "requests": [["x"]]}},
    {"link": "x"},
    {"reviewed_by": "someone"},
]


@pytest.mark.parametrize("parts", REFUSED, ids=range(len(REFUSED)))
def test_bad_proposals_are_refused(workspace, tmp_path, capsys, parts):
    assert propose(workspace, proposal(tmp_path, **parts)) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and "Traceback" not in captured.err
    assert captured.err.startswith("error: ")


def test_a_repeated_change_is_refused(workspace, tmp_path, capsys):
    path = proposal(tmp_path, duplicates=_group(1, 2), link=_link(1))
    assert propose(workspace, path) == 0
    apply_patch(workspace, capsys.readouterr().out)
    assert propose(workspace, path) == 2
    assert propose(workspace, proposal(tmp_path, link=_link(1))) == 2


def test_an_accepted_feature_is_refused(workspace, tmp_path, capsys):
    path = workspace / FEATURE
    text = path.read_text().replace("---\n", "---\naccepted_by: a\naccepted_on: 2026-01-01\n", 1)
    path.write_text(text)
    assert propose(workspace, proposal(tmp_path, link=_link(1))) == 2
    assert "acceptance" in capsys.readouterr().err
