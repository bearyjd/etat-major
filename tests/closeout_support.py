"""Build real temporary Git history around a copy of the demo workspace."""

import json
import os
import subprocess
from pathlib import Path

from etat_major.cli import main
from etat_major.closeout_history import load_history
from etat_major.workspace import load_workspace
from test_cli_json import read_envelope

MILESTONE = "milestones/netlens/m3-latency.md"
FEATURE = "features/netlens/0031-latency-graph.md"
DECISION = "decisions/0012-add-latency-graph.md"
TASK = "tasks/netlens/0042-show-latency.md"
OUTCOME = "Users can see recent round-trip times for a host"
IN_M3 = "milestones: [milestone:netlens/m3]\n"


def git(repo: Path, *args: str) -> str:
    env = {
        "PATH": os.defpath,
        "HOME": str(repo),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        **{f"GIT_{who}_NAME": "Test" for who in ("AUTHOR", "COMMITTER")},
        **{f"GIT_{who}_EMAIL": "test@example.org" for who in ("AUTHOR", "COMMITTER")},
        **{f"GIT_{who}_DATE": "2026-12-01T12:00:00Z" for who in ("AUTHOR", "COMMITTER")},
    }
    command = ["git", "-C", str(repo), *args]
    done = subprocess.run(command, env=env, check=True, capture_output=True, text=True)  # noqa: S603
    return done.stdout.strip()


def edit(root: Path, name: str, old: str, new: str) -> None:
    path = root / name
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def link(workspace: Path) -> None:
    """Put the demo feature in milestone m3, with a checkpoint that task 0042 names."""
    edit(
        workspace,
        FEATURE,
        "decisions: [decision:0012]\n",
        "decisions: [decision:0012]\nmilestones: [milestone:netlens/m3]\n"
        "tasks: [task:netlens/0042]\n",
    )
    steps = "checkpoints:\n  - id: graph\n    title: Graph on screen\n    proof: pr\n"
    edit(workspace, MILESTONE, f"outcome: {OUTCOME}\n", f"outcome: {OUTCOME}\n{steps}")
    edit(workspace, TASK, "milestone: m3\n", "milestone: m3\ncheckpoint: graph\n")


def approved_history(workspace: Path) -> str:
    """Commit a proposed Decision, then a person's approval. Returns the approval commit."""
    link(workspace)
    edit(workspace, DECISION, "status: approved", "status: proposed")
    git(workspace, "init", "-q", "-b", "main")
    commit(workspace, "docs: propose the plan")
    edit(workspace, DECISION, "status: proposed", "status: approved")
    return commit(workspace, "docs: record the decision")


def closeout(capsys, workspace: Path, *extra: object, status: int = 0) -> dict:
    assert main(_args(workspace, *extra, "--format", "json")) == status
    return read_envelope(capsys, "milestone-closeout", status)[1]["data"]


def closeout_text(capsys, workspace: Path, *extra: object, status: int = 0):
    assert main(_args(workspace, *extra)) == status
    return capsys.readouterr()


def _args(workspace: Path, *extra: object) -> list[str]:
    scope = ["--project", "netlens", "--workspace", str(workspace)]
    return ["milestone", "closeout", "m3", *scope, *map(str, extra)]


def record(data: dict, ref: str) -> dict:
    return next(row for row in data["records"] if row["ref"] == ref)


def line(row: dict, name: str) -> dict:
    return next(item for item in row["lines"] if item["name"] == name)


def evidence(tmp_path: Path, repo: Path, prs: list | None = None) -> list[object]:
    """Return the evidence options for a repository and a list of recorded pull requests."""
    for name, rows in (("prs", prs or []), ("releases", [])):
        (tmp_path / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
    recorded = ("--prs", tmp_path / "prs.json", "--releases", tmp_path / "releases.json")
    return ["--repo", repo, *recorded]


def merged_pr(oid: str) -> dict:
    return {
        "number": 7,
        "title": "Show latency",
        "body": "Task: netlens/0042\n",
        "state": "MERGED",
        "isDraft": False,
        "mergedAt": "2026-12-02T00:00:00Z",
        "headRefName": "latency",
        "reviewDecision": "APPROVED",
        "statusCheckRollup": [],
        "mergeCommit": {"oid": oid},
    }


def snapshot(root: Path) -> dict[Path, bytes]:
    return {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def add_pair(workspace, number: int, *, milestone: bool = False) -> None:
    """Add a feature with an approved Decision of its own, outside the milestone by default."""
    feature, decision = f"{number:04}", f"{number + 1000:04}"
    text = (workspace / FEATURE).read_text().replace("0031", feature).replace("0012", decision)
    text = (
        text if milestone else text.replace(IN_M3, "").replace("tasks: [task:netlens/0042]\n", "")
    )
    (workspace / f"features/netlens/{feature}-extra.md").write_text(text)
    text = (workspace / DECISION).read_text().replace("0012", decision).replace("0031", feature)
    (workspace / f"decisions/{decision}-extra.md").write_text(text)


def history_calls(workspace, git_calls):
    ws = load_workspace(workspace)
    git_calls.clear()
    history = load_history(workspace, ws, "netlens", "m3")
    return len(git_calls), history
