"""``etat-major trace`` on a code reference: the "Module -> why" query of TRACEABILITY.md."""

import json

import pytest

from code_trace_helpers import (
    FILE_REF,
    HISTORY_COMPONENT,
    HISTORY_FILE,
    HISTORY_SYMBOL,
    REAL_GRAPH,
    REAL_TRAIL,
    add_feature,
    matches,
)
from etat_major.cli import main

NONE = "no feature references this"


def test_file_ref_finds_feature_decisions_and_research(trace_json):
    data = trace_json(FILE_REF)["data"]
    assert data["code"] == {
        "ref": FILE_REF,
        "state": "unverified",
        "component_matches": "unverified",
        "owners": [],
        "ties": [],
    }
    assert data["result"] == "referenced"
    (row,) = data["features"]
    assert (row["ref"], row["status"], row["provenance"]) == (
        "feature:netlens/0031",
        "planned",
        "human",
    )
    assert row["matches"] == [
        {
            "ref": FILE_REF,
            "relation": "new",
            "state": "unverified",
            "provenance": "human",
            "match": "direct",
            "via": None,
        }
    ]
    assert [(d["ref"], d["status"], d["relation"], d["provenance"]) for d in row["decisions"]] == [
        ("decision:0012", "approved", "linked", "human"),
        ("decision:0013", "rejected", "related", "human"),
    ]
    (research,) = row["research"]
    assert (research["ref"], research["status"], research["provenance"]) == (
        "research:0007",
        "reviewed",
        "ai-generated",
    )
    assert [f["unsourced"] for f in research["findings"]] == [False, True]


def test_postponed_decision_is_listed(workspace_dir, trace_json, trace_text):
    path = workspace_dir / "decisions/0013-add-cloud-sync.md"
    text = path.read_text().replace("status: rejected", "status: postponed")
    path.write_text(text.replace("---\n\n", "---\n"))
    (row,) = trace_json(FILE_REF)["data"]["features"]
    assert row["decisions"][1]["status"] == "postponed"
    assert "decision:0013  postponed  related  human" in trace_text(FILE_REF).out


def test_text_output_for_a_direct_match(trace_text):
    out = trace_text(FILE_REF).out
    assert out.startswith(f"CODE\n  {FILE_REF}  unverified\n  component matches: unverified\n")
    assert "  feature:netlens/0031  planned  human  Live latency graph\n" in out
    assert f"    direct  {FILE_REF}  new  unverified  human\n" in out
    assert "      decision:0013  rejected  related  human" in out
    assert "      research:0007  reviewed  ai-generated" in out
    assert "f2  unsourced" in out


@pytest.mark.parametrize("ref", [HISTORY_SYMBOL, f"fp:f:{HISTORY_FILE}"])
def test_code_refs_match_owning_component_on_real_recordings(
    workspace_dir, netlens_model, trace_json, ref
):
    add_feature(workspace_dir, "0040", [HISTORY_COMPONENT])
    add_feature(workspace_dir, "0041", [ref])
    add_feature(workspace_dir, "0042", ["component:netlens/history"])
    inputs = ["--graph", REAL_GRAPH, "--trail", REAL_TRAIL, "--components", netlens_model]
    value = trace_json(ref, *inputs)
    assert value["data"]["code"] == {
        "ref": ref,
        "state": "existing",
        "component_matches": "checked",
        "owners": [HISTORY_COMPONENT],
        "ties": [],
    }
    assert matches(value) == {
        "feature:netlens/0040": [("derived", HISTORY_COMPONENT, HISTORY_COMPONENT, "existing")],
        "feature:netlens/0041": [("direct", None, ref, "existing")],
    }


SAME_FILE = "app/src/net/Foo.kt"


@pytest.mark.parametrize("with_model", [False, True])
@pytest.mark.parametrize(
    ("ref", "link"),
    [
        (f"fp:f:{SAME_FILE}", f"trail:{SAME_FILE}#Foo.bar"),
        (f"trail:{SAME_FILE}#Foo.bar", f"fp:f:{SAME_FILE}"),
        (f"trail:{SAME_FILE}#Foo.bar", f"trail:{SAME_FILE}#Foo.other"),
    ],
)
def test_links_on_the_same_path_match_as_same_file(
    workspace_dir, netlens_model, trace_json, trace_text, ref, link, with_model
):
    add_feature(workspace_dir, "0050", [link])
    add_feature(workspace_dir, "0051", [ref, f"fp:f:{SAME_FILE}x", "fp:f:app/src/net/Bar.kt"])
    extra = ["--components", netlens_model] if with_model else []
    value = trace_json(ref, *extra)
    assert value["data"]["result"] == "referenced"
    assert matches(value) == {
        "feature:netlens/0050": [("same_file", None, link, "unverified")],
        "feature:netlens/0051": [("direct", None, ref, "unverified")],
    }
    out = trace_text(ref, *extra).out
    assert f"    same file, not this reference  {link}  modifies  unverified  human\n" in out


