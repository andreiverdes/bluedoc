"""The page's state sync in a real browser: headless Chrome over the DevTools protocol, on pages `serve.py run` serves.

Two docs with one doc.id each keep their own outbox (st/shared-outbox). A wider folder leaves a doc's URL as it was,
and a write the server answers with 404 stays in the outbox and reaches the server once the URL answers again
(st/url-move). Approve on a page whose doc was edited in place after it loaded is refused, and the page offers
Reload (st/approval-unseen). An approval holds through a rev that only marks a step done (Approved · rev 1 · progress
in rev 2) and not through a text edit (Changes since approved rev 1) (st/approval-carry). A doc that quotes an HTML
comment opener renders (bld/comment-escape). A plan's item comments and every page's "Need more details" items count
toward Request changes and go with it (rc/items). A design board's link edits and moved screens are drafts in reader
state that go with Request changes with a `patch` command each and are resolved once the doc has them, or marked stale
when a newer rev changed the link (bd/link-edit, bd/move). A review's findings section is one card: its checklist, its
diff or Merged (each finding's full row with its lines, in code order), picked by [Checklist][Diff][Merged] in one
toolbar the browser remembers, which sticks with the section's title row and sizes while its findings scroll (a phone:
the title row and the toolbar); picks sync across the three, Merged keeps item and line keys and item links, and links
into a hidden view show it; a finding opens and closes whole, its details (the text, then its code) behind More
details; the filter (All · Open · Done, each section's own, kept per doc) hides an answered finding once the reader moves on, and the
Tracker, the header chip and the section's status (Answered only once nothing is Open) count Open alike; a send keeps
the reader's place while the answered questions fold; Custom takes the reader's own answer into the reply; a finding's comment
field opens once it has an answer, and says when a saved comment goes. A browser that loses the key
cookie (Tern's WKWebView keeps none) still saves with the key the page kept in localStorage while it had the cookie.
The reader renames a doc and picks its emoji in its header or app bar: they hold through a reload and show in the tab
and the home index, never in a reply or the doc's JSON, and ?rev= shows them as text (rt/name). The reader archives a
doc from its page or a home card; the home page hides it from its views, counts and widgets and says when a search or
filter hides it; a new rev brings it back; an all-done plan offers Archive and Not now (rt/archive).

The browser tests run only with BLUEDOC_BROWSER_TESTS=1 and Chrome installed (BLUEDOC_CHROME names it when it isn't
in a usual place); each starts Chrome with a temp profile and the server on a free port. The URL check needs no browser."""
from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import subprocess
import time
import unittest
from pathlib import Path
from urllib.parse import quote

from _support import Server, TempHome, end_group, off_exit, on_exit, scratch, unscratch

NOTE_ITEM, NOTE_KEY = "checks/unit", "checks:unit:note"   # a checklist item of the example plan, as the page and the server name it


def find_chrome() -> str | None:
    if os.environ.get("BLUEDOC_CHROME"):
        return os.environ["BLUEDOC_CHROME"]
    for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "google-chrome-stable",
              "chromium", "chromium-browser"):
        found = p if os.path.isfile(p) else shutil.which(p)
        if found:
            return found
    return None


CHROME = find_chrome() if os.environ.get("BLUEDOC_BROWSER_TESTS") == "1" else None


def until(fn, timeout: float = 8):
    """fn() once it is truthy, polling; its last value when the time runs out."""
    deadline = time.monotonic() + timeout
    while True:
        v = fn()
        if v or time.monotonic() > deadline:
            return v
        time.sleep(0.1)


class Browser:
    """Headless Chrome with its own profile, driven over one DevTools WebSocket (flat sessions, one per tab). The profile
    (a new temp one by default) is the browser's: close() ends Chrome and every process it started, then removes it;
    one never closed is closed when the run exits (_support.on_exit)."""

    def __init__(self, profile: Path | None = None) -> None:
        self.profile = profile or scratch("bluedoc-chrome-")
        self.proc = subprocess.Popen([CHROME, "--headless=new", f"--user-data-dir={self.profile}", "--remote-debugging-port=0",
                                      "--no-first-run", "--no-default-browser-check", "about:blank"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        on_exit(self.close)
        active, deadline = self.profile / "DevToolsActivePort", time.monotonic() + 20
        while not (active.is_file() and len(active.read_text().split()) >= 2):
            if self.proc.poll() is not None or time.monotonic() > deadline:
                self.close()
                raise RuntimeError("Chrome did not start")
            time.sleep(0.05)
        port, path = active.read_text().split()[:2]
        self.sock = socket.create_connection(("127.0.0.1", int(port)), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        self.buf, self.seq, self.errors = b"", 0, []
        while b"\r\n\r\n" not in self.buf:
            self.buf += self._recv()
        head, self.buf = self.buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0]:
            self.close()
            raise RuntimeError(f"DevTools refused the WebSocket: {head[:200]!r}")

    def close(self) -> None:
        """End Chrome and its helpers (its own process group), then remove the profile; again: nothing."""
        off_exit(self.close)
        if getattr(self, "sock", None):
            self.sock.close()
            self.sock = None
        end_group(self.proc)
        unscratch(self.profile)

    def _recv(self) -> bytes:
        chunk = self.sock.recv(65536)
        if not chunk:
            raise ConnectionError("DevTools closed the connection")
        return chunk

    def _read(self, n: int) -> bytes:
        while len(self.buf) < n:
            self.buf += self._recv()
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send_frame(self, opcode: int, data: bytes) -> None:
        n, mask = len(data), os.urandom(4)   # a client masks every frame
        size = bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, "big") if n < 65536 else bytes([0x80 | 127]) + n.to_bytes(8, "big")
        masked = (int.from_bytes(data, "big") ^ int.from_bytes((mask * (n // 4 + 1))[:n], "big")).to_bytes(n, "big")
        self.sock.sendall(bytes([0x80 | opcode]) + size + mask + masked)

    def _message(self) -> dict:
        parts = []
        while True:
            b0, b1 = self._read(2)
            op, n = b0 & 0x0F, b1 & 0x7F
            if n >= 126:
                n = int.from_bytes(self._read(2 if n == 126 else 8), "big")
            data = self._read(n)
            if op == 8:
                raise ConnectionError("DevTools closed the WebSocket")
            if op == 9:
                self._send_frame(10, data)
            elif op in (0, 1, 2):
                parts.append(data)
                if b0 & 0x80:
                    return json.loads(b"".join(parts))

    def call(self, method: str, params: dict | None = None, session: str | None = None) -> dict:
        self.seq += 1
        self._send_frame(1, json.dumps({"id": self.seq, "method": method, "params": params or {},
                                        **({"sessionId": session} if session else {})}).encode())
        while True:
            m = self._message()
            if m.get("id") == self.seq:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error']}")
                return m.get("result", {})
            if m.get("method") == "Runtime.exceptionThrown":
                d = m["params"]["exceptionDetails"]
                self.errors.append((d.get("exception") or {}).get("description") or d.get("text"))


class Tab:
    def __init__(self, browser: Browser, motion: bool = False) -> None:
        self.browser = browser
        target = browser.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self.session = browser.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        browser.call("Runtime.enable", session=self.session)
        browser.call("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False},
                     session=self.session)
        # the page's folds (fold) ease over 200 ms; a test reads each step's end at once, so it runs with reduced motion
        # (instant) unless it asks to see the motion
        browser.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "no-preference" if motion else "reduce"}]},
                     session=self.session)

    def ev(self, expr: str):
        r = self.browser.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True}, self.session)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise AssertionError(f"{expr}: {(d.get('exception') or {}).get('description') or d.get('text')}")
        return r["result"].get("value")

    def wait_for(self, expr: str, timeout: float = 10):
        got = until(lambda: self.ev(expr), timeout)
        if not got:
            raise AssertionError(f"timed out waiting for {expr}; page errors: {self.browser.errors}")
        return got

    def go(self, url: str) -> None:
        """Load url (again, when it is the current one) and wait until the page script has run."""
        self.ev("window.__bdLeft = true")
        self.browser.call("Page.navigate", {"url": url}, self.session)
        self.wait_for("!window.__bdLeft && document.readyState === 'complete' && !!window.BP")


