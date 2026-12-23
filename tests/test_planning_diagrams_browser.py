"""Real browser checks of the diagrams on the served Planning page, under its real policy."""

import pytest

from browser_support import Tab, launched, serving
from etat_major import planning_diagrams
from etat_major.planning_view import PlanningInputs, load_planning_view
from etat_major.web import create_app
from test_planning_diagram_limits import GROWING, sized
from test_planning_diagrams import diagram_workspace as diagram_workspace
from test_planning_diagrams import write_diagram, write_vision

SETTLED = """(() => {
  const all = [...document.querySelectorAll('figure[data-diagram]')];
  const states = all.map((one) => one.dataset.state);
  return states.length > 0 && states.every(Boolean) && states;
})()"""
# The drawing lives in a shadow root, which an isolated world can read because it is open.
DRAWN = """[...document.querySelectorAll('.drawing')].map((one) => {
  const svg = one.firstElementChild?.shadowRoot?.querySelector('svg');
  const box = svg?.getBoundingClientRect();
  return svg ? { text: svg.textContent, width: box.width, height: box.height } : null;
})"""
# Every way a drawing could run code, load a file or lead away.
ACTIVE = """[...document.querySelectorAll('.drawing > *')].flatMap((host) =>
  [...host.shadowRoot.querySelectorAll('*')].flatMap((node) => [
    ...(['script', 'a', 'image', 'img', 'iframe', 'object', 'embed', 'foreignObject', 'animate',
      'set'].includes(node.localName) ? [node.localName] : []),
    ...[...node.attributes].filter((one) => one.name.startsWith('on') ||
      (one.localName === 'href' && !one.value.startsWith('#'))).map((one) => one.name),
  ]))"""

HOSTILE = {
    "script-tag.mmd": 'flowchart LR\n  a["<script>window.pwned=1;alert(1)</script>"] --> b\n',
    "handlers.mmd": (
        'flowchart LR\n  a["<img src=x onerror=alert(1)>"] --> b["<svg onload=alert(1)>"]\n'
    ),
    "click-call.mmd": 'flowchart LR\n  a --> b\n  click a call alert("x")\n  click b alert "tip"\n',
    "click-link.mmd": (
        'flowchart LR\n  a --> b\n  click a "javascript:alert(1)"\n'
        '  click b href "ftp:evil.invalid" _blank\n'
    ),
    "init-loose.mmd": (
        '%%{init: {"securityLevel": "loose", "secure": [], "htmlLabels": true, '
        '"imageLabels": true, "startOnLoad": true, '
        '"themeCSS": "* { background: url(//evil.invalid/a.png) }", '
        '"flowchart": {"htmlLabels": true}}}%%\n'
        "flowchart LR\n  a[\"<img src='//evil.invalid/b.png'>\"] --> b\n"
        '  click a call alert("x")\n'
    ),
    "front-matter.mmd": (
        "---\nconfig:\n  securityLevel: loose\n  secure: []\n  htmlLabels: true\n---\n"
        "flowchart LR\n  a[\"<iframe src='//evil.invalid'></iframe>\"] --> b\n"
    ),
    "styles.mmd": (
        "flowchart LR\n  a:::x --> b\n"
        "  classDef x fill:#fff,background:url(//evil.invalid/c.png),position:fixed\n"
        "  style b fill:url(//evil.invalid/d.svg#x)\n"
    ),
    "image-remote.mmd": 'flowchart LR\n  a@{ img: "https://evil.invalid/f.png" } --> b\n',
    "image-shape.mmd": 'flowchart LR\n  a@{ img: "//evil.invalid/e.png", label: "x" } --> b\n',
}


@pytest.fixture(scope="module")
def browser(tmp_path_factory):
    with launched(tmp_path_factory.mktemp("browser")) as running:
        yield running


def app_for(root):
    return create_app(load_planning_view(PlanningInputs(root, "netlens")))


def framed(root, sandbox):
    from fastapi import FastAPI
    from fastapi.responses import HTMLResponse

    parent = FastAPI()
    parent.mount("/webview/recorded", app_for(root))
    frame = f'<iframe {sandbox} width="340" height="700" src="/webview/recorded/"></iframe>'
    parent.get("/")(lambda: HTMLResponse(f"<!doctype html>{frame}"))
    return parent


@pytest.mark.parametrize("width", [360, 1280])
def test_demo_diagram_renders_under_the_real_policy(browser, diagram_workspace, width):
    with serving(app_for(diagram_workspace)) as origin:
        tab = Tab(browser, width)
        tab.open(origin + "/")
        assert tab.wait(SETTLED) == ["drawn"]
        [drawing] = tab.run(DRAWN)
        assert "Latency store" in drawing["text"]
        assert drawing["width"] > 100 and drawing["height"] > 10
        assert tab.run("document.documentElement.scrollWidth <= innerWidth")
        assert tab.run("document.querySelector('figure details').open") is False
        assert all(url.startswith((origin, "about:")) for url in tab.requests())
        assert tab.problems() == []


def test_demo_diagram_renders_in_an_opaque_origin_frame(browser, diagram_workspace):
    with serving(framed(diagram_workspace, 'sandbox="allow-scripts"')) as origin:
        tab = Tab(browser, 360)
        tab.open(origin + "/")
        assert tab.wait(SETTLED, frame=True) == ["drawn"]
        assert tab.run("self.origin", frame=True) == "null"
        assert "Scan a host" in tab.run(DRAWN, frame=True)[0]["text"]
        assert tab.run("document.documentElement.scrollWidth <= innerWidth", frame=True)


