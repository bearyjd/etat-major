"""`research brief project:<id> --type`: the default, comparison and market briefs."""

import hashlib

import pytest

from etat_major.cli import main
from etat_major.research_brief import _TEMPLATE, project_brief_text, write_brief
from etat_major.taskfile import TaskFileError

# SHA-256 of the demo briefs written by the code before `--type` existed (commit 586b448).
PROJECT_SHA = "9f437c4bad57a4737d4b698fae6e9111a6899ebe3e8b281049bc7109cd592492"
FEATURE_SHA = "215d171e7b6a6e42ff3cbff1e01b980281b6e8905412e32342d3044cdd4f4e19"
LABELS = ("Shipped", "Publicly announced", "User requested", "Inferred")
NEW_TYPES = ("comparison", "market")


def _brief(workspace, out, *extra, ref="project:netlens"):
    return main(
        ["research", "brief", ref, "--workspace", str(workspace), "--out", str(out), *extra]
    )


def _flat(text):
    return " ".join(text.split())


@pytest.mark.parametrize(
    ("ref", "extra", "digest"),
    [
        ("project:netlens", (), PROJECT_SHA),
        ("project:netlens", ("--type", "competitor"), PROJECT_SHA),
        ("feature:netlens/0031", (), FEATURE_SHA),
    ],
)
def test_the_default_briefs_are_byte_identical(workspace_dir, tmp_path, ref, extra, digest):
    out = tmp_path / "brief.md"
    assert _brief(workspace_dir, out, *extra, ref=ref) == 0
    assert hashlib.sha256(out.read_bytes()).hexdigest() == digest


@pytest.mark.parametrize("kind", NEW_TYPES)
def test_new_briefs_carry_the_project_context_and_labels(workspace_dir, tmp_path, kind):
    out = tmp_path / "brief.md"
    assert _brief(workspace_dir, out, "--type", kind) == 0
    brief = out.read_text()
    default = project_brief_text(workspace_dir, "netlens")
    context = default.split("\n\n", 1)[1].split("## Competitor research", 1)[0]
    assert context in brief
    for label in LABELS:
        assert f"- {label}:" in brief
    text = _flat(brief)
    assert "do not invent threads or citations; write not found instead" in text
    assert "Do not infer absence from a missing mention" in text
    assert "roadmap JSON" not in text and '"milestones"' not in text


def test_comparison_brief_asks_for_sourced_labelled_cells(workspace_dir):
    brief = project_brief_text(workspace_dir, "netlens", brief_type="comparison")
    text = _flat(brief)
    assert "one row per capability and one column per product" in text
    assert "Every filled cell carries one label and cites its source" in text
    assert "one finding per filled cell" in text
    assert "at most 80 characters" in text
    block = brief.split("### F<n>\n", 1)[1].split("~~~", 1)[0].splitlines()
    assert block[0] == "Claim:" and block[-2:] == ["Not verified:", "Capability:"]


def test_market_brief_covers_the_four_topics_in_the_unchanged_format(workspace_dir):
    brief = project_brief_text(workspace_dir, "netlens", brief_type="market")
    headings = ("## Users and jobs", "## Segments", "## Pricing", "## Positioning")
    positions = [brief.index(f"{heading}\n") for heading in headings]
    assert positions == sorted(positions)
    assert brief.endswith(_TEMPLATE) and "Capability:" not in brief


@pytest.mark.parametrize("kind", NEW_TYPES)
@pytest.mark.parametrize(
    "private", ["/srv/private", "example-git:private/data", "token=abc123", "ｌｏｃａｌｈｏｓｔ"]
)
def test_new_briefs_pass_the_redaction_check(workspace_dir, tmp_path, capsys, kind, private):
    vision = workspace_dir / "visions" / "netlens.md"
    vision.write_text(vision.read_text().replace("Make network behavior visible", f"See {private}"))
    out = tmp_path / "brief.md"
    assert _brief(workspace_dir, out, "--type", kind) == 2
    err = capsys.readouterr().err
    assert "vision" in err and "redaction" in err and private not in err
    assert not out.exists()


@pytest.mark.parametrize("kind", ("competitor", *NEW_TYPES))
def test_a_feature_brief_refuses_a_type(workspace_dir, tmp_path, capsys, kind):
    out = tmp_path / "brief.md"
    assert _brief(workspace_dir, out, "--type", kind, ref="feature:netlens/0031") == 2
    assert "field 'type'" in capsys.readouterr().err
    assert not out.exists()


def test_an_unknown_type_is_refused(workspace_dir, tmp_path):
    out = tmp_path / "brief.md"
    with pytest.raises(SystemExit) as exit_:
        _brief(workspace_dir, out, "--type", "pricing")
    assert exit_.value.code == 2
    with pytest.raises(TaskFileError, match="type"):
        write_brief("project:netlens", workspace_dir, out, "pricing")
    assert not out.exists()
