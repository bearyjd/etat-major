"""The snapshot opened from disk in a real browser: narrow, and loading nothing."""

import pytest

from browser_support import Tab, launched
from snapshot_support import export, feature, milestone, task


@pytest.mark.parametrize("width", [360, 1280])
def test_no_sideways_scroll_and_no_request(tmp_path, capsys, width):
    root, long = tmp_path / "workspace", "W" * 300
    steps = [{"id": "c1", "title": long, "proof": "acceptance"}]
    milestone(root, "m1", title=long, outcome=long, target_date="2027-03-01", checkpoints=steps)
    task(root, "0" * 120, title=long, milestone="m1", checkpoint="c1")
    feature(root, "0001", title=long, milestones=["milestone:demo/m1"])
    page = tmp_path / "share.html"
    page.write_text(export(capsys, root, "m1"), encoding="utf-8")
    with launched(tmp_path / "profile") as browser:
        tab = Tab(browser, width)
        tab.open(page.as_uri())
        tab.wait("document.readyState === 'complete' && !!document.querySelector('main')")
        assert tab.run("innerWidth") == width
        assert tab.run("document.documentElement.scrollWidth") <= width
        assert tab.run(
            "[...document.querySelectorAll('body *')].every("
            "e => e.getBoundingClientRect().right <= innerWidth)"
        )
        assert tab.requests() == [page.as_uri()]
        assert tab.problems() == []