def test_source_stays_readable_in_a_frame_without_scripts(browser, diagram_workspace):
    with serving(framed(diagram_workspace, "sandbox")) as origin:
        tab = Tab(browser, 360)
        tab.open(origin + "/")
        shown = "document.querySelector('figure pre')?.getBoundingClientRect().height"
        assert tab.wait(shown, frame=True) > 20
        assert tab.run(SETTLED, frame=True) is False or not any(tab.run(SETTLED, frame=True))
        assert "Scan a host" in tab.run("document.querySelector('figure').innerText", frame=True)
        assert tab.run("document.documentElement.scrollWidth <= innerWidth", frame=True)


@pytest.mark.parametrize("redacted", [True, False])
def test_hostile_diagrams_run_nothing_and_load_nothing(
    browser, diagram_workspace, monkeypatch, redacted
):
    if not redacted:  # redaction hides most URLs, so also check without its help
        monkeypatch.setattr(planning_diagrams, "_public_source", lambda text: (text, False))
    for name, text in HOSTILE.items():
        write_diagram(diagram_workspace, name, text)
    write_vision(diagram_workspace, *HOSTILE)
    with serving(app_for(diagram_workspace)) as origin:
        tab = Tab(browser, 1280)
        tab.open(origin + "/")
        states = dict(zip(HOSTILE, tab.wait(SETTLED), strict=True))
        # Most of them draw, so this checks real output and not only refused input.
        assert list(states.values()).count("drawn") >= 6, states
        assert tab.run(ACTIVE) == []
        assert tab.run_as_page("typeof window.pwned") == "undefined"
        tab.run(
            "document.querySelectorAll('.drawing > *').forEach((host) => "
            "host.shadowRoot.querySelectorAll('*').forEach((node) => "
            "node.dispatchEvent(new MouseEvent('click', {bubbles: true}))))"
        )
        assert tab.run("location.href") == origin + "/"
        assert tab.dialogs() == []
        allowed = (origin + "/", "about:")
        assert [url for url in tab.requests() if not url.startswith(allowed)] == []


@pytest.mark.parametrize("name", ["init-loose.mmd", "front-matter.mmd"])
def test_directives_cannot_weaken_strict_mode(browser, diagram_workspace, name):
    write_diagram(diagram_workspace, name, HOSTILE[name])
    write_vision(diagram_workspace, name)
    with serving(app_for(diagram_workspace)) as origin:
        tab = Tab(browser, 1280)
        tab.open(origin + "/")
        tab.wait(SETTLED)
        refused = tab.run_as_page(
            "mermaid.render('probe', document.querySelector('figure pre').textContent)"
            ".then((out) => out.warnings.filter((one) => one.code === 'CONFIG_SECURE_KEY')"
            ".map((one) => one.path))"
        )
        assert {"securityLevel", "secure"} <= set(refused)


def test_a_diagram_that_cannot_be_drawn_is_named_and_keeps_its_source(browser, diagram_workspace):
    write_diagram(diagram_workspace, "broken.mmd", "flowchart LR\n  a --> --> [\n")
    write_vision(diagram_workspace, "broken.mmd", "latency-flow.mmd")
    with serving(app_for(diagram_workspace)) as origin:
        tab = Tab(browser, 360)
        tab.open(origin + "/")
        assert tab.wait(SETTLED) == ["failed", "drawn"]
        message = tab.run("document.querySelector('figure [role=status]').innerText")
        assert "diagrams/broken.mmd" in message and "could not be drawn" in message
        assert "line 2" in message
        assert tab.run("document.querySelector('figure details').open") is True


def test_a_diagram_at_the_text_limit_draws(browser, diagram_workspace):
    text = sized(planning_diagrams.MAX_CHARACTERS, GROWING["tabs"])
    write_diagram(diagram_workspace, "at.mmd", text)
    write_vision(diagram_workspace, "at.mmd")
    with serving(app_for(diagram_workspace)) as origin:
        tab = Tab(browser, 1280)
        tab.open(origin + "/")
        assert tab.wait(SETTLED) == ["drawn"]
        shown = "document.querySelector('figure pre').textContent.length"
        assert tab.run(shown) == planning_diagrams.MAX_CHARACTERS


def test_a_diagram_cannot_restyle_or_cover_the_page(browser, diagram_workspace):
    css = "position:fixed;top:0;left:0;width:9999px;height:9999px"
    write_diagram(
        diagram_workspace,
        "cover.mmd",
        f"flowchart LR\n  a --> b\n  classDef default {css.replace(';', ',')}\n  style a {css}\n",
    )
    write_vision(diagram_workspace, "cover.mmd")
    with serving(app_for(diagram_workspace)) as origin:
        tab = Tab(browser, 360)
        tab.open(origin + "/")
        tab.wait(SETTLED)
        assert tab.run("document.documentElement.scrollWidth <= innerWidth")
        assert tab.run("getComputedStyle(document.querySelector('.drawing')).contain") == "paint"
        assert tab.run("document.elementFromPoint(20, 40).closest('header') !== null")
