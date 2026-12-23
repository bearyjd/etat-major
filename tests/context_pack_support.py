"""Records and helpers for the task context pack tests."""

import re

from etat_major.cli import main
from snapshot_support import feature, milestone, record, task

REF = "task:demo/0002"
# Every line État-major writes itself. Anything else in a pack must start with "> ".
OWN_LINE = re.compile(
    r"|# Task context pack|## [A-Z][a-z ]+|(?:From|Withheld from) `[^`\n]+`, .+[:.]"
    r"|[A-ZÉ][^\n]*[.:]|`[^`\n]+`[^\n]*\."
)


def decision(root, id_, **fields):
    values = {"question": f"Question {id_}?", "status": "proposed"} | fields
    return record(root, f"decisions/{id_}-x.md", id=id_, **values)


def research(root, id_, **fields):
    source = {"url": "https://example.org/thread/1", "date": "2026-09-14", "kind": "reddit"}
    values = {"title": f"Research {id_}", "status": "unreviewed", "provenance": "ai-generated"}
    return record(root, f"research/{id_}-x.md", id=id_, **(values | {"sources": [source]} | fields))


def _full_tasks(root):
    milestone(
        root,
        "m1",
        outcome="People see delays",
        target_date="2027-03-01",
        checkpoints=[{"id": "c1", "title": "Graph merged", "proof": "pr"}],
    )
    task(root, "0001", title="Record delays")
    task(
        root,
        "0002",
        title="Show delays",
        body="Start with the detail screen.\n\n## Notes\nKeep it small.\n",
        milestone="m1",
        checkpoint="c1",
        depends_on=["0001"],
        targets=["fp:f:app/src/Latency.kt"],
        acceptance=["Updates every second"],
        evidence=[{"kind": "pr", "ref": "pull 9"}],
    )


def _full_feature(root):
    feature(
        root,
        "0031",
        title="Delay graph",
        problem="Delays are hidden",
        outcome="A graph per host",
        tasks=["task:demo/0002"],
        decisions=["decision:0012", "decision:0014"],
        research=["research:0007#f2"],
        research_questions=["How long is a useful window?"],
        acceptance=[{"id": "a1", "text": "Graph has a test"}],
        architecture=[{"ref": "fp:n:ui.detail", "relation": "modifies"}],
    )


def _full_decisions(root):
    decision(
        root,
        "0012",
        question="Add a graph?",
        status="approved",
        decided_by="human",
        decided_on="2026-11-21",
        chosen="Add the graph",
        rationale="Repeated complaints",
        alternatives=[{"option": "Export only", "why_not": "Hides the trend"}],
        evidence=["research:0007#f1"],
        features=["feature:demo/0031"],
    )
    decision(root, "0014", question="Which colors?")


def _full_research(root):
    research(
        root,
        "0007",
        findings=[
            {
                "id": "f1",
                "text": "Scans feel slow",
                "source": "https://example.org/thread/1",
                "evidence": "firsthand",
            },
            {"id": "f2", "text": "Old look", "evidence": "unverified"},
        ],
        unresolved=["Which subnets are slow?"],
    )


def full_workspace(root):
    """One task with everything a pack can hold."""
    _full_tasks(root)
    _full_feature(root)
    _full_decisions(root)
    _full_research(root)
    return root


def arguments(root, ref=REF, *extra):
    return ["task", "context", ref, "--workspace", str(root), *map(str, extra)]


def pack(capsys, root, *extra, ref=REF):
    assert main(arguments(root, ref, *extra)) == 0
    return capsys.readouterr().out


def quoted(text):
    """Return each État-major line that introduces record text, with that text."""
    found, label = {}, None
    for line in text.splitlines():
        if line.startswith(">"):
            found[label] = [*found.get(label, []), line[2:]]
        elif line:
            label = line
    return {key: "\n".join(lines) for key, lines in found.items()}


def assert_only_own_lines(text):
    for line in text.splitlines():
        assert line.startswith("> ") or line == ">" or OWN_LINE.fullmatch(line), line