class ChromePage(unittest.TestCase):
    """Chrome for the class; for each test, the examples in a temp home and `serve.py run` on a free port."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.browser = Browser()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()

    def setUp(self) -> None:
        # each test has its own server port, so its own origin and localStorage in the shared profile
        self.tmp = TempHome()
        self.addCleanup(self.tmp.cleanup)
        self.docs = self.tmp.copy_examples("w/docs")
        self.plan = self.docs / "acme-saved-carts-plan.bluedoc.json"
        self.assertEqual(self.tmp.run("serve.py", "add", self.docs).returncode, 0)
        self.server = Server(self.tmp)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.base = f"http://{self.server.host}"
        self.browser.errors.clear()

    def open(self, url: str) -> Tab:
        """A new tab on url, through a ?key= link (what `serve.py open` prints), so the page may save."""
        status, raw = self.server.req("POST", "/__bluedoc/unlock", b"{}", {"Content-Type": "application/json", "X-Bluedoc": "1"})
        self.assertEqual(status, 200, raw)
        t = Tab(self.browser)
        t.go(f"{self.base}{url}?key={json.loads(raw)['token']}")
        return t

    def state(self, url: str) -> dict:
        status, raw = self.server.req("GET", f"/__bluedoc/state?path={quote(url)}", headers={"X-Bluedoc": "1"})
        return json.loads(raw)["state"] if status == 200 else {}

    def toast(self, tab: Tab, has: str) -> str:
        return tab.wait_for(f"(t => t && t.classList.contains('on') && t.textContent.toLowerCase().includes({json.dumps(has)}) && t.textContent)"
                            "(document.querySelector('#bp-toast'))")

    def send_changes(self, tab: Tab, says: str) -> None:
        """Request changes through the dialog; what it lists (its sections' names, counts and counts in words) says `says`."""
        tab.ev(f"{GO}.click()")
        tab.wait_for("(d => !!d && !d.querySelector('.ft .cp').hidden)(document.querySelector('.bd-chgs[open]'))")   # connected: Send
        self.assertIn(says, tab.ev("[...document.querySelectorAll('.bd-chgs[open] .sd-sh > *')].map(e => e.textContent).join(' · ')"))
        tab.ev("document.querySelector('.bd-chgs[open] .ft .pri').click()")
        self.toast(tab, "change request sent")

    def reply(self, doc: Path, *flags: str) -> str:
        r = self.tmp.run("serve.py", "reply", doc, "--kind", "changes", *flags)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class PageSync(ChromePage):
    def test_two_paths_with_one_doc_id_keep_their_own_outbox(self) -> None:
        copy = self.docs / "acme-saved-carts-copy.bluedoc.json"
        shutil.copy(self.plan, copy)
        url_a, url_b = self.server.url_for(self.plan), self.server.url_for(copy)
        a, b = self.open(url_a), self.open(url_b)
        self.assertTrue(a.ev(f"BP.setNote('{NOTE_ITEM}', 'Written in tab A')"))
        b.ev("dispatchEvent(new Event('online'))")   # B flushes within A's 300 ms debounce, as a tab switch does
        self.assertEqual(until(lambda: self.state(url_a).get(NOTE_KEY)), "Written in tab A")
        time.sleep(0.5)
        self.assertNotIn(NOTE_KEY, self.state(url_b), "tab B sent tab A's note to its own doc")

    def test_a_write_the_server_answers_404_stays_until_it_is_sent(self) -> None:
        url = self.server.url_for(self.plan)
        a = self.open(url)
        a.ev(f"BP.setNote('{NOTE_ITEM}', 'First')")
        self.assertEqual(until(lambda: self.state(url).get(NOTE_KEY)), "First")
        # a wider folder joins (what `open` on a doc above docs/ does): the doc keeps its URL, the open tab keeps syncing
        self.assertEqual(self.tmp.run("serve.py", "add", self.tmp.dir / "w").returncode, 0)
        self.assertEqual(self.server.url_for(self.plan), url)
        a.ev(f"BP.setNote('{NOTE_ITEM}', 'Second')")
        self.assertEqual(until(lambda: self.state(url).get(NOTE_KEY) == "Second" and "Second"), "Second")
        # the review's probe: roots.json loses the folder the URL names, so the next PUT gets 404
        roots = self.tmp.home / "roots.json"
        saved = roots.read_text(encoding="utf-8")
        roots.write_text(json.dumps([str(self.tmp.dir / "w")]), encoding="utf-8")
        self.assertEqual(self.server.req("GET", url)[0], 404)
        a.ev(f"BP.setNote('{NOTE_ITEM}', 'Third')")
        self.toast(a, "no longer serves this doc")   # the reader is told the edit waits in the browser
        roots.write_text(saved, encoding="utf-8")
        a.ev("dispatchEvent(new Event('online'))")
        self.assertEqual(until(lambda: self.state(url).get(NOTE_KEY) == "Third" and "Third"), "Third", "the 404 dropped the write")
        a.go(self.base + url)
        self.assertEqual(a.ev(f"localStorage.getItem('bp:' + BP.doc.id + ':{NOTE_KEY}')"), "Third")

    def test_a_plan_with_an_open_question_holds_approve_and_says_why(self) -> None:
        url = self.server.url_for(self.plan)
        a = self.open(url)
        key = "document.querySelector('.bd-key.approve')"
        self.assertFalse(a.ev(f"{key}.disabled"), "the key stays on")
        a.ev(f"{key}.click()")
        a.wait_for("!!document.querySelector('.bd-approve[open] .ft .pri')")
        self.assertTrue(a.ev("document.querySelector('.bd-approve[open] .ft .pri').disabled"))
        self.assertIn("3 questions have no answer", a.ev("document.querySelector('.bd-approve[open] .sd-alert').textContent"))
        self.assertEqual(a.ev("[...document.querySelectorAll('.bd-approve[open] .sd-chip.need')].length"), 3)
        # an unanswered question is Answer it, a key that opens it
        self.assertEqual(a.ev("document.querySelector('.bd-approve[open] button.sd-dec.go .sd-chip.need').textContent"), "Answer it")
        a.ev("document.querySelector('.bd-approve[open] button.sd-dec.go').click()")
        self.assertFalse(a.ev("!!document.querySelector('.bd-approve[open]')"))
        a.ev("BP.acceptRecommended('decisions')")
        a.ev(f"{key}.click()")
        a.wait_for("!!document.querySelector('.bd-approve[open] .ft .pri')")
        self.assertFalse(a.ev("document.querySelector('.bd-approve[open] .ft .pri').disabled"))
        self.assertIsNone(a.ev("document.querySelector('.bd-approve[open] .sd-alert, .bd-approve[open] .sd-dec.go')"))
        self.assertEqual(self.browser.errors, [])

    def test_sending_closes_the_answered_questions(self) -> None:
        a = self.open(self.server.url_for(self.plan))
        q = "(i => document.querySelector('#item-decisions-' + i))"
        for i in ("retention", "prices"):
            a.ev(f"{OPEN}({q}('{i}'))")
        a.ev(f"{q}('retention').querySelector('.bp-opt[data-id=d180] .pk').click()")
        is_open = f"['retention', 'prices'].map(i => {q}(i).classList.contains('open'))"
        self.assertEqual(a.ev(is_open), [True, True], "a pick closed the question")
        a.ev("BP.setNote('decisions/retention', 'Acme: 180 days is fine')")   # something for Request changes to send
        self.send_changes(a, "")
        self.assertEqual(a.ev(is_open), [False, True], "Request changes left the answered question open, or closed the unanswered one")

    def test_sending_keeps_the_readers_place_while_answered_questions_fold(self) -> None:
        # the answered question above the one asking for more folds as Request changes sends: the one the reader is on
        # stays where it is on every frame of the fold (the fold eases here: no reduced motion)
        status, raw = self.server.req("POST", "/__bluedoc/unlock", b"{}", {"Content-Type": "application/json", "X-Bluedoc": "1"})
        self.assertEqual(status, 200, raw)
        a = Tab(self.browser, motion=True)
        a.go(f"{self.base}{self.server.url_for(self.plan)}?key={json.loads(raw)['token']}")
        q = "document.querySelector('#item-decisions-prices')"
        a.ev("BP.choose('decisions/retention', 'd180'); BP.choose('decisions/guests', ['accounts', 'business']); BP.moreDetails('decisions/prices')")
        self.assertTrue(a.ev("document.querySelector('#item-decisions-retention').classList.contains('open')"))
        a.ev(f"scrollTo({{top: {q}.getBoundingClientRect().top + scrollY - 76, behavior: 'instant'}})")
        a.ev(f"{GO}.click()")
        a.wait_for("(d => !!d && !d.querySelector('.ft .cp').hidden)(document.querySelector('.bd-chgs[open]'))")
        time.sleep(0.3)   # the dialog's own entrance lands
        # each frame's place, read after the page's own frame callbacks (a timer schedules the next read last)
        a.ev(f"(() => {{ window.__tops = []; const t0 = performance.now(); const f = () => {{ __tops.push({q}.getBoundingClientRect().top);"
             " if (performance.now() - t0 < 1500) setTimeout(() => requestAnimationFrame(f)); }; requestAnimationFrame(f); })()")
        a.ev("document.querySelector('.bd-chgs[open] .ft .pri').click()")
        self.toast(a, "change request sent")
        a.wait_for("!document.querySelector('#item-decisions-retention').classList.contains('open')")
        time.sleep(1.6)
        tops = a.ev("__tops")
        self.assertGreater(len(tops), 10)
        self.assertLessEqual(max(tops) - min(tops), 2, f"the question moved under the reader: {sorted(set(round(t) for t in tops))}")

    def test_approve_after_an_unseen_edit_is_refused(self) -> None:
        url = self.server.url_for(self.plan)
        a = self.open(url)
        r = self.tmp.run("build.py", "patch", self.plan, "tldr", "--set", "tldr=Acme changed this after the page loaded.", "--no-bump")
        self.assertEqual(r.returncode, 0, r.stderr)
        a.ev("BP.acceptRecommended('decisions')")   # a plan is approved with every question answered
        a.ev("document.querySelector('.bd-key.approve').click()")
        a.wait_for("!!document.querySelector('.bd-approve[open] .ft .pri')")
        a.ev("document.querySelector('.bd-approve[open] .ft .pri').click()")
        self.toast(a, "reload")
        self.assertEqual(a.ev("document.querySelector('#bp-toast button')?.textContent"), "Reload")
        ping = json.loads(self.server.req("GET", f"/__bluedoc/ping?path={quote(url)}", headers={"X-Bluedoc": "1"})[1])
        self.assertIsNone(ping["approval"])

    def test_marking_steps_done_keeps_an_approval(self) -> None:
        url = self.server.url_for(self.plan)
        a = self.open(url)
        a.ev("BP.acceptRecommended('decisions')")   # a plan is approved with every question answered
        a.ev("document.querySelector('.bd-key.approve').click()")
        a.wait_for("!!document.querySelector('.bd-approve[open] .ft .pri')")
        a.ev("document.querySelector('.bd-approve[open] .ft .pri').click()")
        self.toast(a, "approved")
        chip = "[document.querySelector('.bd-planchip').textContent, document.querySelector('.bd-key.approve').disabled, BP.planState().state]"
        self.assertEqual(a.ev(chip), ["Approved · rev 1", True, "approved"])
        # rev 2 only marks a step done: still approved, and Approve offers rev 2 too (Reapprove); rev 3 changes a step's
        # text: approve again
        for key, field, says, disabled, state in (
                ("step:steps/0/table", "status=done", "Approved · rev 1· progress in rev 2", False, "approved"),
                ("step:steps/0/repo", "title=Acme: a new repo step", "Changes since approved rev 1", False, "stale")):
            with self.subTest(key):
                r = self.tmp.run("build.py", "patch", self.plan, key, "--set", field, "--change", f"Acme: {key}.")
                self.assertEqual(r.returncode, 0, r.stderr)
                a.go(f"{self.base}{url}")
                a.wait_for(f"document.querySelector('.bd-planchip').textContent === {json.dumps(says)}")
                self.assertEqual(a.ev(chip), [says, disabled, state])

    def test_a_doc_quoting_a_comment_opener_renders(self) -> None:
        quoted = "<!-- Acme banner -->\n<h1>Acme</h1>"
        doc = json.loads(self.plan.read_text(encoding="utf-8"))
        doc["id"] = "acme-snippet"
        doc["sections"].append({"id": "snippet", "title": "Snippet", "blocks": [{"type": "code", "lang": "html", "code": quoted}]})
        path = self.docs / "acme-snippet.bluedoc.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        a = self.open(self.server.url_for(path))
        self.assertEqual(a.ev("BP.doc.sections.at(-1).blocks[0].code"), quoted)

    def test_a_browser_without_cookies_saves_with_the_key_it_kept(self) -> None:
        url = self.server.url_for(self.plan)
        a = self.open(url)
        key = (self.tmp.home / "key").read_text(encoding="utf-8").strip()
        self.assertEqual(a.wait_for("localStorage.getItem('bluedoc:key:' + location.port)"), key)
        self.browser.call("Network.enable", session=a.session)
        self.browser.call("Network.clearBrowserCookies", session=a.session)
        cookies = lambda: self.browser.call("Network.getCookies", {"urls": [self.base]}, a.session)["cookies"]  # noqa: E731
        self.assertEqual(cookies(), [])
        # what the reloaded page's fetches get: the ping's `unlocked`, each state PUT's status
        self.browser.call("Page.enable", session=a.session)
        self.browser.call("Page.addScriptToEvaluateOnNewDocument", {"source": (
            "(() => { window.__pings = []; window.__puts = []; const f = window.fetch;"
            " window.fetch = (u, o) => f(u, o).then(r => { const s = String(u);"
            " if (s.startsWith('/__bluedoc/ping')) r.clone().json().then(j => __pings.push(j.unlocked));"
            " else if (s === '/__bluedoc/state' && o && o.method === 'PUT') __puts.push(r.status);"
            " return r; }); })();")}, session=a.session)
        a.go(self.base + url)
        self.assertEqual(a.wait_for("__pings.length && __pings"), [True])
        a.ev(f"BP.setNote('{NOTE_ITEM}', 'Acme: saved without the cookie')")
        self.assertEqual(until(lambda: self.state(url).get(NOTE_KEY)), "Acme: saved without the cookie")
        self.assertEqual(set(a.wait_for("__puts.length && __puts")), {200})
        self.assertFalse(a.ev("!!document.querySelector('.bd-lockbar')"), "the page says it can't save")
        self.assertEqual(cookies(), [], "the save came with the cookie, not the stored key")


GO = "document.querySelector('.bd-anntb .bd-key.go')"   # the tray's Request changes key


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class ItemRequests(ChromePage):
    """Request changes counts what goes with it beside the pending annotations (rc/items): on a plan or a review, a
    comment on an item written or changed since the last send; on every page, a decision item marked "Need more
    details", which shows "Details requested" once sent and resets on a newer rev."""

    def count(self, tab: Tab) -> list:
        """[disabled, the number on the key]"""
        return tab.ev(f"(b => [b.disabled, b.querySelector('.n').textContent])({GO})")

    def test_a_comment_on_a_plan_item_is_a_change_request(self) -> None:
        url = self.server.url_for(self.plan)
        a = self.open(url)
        self.assertEqual(self.count(a), [True, "0"])
        a.ev("BP.setNote('decisions/retention', 'Say what 180 days costs in storage.')")
        self.assertEqual(self.count(a), [False, "1"])
        self.send_changes(a, "Comments · 1")
        self.assertEqual(self.count(a), [True, "0"])
        decisions = self.reply(self.plan).split("## Decisions", 1)[1]
        self.assertIn("`item:decisions/retention`", decisions)
        self.assertIn("  > Say what 180 days costs in storage.", decisions)
        # sent, it left the box for the item's thread, across a reload too; a new comment is pending again
        until(lambda: self.state(url).get("decisions:retention:thread"))
        a.go(self.base + url)
        self.assertEqual(self.count(a), [True, "0"])
        a.ev("BP.setNote('decisions/retention', 'Say what 180 days costs a month.')")
        self.assertEqual(self.count(a), [False, "1"])

    def test_tell_me_more_on_a_plan(self) -> None:
        url = self.server.url_for(self.plan)
        a = self.open(url)
        row = "document.querySelector('#item-decisions-prices')"
        more = f"{row}.querySelector('.ac-more')"
        a.ev(f"BP.choose('decisions/prices', 'notice'); {more}.querySelector('.ac-tmm').click()")
        approve = "document.querySelector('.bd-key.approve').disabled"
        self.assertEqual(self.count(a), [False, "1"])
        self.assertTrue(a.ev(approve), "Approve stays enabled while an item asks for more")
        # asking for more answers the question for now: the tip says so first, though the other two have no answer
        self.assertEqual(a.ev("document.querySelector('.bd-key.approve')._tip"),
                         "1 question asks for more: send it with Request changes and wait for the agent's next revision, or take it back")
        self.assertEqual(a.ev(f"[{row}.classList.contains('more'), {more}.querySelector('.ac-tmm').getAttribute('aria-checked'),"
                              f" document.activeElement === {row}.querySelector(':scope > .ac-reply textarea')]"), [True, "true", True])
        self.send_changes(a, "1 Tell me more")
        self.assertIn("`item:decisions/prices` → **Tell me more**", self.reply(self.plan))
        answers = json.loads(self.reply(self.plan, "--json"))["answers"]
        self.assertEqual([(x["item"], x["choice"]) for x in answers if x.get("more")], [("prices", None)], "Tell me more kept the pick")
        self.assertEqual(self.count(a), [True, "0"])
        self.assertEqual(a.ev(f"{more}.querySelector('.ac-chip').textContent"), "Asked · rev 1")
        # sent: Approve still waits on it; withdrawing it is the reader's way out
        self.assertTrue(a.ev(approve), "Approve enabled while a sent request is unanswered")
        self.assertTrue(a.ev("BP.moreDetails('decisions/prices', false)"))
        self.assertFalse(a.ev(approve), "withdrawing the request left Approve disabled")
        a.ev(f"{more}.querySelector('.ac-tmm').click()")
        self.send_changes(a, "1 Tell me more")
        # the agent answers with a new rev: the pill is back to off
        self.assertTrue(until(lambda: self.state(url).get("decisions:prices:more", "").startswith("sent@")))
        r = self.tmp.run("build.py", "patch", self.plan, "item:decisions/prices", "--set", "detail=Acme shows the saved price and the current one.")
        self.assertEqual(r.returncode, 0, r.stderr)
        a.go(self.base + url)
        self.assertEqual(a.ev(f"[{row}.classList.contains('more'), {more}.classList.contains('on'), {more}.querySelector('.ac-chip').hidden]"), [False, False, True])
        self.assertEqual(self.count(a), [True, "0"])
        self.assertFalse(a.ev(approve), "Approve still disabled after the agent's new rev answered the request")

    def test_tell_me_more_on_a_review(self) -> None:
        url = self.server.url_for(self.docs / "acme-review-findings.bluedoc.json")
        a = self.open(url)
        a.ev("BP.setNote('t412/float-cents', 'Fine as a ticket.')")   # a review's finding comments go with Request changes too
        self.assertEqual(self.count(a), [False, "1"])
        a.ev("document.querySelector('#item-t412-tier-boundary .ac-tmm').click()")
        self.assertEqual(self.count(a), [False, "2"])
        p = a.ev("BP.changesPayload()")
        self.assertEqual([(x["item"], x.get("more")) for x in p["answers"]], [("tier-boundary", True), ("float-cents", None)])
        self.assertIn("`item:t412/tier-boundary` → **Tell me more**", p["markdown"])
        self.assertIn("  > Fine as a ticket.", p["markdown"])
        self.send_changes(a, "Comments · 1 · Picks · 1 · 1 Tell me more")
        self.assertIn("→ **Tell me more**", self.reply(self.docs / "acme-review-findings.bluedoc.json"))
        self.assertEqual(self.count(a), [True, "0"])


REVIEW = "acme-review-findings.bluedoc.json"   # sections pr-412 and pr-415: checklist t412 + diff diff-412, t415 + diff-415
TIER_ROW = "document.querySelector('#item-t412-tier-boundary')"   # its comment (index 0) sits on src/pricing/tiers.ts:17
# a finding's parts that show, in order (Checklist's li or a Merged row)
OPEN = "(li => { if (!li.classList.contains('open')) li.querySelector('.bp-cl-head').click(); })"   # a finding opened, if it isn't
PARTS = "(r => [...r.children].filter(e => e.checkVisibility()).map(e => ['bp-cl-row', 'ac-detrow', 'pv-more', 'bd-dets', 'bd-mcode', 'bp-opts', 'ac-more', 'bp-convo', 'ac-reply', 'bp-note'].find(c => e.classList.contains(c))))"


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class FindingsView(ChromePage):
    """A findings section (a checklist and the diff whose comments are its items) is one card that shows them as
    Merged (the default: each finding's full row with its commented lines, in code order), as its checklist or as its
    diff, picked by [Checklist][Diff][Merged] in its one toolbar and remembered per browser; a link into a hidden view
    shows it, and an item link stays in Merged. The title row, the sizes and the toolbar stick while the findings scroll
    (a phone: the title row and the toolbar). A finding opens and closes whole, its details behind More details; the
    filter (All · Open · Done, each section's own, kept per doc) hides an answered finding once the reader moves on;
    Other takes the reader's own answer; the reply field takes a comment any time."""

    def setUp(self) -> None:
        super().setUp()
        self.url = self.server.url_for(self.docs / REVIEW)

    def shows(self, tab: Tab, *sels: str) -> list:
        return tab.ev(f"{json.dumps(sels)}.map(s => !!document.querySelector(s)?.checkVisibility())")

    def test_the_toggle_swaps_the_views_and_survives_a_reload(self) -> None:
        a = self.open(self.url)
        self.assertEqual(a.ev("[BP.findingsView('pr-412'), BP.findingsView('pr-415'), BP.findingsView('summary')]"), ["merged", "merged", None])
        self.assertEqual(self.shows(a, "#pr-412 .bd-mv", "#cl-t412", "#diff-diff-412", "#pr-412 > .bd-ftb"), [True, False, False, True])
        self.assertTrue(a.ev("document.querySelector('#pr-412 > .bd-prhd').nextElementSibling.matches('.bd-ftb')"), "the toolbar is not right under the header")
        self.assertFalse(a.ev("!!document.querySelector('#summary .bd-ftb')"), "a section without both got the toolbar")
        self.assertEqual(a.ev("[...document.querySelectorAll('#pr-412 .bd-ftb > .bd-fvseg:not(.bd-ffilt) button')].map(b => [b.textContent, !!b.querySelector('.bd-ic'), b.offsetHeight])"),
                         [["Checklist", True, 28], ["Diff", True, 28], ["Merged", True, 28]])
        # one toolbar: the filter, Accept recommended, Collapse all (every finding is unanswered, so open), ⋯ and the views; no checklist header, no view bar
        self.assertEqual(a.ev("[...document.querySelector('#pr-412 > .bd-ftb').children].filter(e => e.checkVisibility()).map(e => e.matches('.bd-ffilt') ? 'filter' : e.matches('.bd-fvseg') ? 'views' : e.matches('.bd-exp') ? 'more' : e.textContent)"),
                         ["filter", "", "Accept recommended (7)", "Collapse all", "more", "views"])
        self.assertEqual(a.ev("document.querySelectorAll('#pr-412 .bp-cl-h, .bd-fvbar, .bd-fvhint').length"), 0)
        a.ev("document.querySelector('#pr-412 .bd-ftb [data-v=diff]').click()")
        # each section has its own view: #415 stays on Merged
        self.assertEqual(self.shows(a, "#cl-t412", "#diff-diff-412", "#pr-415 .bd-mv", "#diff-diff-415"), [False, True, True, False])
        self.assertEqual(a.ev("[...document.querySelectorAll('#pr-412 .bd-fvseg:not(.bd-ffilt) button')].map(b => b.getAttribute('aria-pressed'))"), ["false", "true", "false"])
        self.assertEqual(a.ev("BP.progress().map(c => c.total)"), [7, 4], "the tracker lost the hidden checklists")
        # a reload keeps each section's view; #415, never picked, follows the view last picked anywhere
        a.go(self.base + self.url)
        self.assertEqual(a.ev("[BP.findingsView('pr-412'), BP.findingsView('pr-415')]"), ["diff", "diff"])
        self.assertGreater(a.ev("BP.diffState('diff-412').lines"), 0)
        a.ev("document.querySelector('#pr-415 .bd-ftb [data-v=merged]').click()")
        a.go(self.base + self.url)
        self.assertEqual(a.ev("[BP.findingsView('pr-412'), BP.findingsView('pr-415')]"), ["diff", "merged"])

    def test_merged_orders_the_findings_by_code(self) -> None:
        a = self.open(self.url)
        mx = "[...document.querySelectorAll('#pr-412 .bd-mx')]"
        self.assertEqual(a.ev(f"{mx}.map(e => [e.closest('.bd-xf')?.dataset.file || null, +(e.querySelector('.bd-ln.hit')?.dataset.n || 0), e.querySelector('.bd-mrow').dataset.item])"), [
            [None, 0, "t412/pr-claims"],   # the whole change first, then the diff's files in its order, by line
            ["src/orders/createOrder.ts", 16, "t412/savings-coupon"],
            ["src/pricing/tiers.ts", 10, "t412/tiers-map"],
            ["src/pricing/tiers.ts", 17, "t412/tier-boundary"],
            ["src/pricing/tiers.ts", 25, "t412/float-cents"],
            ["test/tiers.test.ts", 5, "t412/boundary-tests"],
            ["docs/pricing.md", 11, "t412/docs-stale"]])
        tier = "document.querySelector('#pr-412 .bd-mx[data-ci=\"0\"]')"
        self.assertEqual(a.ev(f"[...{tier}.querySelectorAll('.bd-ln')].map(l => +l.dataset.n)"), list(range(14, 21)), "not ±3 lines around line 17")
        self.assertEqual(a.ev(f"[...{tier}.querySelectorAll('.bd-ln.hit')].map(l => +l.dataset.n)"), [17])
        # the full finding row, open: title, size, More details (the keys at its end), its code, the answers with the
        # starred recommendation and Other last, Tell me more, then the reply field
        row = f"{tier}.querySelector('.bd-mrow')"
        self.assertEqual(a.ev(f"{PARTS}({row})"), ["bp-cl-row", "ac-detrow", "bd-mcode", "bp-opts", "ac-more", "ac-reply"], "an unanswered finding opens on load")
        self.assertEqual(a.ev("(r => [r.querySelector('.bp-cl-text').textContent, r.querySelector('.bp-chip').textContent, [...r.querySelectorAll('.bp-opt')].map(o => o.dataset.id),"
                              f" r.querySelector('.bp-opt:has(.rec)').dataset.id, r.querySelector('.bp-opt:last-child').classList.contains('cust')])({row})"),
                         ["tierFor gives no tier at exactly 10 or 50 units", "blocker", ["fix", "ticket", "decline", "custom"], "fix", True])
        # More details: the reviewer's point, the reasoning, the fix and its check, inside it (the code under it)
        a.ev(f"{row}.querySelector('.pv-more').click()")
        self.assertEqual(a.ev(f"[{row}.querySelector('.pv-more').textContent, {PARTS}({row}), {PARTS}({row}.querySelector('.ac-detrow'))]"),
                         ["Hide details", ["bp-cl-row", "ac-detrow", "bd-mcode", "bp-opts", "ac-more", "ac-reply"], ["pv-more", "bd-dets"]])
        body = a.ev(f"{row}.querySelector('.bd-dets').textContent")
        for part in ("Reviewer:", "My reasoning:", "Fix:", "Verify:"):
            self.assertIn(part, body or "")
        self.assertEqual(a.ev("document.querySelectorAll('#pr-412 .bd-mv .bd-cm').length"), 0, "Merged shows the reduced card, not the row")
        self.assertEqual(a.ev("[...document.querySelectorAll('#pr-415 .bd-mx .bd-mrow')].map(r => r.dataset.item)"),
                         ["t415/double-auth", "t415/retry-4xx", "t415/backoff-const", "t415/latency"])

    def test_a_finding_with_no_comment_is_listed_last_as_not_tied_to_code(self) -> None:
        doc = self.docs / REVIEW
        d = json.loads(doc.read_text(encoding="utf-8"))
        diff = next(b for s in d["sections"] if s["id"] == "pr-412" for b in s["blocks"] if b["type"] == "diff")
        diff["comments"] = [c for c in diff["comments"] if c.get("item") != "t412/pr-claims"]
        doc.write_text(json.dumps(d), encoding="utf-8")
        a = self.open(self.url)
        self.assertEqual(a.ev("(g => [g.querySelector('.bd-fh').textContent.startsWith('Not tied to code'), [...g.querySelectorAll('.bd-mrow')].map(r => r.dataset.item)])"
                              "([...document.querySelectorAll('#pr-412 .bd-mv > .bd-mg')].at(-1))"), [True, ["t412/pr-claims"]])
        self.assertEqual(a.ev("document.querySelector('#pr-412 .bd-mv > .bd-mg .bd-fh .p').textContent"), "src/orders/createOrder.ts", "a whole-change group with nothing in it")

    def test_a_pick_in_merged_shows_in_checklist_and_diff(self) -> None:
        a = self.open(self.url)
        row = "document.querySelector('#pr-412 .bd-mx[data-ci=\"0\"] .bd-mrow')"
        a.ev(f"{row}.querySelector('.bp-opt[data-id=ticket] .pk').click()")
        self.assertEqual(a.ev(f"{TIER_ROW}.querySelector(':scope > .bp-opts .pk[aria-checked=true]')?.dataset.id"), "ticket")
        self.assertEqual(a.ev("[BP.progress()[0].done, document.querySelector('#pr-412 > h2 .bd-prm').textContent]"), [1, "1 of 7"])
        self.assertTrue(a.ev(f"{row}.classList.contains('done')"))
        self.assertEqual(a.ev("BP.findingsView('pr-412', 'diff')"), "diff")
        self.assertEqual(a.ev("document.querySelector('#diff-diff-412 .bd-cm[data-ci=\"0\"] [aria-checked=true]')?.dataset.id"), "ticket")
        # the other way: a pick in the checklist, then Tell me more (it clears the pick) and a reply show on the Merged row
        a.ev("BP.findingsView('pr-412', 'checklist')")
        a.ev(f"{TIER_ROW}.querySelector(':scope > .bp-opts .bp-opt[data-id=decline] .pk').click()")
        a.ev("BP.findingsView('pr-412', 'merged')")
        self.assertEqual(a.ev(f"{row}.querySelector('.pk[aria-checked=true]')?.dataset.id"), "decline")
        a.ev("BP.moreDetails('t412/tier-boundary')")
        a.ev("BP.setNote('t412/tier-boundary', 'Acme: the spec owner agrees')")
        self.assertEqual(a.ev(f"[[...{row}.querySelectorAll('.pk[aria-checked=true]')].map(b => b.dataset.id), {row}.classList.contains('more'), {row}.querySelector('.ac-tmm').getAttribute('aria-checked'), {row}.querySelector('.bp-msg.unsent .mb')?.textContent]"),
                         [[], True, "true", "Acme: the spec owner agrees"])
        # Accept recommended in the toolbar picks the starred option on the open decisions, not on one asking for more
        acc = "document.querySelector('#pr-412 > .bd-ftb > .bp-btn')"
        self.assertEqual(a.ev(f"{acc}.textContent"), "Accept recommended (6)")
        a.ev(f"{acc}.click()")
        self.assertEqual(a.ev(f"[BP.progress()[0].done, {acc}.hidden]"), [6, True])

    def test_a_finding_opens_and_closes_whole(self) -> None:
        a = self.open(self.url)
        a.ev("BP.findingsFilter('pr-415', 'all')")
        a.ev("BP.findingsView('pr-415', 'checklist')")
        li = "document.querySelector('#item-t415-retry-4xx')"
        mrow = "document.querySelector('#pr-415 .bd-mrow[data-item=\"t415/retry-4xx\"]')"
        self.assertEqual(a.ev(f"[{PARTS}({li}), {li}.querySelector('.pv-more').textContent]"), [["bp-cl-row", "ac-detrow", "bp-opts", "ac-more", "ac-reply"], "More details"], "an unanswered finding starts open")
        a.ev(f"{li}.querySelector('.bp-cl-head').click()")
        self.assertEqual(a.ev(f"{PARTS}({li})"), ["bp-cl-row"], "a click on its title closes it")
        a.ev(f"{li}.querySelector('.bp-cl-head').click()")
        # More details: the details inside it, the text then the code, above the options
        self.assertEqual(a.ev(f"{li}.querySelectorAll('.bd-xf').length"), 0, "the code was drawn before the details showed")
        a.ev(f"{li}.querySelector('.pv-more').click()")
        self.assertEqual(a.ev(f"[{PARTS}({li}), {PARTS}({li}.querySelector('.ac-detrow')), {li}.querySelector('.pv-more').textContent]"),
                         [["bp-cl-row", "ac-detrow", "bp-opts", "ac-more", "ac-reply"], ["pv-more", "bd-dets"], "Hide details"])
        self.assertEqual(a.ev(f"[...{li}.querySelector('.bd-dets').children].filter(e => e.checkVisibility()).map(e => e.className.split(' ')[0])"), ["bp-cl-detail", "bd-xcs"])
        # the finding is one: Merged shows it open, its details too
        a.ev("BP.findingsView('pr-415', 'merged')")
        self.assertEqual(a.ev(f"[{PARTS}({mrow}), {PARTS}({mrow}.querySelector('.ac-detrow'))]"),
                         [["bp-cl-row", "ac-detrow", "bd-mcode", "bp-opts", "ac-more", "ac-reply"], ["pv-more", "bd-dets"]])
        a.ev("BP.findingsView('pr-415', 'checklist')")
        # a pick leaves it open, and its head shows ✓ and the pick, open or closed; a click on its title closes all of it
        a.ev(f"{li}.querySelector('.bp-opt[data-id=fix] .pk').click()")
        self.assertTrue(a.ev(f"{li}.classList.contains('open')"), "a pick closed the finding")
        self.assertTrue(a.ev(f"{li}.querySelector('.pv-ok').checkVisibility()"), "an open answered finding hides its pick")
        a.ev(f"{li}.querySelector('.bp-cl-head').click()")
        self.assertEqual(a.ev(f"[{PARTS}({li}), {li}.querySelector('.pv-ok').checkVisibility(), {li}.querySelector('.pv-ok').textContent]"), [["bp-cl-row"], True, "Fix in PR"])
        a.ev("BP.findingsView('pr-415', 'merged')")
        self.assertEqual(a.ev(f"[{PARTS}({mrow}), {mrow}.querySelector('.pv-ok').textContent]"), [["bp-cl-row"], "Fix in PR"])
        # Merged's chevron opens it again, in Checklist too
        a.ev(f"{mrow}.querySelector('.bd-mchev').click()")
        self.assertEqual(a.ev(f"[{li}.classList.contains('open'), {mrow}.querySelector('.bd-mchev').getAttribute('aria-expanded')]"), [True, "true"])
        # every finding open: the toolbar reads Collapse all, which closes them; then Expand all opens them
        expand = "[...document.querySelectorAll('#pr-415 > .bd-ftb > .bp-btn')][1]"
        lis = "[...document.querySelectorAll('#cl-t415 .bp-cl-items > .bp-cl-item')].map(li => li.classList.contains('open'))"
        self.assertEqual(a.ev(f"[{lis}, {expand}.textContent]"), [[True] * 4, "Collapse all"])
        a.ev(f"{expand}.click()")
        self.assertEqual(a.ev(f"[{lis}, {expand}.textContent]"), [[False] * 4, "Expand all"])
        a.ev(f"{expand}.click()")
        self.assertEqual(a.ev(f"[{lis}, {expand}.textContent]"), [[True] * 4, "Collapse all"])
        # on load the answered finding (retry-4xx) stays closed, the rest open
        until(lambda: self.state(self.url).get("t415:retry-4xx"))
        a.go(self.base + self.url)
        self.assertEqual(a.ev(lis), [True, False, True, True], "on load: open unless answered")

    def test_the_filter_keeps_answered_findings_out_of_the_way(self) -> None:
        a = self.open(self.url)
        a.ev("BP.findingsView('pr-415', 'checklist')")
        counts = "[...document.querySelectorAll('#pr-415 .bd-ffilt button')].map(b => [b.textContent, b.getAttribute('aria-pressed')])"
        shown = "[...document.querySelectorAll('#cl-t415 .bp-cl-items > .bp-cl-item')].filter(li => li.checkVisibility()).map(li => li.id.slice(10))"
        note = "document.querySelector('#cl-t415 .pv-hidden')"
        self.assertEqual(a.ev(counts), [["All 4", "false"], ["Open 4", "true"], ["Done 0", "false"]], "a first visit opens on Open")
        # an answered finding stays where it is until the reader moves on
        a.ev("document.querySelector('#item-t415-double-auth .bp-opt[data-id=fix] .pk').click()")
        self.assertEqual(a.ev(counts), [["All 4", "false"], ["Open 3", "true"], ["Done 1", "false"]])
        self.assertEqual(a.ev(shown), ["double-auth", "retry-4xx", "latency", "backoff-const"], "it left Open under the cursor")
        self.assertFalse(a.ev(f"{note}.checkVisibility()"))
        a.ev("(h => { h.click(); h.click(); })(document.querySelector('#item-t415-retry-4xx .bp-cl-head'))")   # closing then opening another is moving on
        self.assertEqual(a.ev(shown), ["retry-4xx", "latency", "backoff-const"])
        self.assertEqual(a.ev(f"{note}.checkVisibility() && {note}.textContent"), "1 finding you answered is hidden · Show")
        # Merged and Diff hide it too: its row, its card (Diff keeps the code)
        self.assertTrue(a.ev("document.querySelector('#pr-415 .bd-mrow[data-item=\"t415/double-auth\"]').closest('.bd-mx').classList.contains('fv-out')"))
        a.ev("BP.findingsView('pr-415', 'diff')")
        self.assertEqual(a.ev("[...document.querySelectorAll('#diff-diff-415 .bd-pane .bd-cm')].map(c => [c.dataset.ci, c.checkVisibility()])"), [["0", False], ["1", True], ["3", True]])
        self.assertTrue(a.ev("document.querySelector('#diff-diff-415 .bd-pane .bd-ln[data-n=\"17\"]').checkVisibility()"))
        # a reply from the agent the reader hasn't answered keeps an answered finding Open, until they write back
        a.ev("BP.findingsView('pr-412', 'checklist')")
        a.ev("BP.choose('t412/docs-stale', 'ticket')")
        self.assertEqual(a.ev("document.querySelector('#pr-412 .bd-ffilt [data-f=open]').textContent"), "Open 7")
        a.ev("BP.setNote('t412/docs-stale', 'Acme: a ticket is fine')")
        self.assertEqual(a.ev("document.querySelector('#pr-412 .bd-ffilt [data-f=open]').textContent"), "Open 6")
        # the Tracker and the header's chip count Open the same way
        self.assertEqual(a.ev("[...document.querySelectorAll('.bp-prog-row .c')].map(c => c.textContent)"), ["6 open", "3 open"])
        self.assertEqual(a.ev("document.querySelector('.bd-ask').textContent"), "9 questions need your answer")
        # Show: All, for that section only; each section's choice is kept for the doc
        a.ev("BP.findingsView('pr-415', 'checklist')")
        a.ev(f"{note}.querySelector('button').click()")
        self.assertEqual(a.ev(f"[{shown}.length, {note}.checkVisibility(), [...document.querySelectorAll('.bd-ffilt [aria-pressed=true]')].map(b => b.dataset.f)]"), [4, False, ["open", "all"]])
        self.assertEqual(until(lambda: self.state(self.url).get("__findings-filter:pr-415")), "all")
        a.go(self.base + self.url)
        self.assertEqual(a.ev("[BP.findingsFilter('pr-412'), BP.findingsFilter('pr-415')]"), ["open", "all"])
        # Done: the answered ones, and what it hides
        a.ev("BP.findingsView('pr-415', 'checklist')")
        a.ev("BP.findingsFilter('pr-415', 'done')")
        self.assertEqual(a.ev(f"[{shown}, {note}.textContent]"), [["double-auth"], "3 open findings are hidden · Show"])

    def test_the_header_says_answered_only_once_nothing_is_open(self) -> None:
        # the meter counts answers; Answered agrees with the filter: a reply from the agent the reader hasn't answered
        # (docs-stale's) keeps it Open, so the header doesn't say Answered until they write back
        a = self.open(self.url)
        head = "['.bd-prm', '.bd-prs', '.bd-ffilt [data-f=open]'].map(s => document.querySelector('#pr-412 ' + s).textContent)"
        a.ev("[...document.querySelectorAll('#pr-412 .bd-ftb button')].find(b => b.textContent.startsWith('Accept')).click()")
        self.assertEqual(a.ev(head), ["7 of 7", "", "Open 1"])
        a.ev("BP.setNote('t412/docs-stale', 'Acme: a ticket is fine')")
        self.assertEqual(a.ev(head), ["7 of 7", "Answered", "Open 0"])

    def test_an_other_answer_goes_in_the_payload_and_the_markdown(self) -> None:
        a = self.open(self.url)
        a.ev("BP.findingsView('pr-415', 'checklist')")
        li = "document.querySelector('#item-t415-latency')"
        a.ev(f"{OPEN}({li})")
        self.assertEqual(a.ev(f"[...{li}.querySelectorAll(':scope > .bp-opts .bp-opt')].map(o => o.dataset.id)"), ["fix", "ticket", "decline", "custom"], "Other is not the last answer")
        # typing in its field picks it
        a.ev(f"(i => {{ i.focus(); i.value = 'Ask checkout for a 10 s budget'; i.dispatchEvent(new Event('input', {{ bubbles: true }})); }})({li}.querySelector('.bp-opt.cust textarea'))")
        self.assertEqual(a.ev(f"[{li}.querySelector('.bp-opt.cust .pk').getAttribute('aria-checked'), {li}.classList.contains('done'), BP.progress()[1].done]"), ["true", True, 1])
        item = next(x for x in a.ev("BP.replyPayload().items") if x["item"] == "latency")
        self.assertEqual((item["choice"], item["custom"]), ("custom", "Ask checkout for a 10 s budget"))
        self.assertIn("`item:t415/latency` → **Other**: Ask checkout for a 10 s budget", a.ev("BP.replyPayload().markdown"))
        # Merged's row holds it too; Accept recommended leaves it; it holds through a reload
        mrow = "document.querySelector('#pr-415 .bd-mrow[data-item=\"t415/latency\"]')"
        self.assertEqual(a.ev(f"[{mrow}.querySelector('.bp-opt.cust').classList.contains('on'), {mrow}.querySelector('.bp-opt.cust textarea').value]"), [True, "Ask checkout for a 10 s budget"])
        a.ev("document.querySelector('#pr-415 > .bd-ftb > .bp-btn').click()")
        self.assertEqual(a.ev("BP.replyPayload().items.find(x => x.item === 'latency').choice"), "custom")
        until(lambda: self.state(self.url).get("t415:latency:custom"))
        a.go(self.base + self.url)
        self.assertEqual(a.ev("(x => [x.choice, x.custom])(BP.replyPayload().items.find(x => x.item === 'latency'))"), ["custom", "Ask checkout for a 10 s budget"])
        # a pick takes its place
        a.ev("BP.findingsView('pr-415', 'checklist')")
        a.ev(f"{li}.querySelector('.bp-opt[data-id=ticket] .pk').click()")
        self.assertEqual(a.ev("(x => [x.choice, 'custom' in x])(BP.replyPayload().items.find(x => x.item === 'latency'))"), ["ticket", False])
        self.assertEqual(a.ev(f"[{li}.querySelector('.bp-opt.cust .pk').getAttribute('aria-checked'), {li}.querySelector('.bp-opt.cust textarea').value]"), ["false", ""])

    def test_a_finding_takes_a_comment_before_an_answer(self) -> None:
        a = self.open(self.url)
        a.ev("BP.findingsView('pr-415', 'checklist')")
        li = "document.querySelector('#item-t415-backoff-const')"
        ta = f"{li}.querySelector(':scope > .ac-reply textarea')"
        a.ev(f"{OPEN}({li})")
        self.assertEqual(a.ev(f"[{ta}.disabled, {ta}.placeholder]"), [False, "Reply…"], "the reply field needs no answer first")
        a.ev("BP.setNote('t415/backoff-const', 'Acme: name it RETRY_BACKOFF_MS')")
        # saved, not sent: in the conversation at once, and the field is empty
        self.assertEqual(a.ev(f"[...{li}.querySelectorAll(':scope > .ac-convo .bp-msg.unsent .mb')].map(m => m.textContent)"), ["Acme: name it RETRY_BACKOFF_MS"])
        self.assertEqual(a.ev(f"{ta}.value"), "")

    def test_a_tracker_row_leads_to_the_first_finding_that_needs_the_reader(self) -> None:
        a = self.open(self.url)
        rows = "[...document.querySelectorAll('#pr-415 .bd-mrow')]"
        trk = "[...document.querySelectorAll('.bp-prog-row')][1]"
        in_view = "(b => b.top >= 0 && b.top < innerHeight)"
        for i in (0, 1):
            a.ev(f"{rows}[{i}].querySelector('.bp-opt .pk').click()")
        a.wait_for(f"{trk}.querySelector('.c').textContent === '2 open'")
        a.ev("scrollTo({top: 0, behavior: 'instant'})")
        self.assertFalse(a.ev(f"{in_view}({rows}[2].getBoundingClientRect())"))
        a.ev(f"{trk}.click()")   # the first unanswered one, in page order, open
        a.wait_for(f"{in_view}({rows}[2].getBoundingClientRect()) && {rows}[2].classList.contains('open')")
        # a reply the reader hasn't answered puts an answered finding back in Open, first in page order
        deadline = time.time() + 5
        while not any(k.endswith(":__seen") for k in self.state(self.url)) and time.time() < deadline:
            time.sleep(0.1)
        self.assertEqual(self.tmp.run("build.py", "patch", self.docs / REVIEW, "item:t415/double-auth", "--reply", "Acme: the key is the order id.").returncode, 0)
        a.go(self.base + self.url)
        a.wait_for(f"{trk}.querySelector('.c').textContent === '3 open'")
        self.assertEqual(a.ev(f"{rows}.map(r => r.classList.contains('open'))"), [True, False, True, True], "on load: answered stays closed; a reply waiting or no answer opens")
        a.ev("scrollTo({top: document.body.scrollHeight, behavior: 'instant'})")
        a.ev(f"{trk}.click()")
        a.wait_for(f"{in_view}({rows}[0].getBoundingClientRect())")
        self.assertEqual(a.ev("document.querySelector('#pr-415 .bd-prs').textContent"), "1 reply")

    def test_show_more_lines_grows_the_excerpt(self) -> None:
        a = self.open(self.url)
        ex = "document.querySelector('#pr-412 .bd-mx[data-ci=\"0\"]')"
        lines = f"[...{ex}.querySelectorAll('.bd-ln')].map(l => +l.dataset.n)"
        self.assertEqual(a.ev(lines), list(range(14, 21)))
        a.ev(f"{ex}.querySelector('.bd-mmore').click()")
        self.assertEqual(a.ev(lines), list(range(6, 27)), "not 8 more lines either side (the hunk ends at 26)")
        a.ev(f"{ex}.querySelector('.bd-mmore').click()")
        self.assertEqual(a.ev(f"[{lines}, {ex}.querySelector('.bd-mmore').hidden]"), [list(range(1, 27)), True], "the whole hunk shows, and the control goes")
        self.assertEqual(a.ev(f"[...{ex}.querySelectorAll('.bd-ln.hit')].map(l => +l.dataset.n)"), [17])

    def test_item_and_line_keys_resolve_in_merged(self) -> None:
        a = self.open(self.url)
        pin = "(p => !!p && !p.hidden && !p.classList.contains('away'))(document.querySelector('.bd-ann-pin'))"
        on = "(r => { const p = document.querySelector('.bd-ann-pin').getBoundingClientRect(); return p.top >= r.top - 40 && p.top <= r.bottom; })"
        made = a.ev("BP.annotate({type: 'pin', key: 'item:t412/tier-boundary', note: 'Acme: inclusive bound'})")
        self.assertEqual(made["target"]["key"], "item:t412/tier-boundary")
        self.assertEqual(a.ev("BP.findingsView('pr-412')"), "merged", "an item key left Merged")
        a.wait_for(f"{pin} && {on}(document.querySelector('#pr-412 .bd-mx[data-ci=\"0\"] .bd-mrow').getBoundingClientRect())")
        key = "line:diff-412/src/pricing/tiers.ts:17"   # a line Merged shows under the open finding
        a.ev("(r => { if (!r.classList.contains('open')) r.querySelector('.bd-mchev').click(); })(document.querySelector('#pr-412 .bd-mx[data-ci=\"0\"] .bd-mrow'))")
        made = a.ev(f"BP.annotate({{type: 'pin', key: {json.dumps(key)}, note: 'Acme: inclusive bound'}})")
        self.assertEqual(made["target"]["key"], key)
        self.assertIn("comment:diff-412/0", made["up"], "pinned on a line outside its Merged range")
        self.assertEqual(a.ev("BP.findingsView('pr-412')"), "merged", "a line key left Merged")
        last = "[...document.querySelectorAll('.bd-ann-pin')].at(-1)"
        a.wait_for(f"(p => !!p && !p.hidden && (r => {{ const q = p.getBoundingClientRect(); return q.top >= r.top - 40 && q.top <= r.bottom; }})"
                   f"(document.querySelector('#pr-412 .bd-mx[data-ci=\"0\"] .bd-ln[data-n=\"17\"]').getBoundingClientRect()))({last})")

    def test_the_header_and_toolbar_stick_while_the_findings_scroll(self) -> None:
        a = self.open(self.url)
        a.ev("BP.findingsFilter('pr-412', 'all'); BP.findingsFilter('pr-415', 'all')")
        parts = "['h2', '.bd-prhd', '.bd-ftb'].map(s => (r => [Math.round(r.top), Math.round(r.bottom)])(document.querySelector('#pr-412 > ' + s).getBoundingClientRect()))"
        bar = "document.querySelector('#pr-412 > .bd-ftb')"
        into = "scrollTo({top: document.querySelector('#pr-412 .bd-mx[data-ci=\"3\"]').getBoundingClientRect().top + scrollY - 400, behavior: 'instant'})"
        top_h = a.ev("Math.round(parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--bar-h')))")
        # unstuck: the chevron sits under the number; the lead starts under the title; on the right the branches, then
        # the sizes under them, end where the meter does
        geo = a.ev("(h => { const r = s => h.parentElement.querySelector(s).getBoundingClientRect();"
                   " return [Math.round(r(':scope > h2 .bd-prchev').top - r(':scope > h2 .n').bottom) >= 0, Math.abs(r(':scope > h2 .bd-prchev').left + r(':scope > h2 .bd-prchev').width / 2 - r(':scope > h2 .n').left - r(':scope > h2 .n').width / 2) < 3,"
                   " Math.round(r(':scope > h2 > span:not([class])').left - r(':scope > .bd-prhd > .bp-lead').left),"
                   " [r('.bd-prref').right, r('.bd-prsz').right].map(x => Math.round(x - r('.bd-prm').right)), r('.bd-prsz').top >= r('.bd-prref').bottom,"
                   " Math.abs(r(':scope > .bd-prhd > .bp-lead').top - r('.bd-prref').top) < 8]; })(document.querySelector('#pr-412 > h2'))")
        self.assertEqual(geo[:2], [True, True], "the chevron is not under the number")
        self.assertEqual(geo[2], 0, "the lead doesn't start under the title")
        self.assertEqual(geo[3], [0, 0], "the branches and sizes don't end where the meter does")
        self.assertEqual(geo[4:], [True, True], "the sizes are not under the branches, beside the lead")
        # scrolled into the findings: the title row and the toolbar stick; the header went under them
        a.ev(into)
        a.wait_for(f"{bar}.classList.contains('stuck')")
        h2, hd, tb = a.ev(parts)
        self.assertEqual([h2[0], tb[0]], [top_h, h2[1]])
        self.assertLessEqual(hd[1], tb[0])
        self.assertTrue(a.ev(f"(r => document.elementFromPoint(r.left + 40, r.top + r.height / 2)?.closest('.bd-ftb') === {bar})({bar}.getBoundingClientRect())"))
        # the fold chevron under the number would draw over the stuck toolbar's All: it goes, and comes back at the top
        chev = "document.querySelector('#pr-412 > h2 .bd-prchev')"
        a.wait_for(f"{chev}.classList.contains('off')")
        self.assertEqual(a.ev(f"getComputedStyle({chev}).pointerEvents"), "none")
        a.ev("scrollTo({top: 0, behavior: 'instant'})")
        a.wait_for(f"!{chev}.classList.contains('off')")
        a.ev(into)
        a.wait_for(f"{bar}.classList.contains('stuck') && {chev}.classList.contains('off')")
        # a view picked from the stuck toolbar keeps it there and starts the new view right under it
        a.ev(f"{bar}.querySelector('[data-v=checklist]').click()")
        self.assertEqual(a.ev(f"(r => [Math.round(r.top), document.querySelector('#cl-t412').getBoundingClientRect().top - r.bottom <= 14])({bar}.getBoundingClientRect())"), [tb[0], True])
        # past the section, its header leaves with it
        a.ev("document.querySelector('#pr-415').scrollIntoView({behavior: 'instant'})")
        self.assertLess(a.ev(f"{bar}.getBoundingClientRect().bottom"), a.ev("document.querySelector('#pr-415').getBoundingClientRect().top + 1"))
        # a phone: the lead, then the branches and the sizes, stacked on one left edge; the title row and toolbar stick
        a.browser.call("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True}, session=a.session)
        a.ev("BP.findingsView('pr-412', 'merged')")
        a.ev("scrollTo({top: 0, behavior: 'instant'})")
        self.assertEqual(a.ev("(r => [r('.bd-prref').top >= r(':scope > .bd-prhd > .bp-lead').bottom, r('.bd-prsz').top >= r('.bd-prref').bottom, Math.round(r('.bd-prref').left - r(':scope > .bd-prhd > .bp-lead').left)])"
                              "(s => document.querySelector('#pr-412').querySelector(s).getBoundingClientRect())"), [True, True, 0])
        a.ev(into)
        top_h = a.ev("Math.round(parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--bar-h')))")
        a.wait_for(f"{bar}.classList.contains('stuck')")
        h2, hd, tb = a.ev(parts)
        self.assertEqual([h2[0], tb[0]], [top_h, h2[1]])
        self.assertLessEqual(hd[1], h2[1], "the header stuck on a phone")

    def test_a_long_branch_name_ends_in_its_column_beside_the_lead(self) -> None:
        a = self.open(self.url)
        a.ev("(s => { s.querySelector('.bd-prref code.hd').textContent = 'feature/ACME-782-flutter-standalone-checkout-flow';"
             " s.querySelector('.bd-prhd > .bp-lead').textContent = 'Two things to fix before merge: the cart total after sign-in and the "
             "commented-out retry in the checkout client, then rerun the suite and fix CI. 3 major, 1 minor, 1 nit.'; })(document.querySelector('#pr-412'))")
        hits = ("(s => { const a = s.querySelector('.bd-prhd > .bp-lead').getBoundingClientRect(), hd = s.querySelector('.bd-prref code.hd');"
                " return [[...s.querySelectorAll('.bd-prref code, .bd-prchip')].filter(e => { const b = e.getBoundingClientRect();"
                " return b.left < a.right && b.right > a.left && b.top < a.bottom && b.bottom > a.top; }).length,"
                " hd.scrollWidth > hd.clientWidth, s.querySelector('.bd-prref').getBoundingClientRect().right <= s.querySelector('.bd-prhd').getBoundingClientRect().right]; })"
                "(document.querySelector('#pr-412'))")
        for w in (1440, 1100, 900, 700):
            a.browser.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=a.session)
            self.assertEqual(a.ev(hits), [0, True, True], f"at {w}px the branches draw over the lead or don't end in …")

    def test_more_details_shows_the_finding_then_its_code(self) -> None:
        a = self.open(self.url)
        a.ev("BP.findingsView('pr-412', 'checklist')")
        a.ev(f"{OPEN}({TIER_ROW})")
        self.assertEqual(a.ev(f"{TIER_ROW}.querySelectorAll('.bd-xf').length"), 0, "drawn before the details showed")
        a.ev(f"{TIER_ROW}.querySelector('.pv-more').click()")
        xf = f"{TIER_ROW}.querySelector('.bd-dets .bd-xf')"
        self.assertEqual(a.ev(f"{xf}.querySelector('.bd-fh .p').textContent"), "src/pricing/tiers.ts")
        self.assertTrue(a.ev(f"{xf}.querySelector('.bd-ln.hit[data-n=\"17\"]').checkVisibility()"))
        self.assertEqual(a.ev(f"[...{xf}.querySelectorAll('.bd-ln')].map(l => +l.dataset.n)"), list(range(14, 21)), "not ±3 lines around line 17")
        self.assertEqual(a.ev(f"[{xf}.querySelectorAll('.bd-cm').length, {xf}.querySelector('.bd-fh .bd-xgo').textContent]"), [0, "Open in Diff view"], "the code repeats the options")
        # a finding with no line: its details, no code
        a.ev(f"{OPEN}(document.querySelector('#item-t412-pr-claims'))")
        a.ev("document.querySelector('#item-t412-pr-claims .pv-more').click()")
        self.assertEqual(a.ev("(x => [x.querySelectorAll('.bd-xf').length, x.querySelector('.bd-dets .bp-cl-detail').checkVisibility()])(document.querySelector('#item-t412-pr-claims'))"), [0, True])
        # Open in Diff view: Diff, that comment focused in the diff's pane
        a.ev(f"{xf}.querySelector('.bd-xgo').click()")
        self.assertEqual(a.ev("[BP.findingsView('pr-412'), BP.diffState('diff-412').file]"), ["diff", "src/pricing/tiers.ts"])
        a.wait_for("(e => e.matches('#diff-diff-412 .bd-pane .bd-cm[data-ci=\"0\"]'))(document.activeElement)")

    def test_a_pin_in_the_finding_code_has_the_diff_key_and_shows_in_both(self) -> None:
        a = self.open(self.url)
        a.ev("BP.findingsView('pr-412', 'checklist')")
        a.ev(f"{OPEN}({TIER_ROW})")
        a.ev(f"{TIER_ROW}.querySelector('.pv-more').click()")
        key = "line:diff-412/src/pricing/tiers.ts:17"
        made = a.ev(f"BP.annotate({{type: 'pin', key: {json.dumps(key)}, note: 'Acme: inclusive bound'}})")
        self.assertEqual(made["target"]["key"], key)
        self.assertIn("item:t412/tier-boundary", made["up"], "pinned on the diff's line, not the one under the finding")
        pin = "(p => !!p && !p.hidden && !p.classList.contains('away'))(document.querySelector('.bd-ann-pin'))"
        a.wait_for(pin)
        a.ev("BP.findingsView('pr-412', 'diff')")
        self.assertTrue(a.ev("BP.openCode('diff-412', 'src/pricing/tiers.ts', 17)"))   # the line may sit below the pane's fold
        on = "(r => { const p = document.querySelector('.bd-ann-pin').getBoundingClientRect(); return p.top >= r.top - 40 && p.top <= r.bottom; })"
        a.wait_for(f"{pin} && {on}(document.querySelector('#diff-diff-412 .bd-ln[data-n=\"17\"]').getBoundingClientRect())")
        a.ev("BP.findingsView('pr-412', 'checklist')")   # back: on the line under the open finding
        a.wait_for(f"{pin} && {on}({TIER_ROW}.querySelector('.bd-xf .bd-ln[data-n=\"17\"]').getBoundingClientRect())")
        a.ev("BP.findingsView('pr-412', 'merged')")   # and on the same line in Merged, where the finding is open too
        a.wait_for(f"{pin} && {on}(document.querySelector('#pr-412 .bd-mx[data-ci=\"0\"] .bd-ln[data-n=\"17\"]').getBoundingClientRect())")

    def test_links_into_the_hidden_view_show_it(self) -> None:
        a = self.open(self.url)
        # in Merged, an item link scrolls to its row there and the view stays
        a.ev("location.hash = '#item-t412-float-cents'")
        a.wait_for("(r => r.top > 0 && r.bottom < innerHeight)(document.querySelector('#pr-412 .bd-mrow[data-item=\"t412/float-cents\"]').getBoundingClientRect())")
        self.assertEqual(a.ev("BP.findingsView('pr-412')"), "merged")
        self.assertTrue(a.ev("BP.openComment('diff-412', 0)"))
        self.assertEqual(a.ev("[BP.findingsView('pr-412'), BP.findingsView('pr-415')]"), ["diff", "merged"])
        self.assertEqual(self.shows(a, "#diff-diff-412 .bd-pane .bd-cm"), [True])
        a.ev("location.hash = '#item-t412-tier-boundary'")
        a.wait_for("BP.findingsView('pr-412') === 'checklist' && document.querySelector('#item-t412-tier-boundary').classList.contains('open')")
        self.assertTrue(a.ev("BP.openCode('diff-415', 'src/orders/charge.ts', 17)"))
        self.assertEqual(a.ev("BP.findingsView('pr-415')"), "diff")
        self.assertIsNone(a.ev("localStorage.getItem('bluedoc:findings-view')"), "a link changed the remembered pick")
        # a link to a finding the filter hides shows every finding
        a.ev("BP.choose('t412/float-cents', 'fix'); BP.findingsFilter('pr-412', 'open')")
        a.ev("location.hash = '#item-t412-float-cents'")
        a.wait_for("BP.findingsFilter('pr-412') === 'all' && document.querySelector('#item-t412-float-cents').checkVisibility()")


FIT = "acme-fit-design.bluedoc.json"   # the design example: a phone flow with links, board id `main`


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class BoardDrafts(ChromePage):
    """A design board's edits are drafts in reader state (bd/link-edit, bd/move): a link edit or a moved screen shows at
    once, stays in state.db (a reload, cleared site data, another browser profile), goes with Request changes as a
    `link:` or `layout:main` item with a ready `build.py patch` command, and is resolved once the doc has it. A draft
    whose link a newer rev changed some other way is stale, and the board follows the rev."""

    def setUp(self) -> None:
        super().setUp()
        self.doc = self.docs / FIT
        self.url = self.server.url_for(self.doc)

    def edits(self, tab: Tab, opts: dict | None = None) -> dict:
        tab.wait_for("!!BP.boardEdit()")
        return tab.ev(f"BP.boardEdit({json.dumps(opts) if opts else ''})")

    def stored_drafts(self) -> list:
        out = [json.loads(v) for k, v in self.state(self.url).items() if k.startswith("__ann:")]
        return [a for a in out if a.get("type") in ("link", "layout")]

    def drag(self, tab: Tab, sel: str, dx: float, dy: float) -> None:
        """A mouse drag from the left of sel's box, dx, dy CSS px, in 8 moves, once the board stops moving that box (it
        fits itself again while the screens load, until the reader touches it)."""
        at = f"(r => [r.left + 12, r.top + r.height / 2])(document.querySelector({json.dumps(sel)}).getBoundingClientRect())"
        def still() -> list | None:
            p = tab.ev(at)
            time.sleep(0.25)
            return p if tab.ev(at) == p else None
        x, y = until(still)
        def mouse(kind: str, mx: float, my: float, buttons: int) -> None:
            tab.browser.call("Input.dispatchMouseEvent", {"type": kind, "x": mx, "y": my, "button": "left", "buttons": buttons, "clickCount": 1},
                             tab.session)
        mouse("mousePressed", x, y, 1)
        for i in range(1, 9):
            mouse("mouseMoved", x + dx * i / 8, y + dy * i / 8, 1)
            time.sleep(0.03)
        mouse("mouseReleased", x + dx, y + dy, 0)

    def test_a_moved_screen_is_a_layout_draft_until_the_doc_has_it(self) -> None:
        a = self.open(self.url)
        was, src = self.edits(a)["positions"]["login"], self.doc.read_bytes()
        a.ev("BP.board({fit: true})")
        self.drag(a, ".bd-ab[data-ab=login] .bd-ab-t", 40, 30)
        now = a.wait_for(f"(p => (p[0] !== {was[0]} || p[1] !== {was[1]}) && p)(BP.boardEdit().positions.login)")
        drafts = self.edits(a)["drafts"]
        self.assertEqual([(d["key"], d["status"], d["positions"]) for d in drafts], [("layout:main", "pending", {"login": now})])
        # reader state, not the doc: kept across a reload, cleared site data and another browser profile
        self.assertTrue(until(self.stored_drafts), "the move never reached state.db")
        self.assertEqual(self.doc.read_bytes(), src, "a move wrote the doc")
        a.go(self.base + self.url)
        self.assertEqual(self.edits(a)["positions"]["login"], now)
        a.ev("localStorage.clear()")
        a.go(self.base + self.url)
        self.assertEqual(self.edits(a)["positions"]["login"], now)
        other = Browser()
        try:
            b = Tab(other)
            b.go(self.base + self.url)
            self.assertEqual(self.edits(b)["positions"]["login"], now)
        finally:
            other.close()
        # Request changes: one `layout:main` item with the command that writes it
        self.send_changes(a, "Comments · 1")
        md = self.reply(self.doc)
        self.assertIn(f"- ({drafts[0]['id']}) `layout:main` Move 1 screen: ", md)
        self.assertIn(f"build.py patch {FIT} layout:main --json '{json.dumps({'login': now}, separators=(',', ':'))}'", md)
        # the agent writes the place: on the next load the draft is resolved, applied in the new rev, and nothing moves
        r = self.tmp.run("build.py", "patch", self.doc, "layout:main", "--json", json.dumps({"login": now}))
        self.assertEqual(r.returncode, 0, r.stderr)
        a.go(self.base + self.url)
        st = self.edits(a)
        self.assertEqual(st["positions"]["login"], now)
        mine = [x for x in a.ev("BP.annotations()") if x["id"] == drafts[0]["id"]]
        self.assertEqual([(x["status"], x.get("resolvedBy")) for x in mine], [("resolved", "rev")])

    def test_a_link_draft_shows_in_present_and_clears_once_a_rev_has_it(self) -> None:
        a = self.open(self.url)
        self.edits(a)
        link = a.ev("BP.board().links.find(l => l.from === 'today' && l.kind === 'push' && l.to !== 'settings')")
        key = f"link:today/{link['el']}"
        drafts = self.edits(a, {"link": {"key": key, "to": "settings", "kind": "modal"}})["drafts"]
        self.assertEqual([(d["key"], d["link"]["op"], d["link"]["to"], d["link"]["kind"], d["link"]["base"]["to"]) for d in drafts],
                         [(key, "set", "settings", "modal", link["to"])])
        shown = a.ev(f"BP.board().links.find(l => l.key === {json.dumps(key)})")
        self.assertEqual((shown["to"], shown["kind"], shown["draft"]), ("settings", "modal", drafts[0]["id"]))
        # Present follows the draft at once
        a.ev("BP.board({present: 'today'})")
        a.ev(f"BP.board({{tap: {json.dumps(link['el'])}}})")
        self.assertEqual(a.wait_for("(p => p && p.screen !== 'today' && p.screen)(BP.board().presented)"), "settings")
        a.ev("BP.board({present: false})")
        # kept across a reload; the reply's command makes it
        self.assertTrue(until(self.stored_drafts), "the link draft never reached state.db")
        a.go(self.base + self.url)
        self.assertEqual(a.ev(f"BP.board().links.find(l => l.key === {json.dumps(key)}).draft"), drafts[0]["id"])
        md = a.ev("BP.changesPayload().markdown")
        self.assertIn(f"- ({drafts[0]['id']}) `{key}` Change link Today › ", md)
        self.assertIn(f"build.py patch {FIT} {key} --set to=settings --set kind=modal", md)
        # the agent's rev has the link: the draft is resolved and the board shows the rev's link
        r = self.tmp.run("build.py", "patch", self.doc, key, "--set", "to=settings", "--set", "kind=modal")
        self.assertEqual(r.returncode, 0, r.stderr)
        a.go(self.base + self.url)
        shown = a.ev(f"BP.board().links.find(l => l.key === {json.dumps(key)})")
        self.assertEqual((shown["to"], shown["kind"], shown["draft"]), ("settings", "modal", None))
        mine = [x for x in a.ev("BP.annotations()") if x["id"] == drafts[0]["id"]]
        self.assertEqual([(x["status"], x.get("resolvedBy")) for x in mine], [("resolved", "rev")])

    def test_a_draft_whose_link_a_newer_rev_changed_is_stale(self) -> None:
        a = self.open(self.url)
        self.edits(a)
        link = a.ev("BP.board().links.find(l => l.from === 'today' && l.kind === 'push' && l.to !== 'settings' && l.to !== 'profile')")
        key = f"link:today/{link['el']}"
        did = self.edits(a, {"link": {"key": key, "to": "settings"}})["drafts"][0]["id"]
        self.assertTrue(until(self.stored_drafts))
        r = self.tmp.run("build.py", "patch", self.doc, key, "--set", "to=profile")
        self.assertEqual(r.returncode, 0, r.stderr)
        a.go(self.base + self.url)
        self.assertEqual([(d["id"], d["status"], d["stale"]) for d in self.edits(a)["drafts"]], [(did, "pending", True)])
        shown = a.ev(f"BP.board().links.find(l => l.key === {json.dumps(key)})")
        self.assertEqual((shown["to"], shown["draft"]), ("profile", None), "the board follows the rev, not the stale draft")
        a.ev(f"BP.comments({{open: true}})")
        self.assertIn("Stale", a.wait_for(f"document.querySelector('.bd-cs-c[data-id={did}]')?.textContent"))


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class ReaderName(ChromePage):
    """The reader renames a doc and picks its emoji on the page (rt/name): the h1 on a doc page, the h1 in a board's Brief
    pane (the app bar shows them as the doc menu's key). Enter saves `__title`, Esc restores; the picker's search and
    Enter save `__emoji`; both hold through a reload, show in the tab and the home index, and never in a reply or the
    doc's JSON. The picker's reset items bring the doc's own back. ?rev= shows them as text."""

    def keys(self, t: Tab, key: str, code: int) -> None:
        for kind in ("keyDown", "keyUp"):
            self.browser.call("Input.dispatchKeyEvent", {"type": kind, "key": key, "code": key, "windowsVirtualKeyCode": code,
                                                         **({"text": "\r"} if key == "Enter" and kind == "keyDown" else {})}, t.session)

    def rename(self, t: Tab, sel: str, title: str, emoji_search: str) -> None:
        t.ev(f"document.querySelector({json.dumps(sel + ' .bd-tt')}).click()")
        self.assertTrue(t.ev(f"document.querySelector({json.dumps(sel + ' .bd-tt')}).isContentEditable"))
        self.browser.call("Input.insertText", {"text": title}, t.session)
        self.keys(t, "Enter", 13)
        t.ev(f"document.querySelector({json.dumps(sel + ' button.bd-emo')}).click()")
        self.assertEqual(t.ev("document.activeElement === document.querySelector('.bd-emop input')"), True)
        self.browser.call("Input.insertText", {"text": emoji_search}, t.session)
        self.keys(t, "Enter", 13)

    def card(self, doc: Path) -> dict:
        return next(d for d in self.server.docs() if d["path"] == doc.name)

    def stored(self, url: str) -> dict:
        return {k: v for k, v in self.state(url).items() if k in ("__title", "__emoji")}

    def test_a_plan_renamed_in_its_header(self) -> None:
        url, raw = self.server.url_for(self.plan), self.plan.read_bytes()
        t = self.open(url)
        self.assertEqual(t.ev("document.querySelector('.bd-head h1').textContent"), "📋Acme Shop: saved carts")
        self.rename(t, ".bd-head h1", "Acme carts", "cart")
        self.assertEqual(until(lambda: self.stored(url) if len(self.stored(url)) == 2 else None), {"__title": "Acme carts", "__emoji": "🛒"})
        # Esc restores what was there
        t.ev("document.querySelector('.bd-head h1 .bd-tt').click()")
        self.browser.call("Input.insertText", {"text": "Not kept"}, t.session)
        self.keys(t, "Escape", 27)
        t.go(self.base + url)
        self.assertEqual(t.ev("[document.title, document.querySelector('.bd-head h1').textContent, document.querySelector('.bd-crumb').textContent]"),
                         ["Acme carts · bluedoc", "🛒Acme carts", "/🛒Acme carts"])
        self.assertEqual(t.ev("document.querySelector('.bd-head h1 .bd-tt').title"), "Rename (F2). Doc title: Acme Shop: saved carts")
        card = self.card(self.plan)
        self.assertEqual((card["title"], card["docTitle"], card["emoji"]), ("Acme carts", "Acme Shop: saved carts", "🛒"))
        replies = t.ev("[BP.progressMarkdown(), JSON.stringify(BP.approvePayload()), JSON.stringify(BP.changesPayload())]")
        self.assertEqual([r for r in replies if "Acme carts" in r], [], "a reply names the reader's title")
        self.assertEqual(self.plan.read_bytes(), raw)
        # ?rev= shows them as text
        t.go(f"{self.base}{url}?rev=1")
        self.assertEqual(t.ev("[document.querySelector('.bd-head h1').textContent, document.querySelectorAll('button.bd-emo, .bd-tt[tabindex]').length]"),
                         ["🛒Acme carts", 0])
        # the picker's reset items bring the doc's own back
        t.go(self.base + url)
        for _ in range(2):
            t.ev("document.querySelector('.bd-head h1 button.bd-emo').click()")
            t.ev("document.querySelector('.bd-emop .rs button').click()")
        self.assertEqual(t.ev("document.querySelector('.bd-head h1').textContent"), "📋Acme Shop: saved carts")
        self.assertEqual(until(lambda: not self.stored(url) and "reset"), "reset")
        self.assertEqual(self.browser.errors, [])

    def test_a_board_renamed_in_its_brief(self) -> None:
        doc = self.docs / FIT
        url = self.server.url_for(doc)
        t = self.open(url)
        t.ev("BP.sidebar({section: 'brief'})")
        t.wait_for("!document.getElementById('bd-sp-brief').hidden && BP.board().panel")
        self.rename(t, "#bd-sp-brief .bd-head h1", "Acme Fit: onboarding", "rocket")
        self.assertEqual(until(lambda: self.stored(url) if len(self.stored(url)) == 2 else None), {"__title": "Acme Fit: onboarding", "__emoji": "🚀"})
        t.go(self.base + url)
        self.assertEqual(t.ev("[document.title, document.querySelector('.bd-crumb').textContent]"), ["Acme Fit: onboarding · bluedoc", "/🚀Acme Fit: onboarding"])
        self.assertEqual(self.card(doc)["emoji"], "🚀")
        self.assertEqual(self.browser.errors, [])


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class Archive(ChromePage):
    """The reader archives a doc from its page's ⋯ menu, a home row's Archive or a home card's ⋯ menu (rt/archive): reader
    state `__archived` {at, rev}, never in a reply or the doc's JSON. The page shows a banner with Unarchive and an
    Archived chip; the home page leaves the doc out of its views, counts and Statistics, the Archived status lists it, and
    a search or filter that hides it says so (Show them). A rev the agent writes brings it back, said once on the page.
    An approved plan with every step done and every check ticked offers "All done · Archive it?" on its page and card;
    Not now holds until the next rev."""

    MENU = "document.querySelector('.bd-docm')"

    def setUp(self) -> None:
        super().setUp()
        for p in self.docs.glob("*.bluedoc.json"):   # edited today: the home table opens Today, not Older
            os.utime(p)
        self.server.indexed(fresh=True)   # the index has the new mtimes before a home page asks for them

    def home(self, query: str = "") -> Tab:
        status, raw = self.server.req("POST", "/__bluedoc/unlock", b"{}", {"Content-Type": "application/json", "X-Bluedoc": "1"})
        self.assertEqual(status, 200, raw)
        t = Tab(self.browser)
        self.browser.call("Page.navigate", {"url": f"{self.base}/?key={json.loads(raw)['token']}" + (f"&{query}" if query else "")}, t.session)
        t.wait_for("document.readyState === 'complete' && !!document.querySelector('.bd-fc')")
        return t

    ALL = "+document.querySelector('.bd-side .bd-ni[aria-current] .c').textContent"

    def row(self, url: str) -> str:
        """JS for the home table's row of the doc at url."""
        return f"document.querySelector('.bd-r[data-href=\"{url}\"]')"

    def by_type(self, t: Tab) -> str:
        """Statistics' By type count, through the sidebar and back."""
        t.ev("[...document.querySelectorAll('.bd-side .bd-ni')].find(b => b.textContent === 'Statistics').click()")
        n = t.wait_for("document.querySelectorAll('.bd-w-head .r')[2]?.textContent")
        t.ev("history.back()")
        t.wait_for("location.pathname === '/' && !!document.querySelector('.bd-fc')")
        return n

    def cards(self, t: Tab) -> None:
        """Cards in the toolbar: this origin's home shows cards from now on."""
        t.ev("[...document.querySelectorAll('.bd-sec-head [role=radiogroup] button')].find(b => b.textContent === 'Cards').click()")
        t.wait_for("!!document.querySelector('.bd-grid')")

    def archived(self, url: str) -> dict | None:
        v = self.state(url).get("__archived")
        return json.loads(v) if v else None

    def test_archive_from_the_page_and_back_with_a_new_rev(self) -> None:
        url, raw = self.server.url_for(self.plan), self.plan.read_bytes()
        t = self.open(url)
        t.ev(f"{self.MENU}.querySelector('.bd-ibtn').click()")
        # ⋮ holds Export's rows (above a phone), then Archive
        arc = f"{self.MENU}.querySelector('[role=menuitem]:not(.bd-desk, .bd-ph-only)')"
        self.assertEqual(t.ev(f"{arc}.textContent"), "Archive")
        # its right end, over the right tray's keys, takes the pointer: the open menu sits above the bar's trays
        self.assertEqual(t.ev(f"(r => !!document.elementFromPoint(r.right - 8, r.top + r.height / 2).closest('.bd-docm'))({arc}.getBoundingClientRect())"), True)
        t.ev(f"{arc}.click()")
        self.toast(t, "archived")
        self.assertEqual(until(lambda: (self.archived(url) or {}).get("rev")), "1")
        t.go(self.base + url)
        self.assertRegex(t.ev("document.querySelector('.bd-revbar.arc').textContent"), r"^Archived on \d+ \w+ · it's hidden from the home page's views\.Unarchive$")
        self.assertEqual(t.ev("document.querySelector('.bd-planchip.arc').hidden"), False)
        replies = t.ev("[BP.progressMarkdown(), JSON.stringify(BP.approvePayload()), JSON.stringify(BP.changesPayload())]")
        self.assertEqual([r for r in replies if "rchive" in r], [], "a reply mentions the archive")
        self.assertEqual(self.plan.read_bytes(), raw)
        # Unarchive in the banner
        t.ev("document.querySelector('.bd-revbar.arc .bp-btn').click()")
        self.assertEqual(until(lambda: self.archived(url) is None and "gone"), "gone")
        self.assertEqual(t.ev("[document.querySelectorAll('.bd-revbar.arc').length, document.querySelector('.bd-planchip.arc').hidden]"), [0, True])
        # archived again, then the agent writes rev 2: back, said once
        t.ev(f"{self.MENU}.querySelector('[role=menuitem]:not(.bd-desk, .bd-ph-only)').click()")
        self.assertEqual(until(lambda: (self.archived(url) or {}).get("rev")), "1")
        r = self.tmp.run("build.py", "patch", self.plan, "step:steps/0/table", "--set", "status=done", "--change", "Acme: the table is in.")
        self.assertEqual(r.returncode, 0, r.stderr)
        t.go(self.base + url)
        self.assertEqual(t.ev("document.querySelector('.bd-revbar.arc').textContent"), "Back from the archive: rev 2 changed it.")
        self.assertEqual(until(lambda: self.archived(url) is None and "dropped"), "dropped")
        t.go(self.base + url)
        self.assertEqual(t.ev("document.querySelectorAll('.bd-revbar.arc').length"), 0)
        # an earlier revision has no menu
        t.go(f"{self.base}{url}?rev=1")
        self.assertEqual(t.ev(f"!!{self.MENU}"), False)
        self.assertEqual(self.browser.errors, [])

    def test_the_home_page_hides_archived_docs_and_says_so(self) -> None:
        url = self.server.url_for(self.plan)
        t = self.home()
        before, docs = t.wait_for(self.ALL), self.by_type(t)
        # archive from the plan's open row
        t.ev(f"{self.row(url)}.click()")
        t.wait_for("!!document.querySelector('.bd-rx')")
        t.ev("[...document.querySelectorAll('.bd-rx button')].find(b => b.textContent === 'Archive').click()")
        t.wait_for(f"!{self.row(url)}")
        self.assertEqual((self.archived(url) or {}).get("rev"), "1")
        self.assertEqual(t.ev(self.ALL), before - 1)
        self.assertIn("Undo", t.ev("document.querySelector('.bd-toast').textContent"))
        self.assertEqual(self.by_type(t), f"{int(docs.split()[0]) - 1} docs")
        # a search and a type filter that would show it say so; Show them lists it with an Archived badge
        t = self.home("q=saved+carts&t=plan")
        self.assertEqual(t.wait_for("document.querySelector('.bd-empty .bd-ahint-x')?.textContent"), "1 archived doc does · Show them")
        t.ev("document.querySelector('.bd-empty .bd-ahint-x button').click()")
        t.wait_for(f"!!{self.row(url)}")
        self.assertEqual(t.ev(f"[{self.row(url)}.querySelector('.c-st').textContent, location.search]"), ["Archived", "?q=saved+carts&t=plan&s=archived"])
        # clearing Status goes back to the search as it was
        t.ev("document.querySelector('.bd-sec-head [aria-label=\"Clear Status\"]').click()")
        t.wait_for("location.search === '?q=saved+carts&t=plan'")
        # under the results when other docs match: a search for Acme
        t = self.home("q=acme")
        self.assertEqual(t.wait_for("document.querySelector('.bd-ahint').textContent"), "1 archived doc matches·Show them")
        # unarchive from its card's ⋯ menu in the Archived view, dimmed: back in every count, the line gone
        t = self.home("s=archived")
        self.cards(t)
        card = f"[...document.querySelectorAll('.bd-cw')].find(w => w.querySelector('a').getAttribute('href') === {json.dumps(url)})"
        t.wait_for(f"!!{card}")
        self.assertEqual(t.ev(f"[{card}.classList.contains('arch'), {card}.querySelector('.bd-pill.st').textContent]"), [True, "Archived"])
        t.ev(f"{card}.querySelector('.bd-cm-b').click()")
        self.assertEqual(t.wait_for("document.querySelector('.bd-cm-m [role=menuitem]')?.textContent"), "Unarchive")
        t.ev("document.querySelector('.bd-cm-m [role=menuitem]').click()")
        self.assertEqual(until(lambda: self.archived(url) is None and "gone"), "gone")
        t = self.home("q=acme")
        self.assertEqual(t.ev("document.querySelector('.bd-ahint').textContent"), "")
        t = self.home()
        self.assertEqual(t.wait_for(self.ALL), before)
        self.assertEqual(self.browser.errors, [])

    def test_a_plan_all_done_offers_archive(self) -> None:
        url = self.server.url_for(self.plan)
        html = self.server.req("GET", url)[1].decode()
        seed = json.loads(html.split('id="bp-state">', 1)[1].split("</script>", 1)[0])
        body = {"path": url, "rev": "1", "docHash": seed["docHash"], "decision": "approved", "answers": [], "annotations": [],
                "at": "2026-01-01T00:00:00Z", "markdown": "# Plan approved: Acme\n"}
        self.assertEqual(self.server.req("POST", "/__bluedoc/approve", json.dumps(body).encode(), {"Content-Type": "application/json", "X-Bluedoc": "1"})[0], 200)
        doc = json.loads(self.plan.read_text(encoding="utf-8"))
        steps = next(b for s in doc["sections"] for b in s.get("blocks") or [] if b.get("type") == "steps")
        for i, s in enumerate(steps["items"]):
            r = self.tmp.run("build.py", "patch", self.plan, f"step:steps/0/{s['id']}", "--set", "status=done", *(["--no-bump"] if i else ["--change", "Acme: all steps in."]))
            self.assertEqual(r.returncode, 0, r.stderr)
        t = self.open(url)
        self.assertEqual(t.ev("document.querySelectorAll('.bd-revbar.arc.sug').length"), 0, "offered before every check is ticked")
        checks = next(b for s in doc["sections"] for b in s.get("blocks") or [] if b.get("type") == "checklist" and b["id"] == "checks")
        for it in checks["items"]:
            t.ev(f"document.querySelector('#item-checks-{it['id']} input[type=checkbox]').click()")
        self.assertEqual(t.wait_for("document.querySelector('.bd-revbar.arc.sug')?.textContent"), "All done · Archive it?ArchiveNot now")
        # its keys sit at the strip's right end, as the revision strip's do: Not now ends at the row's padding
        gap = t.ev("(() => { const i = document.querySelector('.bd-revbar.arc.sug .in'), b = i.lastElementChild;"
                   " return i.getBoundingClientRect().right - parseFloat(getComputedStyle(i).paddingRight) - b.getBoundingClientRect().right; })()")
        self.assertLess(abs(gap), 1.5, gap)
        # Not now holds for this rev, on the page and the card
        t.ev("document.querySelector('.bd-revbar.arc.sug .bp-btn:last-child').click()")
        self.assertEqual(until(lambda: self.state(url).get("__archive-later")), "2")
        t.go(self.base + url)
        self.assertEqual(t.ev("document.querySelectorAll('.bd-revbar.arc.sug').length"), 0)
        h = self.home()
        self.cards(h)
        self.assertEqual(h.ev("document.querySelectorAll('.bd-sug').length"), 0)
        # without it the card offers it too; Archive there archives
        body = json.dumps({"path": url, "import": False, "ops": [["__archive-later", None]]}).encode()
        self.assertEqual(self.server.req("PUT", "/__bluedoc/state", body, {"Content-Type": "application/json", "X-Bluedoc": "1", "Origin": self.base})[0], 200)
        h = self.home()
        self.assertEqual(h.wait_for("document.querySelector('.bd-sug')?.textContent"), "All done · Archive it?ArchiveNot now")
        h.ev("document.querySelector('.bd-sug button').click()")
        self.assertEqual(until(lambda: (self.archived(url) or {}).get("rev")), "2")
        h.wait_for("!document.querySelector('.bd-sug')")
        self.assertEqual(self.browser.errors, [])


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class NarrowWindow(ChromePage):
    """A doc's column fills its room, between the window's 6 px edges and the docked panes. Each docked pane takes a handle on the
    edge it shares with the page: dragging it widens or narrows the pane, the page takes what is left, the pane stays
    docked (the page keeps READ_W), and the width is kept."""

    COL = "Math.round(document.querySelector('.bd-shell > main').getBoundingClientRect().width)"
    ROOM = "(s => document.documentElement.clientWidth - parseFloat(s.getPropertyValue('--room-l')) - parseFloat(s.getPropertyValue('--room-r')))(getComputedStyle(document.documentElement))"
    PANE = "Math.round(document.querySelector('{}').getBoundingClientRect().width)"
    DOCKED = "document.documentElement.classList.contains('bd-lp-dock') && document.documentElement.classList.contains('bd-sp-dock')"

    def size(self, t: Tab, w: int) -> None:
        self.browser.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": 900, "deviceScaleFactor": 1, "mobile": False}, t.session)
        t.wait_for(f"innerWidth === {w}")

    def fills(self, t: Tab, pad: int) -> None:
        self.assertLessEqual(abs(t.ev(self.COL) - (t.ev(self.ROOM) - 2 * pad)), 1, "the column fills its room")

    def test_the_column_fills_its_room_at_any_window(self) -> None:
        t = self.open(self.server.url_for(self.plan))
        t.ev("BP.sidebar({open: false}), BP.contents({open: false})")
        # 700 px: the window's 6 px edges and the paddings (16 px from 900 px down)
        self.size(t, 700)
        t.wait_for(f"{self.COL} === document.documentElement.clientWidth - 12 - 32")
        # 1600 px, no pane docked: no handle, the column as wide as the room
        self.size(t, 1600)
        t.wait_for(f"{self.COL} > 1400")
        self.fills(t, 20)
        self.assertEqual(t.ev("[...document.querySelectorAll('.bd-rh')].map(h => getComputedStyle(h).display)"), ["none", "none"])
        # both panes docked: a handle on each pane's edge, the column fills what they leave
        t.ev("BP.sidebar({open: true}), BP.contents({open: true})")
        t.wait_for(self.DOCKED)
        time.sleep(0.4)
        self.fills(t, 20)
        self.assertEqual(t.ev("[...document.querySelectorAll('.bd-rh')].map(h => getComputedStyle(h).display)"), ["block", "block"])
        self.assertEqual(self.browser.errors, [])

    def drag(self, t: Tab, side: str, to: int) -> None:
        """Press a pane's handle (left or right), move the mouse to x = to, release: real pointer events. Waits first, so two
        drags in a row aren't a double press (which resets the width)."""
        time.sleep(0.4)
        x = self.handle_x(t, side)
        for kind, at in (("mousePressed", x), ("mouseMoved", (x + to) // 2), ("mouseMoved", to), ("mouseReleased", to)):
            self.browser.call("Input.dispatchMouseEvent", {"type": kind, "x": at, "y": 450, "button": "left", "buttons": 0 if kind == "mouseReleased" else 1,
                                                           "clickCount": 1}, t.session)
            time.sleep(0.05)

    def handle_x(self, t: Tab, side: str) -> int:
        return t.ev(f"(r => Math.round(r.left + r.width / 2))(document.querySelector('.bd-rh-{side}').getBoundingClientRect())")

    def test_a_handle_resizes_its_pane_and_the_column_takes_the_rest(self) -> None:
        t = self.open(self.server.url_for(self.plan))
        self.size(t, 1600)
        t.ev("BP.sidebar({open: true}), BP.contents({open: true})")
        t.wait_for(self.DOCKED)
        time.sleep(0.4)
        cp, sp, col = t.ev(self.PANE.format(".bp-side")), t.ev(self.PANE.format(".bd-sp")), t.ev(self.COL)
        # the right pane's handle 80 px left: that pane 80 px wider, the column 80 px narrower
        self.drag(t, "right", self.handle_x(t, "right") - 80)
        t.wait_for(f"Math.abs({self.PANE.format('.bd-sp')} - {sp + 80}) <= 2 && Math.abs({self.COL} - {col - 80}) <= 2")
        self.assertLessEqual(abs(t.ev("+localStorage.getItem('bluedoc:doc-right-w')") - (sp + 80)), 2)
        # the left pane's handle 60 px right: the Contents pane 60 px wider
        self.drag(t, "left", self.handle_x(t, "left") + 60)
        t.wait_for(f"Math.abs({self.PANE.format('.bp-side')} - {cp + 60}) <= 2 && Math.abs({self.COL} - {col - 140}) <= 2")
        self.fills(t, 20)
        # far right: the pane stops where the column keeps READ_W, and both stay docked
        self.drag(t, "left", 1500)
        t.wait_for(f"{self.COL} <= 642")
        self.assertGreaterEqual(t.ev(self.COL), 638)
        self.assertTrue(t.ev(self.DOCKED))
        # a reload keeps the widths
        cp2 = t.ev(self.PANE.format(".bp-side"))
        t.go(t.ev("location.href"))
        self.size(t, 1600)
        t.wait_for(f"Math.abs({self.PANE.format('.bp-side')} - {cp2}) <= 2 && Math.abs({self.PANE.format('.bd-sp')} - {sp + 80}) <= 2")
        self.assertEqual(self.browser.errors, [])


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class Drawings(ChromePage):
    """A drawing's strokes show while it is drawn; once saved only its pin stays, and hovering the pin or its card
    shows the strokes again."""

    INK = "[...document.querySelectorAll('.bd-ann-ink')].map(s => s.style.display !== 'none')"

    def mouse(self, tab: Tab, kind: str, x: float, y: float, buttons: int = 0) -> None:
        self.browser.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "buttons": buttons,
                                                       "clickCount": 1}, tab.session)

    def test_a_saved_drawing_leaves_its_pin_and_shows_on_hover(self) -> None:
        a = self.open(self.server.url_for(self.plan))
        x, y = a.ev("(r => [r.left + 20, r.bottom + 40])(document.querySelector('h1').getBoundingClientRect())")
        a.ev("BP.setMode('draw')")
        self.mouse(a, "mousePressed", x, y, 1)
        for i in range(1, 11):
            self.mouse(a, "mouseMoved", x + i * 25, y + i * 6, 1)
        self.mouse(a, "mouseReleased", x + 250, y + 60)
        a.wait_for("!!document.querySelector('.bd-cmp:not([hidden]) textarea')")
        a.wait_for(f"{self.INK}.join() === 'true'")   # the drawing in progress shows
        a.ev("(ta => { ta.value = 'Acme: circle the title'; ta.dispatchEvent(new Event('input', {bubbles: true})); })"
             "(document.querySelector('.bd-cmp textarea'))")
        a.ev("[...document.querySelectorAll('.bd-cmp .bp-btn.primary')].find(b => b.textContent === 'Save').click()")
        a.wait_for(f"{self.INK}.join() === 'false'")
        px, py = a.wait_for("(p => p && !p.hidden && (r => [r.left + r.width / 2, r.top + r.height / 2])(p.getBoundingClientRect()))"
                            "(document.querySelector('.bd-ann-pin'))")
        self.mouse(a, "mouseMoved", px, py)
        a.wait_for(f"{self.INK}.join() === 'true'")
        self.mouse(a, "mouseMoved", x, y + 200)
        a.wait_for(f"{self.INK}.join() === 'false'")
        cx, cy = a.ev("(r => [r.left + 40, r.top + 20])(document.querySelector('.bd-cs-c').getBoundingClientRect())")
        self.mouse(a, "mouseMoved", cx, cy)
        a.wait_for(f"{self.INK}.join() === 'true'")
        self.assertEqual(self.browser.errors, [])


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class Folds(ChromePage):
    """Every expand and collapse eases (fold): closing a question, its height runs through the values between open and
    shut over about 200 ms, and no inline style stays on its parts once it lands; with reduced motion it is at once."""

    # close an open question by its title, sample its height each frame for 400 ms, then read it once the fold landed
    CLOSE = """(async () => {
      const li = document.querySelector('#item-decisions-retention'), hs = [], t0 = performance.now();
      li.querySelector('.bp-cl-head').click();
      while (performance.now() - t0 < 400) { hs.push(Math.round(li.getBoundingClientRect().height)); await new Promise(r => requestAnimationFrame(r)); }
      await new Promise(r => setTimeout(r, 300));
      return { hs, open: li.classList.contains('open'), opts: li.querySelector('.bp-opts').checkVisibility(),
               styled: [...li.children].filter(e => e.style.length).length };
    })()"""

    def tab(self, motion: bool) -> Tab:
        status, raw = self.server.req("POST", "/__bluedoc/unlock", b"{}", {"Content-Type": "application/json", "X-Bluedoc": "1"})
        self.assertEqual(status, 200, raw)
        t = Tab(self.browser, motion)
        t.go(f"{self.base}{self.server.url_for(self.plan)}?key={json.loads(raw)['token']}")
        t.wait_for("document.querySelector('#item-decisions-retention').classList.contains('open')")
        time.sleep(0.3)   # the page settles before its folds ease
        return t

    def test_a_fold_eases_and_leaves_no_inline_style(self) -> None:
        r = self.tab(True).ev(self.CLOSE)
        hs, top, end = r["hs"], r["hs"][0], r["hs"][-1]
        self.assertGreater(top, end, "the question did not close")
        self.assertTrue(any(end < x < top for x in hs), f"no height between open and shut: {hs}")
        self.assertEqual([r["open"], r["opts"], r["styled"]], [False, False, 0])

    def test_reduced_motion_folds_at_once(self) -> None:
        r = self.tab(False).ev(self.CLOSE)
        self.assertEqual(len(set(r["hs"])), 1, f"it eased: {r['hs']}")
        self.assertEqual([r["open"], r["opts"], r["styled"]], [False, False, 0])
        self.assertEqual(self.browser.errors, [])


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class Reapprove(ChromePage):
    """A plan approved at rev 1 stays approved through a progress-only rev 2 (the chip says so), and its key offers
    Approve rev 2: once approved there, it reads Approved · rev 2."""
    KEY = "document.querySelector('.bd-anntb .bd-key.approve')"
    CHIP = "document.querySelector('.bd-planchip:not(.arc)').textContent.replace(/\\s+/g, ' ').trim()"

    def key(self, t: Tab) -> list:
        return t.ev(f"[{self.KEY}.disabled, {self.KEY}.textContent.trim()]")

    def approve(self, t: Tab) -> None:
        t.ev(f"{self.KEY}.click()")
        t.wait_for("(d => !!d && !d.querySelector('.ft .cp').hidden)(document.querySelector('.bd-approve[open]'))")   # connected: Send
        t.ev("document.querySelector('.bd-approve[open] .ft .pri').click()")
        self.toast(t, "approved")

    def test_a_progress_rev_can_be_approved_again(self) -> None:
        url = self.server.url_for(self.plan)
        t = self.open(url)
        t.wait_for(f"!!{self.KEY} && !{self.KEY}.disabled")
        self.assertGreater(t.ev("BP.acceptRecommended('decisions')"), 0)
        self.approve(t)
        t.wait_for(f"{self.KEY}.textContent.trim() === 'Approved · rev 1'")
        self.assertEqual(self.key(t), [True, "Approved · rev 1"])
        # the picks reach the server before the reload (the page sends its state after a short debounce)
        self.assertTrue(until(lambda: any("guests" in k for k in self.state(url))), "the picks never reached the server")
        # the agent marks a step done: progress only, so rev 1's approval carries to rev 2
        r = self.tmp.run("build.py", "patch", self.plan, "step:steps/0/table", "--set", "status=done", "--change", "Acme: the saved_carts table landed.")
        self.assertEqual(r.returncode, 0, r.stderr)
        t.go(f"{self.base}{url}")
        t.wait_for(f"{self.KEY}.textContent.trim() === 'Approve rev 2'")
        self.assertEqual(self.key(t), [False, "Approve rev 2"])
        self.assertEqual(t.ev(f"{self.KEY}._tip"), "You approved rev 1; rev 2 has changes since (progress only). Approve rev 2 too")
        self.assertEqual(t.ev(self.CHIP), "Approved · rev 1· progress in rev 2")   # textContent: the sub's gap is CSS
        self.approve(t)
        t.wait_for(f"{self.KEY}.textContent.trim() === 'Approved · rev 2'")
        self.assertEqual(self.key(t), [True, "Approved · rev 2"])
        self.assertEqual(t.ev(self.CHIP), "Approved · rev 2")
        ping = json.loads(self.server.req("GET", f"/__bluedoc/ping?path={quote(url)}", headers={"X-Bluedoc": "1"})[1])
        self.assertEqual((ping["approval"]["rev"], ping["approval"]["carried"]), ("2", False))
        # as the server seeds it, on a new load
        t.go(f"{self.base}{url}")
        t.wait_for(f"{self.KEY}.textContent.trim() === 'Approved · rev 2'")
        self.assertEqual(self.key(t), [True, "Approved · rev 2"])
        self.assertEqual(self.browser.errors, [])


class UrlKeptByAWiderFolder(unittest.TestCase):
    """st/url-move without a browser: registering a folder above a registered docs/ leaves its docs' URLs working."""

    def test_old_url_still_answers(self) -> None:
        tmp = TempHome()
        self.addCleanup(tmp.cleanup)
        docs = tmp.copy_examples("w/docs")
        plan = docs / "acme-saved-carts-plan.bluedoc.json"
        self.assertEqual(tmp.run("serve.py", "add", docs).returncode, 0)
        server = Server(tmp)
        server.start()
        self.addCleanup(server.stop)
        url = server.url_for(plan)
        self.assertEqual(tmp.run("serve.py", "add", tmp.dir / "w").returncode, 0)
        self.assertEqual(server.url_for(plan), url)
        self.assertEqual(server.req("GET", url)[0], 200)
        body = json.dumps({"path": url, "import": False, "ops": [[NOTE_KEY, "kept"]]}).encode()
        headers = {"Content-Type": "application/json", "X-Bluedoc": "1", "Origin": f"http://{server.host}"}
        self.assertEqual(server.req("PUT", "/__bluedoc/state", body, headers)[0], 200)
        self.assertEqual(sum(d["path"].endswith(plan.name) for d in server.docs()), 1, "the plan is listed twice")


if __name__ == "__main__":
    unittest.main()
