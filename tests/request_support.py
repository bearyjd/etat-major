"""Shared helpers for the request intake tests."""

import json
from pathlib import Path

from etat_major.cli import main
from patch_support import apply_patch

LIST = """- Dark mode for the dashboard | https://example.org/forum/1 | 2026-01-02
- Please add dark mode | https://example.org/forum/2
* Export scans to CSV | support call | 2026-02-03
3. Faster subnet scan
"""
FEATURE = "features/netlens/0031-latency-graph.md"


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def import_args(source: Path, workspace: Path, *extra: str) -> list[str]:
    base = ["research", "import", str(source), "--workspace", str(workspace), "--requests"]
    return [*base, *extra]


def imported(workspace: Path, source: Path, capsys, *extra: str) -> str:
    """Print the import patch, apply it as a person would and return it."""
    assert main(import_args(source, workspace, *extra)) == 0
    patch = capsys.readouterr().out
    apply_patch(workspace, patch)
    return patch


def proposal(tmp_path: Path, **parts) -> Path:
    data = {"schema": "etat-major/request-proposal@1", **parts}
    return write(tmp_path, "proposal.json", json.dumps(data))


def propose(workspace: Path, path: Path) -> int:
    return main(["research", "requests", "propose", str(path), "--workspace", str(workspace)])


def snapshot(root: Path) -> dict[Path, bytes]:
    return {
        p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.parts
    }
