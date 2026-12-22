"""``trace research:<id>`` and ``trace decision:<id>``: what a record led to."""

import pytest

from etat_major.cli import main
from test_cli_json import read_envelope

FEATURE = """---
id: {id}
project: netlens
title: {title}
status: idea
{extra}---
"""
DECISION = """---
id: {id}
question: {question}
status: {status}
{extra}---
"""
RESEARCH = "research/0007-android-network-tools.md"
D12 = "decisions/0012-add-latency-graph.md"
F31 = "features/netlens/0031-latency-graph.md"


@pytest.fixture
def add(workspace_dir):
    def feature(record_id, extra="", title="Extra"):
        text = FEATURE.format(id=record_id, title=title, extra=extra)
        (workspace_dir / f"features/netlens/{record_id}-x.md").write_text(text, encoding="utf-8")

    def decision(record_id, status, extra=""):
        if status in ("approved", "rejected", "postponed"):
            extra = "decided_by: human\n" + extra
        text = DECISION.format(id=record_id, question="Extra?", status=status, extra=extra)
        (workspace_dir / f"decisions/{record_id}-x.md").write_text(text, encoding="utf-8")

    def edit(name, old, new):
        path = workspace_dir / name
        text = path.read_text(encoding="utf-8")
        assert old in text
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    feature.decision, feature.edit = decision, edit
    return feature


@pytest.fixture
def as_json(workspace_dir, capsys):
    def run(ref, *extra, status=0):
        args = ["trace", ref, "--workspace", str(workspace_dir), *map(str, extra)]
        assert main([*args, "--format", "json"]) == status
        return read_envelope(capsys, "trace", status)[1]

    return run


@pytest.fixture
def as_text(workspace_dir, capsys):
    def run(ref, *extra, status=0):
        args = ["trace", ref, "--workspace", str(workspace_dir), *map(str, extra)]
        assert main(args) == status
        return capsys.readouterr()

    return run


def reached(data):
    return {
        row["ref"]: [(r["ref"], r["listed_by"]) for r in row["reached_by"]]
        for row in data["features"]
    }


def messages(value, severity):
    return [i["message"] for i in value["issues"] if i["severity"] == severity]


def test_research_lists_citing_decisions_rejected_and_postponed_included(add, as_json):
    add.decision("0014", "postponed", "evidence: [research:0007]\n")
    add.decision("0015", "proposed")
    data = as_json("research:0007")["data"]
    assert data["subject"] == "research:0007"
    assert [(d["ref"], d["status"], d["relation"]) for d in data["decisions"]] == [
        ("decision:0012", "approved", "cites"),
        ("decision:0013", "rejected", "cites"),
        ("decision:0014", "postponed", "cites"),
    ]
    assert data["decisions"][1]["cites"] == [{"ref": "research:0007#f2", "state": "unsourced"}]


def test_research_features_through_decisions_and_direct_citations(add, as_json):
    add("0032", "decisions: [decision:0013]\n")
    add("0033", "research: ['research:0007#f1', 'research:0007#f2']\n")
    add("0034")
    data = as_json("research:0007")["data"]
    assert reached(data) == {
        "feature:netlens/0031": [("decision:0012", "both"), ("research:0007", "feature")],
        "feature:netlens/0032": [("decision:0013", "feature")],
        "feature:netlens/0033": [("research:0007#f1", "feature"), ("research:0007#f2", "feature")],
    }
    assert data["features"][1]["reached_by"][0]["status"] == "rejected"


def test_research_prints_code_links_with_states(as_json, graph_file):
    value = as_json("research:0007", "--graph", graph_file, status=1)
    (feature,) = value["data"]["features"]
    assert [(a["ref"], a["relation"], a["state"]) for a in feature["architecture"]] == [
        ("fp:n:ui.hostdetail", "modifies", "existing"),
        ("fp:f:app/src/net/Latency.kt", "new", "gap"),
    ]
    assert messages(value, "error") == ["gap: fp:f:app/src/net/Latency.kt"]


def test_component_links_resolve(add, as_json, tmp_path):
    model = tmp_path / "netlens.yaml"
    model.write_text(
        "version: 1\nproject: netlens\ncomponents:\n"
        "  - {id: ui, label: UI, kind: module, paths: [app/ui]}\n",
        encoding="utf-8",
    )
    link = "architecture:\n  - {ref: 'component:netlens/ui', relation: uses}\n"
    add("0032", "decisions: [decision:0013]\n" + link)
    (feature,) = as_json("decision:0013", "--components", model)["data"]["features"]
    assert feature["architecture"][0]["state"] == "existing"
    assert feature["architecture"][0]["paths"] == ["app/ui"]


def test_decision_prints_research_tasks_links_and_unverified_outcome(add, as_json):
    add.edit(F31, "acceptance:", "tasks: [task:netlens/0042]\nmilestones: [milestone:netlens/m3]\n"
             "acceptance:")  # fmt: skip
    data = as_json("decision:0012")["data"]
    assert data["subject"] == "decision:0012"
    assert [d["ref"] for d in data["decisions"]] == ["decision:0012"]
    assert [(r["ref"], r["status"], r["provenance"]) for r in data["research"]] == [
        ("research:0007", "reviewed", "ai-generated")
    ]
    (feature,) = data["features"]
    assert feature["tasks"] == [{"ref": "task:netlens/0042", "state": "unverified"}]
    assert [a["state"] for a in feature["architecture"]] == ["unverified", "unverified"]
    assert feature["outcome"] == {
        "text": "A graph of round-trip time per host over the last 5 minutes.",
        "state": "unverified",
    }


