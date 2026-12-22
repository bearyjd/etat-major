"""Drive an installed Chromium over its DevTools pipe, with no browser library."""

import json
import os
import select
import shutil
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager

import pytest

BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
WAIT = 90
# Chromium reads commands on descriptor 3 and answers on 4. Copy high first: either may be taken.
_EXEC = """
import fcntl, os, sys
ends = [fcntl.fcntl(int(fd), fcntl.F_DUPFD, 10) for fd in sys.argv[1:3]]
os.dup2(ends[0], 3)
os.dup2(ends[1], 4)
os.execv(sys.argv[3], sys.argv[3:])
"""


def browser_path():
    """Find a browser, or skip. CI must have one, so the check cannot vanish there."""
    chosen = os.environ.get("ETAT_MAJOR_TEST_BROWSER")
    found = chosen or next(filter(None, map(shutil.which, BROWSERS)), None)
    if found is None:
        if os.environ.get("GITHUB_ACTIONS"):
            pytest.fail("CI needs an installed Chrome or Chromium for the diagram checks")
        pytest.skip("no Chrome or Chromium found; set ETAT_MAJOR_TEST_BROWSER to its path")
    return found


@contextmanager
def serving(app):
    """Serve an app on a free loopback port and yield its origin."""
    import uvicorn

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = threading.Thread(target=server.run, args=([listener],), daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(30)


class Browser:
    def __init__(self, process, send_fd, receive_fd):
        self.process, self.send_fd, self.receive_fd = process, send_fd, receive_fd
        self.buffer = b""
        self.next_id = 0
        self.events = []

    def _message(self, deadline):
        while b"\0" not in self.buffer:
            ready, _, _ = select.select([self.receive_fd], [], [], max(0, deadline - time.time()))
            chunk = os.read(self.receive_fd, 65536) if ready else b""
            if not chunk:
                raise AssertionError("the browser stopped answering")
            self.buffer += chunk
        raw, _, self.buffer = self.buffer.partition(b"\0")
        return json.loads(raw)

    def call(self, method, session=None, **params):
        self.next_id += 1
        request = {"id": self.next_id, "method": method, "params": params}
        if session:
            request["sessionId"] = session
        os.write(self.send_fd, json.dumps(request).encode() + b"\0")
        deadline = time.time() + WAIT
        while True:
            message = self._message(deadline)
            if message.get("id") == self.next_id:
                assert "error" not in message, (method, message["error"])
                return message["result"]
            self.events.append(message)


class Tab:
    """One page. ``run`` evaluates in the page, or in its first child frame."""

    def __init__(self, browser, width):
        self.browser = browser
        browser.events.clear()
        target = browser.call("Target.createTarget", url="about:blank")["targetId"]
        attached = browser.call("Target.attachToTarget", targetId=target, flatten=True)
        self.session = attached["sessionId"]
        for domain in ("Page", "Network", "Log", "Runtime"):
            self.call(f"{domain}.enable")
        size = {"width": width, "height": 800, "deviceScaleFactor": 1, "mobile": False}
        self.call("Emulation.setDeviceMetricsOverride", **size)

    def call(self, method, **params):
        return self.browser.call(method, self.session, **params)

    def open(self, url):
        self.call("Page.navigate", url=url)

    def run(self, expression, *, frame=False):
        tree = self.call("Page.getFrameTree")["frameTree"]
        target = tree["childFrames"][0]["frame"] if frame else tree["frame"]
        # An isolated world shares the DOM and works even where page scripts are off.
        world = self.call("Page.createIsolatedWorld", frameId=target["id"])
        result = self.call(
            "Runtime.evaluate",
            contextId=world["executionContextId"],
            expression=expression,
            returnByValue=True,
            awaitPromise=True,
        )
        assert "exceptionDetails" not in result, result["exceptionDetails"]
        return result["result"].get("value")

    def run_as_page(self, expression):
        result = self.call(
            "Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True
        )
        assert "exceptionDetails" not in result, result["exceptionDetails"]
        return result["result"].get("value")

    def wait(self, expression, *, frame=False):
        deadline = time.time() + WAIT
        while time.time() < deadline:
            try:
                if value := self.run(expression, frame=frame):
                    return value
            except (AssertionError, KeyError, IndexError):
                pass  # the document or its frame is still being replaced
            time.sleep(0.1)
        raise AssertionError(f"timed out waiting for {expression}: {self.problems()}")

    def _events(self, method):
        return [e["params"] for e in self.browser.events if e.get("method") == method]

    def requests(self):
        return [event["request"]["url"] for event in self._events("Network.requestWillBeSent")]

    def dialogs(self):
        return self._events("Page.javascriptDialogOpening")

    def problems(self):
        entries = [event["entry"]["text"] for event in self._events("Log.entryAdded")]
        return entries + [str(event) for event in self._events("Runtime.exceptionThrown")]


@contextmanager
def launched(profile):
    """Start a headless browser that can reach loopback only."""
    to_browser, send_fd = os.pipe()
    receive_fd, from_browser = os.pipe()
    flags = [
        "--headless",
        "--no-sandbox",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--no-first-run",
        "--disable-background-networking",
        # Keep a sandboxed frame in the page's process so one session sees it. Its origin
        # stays opaque.
        "--disable-features=IsolateSandboxedIframes",
        "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
        "--remote-debugging-pipe",
        f"--user-data-dir={profile}",
        "about:blank",
    ]
    process = subprocess.Popen(  # noqa: S603
        [sys.executable, "-c", _EXEC, str(to_browser), str(from_browser), browser_path(), *flags],
        pass_fds=(to_browser, from_browser),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    os.close(to_browser)
    os.close(from_browser)
    try:
        yield Browser(process, send_fd, receive_fd)
    finally:
        process.kill()
        process.wait(30)
        os.close(send_fd)
        os.close(receive_fd)
