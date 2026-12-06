"""Shared paths and helpers for the bluedoc tests (stdlib only)."""
from __future__ import annotations

import atexit
import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

sys.dont_write_bytecode = True   # importing the scripts must not write __pycache__ into the skill folder

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "bluedoc"
SCRIPTS = SKILL / "scripts"
EXAMPLES = SKILL / "examples"
TEMPLATE = SKILL / "assets" / "template.html"
GH_STANDIN = REPO / "tests" / "fixtures" / "gh_standin.py"
EXPORTS = REPO / "docs" / "examples"
EXAMPLE_STEMS = ("acme-orders", "acme-review-findings", "acme-saved-carts-plan", "acme-status", "acme-site")

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

# what a run leaves in the temp folder: each TempHome and Chrome profile (scratch) goes as its test or class ends; the
# rest, and each Chrome still running (on_exit), go when the run exits, a run stopped by SIGTERM (a timeout) too
_SCRATCH: set[Path] = set()
_ON_EXIT: list = []


def scratch(prefix: str) -> Path:
    """A new temp dir the run removes (unscratch, else when it exits)."""
    d = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    _SCRATCH.add(d)
    return d


def unscratch(d: Path) -> None:
    """Remove d, again a few times while a process that just ended still lets go of its files."""
    for _ in range(10):
        shutil.rmtree(d, ignore_errors=True)
        if not d.exists():
            break
        time.sleep(0.2)
    _SCRATCH.discard(d)


def on_exit(fn) -> None:
    _ON_EXIT.append(fn)


def off_exit(fn) -> None:
    if fn in _ON_EXIT:
        _ON_EXIT.remove(fn)


def _sweep() -> None:
    for fn in reversed(_ON_EXIT[:]):
        try:
            fn()
        except Exception:   # noqa: BLE001 — the sweep goes on
            pass
    for d in list(_SCRATCH):
        unscratch(d)


def _stopped(signum, _frame) -> None:
    _sweep()
    os._exit(128 + signum)


atexit.register(_sweep)
if signal.getsignal(signal.SIGTERM) is signal.SIG_DFL:   # a stopped run (timeout's SIGTERM) runs no atexit: sweep, then go
    signal.signal(signal.SIGTERM, _stopped)


class TempHome:
    """A temp dir with a copy of the examples and its own BLUEDOC_HOME, for one test."""

    def __init__(self) -> None:
        self.dir = scratch("bluedoc-test-")
        self.home = self.dir / "home"
        self.home.mkdir()
        # Share talks to the stand-in gh (fixtures/gh_standin.py: acme-dev signed in with the gist scope, its gists in
        # <dir>/gh), never the user's own; other gh calls (a review's `gh pr diff`) still find gh on PATH
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("STANDIN_GH_")}
        self.env.update({"BLUEDOC_HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1", "BLUEDOC_GH": str(GH_STANDIN),
                         "STANDIN_GH_DIR": str(self.dir / "gh")})
        self.env.pop("BLUEDOC_PORT", None)

    def copy_examples(self, dest: str = "docs") -> Path:
        out = self.dir / dest
        shutil.copytree(EXAMPLES, out, ignore=shutil.ignore_patterns("*.icons"))   # a reader's exported icon sets aren't examples
        return out

    def run(self, script: str, *args: str, timeout: float = 30) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], env=self.env, cwd=self.dir,
                              capture_output=True, text=True, timeout=timeout)

    def cleanup(self) -> None:
        unscratch(self.dir)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def end_group(proc: subprocess.Popen, wait: float = 5) -> None:
    """End proc, started with start_new_session, and every process it started: SIGTERM to its group, then SIGKILL to
    what is left (a helper, a child that ignored it)."""
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=wait)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    proc.wait()


