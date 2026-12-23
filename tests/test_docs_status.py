"""Status sentences in the docs must not contradict what has been released."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "stale"),
    [
        ("CLAUDE.md", "not yet built"),
        ("CLAUDE.md", "once built"),
        ("CLAUDE.md", "Once implemented"),
        ("docs/BRIEF-HANDOFF.md", "Nothing in this document is built"),
        ("docs/DELIVERY-ROADMAP.md", "Not built. Needs a plugin SDK typecheck"),
        ("docs/DELIVERY-ROADMAP.md", "not yet released"),
        ("docs/DELIVERY-ROADMAP.md", "the plugin does not send it yet"),
        ("docs/DELIVERY-ROADMAP.md", "Then a tests-first change"),
        ("docs/NEXT.md", "Checkpoint proofs (unreleased)"),
        ("docs/NEXT.md", "is the current plugin release (it adds the copyable"),
        ("docs/RESEARCH-EXPANSION.md", "Nothing here is implemented"),
        ("docs/RESEARCH-EXPANSION.md", "UX review section of the briefs"),
        ("docs/ROADMAP-PRACTICES.md", "Nothing here is decided or built"),
        ("docs/ROADMAP-PRACTICES.md", "release and deployment remain"),
        ("docs/FEATURE-ROADMAP.md", "is why traceability"),
        ("docs/FEATURE-ROADMAP.md", "is how traceability fails"),
        ("docs/FEATURE-ROADMAP.md", "StrictDoc and Sphinx-Test-Reports connect"),
    ],
)
def test_stale_status_is_gone(name, stale):
    assert stale not in read(name)


@pytest.mark.parametrize(
    ("name", "fact"),
    [
        ("CLAUDE.md", "sent since plugin v0.11.9"),
        ("docs/BRIEF-HANDOFF.md", "The send (option C) shipped in"),
        ("docs/DELIVERY-ROADMAP.md", "v0.11.13"),
        ("docs/VISUALIZATION-ROADMAP.md", "v0.11.9"),
        ("docs/VISUALIZATION-ROADMAP.md", "with a bundled, pinned Mermaid in strict mode"),
        ("AGENTS.md", "on 2026-12-22 one bundled browser library: Mermaid (MIT)"),
        ("docs/NEXT.md", "v0.11.13"),
        ("docs/NEXT.md", "unreleased decision-draft"),
        ("docs/RESEARCH-EXPANSION.md", "UX review section of the project brief"),
        ("docs/RESEARCH-EXPANSION.md", "the feature brief gained the checklist in v0.6.2"),
    ],
)
def test_current_status_is_stated(name, fact):
    assert fact in read(name)


@pytest.mark.parametrize(
    ("name", "row", "open_step"),
    [
        (
            "docs/DELIVERY-ROADMAP.md",
            "| Later | Publish État-major to PyPI",
            "an independent review of the publish workflow",
        ),
        (
            "docs/VISUALIZATION-ROADMAP.md",
            "**Status** — Read-only Planning and Fleet",
            "the brief on the phone's authenticated client",
        ),
    ],
)
def test_unrecorded_step_stays_open(name, row, open_step):
    line = next(text for text in read(name).splitlines() if text.startswith(row))
    open_list = line.lower().partition("still open")[2]
    assert open_step in open_list


def test_handoff_stays_under_sixty_lines():
    assert len(read("docs/NEXT.md").splitlines()) < 60
