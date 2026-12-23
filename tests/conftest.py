import shutil
import subprocess
from pathlib import Path

import pytest

from code_trace_helpers import MODEL
from etat_major import renames
from etat_major.cli import main
from plan_support import PLANS
from test_cli_json import read_envelope

FIXTURES = Path(__file__).parent / "fixtures"
DEMO = FIXTURES / "demo-workspace"
GRAPH = FIXTURES / "floorplan" / "graph.json"


@pytest.fixture
def workspace_dir(tmp_path: Path) -> Path:
    """A writable copy of the demo workspace."""
    dest = tmp_path / "workspace"
    shutil.copytree(DEMO, dest)
    return dest


@pytest.fixture
def graph_file(tmp_path: Path) -> Path:
    """A writable copy of the recorded Floorplan graph."""
    dest = tmp_path / "graph.json"
    shutil.copy(GRAPH, dest)
    return dest


@pytest.fixture
def netlens_model(tmp_path):
    path = tmp_path / "netlens.yaml"
    path.write_text(MODEL, encoding="utf-8")
    return path


@pytest.fixture
def trace_json(workspace_dir, capsys):
    def run(ref, *extra, status=0):
        args = ["trace", ref, "--workspace", str(workspace_dir), *map(str, extra)]
        assert main([*args, "--format", "json"]) == status
        return read_envelope(capsys, "trace", status)[1]

    return run


@pytest.fixture
def trace_text(workspace_dir, capsys):
    def run(ref, *extra, status=0):
        args = ["trace", ref, "--workspace", str(workspace_dir), *map(str, extra)]
        assert main(args) == status
        return capsys.readouterr()

    return run


@pytest.fixture
def spec_kit(tmp_path):
    return Path(shutil.copytree(PLANS / "spec-kit", tmp_path / "spec-kit"))


@pytest.fixture
def openspec(tmp_path):
    return Path(shutil.copytree(PLANS / "openspec", tmp_path / "openspec-project"))


@pytest.fixture
def plan_run(workspace_dir, capsys):
    """Run `plan propose` and return stdout and stderr."""

    def call(folder, *extra, status=0, project="netlens"):
        argv = ["plan", "propose", str(folder), "--project", project]
        code = main([*argv, "--workspace", str(workspace_dir), *extra])
        out, err = capsys.readouterr()
        assert code == status, err
        assert "Traceback" not in err
        if status:
            assert out == "" and err.startswith("error: ")
        return out, err

    return call


@pytest.fixture
def git_calls(monkeypatch):
    """Record the Git command of every subprocess the product code starts."""
    calls = []

    class Recorded(subprocess.Popen):
        def __init__(self, command, **options):
            calls.append(command)
            super().__init__(command, **options)

    monkeypatch.setattr(renames.subprocess, "Popen", Recorded)
    return calls
