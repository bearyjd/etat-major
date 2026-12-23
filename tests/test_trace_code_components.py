"""Component ownership in ``etat-major trace`` on a code reference."""

import pytest

from code_trace_helpers import (
    FILE_REF,
    HISTORY_COMPONENT,
    HISTORY_FILE,
    HISTORY_SYMBOL,
    MODEL,
    REAL_GRAPH,
    REAL_TRAIL,
    add_feature,
    matches,
)


def test_component_ref_matches_links_to_files_it_owns(
    workspace_dir, netlens_model, trace_json, trace_text
):
    add_feature(workspace_dir, "0040", [HISTORY_COMPONENT, HISTORY_SYMBOL])
    add_feature(workspace_dir, "0041", [f"fp:f:{HISTORY_FILE}"])
    add_feature(workspace_dir, "0042", ["fp:f:feature/history/build.gradle.kts"])
    inputs = ["--trail", REAL_TRAIL, "--components", netlens_model]
    assert matches(trace_json(HISTORY_COMPONENT, *inputs)) == {
        "feature:netlens/0040": [
            ("direct", None, HISTORY_COMPONENT, "existing"),
            ("derived", HISTORY_COMPONENT, HISTORY_SYMBOL, "existing"),
        ],
        "feature:netlens/0041": [
            ("derived", HISTORY_COMPONENT, f"fp:f:{HISTORY_FILE}", "unverified"),
        ],
    }
    out = trace_text(HISTORY_COMPONENT, *inputs).out
    assert f"    direct  {HISTORY_COMPONENT}  modifies  existing  human\n" in out
    label = f"derived through the component model via {HISTORY_COMPONENT}"
    assert f"    {label}  {HISTORY_SYMBOL}  modifies  existing  human\n" in out


def test_component_ref_without_model_keeps_direct_links_only(workspace_dir, trace_json):
    add_feature(workspace_dir, "0040", [HISTORY_COMPONENT])
    add_feature(workspace_dir, "0041", [f"fp:f:{HISTORY_FILE}"])
    value = trace_json(HISTORY_COMPONENT)
    assert value["data"]["code"]["state"] == "unverified"
    assert value["data"]["code"]["component_matches"] == "unverified"
    assert matches(value) == {
        "feature:netlens/0040": [("direct", None, HISTORY_COMPONENT, "unverified")]
    }


def test_component_paths_never_match_another_projects_files(
    workspace_dir, netlens_model, trace_json
):
    # Both projects link the same path, so only the feature's project tells them apart.
    link = f"fp:f:{HISTORY_FILE}"
    add_feature(workspace_dir, "0040", [link])
    add_feature(workspace_dir, "0001", [link], project="other")
    value = trace_json(HISTORY_COMPONENT, "--components", netlens_model)
    assert matches(value) == {
        "feature:netlens/0040": [("derived", HISTORY_COMPONENT, link, "unverified")]
    }


def test_gap_in_a_derived_match_alone_exits_1(netlens_model, trace_json):
    component = "component:netlens/net"
    inputs = ["--graph", REAL_GRAPH, "--components", netlens_model]
    value = trace_json(component, *inputs, status=1)
    assert value["data"]["code"]["state"] == "existing"
    assert matches(value) == {"feature:netlens/0031": [("derived", component, FILE_REF, "gap")]}


def test_model_without_the_project_leaves_component_matches_unverified(tmp_path, trace_json):
    other = tmp_path / "other.yaml"
    other.write_text(MODEL.replace("project: netlens", "project: other"))
    value = trace_json(HISTORY_COMPONENT, "--components", other, status=1)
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
    workspace_dir, tmp_path, netlens_model, trace_json, trace_text, ref, paths, owners
):
    add_feature(workspace_dir, "0040", ["component:netlens/net"])
    models = tmp_path / "models"
    models.mkdir()
    (models / "other.yaml").write_text(UNRELATED % paths)
    value = trace_json(ref, "--components", models)
    assert value["data"]["code"]["component_matches"] == "unverified"
    assert value["data"]["code"]["owners"] == owners
    assert value["data"]["result"] == "unreferenced"
    assert "  component matches: unverified\n" in trace_text(ref, "--components", models).out

    (models / "netlens.yaml").write_text(netlens_model.read_text())
    value = trace_json(ref, "--components", models)
    assert value["data"]["code"]["component_matches"] == "checked"
    assert set(matches(value)) == {"feature:netlens/0040"}


@pytest.mark.parametrize("ref", ["fp:f:docs/x.md", "trail:docs/x.py#main"])
def test_path_no_component_covers_reads_unverified(netlens_model, trace_json, ref):
    code = trace_json(ref, "--components", netlens_model)["data"]["code"]
    assert (code["component_matches"], code["owners"], code["ties"]) == ("unverified", [], [])


@pytest.mark.parametrize("ref", ["component:netlens/a", "fp:f:lib/x.kt"])
def test_tied_ownership_is_reported_and_never_matched(
    workspace_dir, tmp_path, trace_json, trace_text, ref
):
    tied = tmp_path / "netlens.yaml"
    tied.write_text(
        "version: 1\nproject: netlens\ncomponents:\n"
        "  - {id: a, label: A, kind: m, paths: [lib]}\n"
        "  - {id: b, label: B, kind: m, paths: [lib]}\n"
    )
    linked = "component:netlens/a" if ref.startswith("fp:") else "fp:f:lib/x.kt"
    add_feature(workspace_dir, "0040", [linked])
    value = trace_json(ref, "--components", tied)
    assert value["data"]["features"] == []
    assert value["data"]["code"]["ties"] == [
        {"path": "lib/x.kt", "components": ["component:netlens/a", "component:netlens/b"]}
    ]
    out = trace_text(ref, "--components", tied).out
    assert "  tied: lib/x.kt  component:netlens/a, component:netlens/b\n" in out


def test_path_the_component_model_cannot_express_reads_unverified(
    workspace_dir, netlens_model, trace_json
):
    ref = "fp:f:app/src/net/odd:name.kt"
    assert (
        trace_json(ref, "--components", netlens_model)["data"]["code"]["component_matches"]
        == "unverified"
    )
    add_feature(workspace_dir, "0040", [ref])
    value = trace_json("component:netlens/net", "--components", netlens_model)
    assert value["data"]["code"]["component_matches"] == "unverified"
    assert set(matches(value)) == {"feature:netlens/0031"}