class Server:
    """`serve.py run` on a free port with tmp's BLUEDOC_HOME; start() again after stop() is a restart. scripts: another
    install's scripts folder (an earlier version), this repo's by default; port: keep another server's port."""

    def __init__(self, tmp: TempHome, scripts: Path | None = None, port: int | None = None) -> None:
        self.tmp, self.port, self.scripts = tmp, port or free_port(), scripts or SCRIPTS
        self.host = f"127.0.0.1:{self.port}"
        self.proc: subprocess.Popen | None = None

    def start(self) -> None:
        self.log = open(self.tmp.dir / "server.log", "a")
        # its own process group: stop() ends what it started too (a gh stand-in still writing into tmp)
        self.proc = subprocess.Popen([sys.executable, str(self.scripts / "serve.py"), "run", "--port", str(self.port)],
                                     env=self.tmp.env, cwd=self.tmp.dir, stdout=self.log, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL, start_new_session=True)
        on_exit(self.stop)
        deadline = time.monotonic() + 10
        while True:
            try:
                if self.req("GET", "/__bluedoc/ping", headers={"X-Bluedoc": "1"})[0] == 200:
                    return
            except OSError:
                pass
            if self.proc.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError(f"server did not start: {(self.tmp.dir / 'server.log').read_text()}")
            time.sleep(0.05)

    def stop(self) -> None:
        off_exit(self.stop)
        if self.proc is None:
            return
        end_group(self.proc)
        self.proc = None
        self.log.close()

    def req(self, method: str, path: str, body: bytes | None = None, headers: dict | None = None) -> tuple[int, bytes]:
        """One request, path sent as is (no normalisation); Host defaults to the server's own. A request that sends
        X-Bluedoc also sends the server's key (BLUEDOC_HOME/key), as the page does, unless it sets X-Bluedoc-Key."""
        status, _, data = self.exchange(method, path, body, headers)
        return status, data

    def exchange(self, method: str, path: str, body: bytes | None = None, headers: dict | None = None,
                 timeout: float = 10) -> tuple[int, dict, bytes]:
        """req, with the response's headers (names lower-cased) too."""
        headers = {"Host": self.host, **(headers or {})}
        key = self.tmp.home / "key"
        if "X-Bluedoc" in headers and "X-Bluedoc-Key" not in headers and key.is_file():
            headers["X-Bluedoc-Key"] = key.read_text(encoding="utf-8").strip()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            c.request(method, path, body=body, headers=headers)
            r = c.getresponse()
            return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
        finally:
            c.close()

    def url_for(self, doc: Path) -> str:
        return json.loads(self.req("GET", f"/__bluedoc/url?doc={quote(str(doc))}", headers={"X-Bluedoc": "1"})[1])["url"]

    def index_counts(self) -> dict:
        """ping's `index`: {docs, summarized, validated, bytes}."""
        return json.loads(self.req("GET", "/__bluedoc/ping", headers={"X-Bluedoc": "1"})[1])["index"]

    def indexed(self, timeout: float = 30, fresh: bool = False) -> dict:
        """Wait until the indexer has summarized and validated every listed doc (ping's index counts); the counts.
        fresh: after a change on disk or in state.db by hand, wait instead for a sweep that started after now to have
        written its summaries (validation may follow later)."""
        deadline = time.monotonic() + timeout
        start = time.time()
        if fresh:
            self.req("GET", "/__bluedoc/index.json?view=menu&limit=1", headers={"X-Bluedoc": "1"})   # sweeps every 2 s
        while True:
            n = self.index_counts()
            if (n["swept"] >= start and n["summarized"] == n["docs"] if fresh
                    else n["summarized"] == n["validated"] == n["docs"]):
                return n
            if time.monotonic() > deadline:
                raise AssertionError(f"not indexed in {timeout} s: {n}")
            time.sleep(0.05)

    def index(self, query: str = "", view: str = "cards") -> dict:
        """GET /__bluedoc/index.json?view=<view>&<query> as JSON (asserting 200); 200 rows unless query sets a limit."""
        limit = "" if "limit=" in query else "&limit=200"
        status, raw = self.req("GET", f"/__bluedoc/index.json?view={view}{limit}" + ("&" + query if query else ""),
                               headers={"X-Bluedoc": "1"})
        if status != 200:
            raise AssertionError(f"index.json answered {status}: {raw[:300]!r}")
        return json.loads(raw)

    def docs(self, view: str = "cards", wait: bool = True, fresh: bool = False) -> list[dict]:
        """Every registered folder's docs as index.json lists them, archived ones too (each folder picked with ?p=, so
        temporary and hidden ones count), once indexed (fresh: see indexed) unless wait is False."""
        if wait:
            self.indexed(fresh=fresh)
        out = []
        for r in self.index("", view)["roots"]:
            for s in ("", "&s=archived"):
                out += self.index("p=" + quote(r["slug"]) + s, view)["docs"]
        return out


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def template_text() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def template_slice(start_marker: str, end_marker: str) -> str:
    """The template source between two marker strings (start included, end excluded)."""
    t = template_text()
    i = t.index(start_marker)
    return t[i:t.index(end_marker, i)]
