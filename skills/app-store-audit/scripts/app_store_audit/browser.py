"""Drive a local Chromium browser (Chrome, Edge, Brave, Chromium) without any package.

Chrome speaks the DevTools protocol over two pipes when started with --remote-debugging-pipe: it reads JSON
commands on file descriptor 3 and writes JSON messages on descriptor 4, each one ending with a NUL byte.
The Wrapped pages use it to save their PNG frames and MP4 videos; nothing leaves the machine.
"""

import json
import os
import select
import shutil
import subprocess
import tempfile
import time
from typing import List, Optional

BROWSERS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser",
]


def find_browser() -> Optional[str]:
    for candidate in BROWSERS:
        if os.path.isabs(candidate) and os.access(candidate, os.X_OK):
            return candidate
        if not os.path.isabs(candidate) and shutil.which(candidate):
            return shutil.which(candidate)
    return None


class BrowserError(RuntimeError):
    pass


def frames(data: bytes) -> List[dict]:
    """Split what the browser wrote into its JSON messages (each ends with a NUL byte)."""
    return [json.loads(part) for part in data.split(b"\0") if part.strip()]


class Browser:
    """One headless browser, one page at a time."""

    def __init__(self, path: str, timeout: float = 120.0):
        try:
            import fcntl                          # macOS and Linux: the pipes go to fd 3 and 4 in the child
        except ImportError:
            raise BrowserError("driving the browser needs macOS or Linux")
        self.timeout = timeout
        self.profile = tempfile.mkdtemp(prefix="wrapped-chrome-")
        child_in, self._out = os.pipe()       # we write commands, the browser reads them on fd 3
        self._in, child_out = os.pipe()       # the browser writes on fd 4, we read
        high_in = fcntl.fcntl(child_in, fcntl.F_DUPFD, 10)
        high_out = fcntl.fcntl(child_out, fcntl.F_DUPFD, 10)

        def pipes_to_3_and_4():               # runs in the child, before exec
            os.dup2(high_in, 3)
            os.dup2(high_out, 4)

        try:
            self.proc = subprocess.Popen(
                [path, "--headless=new", "--remote-debugging-pipe", "--no-first-run", "--no-default-browser-check",
                 "--hide-scrollbars", "--mute-audio", "--disable-extensions", "--allow-file-access-from-files",
                 f"--user-data-dir={self.profile}", "about:blank"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                preexec_fn=pipes_to_3_and_4, close_fds=False)
        except OSError as exc:
            shutil.rmtree(self.profile, ignore_errors=True)
            raise BrowserError(str(exc))
        finally:
            for fd in (child_in, child_out, high_in, high_out):
                os.close(fd)
        self._buf = bytearray()
        self._seen = 0
        self._id = 0
        self.session: Optional[str] = None

    # -- protocol
    def _send(self, message: dict) -> None:
        data = json.dumps(message).encode() + b"\0"
        while data:
            data = data[os.write(self._out, data):]

    def _next(self, deadline: float) -> dict:
        while True:
            end = self._buf.find(b"\0", self._seen)
            if end >= 0:
                raw = bytes(self._buf[:end])
                del self._buf[:end + 1]
                self._seen = 0
                return json.loads(raw)
            self._seen = len(self._buf)
            left = deadline - time.monotonic()
            if left <= 0:
                raise BrowserError("the browser did not answer in time")
            ready, _, _ = select.select([self._in], [], [], left)
            if not ready:
                continue
            chunk = os.read(self._in, 1 << 20)
            if not chunk:
                raise BrowserError("the browser closed")
            self._buf.extend(chunk)

    def call(self, method: str, params: Optional[dict] = None, timeout: Optional[float] = None,
             session: bool = True) -> dict:
        self._id += 1
        message = {"id": self._id, "method": method, "params": params or {}}
        if session and self.session:
            message["sessionId"] = self.session
        self._send(message)
        deadline = time.monotonic() + (timeout or self.timeout)
        while True:
            reply = self._next(deadline)
            if reply.get("id") != self._id:
                continue                        # an event, or an answer for another session
            if "error" in reply:
                raise BrowserError(reply["error"].get("message", "browser error"))
            return reply.get("result", {})

    # -- pages
    def open(self, url: str) -> None:
        if self.session is None:
            target = self.call("Target.createTarget", {"url": "about:blank"}, session=False)["targetId"]
            self.session = self.call("Target.attachToTarget", {"targetId": target, "flatten": True},
                                     session=False)["sessionId"]
        self.call("Page.navigate", {"url": url})

    def evaluate(self, expression: str, timeout: Optional[float] = None):
        result = self.call("Runtime.evaluate", {"expression": expression, "awaitPromise": True,
                                                "returnByValue": True}, timeout)
        if result.get("exceptionDetails"):
            details = result["exceptionDetails"]
            text = (details.get("exception") or {}).get("description") or details.get("text") or "script error"
            raise BrowserError(text.splitlines()[0])
        return result.get("result", {}).get("value")

    def wait_for(self, expression: str, timeout: float = 30.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if self.evaluate(expression, timeout=5):
                    return
            except BrowserError:
                pass                            # the page is still loading
            time.sleep(0.05)
        raise BrowserError("the page did not load")

    def close(self) -> None:
        try:
            self.call("Browser.close", session=False, timeout=5)
        except (BrowserError, OSError, ValueError):
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        for fd in (self._out, self._in):
            try:
                os.close(fd)
            except OSError:
                pass
        shutil.rmtree(self.profile, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