def test_outcome_stays_unverified_after_acceptance_and_is_null_when_unstated(add, as_json, as_text):
    add.edit(F31, "acceptance:", "accepted_by: someone\naccepted_on: 2026-12-01\nacceptance:")
    add("0032", "decisions: [decision:0012]\n")
    first, second = as_json("decision:0012")["data"]["features"]
    assert first["outcome"]["state"] == "unverified"
    assert second["outcome"] is None
    out = as_text("decision:0012").out
    assert "    outcome  unverified  A graph of round-trip time" in out
    assert "    outcome  (none stated)" in out


def test_decision_links_from_either_side_warn_when_one_sided(add, as_json, as_text):
    add("0032", "decisions: [decision:0012]\n")
    add("0033")
    add.edit(D12, "features: [feature:netlens/0031]",
             "features: [feature:netlens/0031, feature:netlens/0033]")  # fmt: skip
    value = as_json("decision:0012")
    assert reached(value["data"]) == {
        "feature:netlens/0031": [("decision:0012", "both")],
        "feature:netlens/0032": [("decision:0012", "feature")],
        "feature:netlens/0033": [("decision:0012", "decision")],
    }
    warnings = messages(value, "warning")
    assert len(warnings) == 2 and all("one-sided link" in w for w in warnings)
    assert as_text("decision:0012").out.count("one-sided link") == 2


def test_warnings_leave_out_links_to_other_decisions(add, as_json):
    add.decision("0014", "proposed", "features: ['feature:netlens/0031']\n")
    assert messages(as_json("decision:0012"), "warning") == []


@pytest.mark.parametrize("ref", ["research:0007", "decision:0012"])
def test_unreviewed_and_unsourced_labels_are_kept(add, as_json, as_text, ref):
    add.edit(RESEARCH, "status: reviewed", "status: unreviewed")
    add.edit(D12, "research:0007#f1", "research:0007#f2")
    value = as_json(ref)
    (research,) = value["data"]["research"]
    assert (research["status"], research["provenance"]) == ("unreviewed", "ai-generated")
    assert [f["unsourced"] for f in research["findings"]] == [False, True]
    assert value["data"]["decisions"][0]["cites"][0]["state"] == "unsourced"
    assert messages(value, "warning") == [
        "decision:0012 is approved but cites unreviewed research:0007",
        "decision:0012 is approved but cites unsourced finding research:0007#f2",
    ]
    out = as_text(ref).out
    assert "research:0007  unreviewed  ai-generated" in out
    assert "f2  unsourced  ai-generated" in out


def test_research_reached_directly_shows_its_status(add, as_text):
    add.edit(RESEARCH, "status: reviewed", "status: unreviewed")
    out = as_text("research:0007").out
    assert "    via research:0007  unreviewed  listed by feature" in out


def test_missing_records_are_listed_and_exit_1(add, as_json, as_text):
    add.edit(D12, "evidence: [research:0007#f1]", "evidence: [research:0099]")
    add.edit(D12, "features: [feature:netlens/0031]",
             "features: [feature:netlens/0031, feature:netlens/0999]")  # fmt: skip
    data = as_json("decision:0012", status=1)["data"]
    assert [(r["ref"], r["found"], r["status"]) for r in data["research"]] == [
        ("research:0099", False, "missing")
    ]
    missing = data["features"][-1]
    assert (missing["ref"], missing["found"], missing["status"]) == (
        "feature:netlens/0999",
        False,
        "missing",
    )
    assert missing["reached_by"] == [
        {"ref": "decision:0012", "status": "approved", "listed_by": "decision"}
    ]
    assert "feature:netlens/0999  missing  unverified" in as_text("decision:0012", status=1).out


def test_records_without_consequences(add, as_json, as_text):
    add.decision("0015", "rejected")
    data = as_json("decision:0015")["data"]
    assert (data["research"], data["features"]) == ([], [])
    out = as_text("decision:0015").out
    assert "RESEARCH\n  (none)  unverified" in out
    assert "FEATURES\n  (none)  no linked feature" in out


def test_research_that_no_decision_cites(workspace_dir, as_text):
    text = (workspace_dir / RESEARCH).read_text(encoding="utf-8")
    copy = workspace_dir / "research/0008-other.md"
    copy.write_text(text.replace("id: 0007", "id: 0008"), encoding="utf-8")
    assert "DECISIONS\n  (none)  no decision cites this" in as_text("research:0008").out


def test_text_is_deterministic_and_escapes_untrusted_values(add, as_text):
    add.edit(F31, "title: Live latency graph", 'title: "Live\\e[31m /home/someone/x"')
    first = as_text("research:0007").out
    assert first == as_text("research:0007").out
    assert "\x1b" not in first and "/home/someone" not in first


@pytest.mark.parametrize(
    "ref",
    [
        "research:0999",
        "decision:0999",
        "research:abc",
        "decision:",
        "research:netlens/0007",
        "decision:0012#f1",
        "research:0007#",
        "research:0007#f1",
        "task:netlens/0042",
        "milestone:netlens/m3",
        "decision:0012\x1b[31m",
    ],
)
def test_unknown_and_malformed_refs_exit_2(as_json, as_text, ref):
    value = as_json(ref, status=2)
    assert value["data"] is None and value["issues"][0]["field"] == "ref"
    output = as_text(ref, status=2)
    assert not output.out and output.err.startswith("error: ")
    assert "Traceback" not in output.err and "\x1b" not in output.err
