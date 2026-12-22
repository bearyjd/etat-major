"""``etat-major trace`` on a code reference: the "Module -> why" query of TRACEABILITY.md."""

import json
from pathlib import Path

import pytest

from etat_major.cli import main
from test_cli_json import read_envelope

FIXTURES = Path(__file__).parent / "fixtures"
REAL_GRAPH = FIXTURES / "floorplan/graph-real.json"
REAL_TRAIL = FIXTURES / "trail/wiring-kotlin.json"
HISTORY = "feature/history/src/main/kotlin/com/ventouxlabs/netlens/feature/history"
HISTORY_FILE = f"{HISTORY}/HistoryViewModel.kt"
HISTORY_SYMBOL = f"trail:{HISTORY_FILE}#HistoryViewModel.mapToItems"
HISTORY_COMPONENT = "component:netlens/history.model"
FILE_REF = "fp:f:app/src/net/Latency.kt"
NONE = "no feature references this"

MODEL = f"""version: 1
project: netlens
components:
  - {{id: history, label: History, kind: group, paths: [feature/history]}}
  - {{id: history.model, label: Model, parent: history, kind: module, paths: [{HISTORY}]}}
  - {{id: net, label: Net, kind: module, paths: [app/src/net]}}
"""


def add_feature(workspace, ident, refs, *, project="netlens", extra=""):
    links = "".join(f"  - ref: {json.dumps(ref)}\n    relation: modifies\n" for ref in refs)
    directory = workspace / "features" / project
    directory.mkdir(exist_ok=True)
    (directory / f"{ident}-x.md").write_text(
        f"---\nid: {ident}\nproject: {project}\ntitle: Feature {ident}\nstatus: idea\n"
        f"{extra}architecture:\n{links}---\n",
        encoding="utf-8",
    )


@pytest.fixture
def model(tmp_path):
    path = tmp_path / "netlens.yaml"
    path.write_text(MODEL, encoding="utf-8")
    return path


@pytest.fixture
def run_json(workspace_dir, capsys):
    def run(ref, *extra, status=0):
        args = ["trace", ref, "--workspace", str(workspace_dir), *map(str, extra)]
        assert main([*args, "--format", "json"]) == status
        return read_envelope(capsys, "trace", status)[1]

    return run


@pytest.fixture
def run_text(workspace_dir, capsys):
    def run(ref, *extra, status=0):
        args = ["trace", ref, "--workspace", str(workspace_dir), *map(str, extra)]
        assert main(args) == status
        return capsys.readouterr()

    return run


def matches(value):
    return {
        row["ref"]: [(m["match"], m["via"], m["ref"], m["state"]) for m in row["matches"]]
        for row in value["data"]["features"]
    }


def test_file_ref_finds_feature_decisions_and_research(run_json):
    data = run_json(FILE_REF)["data"]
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


def test_postponed_decision_is_listed(workspace_dir, run_json, run_text):
    path = workspace_dir / "decisions/0013-add-cloud-sync.md"
    text = path.read_text().replace("status: rejected", "status: postponed")
    path.write_text(text.replace("---\n\n", "---\n"))
    (row,) = run_json(FILE_REF)["data"]["features"]
    assert row["decisions"][1]["status"] == "postponed"
    assert "decision:0013  postponed  related  human" in run_text(FILE_REF).out


def test_text_output_for_a_direct_match(run_text):
    out = run_text(FILE_REF).out
    assert out.startswith(f"CODE\n  {FILE_REF}  unverified\n  component matches: unverified\n")
    assert "  feature:netlens/0031  planned  human  Live latency graph\n" in out
    assert f"    direct  {FILE_REF}  new  unverified  human\n" in out
    assert "      decision:0013  rejected  related  human" in out
    assert "      research:0007  reviewed  ai-generated" in out
    assert "f2  unsourced" in out


@pytest.mark.parametrize("ref", [HISTORY_SYMBOL, f"fp:f:{HISTORY_FILE}"])
def test_code_refs_match_owning_component_on_real_recordings(workspace_dir, model, run_json, ref):
    add_feature(workspace_dir, "0040", [HISTORY_COMPONENT])
    add_feature(workspace_dir, "0041", [ref])
    add_feature(workspace_dir, "0042", ["component:netlens/history"])
    inputs = ["--graph", REAL_GRAPH, "--trail", REAL_TRAIL, "--components", model]
    value = run_json(ref, *inputs)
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
    workspace_dir, model, run_json, run_text, ref, link, with_model
):
    add_feature(workspace_dir, "0050", [link])
    add_feature(workspace_dir, "0051", [ref, f"fp:f:{SAME_FILE}x", "fp:f:app/src/net/Bar.kt"])
    extra = ["--components", model] if with_model else []
    value = run_json(ref, *extra)
    assert value["data"]["result"] == "referenced"
    assert matches(value) == {
        "feature:netlens/0050": [("same_file", None, link, "unverified")],
        "feature:netlens/0051": [("direct", None, ref, "unverified")],
    }
    out = run_text(ref, *extra).out
    assert f"    same file, not this reference  {link}  modifies  unverified  human\n" in out


