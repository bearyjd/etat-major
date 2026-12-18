"""`research import --preview` prints the patch a real import would create, and writes nothing."""

import shutil
from pathlib import Path

import pytest

from etat_major.cli import main
from patch_support import apply_patch

FIXTURES = Path(__file__).parent / "fixtures" / "research"
URL = "https://example.org/topic"


@pytest.fixture
def answer(tmp_path):
    path = tmp_path / "answer.md"
    path.write_text((FIXTURES / "sample.md").read_text().replace("SOURCE_URL", URL))
    return path


def _snapshot(root):
    return {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def _preview(workspace, answer, *extra):
    return main(
        ["research", "import", str(answer), "--workspace", str(workspace), "--preview", *extra]
    )


def test_preview_picks_the_next_free_id_and_writes_nothing(workspace_dir, answer, capsys):
    before = _snapshot(workspace_dir)
    assert _preview(workspace_dir, answer) == 0
    patch = capsys.readouterr().out
    assert "+++ b/research/0008-chatgpt-research.md" in patch
    assert "new file mode 100644" in patch
    assert _snapshot(workspace_dir) == before


def test_preview_matches_a_real_import_byte_for_byte(workspace_dir, answer, tmp_path, capsys):
    assert _preview(workspace_dir, answer, "--id", "0042") == 0
    patch = capsys.readouterr().out
    added = "".join(
        line[1:] for line in patch.splitlines(keepends=True)[5:] if line.startswith("+")
    )
    real = tmp_path / "real"
    shutil.copytree(workspace_dir, real)
    assert main(["research", "import", str(answer), "--workspace", str(real), "--id", "0042"]) == 0
    assert (real / "research/0042-chatgpt-research.md").read_text() == added


def test_preview_patch_applies_in_git(workspace_dir, answer, capsys, tmp_path):

    _preview(workspace_dir, answer)
    apply_patch(workspace_dir, capsys.readouterr().out, check=True)


def test_preview_with_an_existing_id_is_refused(workspace_dir, answer, capsys):
    assert _preview(workspace_dir, answer, "--id", "0007") == 2
    assert "already exists" in capsys.readouterr().err


def test_preview_works_without_a_research_directory(tmp_path, answer, capsys):
    assert _preview(tmp_path / "empty", answer) == 2  # no workspace: usage error, no traceback
    empty = tmp_path / "ws"
    empty.mkdir()
    assert _preview(empty, answer) == 0
    assert "research/0001-chatgpt-research.md" in capsys.readouterr().out
    assert not (empty / "research").exists()


def test_preview_reports_malformed_input_like_import(workspace_dir, tmp_path, capsys):
    bad = tmp_path / "bad.md"
    bad.write_text("not a finding\n")
    assert _preview(workspace_dir, bad) == 2
    assert "heading" in capsys.readouterr().err


def test_real_import_still_needs_an_id(workspace_dir, answer, capsys):
    assert main(["research", "import", str(answer), "--workspace", str(workspace_dir)]) == 2
    assert "--id" in capsys.readouterr().err
