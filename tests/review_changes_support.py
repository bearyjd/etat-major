"""Real temporary repositories that hold reviewed records, for the changes-since-review tests."""

import os
import subprocess

from etat_major.review_changes import load_review_changes
from etat_major.workspace import load_workspace

RESEARCH = """---
id: "0007"
title: Timeline
status: {status}
provenance: ai-generated
{review}sources:
  - url: https://example.org/a
    date: 2026-01-02
findings:
  - id: f1
    text: {text}
    source: https://example.org/a
    evidence: opinion
---
{body}
"""
REVIEWED = "reviewed_by: Ada Example\nreviewed_on: 2026-12-18\n"
DECISION = """---
id: "0003"
question: Which timeline?
status: {status}
{review}chosen: {chosen}
---
"""
FEATURE = """---
id: "0031"
project: demo
title: Timeline
status: idea
outcome: {outcome}
{review}---
"""
TASK = """---
id: "0041"
title: Draw it
initiative: i
project: demo
owner: human
status: {status}
{review}---
{body}
"""
NOTE = "research/0007-timeline.md"


def research(text="People want a timeline.", *, status="reviewed", review=REVIEWED, body="Body"):
    return RESEARCH.format(text=text, status=status, review=review, body=body)


class Repo:
    def __init__(self, root, workspace="."):
        self.root = root
        self.workspace = root / workspace
        self.workspace.mkdir(parents=True)
        self.git("init", "-q", "--template=", "-b", "main")
        self.write("tasks/demo/0040-seed.md", TASK.format(status="draft", review="", body="x"))
        self.clock = 1_790_000_000

    def git(self, *args):
        stamp = f"{getattr(self, 'clock', 0)} +0000"
        env = {
            "PATH": os.defpath,
            "HOME": "/nonexistent",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_DATE": stamp,
            "GIT_COMMITTER_DATE": stamp,
        }
        command = ["git", "-c", "user.name=T", "-c", "user.email=t", *args]
        done = subprocess.run(  # noqa: S603 - local test repository only
            command, cwd=self.root, env=env, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def write(self, name, text):
        path = self.workspace / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith("0040-seed.md"):
            text = text.replace('"0041"', '"0040"')
        path.write_text(text, encoding="utf-8")

    def commit(self, name=None, text=None):
        if name:
            self.write(name, text)
        self.clock += 60
        self.git("add", "-A")
        self.git("commit", "-qm", "c", "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def changes(self, key="research/0007", workspace=None):
        root = workspace or self.workspace
        return load_review_changes(root, load_workspace(root), "demo").get(key)


CASES = [
    (
        "decision/0003",
        "decisions/0003-timeline.md",
        lambda text, on: DECISION.format(
            chosen=text,
            status="approved" if on else "proposed",
            review="decided_by: human\ndecided_on: 2026-12-18\n" if on else "",
        ),
    ),
    (
        "feature/demo/0031",
        "features/demo/0031-timeline.md",
        lambda text, on: FEATURE.format(
            outcome=text, review="accepted_by: Ada\naccepted_on: 2026-12-18\n" if on else ""
        ),
    ),
    (
        "task/demo/0041",
        "tasks/demo/0041-draw.md",
        lambda text, on: TASK.format(
            body=text,
            status="done" if on else "ready",
            review="accepted_by: Ada\naccepted_on: 2026-12-18\n" if on else "",
        ),
    ),
]


HOSTILE = "<script>alert(1)</script><img src=x onerror=alert(1)>&lt;"
