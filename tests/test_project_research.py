"""Project-wide competitor research through the CLI handoff."""

import pytest

from etat_major.cli import main


def test_project_research_brief(workspace_dir, tmp_path):
    out = tmp_path / "brief.md"
    assert (
        main(
            [
                "research",
                "brief",
                "project:netlens",
                "--workspace",
                str(workspace_dir),
                "--out",
                str(out),
            ]
        )
        == 0
    )
    brief = out.read_text()
    assert "Make network behavior visible during a scan" in brief
    assert "Live latency graph" in brief
    assert "rejected" in brief and "sync scan history" in brief.lower()
    assert "publicly announced" in brief.lower() and "inferred" in brief.lower()
    assert "Now, Next, and Later" in brief
    assert "### F<n>" in brief


@pytest.mark.parametrize(
    "private", ["/srv/private", "~example/private", "example-git:private/data"]
)
def test_project_research_refuses_private_vision(workspace_dir, tmp_path, capsys, private):
    vision = workspace_dir / "visions" / "netlens.md"
    vision.write_text(vision.read_text().replace("Make network behavior visible", f"See {private}"))
    out = tmp_path / "brief.md"
    assert (
        main(
            [
                "research",
                "brief",
                "project:netlens",
                "--workspace",
                str(workspace_dir),
                "--out",
                str(out),
            ]
        )
        != 0
    )
    err = capsys.readouterr().err
    assert "vision" in err and "redaction" in err and private not in err
    assert not out.exists()
