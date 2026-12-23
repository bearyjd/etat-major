"""Write intent records and commit them, for the shareable roadmap snapshot tests."""

import json
import os
import re
import subprocess
from html import unescape

from etat_major.cli import main


def git(root, *args, date=None):
    env = os.environ | ({"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {})
    command = ("git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args)
    done = subprocess.run(command, cwd=root, check=True, capture_output=True, env=env)  # noqa: S603
    return done.stdout.decode().strip()


def commit(root, date="2026-12-01T12:00:00+00:00"):
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", "records", date=date)
    return git(root, "rev-parse", "HEAD")


def init(root):
    git(root, "init", "-q", "-b", "main", "--template=")
    return commit(root)


def record(root, path, body="", **fields):
    """Write one Markdown record. JSON is valid YAML, so any text survives as written."""
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{key}: {json.dumps(value)}" for key, value in fields.items()]
    target.write_text("\n".join(["---", *lines, "---", body]), encoding="utf-8")
    return target


def milestone(root, id_, project="demo", body="", **fields):
    values = {"title": f"Title {id_}", "horizon": "now", "outcome": f"Outcome {id_}"} | fields
    return record(root, f"milestones/{project}/{id_}-x.md", body, id=id_, **values)


def task(root, id_, project="demo", body="", **fields):
    values = {"title": f"Task {id_}", "initiative": "i", "owner": "o", "status": "ready"}
    values |= fields
    return record(root, f"tasks/{project}/{id_}-x.md", body, id=id_, project=project, **values)


def feature(root, id_, project="demo", body="", **fields):
    values = {"title": f"Feature {id_}", "problem": "p", "outcome": "o", "status": "proposed"}
    values |= fields
    return record(root, f"features/{project}/{id_}-x.md", body, id=id_, project=project, **values)


def arguments(root, *picks, project="demo"):
    chosen = [part for pick in picks for part in ("--milestone", pick)]
    return ["export", "snapshot", "--workspace", str(root), "--project", project, *chosen]


def export(capsys, root, *picks, extra=(), project="demo"):
    assert main([*arguments(root, *picks, project=project), *map(str, extra)]) == 0
    return capsys.readouterr().out


def visible(html):
    body = html.split("<body>", 1)[1]
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", body)).split())
