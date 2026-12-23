"""A feature lists its requests with sources; the count is context and orders nothing."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from etat_major.cli import main
from etat_major.discover_html import render
from etat_major.discover_view import build_discover
from etat_major.workspace import load_workspace
from patch_support import apply_patch
from request_support import LIST, imported, proposal, propose, write

SCHEMA = Path(__file__).parents[1] / "docs/contracts/schemas/discover.schema.json"
REF = "research:0008#f{}".format


def _export(workspace, capsys):
    args = ["export", "discover", "--json", "--workspace", str(workspace)]
    assert main([*args, "--project", "netlens"]) == 0
    payload = json.loads(capsys.readouterr().out)
    Draft202012Validator(json.loads(SCHEMA.read_text())).validate(payload)
    return payload


def _linked(workspace, tmp_path, capsys):
    imported(workspace, write(tmp_path, "r.txt", LIST), capsys)
    parts = {
        "duplicates": [{"same_as": REF(1), "requests": [REF(2)]}],
        "link": {"feature": "feature:netlens/0031", "requests": [REF(1), REF(3)]},
    }
    assert propose(workspace, proposal(tmp_path, **parts)) == 0
    apply_patch(workspace, capsys.readouterr().out)


def test_export_without_requests_has_no_new_keys(workspace_dir, capsys):
    payload = _export(workspace_dir, capsys)
    assert "requests_by_feature" not in payload
    assert all("request" not in f for r in payload["research"] for f in r["findings"])


def test_feature_lists_requests_with_sources(workspace_dir, tmp_path, capsys):
    _linked(workspace_dir, tmp_path, capsys)
    payload = _export(workspace_dir, capsys)
    (group,) = payload["requests_by_feature"]
    assert group["feature"] == "netlens/0031"
    assert group["context_count"] == 3 and group["omitted_requests"] == 0
    rows = group["requests"]
    assert [r["ref"] for r in rows] == [REF(1), REF(2), REF(3)]
    assert rows[0]["source"] == "https://example.org/forum/1"
    assert rows[0]["requested_on"] == "2026-01-02" and not rows[0]["unsourced"]
    assert rows[1]["same_as"] == REF(1) and rows[1]["unsourced"]
    assert rows[2]["origin"] == "support call" and rows[2]["unsourced"]
    assert {r["status"] for r in rows} == {"unreviewed"}
    finding = payload["research"][1]["findings"][0]
    assert finding["request"] == {"origin": None, "requested_on": "2026-01-02", "same_as": None}
    assert finding["source_date"] == "2026-01-02"


def test_page_labels_the_count_as_context(workspace_dir, tmp_path, capsys):
    _linked(workspace_dir, tmp_path, capsys)
    page = render(build_discover(load_workspace(workspace_dir)))
    assert "Feature requests" in page
    assert "3 requests, shown as context only: not a priority or a score" in page
    assert "support call" in page and "https://example.org/forum/1" in page


def test_counts_never_order_features(workspace_dir, tmp_path, capsys):
    imported(workspace_dir, write(tmp_path, "r.txt", LIST), capsys)
    first = workspace_dir / "features/netlens/0031-latency-graph.md"
    second = workspace_dir / "features/netlens/0032-other.md"
    second.write_text(
        "---\nid: '0032'\nproject: netlens\ntitle: Other\nstatus: idea\n"
        "research:\n- research:0008#f1\n- research:0008#f2\n- research:0008#f3\n---\n"
    )
    text = first.read_text().replace("---\n", "---\n", 1)
    assert (
        propose(
            workspace_dir,
            proposal(tmp_path, link={"feature": "feature:netlens/0031", "requests": [REF(4)]}),
        )
        == 0
    )
    apply_patch(workspace_dir, capsys.readouterr().out)
    assert first.read_text() != text
    groups = _export(workspace_dir, capsys)["requests_by_feature"]
    assert [(g["feature"], g["context_count"]) for g in groups] == [
        ("netlens/0031", 1),
        ("netlens/0032", 3),
    ]


def test_review_keeps_the_request_date(workspace_dir, tmp_path, capsys):
    imported(workspace_dir, write(tmp_path, "r.txt", LIST), capsys)
    args = ["research", "review", "revision", "0008", "--workspace", str(workspace_dir)]
    assert main(args) == 0
    base = capsys.readouterr().out.strip()
    review = {
        "schema": "etat-major/research-review-proposal@1",
        "research": "0008",
        "base": base,
        "reviewer": "A person",
        "reviewed_on": "2026-03-03",
        "findings": [{"id": "f1", "evidence": "firsthand"}],
    }
    path = write(tmp_path, "review.json", json.dumps(review))
    assert (
        main(["research", "review", "propose", str(path), "--workspace", str(workspace_dir)]) == 0
    )
    apply_patch(workspace_dir, capsys.readouterr().out)
    row = _export(workspace_dir, capsys)["research"][1]["findings"][0]
    assert row["request"]["requested_on"] == "2026-01-02" and not row["unsourced"]