@pytest.mark.parametrize(
    "ref", ["fp:f:app/Unused.kt", "trail:app/My File.kt#main", "component:netlens/net.unused"]
)
def test_unreferenced_code_is_explicit(trace_json, trace_text, ref):
    value = trace_json(ref)
    assert value["data"]["result"] == "unreferenced"
    assert value["data"]["features"] == []
    assert value["data"]["code"]["state"] == "unverified"
    assert trace_text(ref).out == (
        f"CODE\n  {ref}  unverified\n  component matches: unverified\nFEATURES\n  (none)  {NONE}\n"
    )


@pytest.mark.parametrize(
    ("ref", "flag", "source"),
    [
        ("fp:f:app/Unused.kt", "--graph", REAL_GRAPH),
        ("trail:app/Unused.kt#main", "--trail", REAL_TRAIL),
        ("component:netlens/unused", "--components", None),
    ],
)
def test_code_absent_from_supplied_input_is_missing(
    netlens_model, trace_json, trace_text, ref, flag, source
):
    value = trace_json(ref, flag, source or netlens_model, status=1)
    assert value["data"]["code"]["state"] == "missing"
    assert value["data"]["result"] == "unreferenced"
    assert value["issues"] == [
        {
            "path": ref,
            "field": "ref",
            "message": "missing: not found in the supplied input",
            "severity": "error",
        }
    ]
    assert f"  {ref}  missing\n" in trace_text(ref, flag, source or netlens_model, status=1).out


def test_planned_file_absent_from_graph_reports_the_gap(trace_json, graph_file):
    value = trace_json(FILE_REF, "--graph", graph_file, status=1)
    assert matches(value)["feature:netlens/0031"][0][3] == "gap"
    assert ("feature:netlens/0031", f"gap: {FILE_REF}") in [
        (issue["path"], issue["message"]) for issue in value["issues"]
    ]


def test_stale_match_alone_exits_1(workspace_dir, trace_json):
    stale = f"trail:{HISTORY_FILE}#HistoryViewModel.removed"
    add_feature(workspace_dir, "0040", [stale])
    inputs = ["--graph", REAL_GRAPH, "--trail", REAL_TRAIL]
    value = trace_json(f"fp:f:{HISTORY_FILE}", *inputs, status=1)
    assert value["data"]["code"]["state"] == "existing"
    assert matches(value) == {"feature:netlens/0040": [("same_file", None, stale, "stale")]}


def test_other_links_of_a_matched_feature_do_not_change_the_exit_code(
    workspace_dir, trace_json, graph_file
):
    add_feature(workspace_dir, "0040", ["component:netlens/net", "fp:f:gone.py"])
    trace_json("component:netlens/net", "--graph", graph_file)


@pytest.mark.parametrize("fmt", ["text", "json"])
@pytest.mark.parametrize(
    "ref",
    [
        "component:netlens",
        "component:netlens/UI",
        "fp:f:",
        "fp:f:/etc/passwd",
        "fp:f:../x.py",
        "fp:f:a\x1b[31m.py",
        "trail:app/x.py",
        "trail:app/x.py#",
        "app/x.py",
        "fp:n:ui.hostdetail",
        "task:netlens/0042",
    ],
)
def test_bad_or_unsupported_ref_exits_2(workspace_dir, capsys, ref, fmt):
    assert main(["trace", ref, "--workspace", str(workspace_dir), "--format", fmt]) == 2
    output = capsys.readouterr()
    assert "Traceback" not in output.out + output.err
    assert "\x1b" not in output.out + output.err
    if fmt == "json":
        value = json.loads(output.out)
        assert value["data"] is None
        assert [(i["path"], i["field"]) for i in value["issues"]] == [("trace", "ref")]
    else:
        assert output.out == ""
        assert output.err.startswith("error: trace: field 'ref': ")


def test_untrusted_text_is_escaped(workspace_dir, trace_json, trace_text):
    path = workspace_dir / "features/netlens/0031-latency-graph.md"
    path.write_text(
        path.read_text().replace("title: Live latency graph", 'title: "x\\e[31m\\nFEATURES"')
    )
    out = trace_text(FILE_REF).out
    assert "\x1b" not in out
    assert out.count("\nFEATURES\n") == 1
    assert trace_json(FILE_REF)["data"]["features"][0]["title"] == "x\x1b[31m\nFEATURES"


def test_warnings_and_workspace_issues_are_reported(workspace_dir, trace_json, trace_text):
    research = workspace_dir / "research/0007-android-network-tools.md"
    research.write_text(research.read_text().replace("status: reviewed", "status: unreviewed"))
    message = "decision:0012 is approved but cites unreviewed research:0007"
    assert {
        "path": "feature:netlens/0031",
        "field": "evidence",
        "message": message,
        "severity": "warning",
    } in trace_json(FILE_REF)["issues"]
    assert f"WARNINGS\n  {message}\n" in trace_text(FILE_REF).out
    research.unlink()
    value = trace_json(FILE_REF, status=1)
    assert value["data"]["features"][0]["research"][0]["status"] == "missing"
    assert "invalid: decision:0012" in trace_text(FILE_REF, status=1).err


def test_output_is_deterministic(trace_text):
    assert trace_text(FILE_REF).out == trace_text(FILE_REF).out