def test_component_ref_matches_links_to_files_it_owns(workspace_dir, model, run_json, run_text):
    add_feature(workspace_dir, "0040", [HISTORY_COMPONENT, HISTORY_SYMBOL])
    add_feature(workspace_dir, "0041", [f"fp:f:{HISTORY_FILE}"])
    add_feature(workspace_dir, "0042", ["fp:f:feature/history/build.gradle.kts"])
    inputs = ["--trail", REAL_TRAIL, "--components", model]
    assert matches(run_json(HISTORY_COMPONENT, *inputs)) == {
        "feature:netlens/0040": [
            ("direct", None, HISTORY_COMPONENT, "existing"),
            ("derived", HISTORY_COMPONENT, HISTORY_SYMBOL, "existing"),
        ],
        "feature:netlens/0041": [
            ("derived", HISTORY_COMPONENT, f"fp:f:{HISTORY_FILE}", "unverified"),
        ],
    }
    out = run_text(HISTORY_COMPONENT, *inputs).out
    assert f"    direct  {HISTORY_COMPONENT}  modifies  existing  human\n" in out
    label = f"derived through the component model via {HISTORY_COMPONENT}"
    assert f"    {label}  {HISTORY_SYMBOL}  modifies  existing  human\n" in out


def test_component_ref_without_model_keeps_direct_links_only(workspace_dir, run_json):
    add_feature(workspace_dir, "0040", [HISTORY_COMPONENT])
    add_feature(workspace_dir, "0041", [f"fp:f:{HISTORY_FILE}"])
    value = run_json(HISTORY_COMPONENT)
    assert value["data"]["code"]["state"] == "unverified"
    assert value["data"]["code"]["component_matches"] == "unverified"
    assert matches(value) == {
        "feature:netlens/0040": [("direct", None, HISTORY_COMPONENT, "unverified")]
    }


def test_component_paths_never_match_another_projects_files(workspace_dir, model, run_json):
    add_feature(workspace_dir, "0001", [f"fp:f:{HISTORY_FILE}"], project="other")
    value = run_json(HISTORY_COMPONENT, "--components", model)
    assert value["data"]["result"] == "unreferenced"


