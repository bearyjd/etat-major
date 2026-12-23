"""A context pack never joins two records that share an ID, and never picks one of them."""

import pytest

from context_pack_support import (
    REF,
    assert_only_own_lines,
    decision,
    full_workspace,
    pack,
    quoted,
    research,
)
from etat_major.planning_html import render
from etat_major.planning_view import PlanningInputs, load_planning_view
from snapshot_support import feature, record, task

ACCEPTED = {"accepted_by": "Somebody", "accepted_on": "2026-12-01"}
WITHHELD = "derived state not given, a shared ID affects it"


@pytest.fixture
def root(tmp_path):
    return full_workspace(tmp_path / "workspace")


def copy_task(root, id_, **fields):
    values = {"title": "Copy", "initiative": "i", "owner": "o", "status": "done", **ACCEPTED}
    values |= fields
    return record(root, f"tasks/demo/{id_}-zz.md", id=id_, project="demo", **values)


def copy_milestone(root):
    values = {"title": "OTHER", "horizon": "later", "outcome": "Other", "target_date": "2030-01-01"}
    return record(root, "milestones/demo/m1-zz.md", id="m1", **values)


def test_a_repeated_dependency_is_stated_and_none_is_picked(root, capsys):
    copy_task(root, "0001")
    text = pack(capsys, root)
    said = "`task:demo/0001` is the ID of 2 records, so none of them is shown. `task:demo/0002`"
    assert f"{said} names it." in text
    assert "Record delays" not in text and "Copy" not in text and "`done`" not in text
    assert f"`task:demo/0002` has the stored status `ready` and {WITHHELD}." in text
    assert_only_own_lines(text)


def test_a_repeated_milestone_is_stated_and_none_is_picked(root, capsys):
    copy_milestone(root)
    text = pack(capsys, root)
    said = "`milestone:demo/m1` is the ID of 2 records, so none of them is shown"
    assert f"{said}. `task:demo/0002` names it." in text
    assert f"`task:demo/0002` names the checkpoint `c1`, but {said}." in text
    assert f"The target date is missing: {said}." in text
    for part in ("Title m1", "OTHER", "People see delays", "Graph merged", "2027", "2030"):
        assert part not in text
    assert_only_own_lines(text)
    html = render(load_planning_view(PlanningInputs(root, "demo")))
    box = html.split('aria-label="Context pack for demo/0002">', 1)[1].split("</textarea>")[0]
    assert said in box and "Title m1" not in box and "OTHER" not in box


def test_a_repeated_feature_gets_no_derived_state(root, capsys):
    values = {"title": "Copy", "status": "idea", "tasks": [REF], **ACCEPTED}
    record(root, "features/demo/0031-zz.md", id="0031", project="demo", **values)
    text = pack(capsys, root)
    rows = quoted(text)
    lists = "From `feature:demo/0031`, title of a feature that lists this task, stored status"
    assert rows[f"{lists} `proposed`, {WITHHELD}:"] == "Delay graph"
    assert rows[f"{lists} `idea`, {WITHHELD}:"] == "Copy"
    accepted = "`feature:demo/0031` records acceptance by a person on 2026-12-01."
    assert f"{accepted} 2 records share this ID." in text
    assert_only_own_lines(text)


def test_a_feature_state_that_rests_on_a_repeated_id_is_not_given(root, capsys):
    title = "title of a feature that lists this task, stored status `proposed`"
    assert WITHHELD not in pack(capsys, root)
    feature(root, "0031", title="Delay graph", tasks=[REF, "task:demo/0001"])
    copy_task(root, "0001")
    assert f"{title}, {WITHHELD}:" in pack(capsys, root)


def test_a_repeated_decision_is_marked_where_it_is_summed_up(root, capsys):
    record(root, "decisions/0012-zz.md", id="0012", question="Again?", status="proposed")
    text = pack(capsys, root)
    for said in ("is decided, with status `approved`", "is open, with status `proposed`"):
        line = f"`decision:0012` {said}. See Linked decisions. 2 records share this ID."
        assert line in text
    assert WITHHELD in text


def test_repeated_research_is_stated_and_none_is_picked(root, capsys):
    values = {"title": "Copy", "status": "unreviewed", "provenance": "human"}
    source = {"url": "https://example.org/thread/1", "date": "2026-09-14"}
    record(root, "research/0007-zz.md", id="0007", sources=[source], **values)
    text = pack(capsys, root)
    said = "`research:0007` is the ID of 2 records, so none of them is shown"
    assert text.count(said) == 4  # cited twice, listed under Cited research, open questions
    assert f"Unresolved points of cited research are missing: {said}." in text
    assert "Old look" not in text and "Which subnets" not in text and "ai-generated" not in text
    assert_only_own_lines(text)


def test_repeated_findings_and_source_dates_are_all_kept(root, capsys):
    url = "https://example.org/thread/1"
    findings = [
        {"id": "f1", "text": "First", "source": url, "evidence": "firsthand"},
        {"id": "f1", "text": "Second", "evidence": "unverified"},
    ]
    sources = [{"url": url, "date": day} for day in ("2026-09-14", "2026-10-01")]
    research(root, "0007", findings=findings, sources=sources)
    decision(root, "0012", evidence=["research:0007#f1"])
    text = pack(capsys, root)
    assert "`research:0007#f1` is the ID of 2 findings. Do not rely on it." in text
    assert {"First", "Second"} <= set(quoted(text).values())
    assert "provenance `ai-generated`, finding `unsourced`." in text
    assert "source recorded with 2 dates, not opened by État-major:" in text


def test_a_single_dependency_keeps_its_state(root, capsys):
    task(root, "0001", title="Record delays", status="done", **ACCEPTED)
    rows = quoted(pack(capsys, root))
    label = "From `task:demo/0001`, title of a dependency, derived state `done`:"
    assert rows[label] == "Record delays"
