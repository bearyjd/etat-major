"""Recorded inputs and helpers shared by the code-reference trace tests."""

import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"
REAL_GRAPH = FIXTURES / "floorplan/graph-real.json"
REAL_TRAIL = FIXTURES / "trail/wiring-kotlin.json"
HISTORY = "feature/history/src/main/kotlin/com/ventouxlabs/netlens/feature/history"
HISTORY_FILE = f"{HISTORY}/HistoryViewModel.kt"
HISTORY_SYMBOL = f"trail:{HISTORY_FILE}#HistoryViewModel.mapToItems"
HISTORY_COMPONENT = "component:netlens/history.model"
FILE_REF = "fp:f:app/src/net/Latency.kt"
MODEL = f"""version: 1
project: netlens
components:
  - {{id: history, label: History, kind: group, paths: [feature/history]}}
  - {{id: history.model, label: Model, parent: history, kind: module, paths: [{HISTORY}]}}
  - {{id: net, label: Net, kind: module, paths: [app/src/net]}}
"""


def add_feature(workspace, ident, refs, *, project="netlens", extra=""):
    links = "".join(f"  - ref: {json.dumps(ref)}\n    relation: modifies\n" for ref in refs)
    directory = workspace / "features" / project
    directory.mkdir(exist_ok=True)
    (directory / f"{ident}-x.md").write_text(
        f"---\nid: {ident}\nproject: {project}\ntitle: Feature {ident}\nstatus: idea\n"
        f"{extra}architecture:\n{links}---\n",
        encoding="utf-8",
    )


def matches(value):
    return {
        row["ref"]: [(m["match"], m["via"], m["ref"], m["state"]) for m in row["matches"]]
        for row in value["data"]["features"]
    }