@pytest.mark.parametrize(
    "ref", ["fp:f:app/Unused.kt", "trail:app/My File.kt#main", "component:netlens/net.unused"]
)
def test_unreferenced_code_is_explicit(run_json, run_text, ref):
    value = run_json(ref)
    assert value["data"]["result"] == "unreferenced"
    assert value["data"]["features"] == []
    assert value["data"]["code"]["state"] == "unverified"
    assert run_text(ref).out == (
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
def test_code_absent_from_supplied_input_is_missing(model, run_json, run_text, ref, flag, source):
    value = run_json(ref, flag, source or model, status=1)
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
    assert f"  {ref}  missing\n" in run_text(ref, flag, source or model, status=1).out


def test_planned_file_absent_from_graph_reports_the_gap(run_json, graph_file):
    value = run_json(FILE_REF, "--graph", graph_file, status=1)
    assert matches(value)["feature:netlens/0031"][0][3] == "gap"
    assert ("feature:netlens/0031", f"gap: {FILE_REF}") in [
        (issue["path"], issue["message"]) for issue in value["issues"]
    ]


def test_other_links_of_a_matched_feature_do_not_change_the_exit_code(
    workspace_dir, run_json, graph_file
):
    add_feature(workspace_dir, "0040", ["component:netlens/net", "fp:f:gone.py"])
    run_json("component:netlens/net", "--graph", graph_file)


def test_model_without_the_project_leaves_component_matches_unverified(tmp_path, run_json):
    other = tmp_path / "other.yaml"
    other.write_text(MODEL.replace("project: netlens", "project: other"))
    value = run_json(HISTORY_COMPONENT, "--components", other, status=1)
    assert value["data"]["code"]["state"] == "missing"
    assert value["data"]["code"]["component_matches"] == "unverified"


UNRELATED = """version: 1
project: other
components:
  - {id: z, label: Z, kind: module, paths: [%s]}
"""


@pytest.mark.parametrize("ref", ["fp:f:app/src/net/Other.kt", "trail:app/src/net/Other.kt#main"])
@pytest.mark.parametrize(("paths", "owners"), [("zz", []), ("app", ["component:other/z"])])
def test_path_query_without_the_linked_projects_model_reads_unverified(
    workspace_dir, tmp_path, model, run_json, run_text, ref, paths, owners
):
    add_feature(workspace_dir, "0040", ["component:netlens/net"])
    models = tmp_path / "models"
    models.mkdir()
    (models / "other.yaml").write_text(UNRELATED % paths)
    value = run_json(ref, "--components", models)
    assert value["data"]["code"]["component_matches"] == "unverified"
    assert value["data"]["code"]["owners"] == owners
    assert value["data"]["result"] == "unreferenced"
    assert "  component matches: unverified\n" in run_text(ref, "--components", models).out

    (models / "netlens.yaml").write_text(model.read_text())
    value = run_json(ref, "--components", models)
    assert value["data"]["code"]["component_matches"] == "checked"
    assert set(matches(value)) == {"feature:netlens/0040"}


@pytest.mark.parametrize("ref", ["fp:f:docs/x.md", "trail:docs/x.py#main"])
def test_path_no_component_covers_reads_unverified(model, run_json, ref):
    code = run_json(ref, "--components", model)["data"]["code"]
    assert (code["component_matches"], code["owners"], code["ties"]) == ("unverified", [], [])


@pytest.mark.parametrize("ref", ["component:netlens/a", "fp:f:lib/x.kt"])
def test_tied_ownership_is_reported_and_never_matched(
    workspace_dir, tmp_path, run_json, run_text, ref
):
    tied = tmp_path / "netlens.yaml"
    tied.write_text(
        "version: 1\nproject: netlens\ncomponents:\n"
        "  - {id: a, label: A, kind: m, paths: [lib]}\n"
        "  - {id: b, label: B, kind: m, paths: [lib]}\n"
    )
    linked = "component:netlens/a" if ref.startswith("fp:") else "fp:f:lib/x.kt"
    add_feature(workspace_dir, "0040", [linked])
    value = run_json(ref, "--components", tied)
    assert value["data"]["features"] == []
    assert value["data"]["code"]["ties"] == [
        {"path": "lib/x.kt", "components": ["component:netlens/a", "component:netlens/b"]}
    ]
    out = run_text(ref, "--components", tied).out
    assert "  tied: lib/x.kt  component:netlens/a, component:netlens/b\n" in out


def test_path_the_component_model_cannot_express_reads_unverified(workspace_dir, model, run_json):
    ref = "fp:f:app/src/net/odd:name.kt"
    assert run_json(ref, "--components", model)["data"]["code"]["component_matches"] == "unverified"
    add_feature(workspace_dir, "0040", [ref])
    value = run_json("component:netlens/net", "--components", model)
    assert value["data"]["code"]["component_matches"] == "unverified"
    assert set(matches(value)) == {"feature:netlens/0031"}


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


def test_untrusted_text_is_escaped(workspace_dir, run_json, run_text):
    path = workspace_dir / "features/netlens/0031-latency-graph.md"
    path.write_text(
        path.read_text().replace("title: Live latency graph", 'title: "x\\e[31m\\nFEATURES"')
    )
    out = run_text(FILE_REF).out
    assert "\x1b" not in out
    assert out.count("\nFEATURES\n") == 1
    assert run_json(FILE_REF)["data"]["features"][0]["title"] == "x\x1b[31m\nFEATURES"


def test_warnings_and_workspace_issues_are_reported(workspace_dir, run_json, run_text):
    research = workspace_dir / "research/0007-android-network-tools.md"
    research.write_text(research.read_text().replace("status: reviewed", "status: unreviewed"))
    message = "decision:0012 is approved but cites unreviewed research:0007"
    assert {
        "path": "feature:netlens/0031",
        "field": "evidence",
        "message": message,
        "severity": "warning",
    } in run_json(FILE_REF)["issues"]
    assert f"WARNINGS\n  {message}\n" in run_text(FILE_REF).out
    research.unlink()
    value = run_json(FILE_REF, status=1)
    assert value["data"]["features"][0]["research"][0]["status"] == "missing"
    assert "invalid: decision:0012" in run_text(FILE_REF, status=1).err


def test_output_is_deterministic(run_text):
    assert run_text(FILE_REF).out == run_text(FILE_REF).out
