"""Design and presentation docs: the Acme Fit example, the board contract, screen-file lint, screen HTML in the
history, links, the flow layout, app icons, `new presentation`, and the screen route's framework fallback.

The example builds clean and its history holds its three revisions with one HTML entry per screen version. The contract
wants exactly one board with an artboard; the board's ids, devices, fidelity, variants, themes and frameworks are
checked. Each banned construct in a screen file is one ERROR. An edit to a screen file under the same rev is an edit
in place that changes the approval hash, and the old rev's HTML stays readable. Each link lint row (data-nav targets,
kinds, names, labels, entry, layout, reach) fires on a scratch board; `layout: "flow"` puts reached screens in depth
columns; each icon layer lint row fires, and layers join the revision and the approval hash. Every revision records
its links and the page gets them, with board-geo.js inlined only into design pages. Every revision also records, per
artboard, one hash of the local files its screen loads (`kit`: framework files, linked CSS and JS followed through
@import, url() and imports, inside the doc's folder only), so a kit-only edit marks every screen that loads it in the
compare view and the revision list, while a revision recorded before kit hashes marks nothing. `new design --target mobile
--icons` builds clean once filled in, and `new design --target presentation` is refused with a pointer to `new
presentation`. `new presentation` writes a three-slide deck in one column that builds clean once filled in; speaker
notes over 2 KB are an ERROR, and so is a phone artboard in a presentation, while a design may hold a slide. The bundled
deck, acme-fit-deck, is a presentation that builds clean: five hi-fi plain-kit slides in one column with notes, one
revision; `--deck` and GET /__bluedoc/deck make it one HTML file that plays offline (in headless Chrome over file://
with BLUEDOC_BROWSER_TESTS=1), or with Chrome a PDF of one 16:9 page per slide, and refuse other doc types; the page's
Export to… menu offers both. The server serves only screens and declared framework files, and wraps a screen whose
framework is missing in the plain kit with a notice; a HorizonUI or HeroUI screen carries its theme's scheme on <html>."""
from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import quote

from _support import EXAMPLES, Server, TempHome, load_json
from test_page_state import CHROME, Browser, ChromePage, Tab, until

import build

STEM = "acme-fit-design"
DOC = EXAMPLES / f"{STEM}.bluedoc.json"
SCREENS = EXAMPLES / f"{STEM}.design"


def errors(out: str) -> list[str]:
    return [l for l in out.splitlines() if l.startswith("ERROR")]


def warnings(out: str) -> list[str]:
    return [l for l in out.splitlines() if l.startswith("WARN")]


def board_of(doc: dict) -> dict:
    return next(b for b in build.all_blocks(doc) if b.get("type") == "board")


class DesignCase(unittest.TestCase):
    """A temp copy of the examples; check() validates the design example (or a changed copy of it) without history."""

    def setUp(self) -> None:
        self.tmp = TempHome()
        self.addCleanup(self.tmp.cleanup)
        self.docs = self.tmp.copy_examples()
        self.doc_path = self.docs / f"{STEM}.bluedoc.json"
        self.screens = self.docs / f"{STEM}.design"
        self.doc = load_json(self.doc_path)

    def write_doc(self, doc: dict) -> None:
        self.doc_path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def check(self, doc: dict | None = None):
        if doc is not None:
            self.write_doc(doc)
        return self.tmp.run("build.py", self.doc_path, "--check")


class Example(unittest.TestCase):
    def test_the_example_builds_clean(self) -> None:
        tmp = TempHome()
        self.addCleanup(tmp.cleanup)
        docs = tmp.copy_examples()
        r = tmp.run("build.py", docs / f"{STEM}.bluedoc.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0 error(s), 0 warning(s)", r.stderr)

    def test_example_shape(self) -> None:
        doc = load_json(DOC)
        self.assertEqual(doc["meta"]["type"], "design")
        board = board_of(doc)
        ids = [a["id"] for a in board["artboards"]]
        self.assertEqual(ids, ["watch-face", "login", "login-b", "today", "activity", "workouts", "workout", "profile",
                               "settings", "app-icon", "dashboard"])
        devices = {a["id"]: a["device"] for a in board["artboards"]}
        self.assertEqual(devices["watch-face"], "watch-round")
        self.assertEqual(devices["dashboard"], "browser")
        self.assertEqual(devices["app-icon"], "icons")
        self.assertEqual(board["entry"], ["login"])
        self.assertEqual([a["id"] for a in board["artboards"] if a.get("variantOf")], ["login-b"])
        # the example runs on what ships with bluedoc: the plain kit and HorizonUI, no reader framework
        used = {a.get("framework", board.get("framework", "plain")) for a in board["artboards"]}
        self.assertEqual(used, {"plain", "horizon"})
        self.assertFalse(board.get("frameworks"), "the example must need nothing the reader provides")
        for a in ids:
            if devices[a] == "icons":
                for layer in ("fg.svg", "mono.svg"):
                    self.assertTrue((SCREENS / a / layer).is_file(), f"no {layer} for {a}")
            else:
                self.assertTrue((SCREENS / f"{a}.html").is_file(), f"no screen file for {a}")

    def test_the_history_holds_three_revs_and_one_html_entry_per_screen_version(self) -> None:
        h = load_json(EXAMPLES / f"{STEM}.bluedoc.history.json")
        self.assertEqual([r["rev"] for r in h["revs"]], ["A", "B", "C"])
        screens = [r["screens"] for r in h["revs"]]
        versions = {v for s in screens for v in s.values()}
        self.assertEqual(set(h["html"]), versions, "the html pool holds exactly the screen versions the revs name")
        a, b, c = screens
        self.assertEqual(sorted(a), ["dashboard", "login", "watch-face"], "rev A: three wireframes")
        self.assertEqual(sorted(b), ["dashboard", "login", "login-b", "watch-face"], "rev B adds the passkey-first variant")
        self.assertEqual(set(c) - set(b), {"today", "activity", "workouts", "workout", "profile", "settings",
                                           "app-icon/fg.svg", "app-icon/mono.svg"}, "rev C: the phone flow and the icon")
        self.assertTrue(all(a[k] != b[k] for k in a), "every rev A wireframe was redrawn hi-fi in rev B")
        self.assertIn("wf-box", h["html"][a["login"]], "rev A's sign-in is a wireframe")
        # the current rev's hashes are the files on disk, its links the files' links
        self.assertEqual(c, build.screen_hashes(load_json(DOC), DOC))
        self.assertEqual(h["revs"][2]["links"], build.board_links(load_json(DOC), DOC))
        self.assertFalse(h["revs"][0].get("links") or h["revs"][1].get("links"), "revs A and B had no links")


class Contract(DesignCase):
    def assert_error(self, doc: dict, *needles: str) -> None:
        r = self.check(doc)
        self.assertEqual(r.returncode, 1, r.stderr)
        errs = "\n".join(errors(r.stderr))
        for n in needles:
            self.assertIn(n, errs)

    def test_the_example_checks_clean(self) -> None:
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(errors(r.stderr) + warnings(r.stderr), [])

    def test_a_design_needs_exactly_one_board_with_an_artboard(self) -> None:
        none = copy.deepcopy(self.doc)
        none["sections"] = [s for s in none["sections"] if s["id"] != "screens"]
        self.assertTrue(any("board" in e for e in build.check_contract(none)), "no board must break the contract")
        two = copy.deepcopy(self.doc)
        extra = copy.deepcopy(board_of(two))
        extra["id"] = "second"
        two["sections"][-1]["blocks"].append(extra)
        self.assertTrue(any("board" in e for e in build.check_contract(two)), "two boards must break the contract")
        empty = copy.deepcopy(self.doc)
        board_of(empty)["artboards"] = []
        self.assertTrue(build.check_contract(empty) or errors(self.check(empty).stderr), "an empty board must fail")

    def test_kind_design_alone_stays_docs(self) -> None:
        self.assertEqual(build.doc_type({"kind": "Design"}), "docs")
        self.assertEqual(build.doc_type({"kind": "Design", "type": "design"}), "design")

    def test_board_fields_are_checked(self) -> None:
        cases = {
            "duplicate id": lambda b: b["artboards"].append({**b["artboards"][0]}),
            "unknown device": lambda b: b["artboards"][0].update(device="toaster"),
            "fidelity": lambda b: b["artboards"][0].update(fidelity="glossy"),
            "variantOf": lambda b: b["artboards"][2].update(variantOf="nowhere"),
            "framework": lambda b: b["artboards"][3].update(framework="bootstrap"),
        }
        for name, change in cases.items():
            with self.subTest(case=name):
                d = copy.deepcopy(self.doc)
                change(board_of(d))
                r = self.check(d)
                self.assertEqual(r.returncode, 1, f"{name}: {r.stderr}")

    def test_a_board_without_a_device_takes_w_and_h(self) -> None:
        d = copy.deepcopy(self.doc)
        a = board_of(d)["artboards"][1]
        del a["device"]
        a.update(w=375, h=812)
        r = self.check(d)
        self.assertEqual(errors(r.stderr), [], r.stderr)

    def test_theme_choices_match_the_board_themes(self) -> None:
        d = copy.deepcopy(self.doc)
        board_of(d)["themes"].pop()
        r = self.check(d)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertTrue(any("forest" in e for e in errors(r.stderr)), r.stderr)


class ScreenLint(DesignCase):
    SCREEN = "dashboard"   # outside the phone flow: its links don't decide what the entry reaches

    def lint(self, html: str):
        (self.screens / f"{self.SCREEN}.html").write_text(html, encoding="utf-8")
        return self.check()

    def test_each_network_url_base_and_refresh_is_one_error(self) -> None:
        r = self.lint('<main data-bd="x"><img src="https://cdn.example.com/a.png">'
                      '<base href="/">\n<meta http-equiv="refresh" content="0;url=/x"></main>')
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertEqual(len(errors(r.stderr)), 3, r.stderr)

    def test_banned_constructs_are_errors(self) -> None:
        cases = {
            "http attribute": '<main data-bd="x"><a href="http://example.com">x</a></main>',
            "protocol-relative": '<main data-bd="x"><img src="//example.com/a.png"></main>',
            "css url": '<main data-bd="x" style="background:url(https://example.com/a.png)"></main>',
            "style block url": '<style>.a{background:url("//example.com/a.png")}</style><main data-bd="x"></main>',
            "iframe": '<main data-bd="x"><iframe src="about:blank"></iframe></main>',
            "object": '<main data-bd="x"><object data="a.swf"></object></main>',
            "embed": '<main data-bd="x"><embed src="a.swf"></main>',
            "form action": '<main data-bd="x"><form action="/__bluedoc/approve"></form></main>',
            "whole document": '<html><head><title>x</title></head><body><main data-bd="x"></main></body></html>',
            "base": '<base href="/"><main data-bd="x"></main>',
        }
        for name, html in cases.items():
            with self.subTest(case=name):
                r = self.lint(html)
                self.assertEqual(r.returncode, 1, f"{name}: {r.stderr}")
                self.assertTrue(errors(r.stderr), f"{name}: no ERROR line")

    def test_a_missing_screen_file_is_an_error(self) -> None:
        (self.screens / f"{self.SCREEN}.html").unlink()
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertTrue(any(f"{self.SCREEN}.html" in e for e in errors(r.stderr)), r.stderr)

    def test_size_and_data_bd_are_warnings(self) -> None:
        big = '<main data-bd="x">' + "<p>Acme Fit keeps you moving.</p>\n" * 900 + "</main>"
        self.assertGreater(len(big.encode()), 24 * 1024)
        r = self.lint(big)
        self.assertEqual(errors(r.stderr), [], r.stderr)
        self.assertTrue(warnings(r.stderr), "a screen over 24 KB must warn")
        r = self.lint("<main><p>No names to point at.</p></main>")
        self.assertEqual(errors(r.stderr), [], r.stderr)
        self.assertTrue(any("data-bd" in w for w in warnings(r.stderr)), r.stderr)

    def test_a_fragment_with_local_links_and_scripts_is_clean(self) -> None:
        r = self.lint('<main data-bd="x"><a href="#top">Top</a><img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=">'
                      "<script>document.title = 'Acme';</script></main>")
        self.assertEqual(errors(r.stderr) + warnings(r.stderr), [], r.stderr)


class ScreenHistory(DesignCase):
    def build(self):
        r = self.tmp.run("build.py", self.doc_path)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stderr

    def test_an_edit_to_a_screen_is_an_edit_in_place_and_voids_the_approval(self) -> None:
        self.build()
        before = build.approval_hash(load_json(self.doc_path), self.doc_path)
        login = self.screens / "login.html"
        old = login.read_text(encoding="utf-8")
        login.write_text(old.replace("Welcome back", "Good to see you"), encoding="utf-8")
        out = self.build()
        self.assertIn("in place", out)
        self.assertNotEqual(build.approval_hash(load_json(self.doc_path), self.doc_path), before,
                            "an HTML edit must change the hash an approval names")

    def test_old_revs_keep_their_html(self) -> None:
        self.build()   # the example's current rev, recorded
        login = self.screens / "login.html"
        old = login.read_text(encoding="utf-8")
        doc = load_json(self.doc_path)
        cur = doc["meta"]["rev"]
        nxt = build.next_rev(cur)
        doc["meta"]["rev"], doc["changes"] = nxt, ["Sign in: friendlier heading."]
        self.write_doc(doc)
        login.write_text(old.replace("Welcome back", "Good to see you"), encoding="utf-8")
        self.build()
        self.assertEqual(build.screen_source(self.doc_path, "login", rev=cur), old)
        self.assertIn("Good to see you", build.screen_source(self.doc_path, "login"))
        h = build.load_history(build.history_path(self.doc_path))
        self.assertEqual([r["rev"] for r in h["revs"]][-2:], [cur, nxt])
        self.assertNotEqual(h["revs"][-2]["screens"]["login"], h["revs"][-1]["screens"]["login"])
        self.assertEqual(h["revs"][-2]["screens"]["watch-face"], h["revs"][-1]["screens"]["watch-face"],
                         "an unchanged screen keeps its hash, so the pool stores it once")

    def test_other_types_keep_no_screens(self) -> None:
        plan = self.docs / "acme-saved-carts-plan.bluedoc.json"
        h = build.load_history(build.history_path(plan))
        self.assertTrue(all("screens" not in r for r in h["revs"]))
        self.assertFalse(h.get("html"))


def scratch_doc(artboards: list[dict], **board) -> dict:
    return {"id": "scratch", "title": "Scratch board", "meta": {"type": "design", "rev": "A"},
            "sections": [{"id": "screens", "title": "Screens",
                          "blocks": [{"type": "board", "id": "main", **board, "artboards": artboards}]}]}


def phone(aid: str, **kw) -> dict:
    return {"id": aid, "title": aid.capitalize(), "device": "phone", "fidelity": "wireframe", **kw}


class Scratch(unittest.TestCase):
    """A design doc written into a temp folder: scratch.bluedoc.json, its screens and icon layers."""

    def setUp(self) -> None:
        self.tmp = TempHome()
        self.addCleanup(self.tmp.cleanup)
        self.doc_path = self.tmp.dir / "scratch.bluedoc.json"
        self.design = self.tmp.dir / "scratch.design"

    def write(self, doc: dict, screens: dict[str, str], layers: dict[str, str] | None = None):
        self.design.mkdir(parents=True, exist_ok=True)
        self.doc_path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        for aid, html in screens.items():
            (self.design / f"{aid}.html").write_text(html, encoding="utf-8")
        for name, svg in (layers or {}).items():
            (self.design / "app-icon").mkdir(exist_ok=True)
            (self.design / "app-icon" / name).write_text(svg, encoding="utf-8")

    def check(self, doc: dict, screens: dict[str, str], layers: dict[str, str] | None = None) -> tuple[list, list]:
        self.write(doc, screens, layers)
        r = self.tmp.run("build.py", self.doc_path, "--check")
        return errors(r.stderr), warnings(r.stderr)


SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108">\n{}\n</svg>\n'


class Links(Scratch):
    def test_the_example_link_list(self) -> None:
        links = build.board_links(load_json(DOC), DOC)
        self.assertEqual(links[0], {"from": "login", "el": "submit", "to": "today", "kind": "replace", "label": "Tap Sign in"})
        self.assertIn({"from": "today", "el": "tab-workouts", "to": "workouts", "kind": "tab"}, links)
        self.assertIn({"from": "profile", "el": "open-settings", "to": "settings", "kind": "modal",
                       "label": "Tap the gear"}, links)
        edge = next(l for l in links if l.get("edge"))
        self.assertEqual((edge["from"], edge["kind"], edge["to"]), ("workout", "back", None))
        order = [a["id"] for a in board_of(load_json(DOC))["artboards"]]
        self.assertEqual([l["from"] for l in links], sorted([l["from"] for l in links], key=order.index),
                         "board order, then document order")

    def test_each_link_lint_row(self) -> None:
        ok = '<main data-bd="b"><a data-bd="home" data-nav="a">Home</a></main>'
        cases = {   # a.html -> (ERROR or WARN, a needle of the message)
            '<main data-bd="a"><a data-bd="x" data-nav="nowhere">X</a><a data-bd="y" data-nav="b">Y</a></main>':
                ("ERROR", "no artboard 'nowhere'"),
            '<main data-bd="a"><a data-bd="x" data-nav="jump:b">X</a><a data-bd="y" data-nav="b">Y</a></main>':
                ("ERROR", "kinds push, modal, tab, replace"),
            '<main data-bd="a"><a data-bd="x" data-nav="back:b">X</a><a data-bd="y" data-nav="b">Y</a></main>':
                ("ERROR", "takes no target"),
            '<main data-bd="a"><a data-nav="b">X</a></main>': ("ERROR", "has no data-bd"),
            '<main data-bd="a"><a data-bd="x" data-nav="b">X</a><b data-bd="x"></b></main>': ("ERROR", "not unique"),
            '<main data-bd="a"><a data-bd="x" data-nav-label="Tap X">X</a><a data-bd="y" data-nav="b">Y</a></main>':
                ("ERROR", "data-nav-label without data-nav"),
            '<main data-bd="a"><a data-bd="x" data-nav="a">X</a><a data-bd="y" data-nav="b">Y</a></main>':
                ("WARN", "its own screen"),
            '<main data-bd="a"><i hidden data-bd="swipe" data-nav="b"></i></main>': ("WARN", "no data-nav-label"),
            f'<main data-bd="a"><a data-bd="x" data-nav="b" data-nav-label="{"Tap " * 11}">X</a></main>':
                ("WARN", "characters (> 40)"),
        }
        doc = scratch_doc([phone("a"), phone("b")], entry=["a"])
        for html, (level, needle) in cases.items():
            with self.subTest(html=html):
                errs, warns = self.check(doc, {"a": html, "b": ok})
                got = errs if level == "ERROR" else warns
                self.assertTrue(any(needle in l and "a.html:1" in l for l in got), f"{level} {needle!r}: {errs + warns}")
                if level == "WARN":
                    self.assertEqual(errs, [])
        self.assertEqual(self.check(doc, {"a": '<main data-bd="a"><a data-bd="go" data-nav="b">Go</a></main>', "b": ok}),
                         ([], []))

    def test_entry_layout_and_reach(self) -> None:
        screens = {"a": '<main data-bd="a"><a data-bd="go" data-nav="b">Go</a></main>',
                   "b": '<main data-bd="b"><a data-bd="back" data-nav="back">Back</a></main>',
                   "orphan": '<main data-bd="o"></main>', "a2": '<main data-bd="a2"></main>',
                   "web": '<main data-bd="w"></main>', "deck": '<section data-bd="d"></section>'}
        arts = [phone("a"), phone("b"), phone("orphan"), phone("a2", variantOf="a"),
                {"id": "web", "title": "Web", "device": "browser", "fidelity": "wireframe"},
                {"id": "deck", "title": "Deck", "device": "slide", "fidelity": "wireframe"}]
        errs, warns = self.check(scratch_doc(arts, entry=["a"], layout="flow"), screens)
        self.assertEqual(errs, [])
        self.assertEqual(len(warns), 1, warns)
        self.assertIn("'orphan': no entry reaches it", warns[0])
        errs, warns = self.check(scratch_doc(arts), screens)
        self.assertTrue(any("no entry" in w for w in warns), warns)
        errs, _ = self.check(scratch_doc(arts, entry=["nope"], layout="grid"), screens)
        self.assertTrue(any("entry[0]" in e and "'nope'" in e for e in errs), errs)
        self.assertTrue(any(".layout" in e and "'grid'" in e for e in errs), errs)
        errs, _ = self.check(scratch_doc(arts, entry="a"), screens)
        self.assertTrue(any("entry" in e and "a list" in e for e in errs), errs)


class FlowLayout(unittest.TestCase):
    BOARD = {"layout": "flow", "entry": ["a"], "artboards": [
        {"id": "w", "device": "browser"}, {"id": "a", "device": "phone"}, {"id": "b", "device": "phone"},
        {"id": "c", "device": "phone"}, {"id": "d", "device": "phone"}, {"id": "v", "device": "phone", "variantOf": "a"},
        {"id": "p", "device": "phone", "x": 5000, "y": 0}, {"id": "s", "device": "slide"}]}
    LINKS = [{"from": "a", "el": "x", "to": "b", "kind": "push"}, {"from": "a", "el": "y", "to": "c", "kind": "tab"},
             {"from": "b", "el": "z", "to": "d", "kind": "modal"}, {"from": "d", "el": "q", "to": "p", "kind": "push"},
             {"from": "c", "el": "back", "to": None, "kind": "back"}, {"from": "v", "el": "r", "to": "a", "kind": "replace"}]

    def test_columns_by_depth_variants_under_their_source_and_the_rest_below(self) -> None:
        at = {k: v[:2] for k, v in build.board_layout(self.BOARD, self.LINKS).items()}
        self.assertEqual(at["a"], (0, 0))
        self.assertEqual(at["v"], (0, 964), "a variant sits right under its source")
        self.assertEqual((at["b"], at["c"]), ((590, 0), (590, 964)))
        self.assertEqual(at["d"], (1180, 0))
        self.assertEqual(at["p"], (5000, 0), "a placed screen keeps its place")
        self.assertEqual(at["w"], (0, 1928), "unreached screens go in rows below the flow")
        self.assertEqual(at["s"], (5390 + 80, 0), "the slide column stays right of everything")

    def test_rows_without_flow_or_entry_are_unchanged(self) -> None:
        rows = {**self.BOARD, "layout": "rows"}
        no_entry = {**self.BOARD, "entry": []}
        plain = {k: v for k, v in self.BOARD.items() if k not in ("layout", "entry")}
        for b in (rows, no_entry):
            self.assertEqual(build.board_layout(b, self.LINKS), build.board_layout(plain))
        self.assertEqual(build.board_layout(plain)["a"][:2], (1520, 0))

    def test_without_links_the_entries_and_their_variants_flow(self) -> None:
        at = build.board_layout(self.BOARD)
        self.assertEqual((at["a"][:2], at["v"][:2]), ((0, 0), (0, 964)))
        self.assertEqual(at["b"][:2], (1520, 1928), "unreached: row 0 below the flow, right of w")


class RowLayout(unittest.TestCase):
    # phones 390 x 844, a browser 1440 x 900, BOARD_GAP 80
    BOARD = {"artboards": [
        {"id": "a", "device": "phone"}, {"id": "b", "device": "phone"},
        {"id": "new", "device": "phone", "x": 0, "y": 2800}, {"id": "shared", "device": "phone"},
        {"id": "deck", "device": "slide"}, {"id": "update", "device": "phone"},
        {"id": "web", "device": "browser", "x": 0, "y": 5000}, {"id": "web-2", "device": "phone"},
        {"id": "a-v", "device": "phone", "variantOf": "a"}]}

    def test_x_y_start_a_row_and_the_unplaced_after_it_follow_on_it(self) -> None:
        at = {k: v[:2] for k, v in build.board_layout(self.BOARD).items()}
        self.assertEqual((at["a"], at["b"]), ((0, 0), (470, 0)), "the first unplaced ones: row 0, left to right")
        self.assertEqual((at["new"], at["shared"], at["update"]), ((0, 2800), (470, 2800), (940, 2800)),
                         "after new (x 0, y 2800) its row, the slide between skipped")
        self.assertEqual((at["web"], at["web-2"]), ((0, 5000), (1520, 5000)), "the next x, y starts another row")
        self.assertEqual(at["a-v"], (940, 0), "a variant still joins its source's row")
        self.assertEqual(at["deck"], (1990, 0), "the slide column stays right of everything")



class Icons(Scratch):
    DOC = scratch_doc([{"id": "app-icon", "title": "App icon", "device": "icons", "fidelity": "hifi",
                        "icon": {"bg": "#0f766e", "name": "Acme Fit"}}])
    FG = SVG.format('<circle cx="54" cy="54" r="24" fill="#fff"/>')
    MONO = SVG.format('<path d="M40 54 L54 40 L68 54 Z"/>')

    def test_clean_layers(self) -> None:
        self.assertEqual(self.check(self.DOC, {}, {"fg.svg": self.FG, "mono.svg": self.MONO}), ([], []))
        self.assertEqual(build.DEVICES["icons"], {"w": 1280, "h": 860, "safe": [0, 0, 0, 0]})

    def test_each_icon_lint_row(self) -> None:
        cases = {   # fg.svg -> (ERROR or WARN, needle)
            "<svg": ("ERROR", "not XML"),
            '<svg xmlns="http://www.w3.org/2000/svg"><circle r="1"/></svg>': ("ERROR", "no viewBox"),
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 100"/>': ("ERROR", "not square"),
            SVG.format("<script>alert(1)</script>"): ("ERROR", "<script>"),
            SVG.format("<foreignObject/>"): ("ERROR", "<foreignObject>"),
            SVG.format('<circle cx="54" cy="54" r="9" onclick="x()"/>'): ("ERROR", "onclick"),
            SVG.format('<image href="https://cdn.example.com/a.png" width="9" height="9"/>'): ("ERROR", "network URL"),
            '<!DOCTYPE svg [<!ENTITY x "y">]><svg viewBox="0 0 108 108"/>': ("ERROR", "DOCTYPE"),
            SVG.format('<circle cx="54" cy="54" r="40"/>'): ("WARN", "outside the 66 dp safe circle"),
            SVG.format('<g transform="translate(30 0)"><rect x="40" y="44" width="20" height="20"/></g>'):
                ("WARN", "outside the 66 dp safe circle"),
            SVG.format('<path d="M54 30 C 100 30, 100 78, 54 78 Z"/>'): ("WARN", "outside the 66 dp safe circle"),
            SVG.format('<text x="40" y="54">A</text>'): ("WARN", "<text>"),
        }
        for fg, (level, needle) in cases.items():
            with self.subTest(fg=fg):
                errs, warns = self.check(self.DOC, {}, {"fg.svg": fg, "mono.svg": self.MONO})
                got = errs if level == "ERROR" else warns
                self.assertTrue(any(needle in l and "fg.svg" in l for l in got), f"{needle!r}: {errs + warns}")
        # inside the circle at another viewBox scale: clean
        big = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024"><circle cx="512" cy="512" r="300"/></svg>'
        self.assertEqual(self.check(self.DOC, {}, {"fg.svg": big, "mono.svg": self.MONO}), ([], []))

    def test_missing_layers_and_fields(self) -> None:
        (self.design / "app-icon").mkdir(parents=True)
        errs, warns = self.check(self.DOC, {})
        self.assertTrue(any("fg.svg is missing" in e for e in errs), errs)
        no_bg = copy.deepcopy(self.DOC)
        del board_of(no_bg)["artboards"][0]["icon"]
        errs, warns = self.check(no_bg, {}, {"fg.svg": self.FG})
        self.assertEqual(errs, [])
        self.assertTrue(any("mono.svg" in w for w in warns), warns)
        self.assertTrue(any("no background" in w for w in warns), warns)
        self.assertEqual(self.check(no_bg, {}, {"fg.svg": self.FG, "mono.svg": self.MONO, "bg.svg": SVG.format(
            '<rect width="108" height="108" fill="#0f766e"/>')}), ([], []))
        bad = copy.deepcopy(self.DOC)
        board_of(bad)["artboards"][0]["icon"]["bg"] = "teal"
        board_of(bad)["artboards"].append(phone("a", icon={"bg": "#fff"}))
        errs, _ = self.check(bad, {"a": '<main data-bd="a"></main>'})
        self.assertTrue(any("icon.bg" in e and "hex colour" in e for e in errs), errs)
        self.assertTrue(any("artboards[1].icon" in e and "only an artboard" in e for e in errs), errs)

    def test_layers_join_the_revision_and_the_approval(self) -> None:
        self.write(self.DOC, {}, {"fg.svg": self.FG, "mono.svg": self.MONO})
        r = self.tmp.run("build.py", self.doc_path)
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = load_json(self.doc_path)
        self.assertEqual(sorted(build.screen_hashes(doc, self.doc_path)), ["app-icon/fg.svg", "app-icon/mono.svg"])
        self.assertEqual(list(build.icon_layers(doc, self.doc_path)["app-icon"]), ["fg.svg", "mono.svg"])
        before = build.approval_hash(doc, self.doc_path)
        (self.design / "app-icon" / "fg.svg").write_text(self.FG.replace("24", "20"), encoding="utf-8")
        self.assertNotEqual(build.approval_hash(doc, self.doc_path), before, "a layer edit asks for approval again")
        doc["meta"]["rev"], doc["changes"] = "B", ["A smaller mark."]
        self.doc_path.write_text(json.dumps(doc), encoding="utf-8")
        self.assertEqual(self.tmp.run("build.py", self.doc_path).returncode, 0)
        self.assertEqual(build.screen_source(self.doc_path, "app-icon/fg.svg", rev="A"), self.FG)
        self.assertIn('r="20"', build.screen_source(self.doc_path, "app-icon/fg.svg"))


# three screens that load one shared kit: kit.js (importing draw.js, which re-exports deep.js) and kit.css (an
# @import of base.css, a url() to an image and one to an http URL), and references build.py must skip: a file outside
# the doc's folder, data: and an absolute path (screen lint refuses network URLs in the screen itself)
KIT_SCREEN = ('<link rel="stylesheet" href="kit.css"><script src="kit.js?v=1"></script>'
              '<script src="../../outside.js"></script>'
              '<img src="data:image/png;base64,AA==" alt=""><img src="/abs.png" alt="">'
              '<main data-bd="{0}"><span data-logo></span>{0}</main>')
KIT_FILES = {"kit.js": "import { draw } from './draw.js';\ndraw();\n", "draw.js": 'export * from "./deep.js";\n',
             "deep.js": "export const draw = () => 1;\n", "base.css": ":root { --gap: 8px; }\n",
             "kit.css": '@import "base.css";\n[data-logo] { background: url(img/logo.svg) }\n'
                        "b { background: url(https://cdn.example.com/a.png) }\n"}


class KitHashes(Scratch):
    """Each revision records, per artboard, one hash of the local files its screen loads (`kit`), so editing a shared
    file is a change to every screen that loads it, while `screens` stays each screen file's own hash."""

    def setUp(self) -> None:
        super().setUp()
        self.doc_path = self.tmp.dir / "proj" / "scratch.bluedoc.json"
        self.design = self.tmp.dir / "proj" / "scratch.design"
        self.doc = scratch_doc([phone("a"), phone("b"), phone("c")])
        self.doc["changes"] = ["First."]
        self.write(self.doc, {aid: KIT_SCREEN.format(aid) for aid in "abc"})
        for name, text in {**KIT_FILES, "img/logo.svg": SVG.format("<circle r='4'/>")}.items():
            (self.design / name).parent.mkdir(exist_ok=True)
            (self.design / name).write_text(text, encoding="utf-8")
        (self.tmp.dir / "outside.js").write_text("// outside the doc's folder\n", encoding="utf-8")

    def build(self) -> str:
        r = self.tmp.run("build.py", self.doc_path)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stderr

    def bump(self, change: str) -> None:
        self.doc["meta"]["rev"] = build.next_rev(self.doc["meta"]["rev"])
        self.doc["changes"] = [change]
        self.doc_path.write_text(json.dumps(self.doc, indent=1) + "\n", encoding="utf-8")

    def edit(self, name: str, text: str) -> None:
        f = self.design / name
        f.write_text(f.read_text(encoding="utf-8") + text, encoding="utf-8")

    def revs(self) -> list[dict]:
        return build.load_history(build.history_path(self.doc_path))["revs"]

    def test_a_kit_edit_changes_every_screens_kit_and_a_screen_edit_only_its_own_screen(self) -> None:
        self.build()
        one = self.revs()[-1]
        self.assertEqual(sorted(one["kit"]), ["a", "b", "c"])
        self.assertEqual(len(set(one["kit"].values())), 1, "the same files, the same hash")
        self.bump("New logo.")
        self.edit("kit.js", "// the new logo\n")
        self.build()
        two = self.revs()[-1]
        self.assertEqual(two["rev"], "B")
        self.assertEqual(two["screens"], one["screens"], "no screen file changed")
        self.assertTrue(all(two["kit"][a] != one["kit"][a] for a in "abc"), "kit.js changed for all three")
        self.bump("Screen a: new heading.")
        self.edit("a.html", "<p>New</p>")
        self.build()
        three = self.revs()[-1]
        self.assertEqual([a for a in "abc" if three["screens"][a] != two["screens"][a]], ["a"])
        self.assertEqual(three["kit"], two["kit"])
        page = build.embed_history(build.load_history(build.history_path(self.doc_path)), self.doc)
        self.assertEqual([r["kit"] for r in page["revs"]], [one["kit"], two["kit"], three["kit"]], "the page gets every rev's kit")

    def test_import_chains_css_imports_and_urls_count_and_outside_files_do_not(self) -> None:
        self.build()
        for name, counts in (("deep.js", True), ("base.css", True), ("img/logo.svg", True), ("../../outside.js", False)):
            with self.subTest(name=name):
                before = self.revs()[-1]["kit"]
                self.edit(name, "\n/* edited */\n")
                out = self.build()
                after = self.revs()[-1]["kit"]
                if counts:
                    self.assertIn("updated in place (files loaded by a, b, c", out)
                    self.assertTrue(all(after[a] != before[a] for a in "abc"))
                else:
                    self.assertIn("rev A unchanged", out)
                    self.assertEqual(after, before)

    def test_screen_deps_follows_the_declared_framework_and_skips_screens_without_local_files(self) -> None:
        board = board_of(self.doc)
        board["frameworks"] = [{"id": "acme", "label": "Acme kit", "files": ["scratch.design/deep.js"]}]
        board["artboards"][2]["framework"] = "acme"
        (self.design / "b.html").write_text('<main data-bd="b">b</main>', encoding="utf-8")
        (self.design / "c.html").write_text('<main data-bd="c">c</main>', encoding="utf-8")
        deps = build.screen_deps(self.doc, self.doc_path)
        self.assertEqual(sorted(deps), ["a", "c"], "b loads no local file")
        self.edit("deep.js", "// edited\n")
        again = build.screen_deps(self.doc, self.doc_path)
        self.assertTrue(again["a"] != deps["a"] and again["c"] != deps["c"])

    def test_a_revision_recorded_before_kit_hashes_gets_them_unchanged(self) -> None:
        self.build()
        hp = build.history_path(self.doc_path)
        h = json.loads(hp.read_text(encoding="utf-8"))
        kit = h["revs"][-1].pop("kit")
        hp.write_text(json.dumps(h), encoding="utf-8")
        self.assertIn("rev A unchanged", self.build())
        self.assertEqual(self.revs()[-1]["kit"], kit)


class LinksInTheHistoryAndThePage(Scratch):
    A = '<main data-bd="a"><a data-bd="go" data-nav="b" data-nav-label="Tap Go">Go</a></main>'
    B = '<main data-bd="b"><a data-bd="back" data-nav="back">Back</a></main>'

    def test_each_rev_records_its_links_and_the_page_gets_them(self) -> None:
        doc = scratch_doc([phone("a"), phone("b")], entry=["a"])
        self.write(doc, {"a": self.A, "b": self.B})
        self.assertEqual(self.tmp.run("build.py", self.doc_path).returncode, 0)
        links = build.board_links(doc, self.doc_path)
        self.assertEqual(links, [{"from": "a", "el": "go", "to": "b", "kind": "push", "label": "Tap Go"},
                                 {"from": "b", "el": "back", "to": None, "kind": "back"}])
        h = build.load_history(build.history_path(self.doc_path))
        self.assertEqual(h["revs"][0]["links"], links)
        self.assertEqual(build.embed_history(h, doc), {"revs": [{"rev": "A", "links": links}], "blocks": {}},
                         "one rev: its links alone")
        (self.design / "a.html").write_text(self.A.replace('data-nav="b"', 'data-nav="modal:b"'), encoding="utf-8")
        doc["meta"]["rev"], doc["changes"] = "B", ["Go opens B as a sheet."]
        self.write(doc, {})
        self.assertEqual(self.tmp.run("build.py", self.doc_path).returncode, 0)
        h = build.load_history(build.history_path(self.doc_path))
        page = build.embed_history(h, doc)
        self.assertEqual([r["links"][0]["kind"] for r in page["revs"]], ["push", "modal"])
        self.assertNotIn("head", page["revs"][-1], "the current rev is the page's own doc")
        fresh = build.embed_history(h, doc, [{"from": "a", "el": "go", "to": "b", "kind": "tab"}])
        self.assertEqual(fresh["revs"][-1]["links"][0]["kind"], "tab", "the current rev's links come from the files")

    def test_design_pages_inline_board_geo_and_pages_without_a_board_or_canvas_do_not(self) -> None:
        doc = scratch_doc([phone("a"), phone("b")], entry=["a"])
        self.write(doc, {"a": self.A, "b": self.B})
        template = ("<script>/*__BOARD_GEO__*/</script><script type=\"application/json\">__BLUEDOC_DOC__</script>"
                    "<script type=\"application/json\">__BLUEDOC_HISTORY__</script>")
        page = build.build(doc, template, None, diff_path=self.doc_path, problems=[])
        geo = build.BOARD_GEO.read_text(encoding="utf-8")
        self.assertIn(geo.strip().splitlines()[0], page)
        self.assertNotIn("/*__BOARD_GEO__*/", page)
        self.assertNotIn("</script", page.split("<script>", 1)[1][:-len(page.split("</script>", 1)[1]) - 9])
        self.assertIn('"links":[{"from":"a"', page, "bp-hist carries the current links")
        other = build.build(load_json(EXAMPLES / "acme-review-findings.bluedoc.json"), template, None, problems=[])
        self.assertIn("<script></script>", other)

    def test_the_flow_layout_of_a_scratch_board(self) -> None:
        doc = scratch_doc([phone("b"), phone("a")], entry=["a"], layout="flow")
        self.write(doc, {"a": self.A, "b": self.B})
        at = build.board_layout(board_of(doc), build.board_links(doc, self.doc_path))
        self.assertEqual((at["a"][:2], at["b"][:2]), ((0, 0), (590, 0)))


class IconsAndFlowScaffold(unittest.TestCase):
    def test_new_design_mobile_icons(self) -> None:
        tmp = TempHome()
        self.addCleanup(tmp.cleanup)
        p = tmp.dir / "fit.bluedoc.json"
        r = tmp.run("build.py", "new", "design", p, "--target", "mobile,web", "--icons")
        self.assertEqual(r.returncode, 0, r.stderr)
        board = board_of(load_json(p))
        self.assertEqual((board["entry"], board["layout"]), (["mobile"], "flow"))
        icon = board["artboards"][-1]
        self.assertEqual((icon["id"], icon["device"], icon["icon"]["bg"]), ("app-icon", "icons", "#2563eb"))
        for layer in ("fg.svg", "mono.svg"):
            self.assertTrue((tmp.dir / "fit.design" / "app-icon" / layer).is_file())
        p.write_text(build.PLACEHOLDER.sub("Acme Fit", p.read_text(encoding="utf-8")), encoding="utf-8")
        r = tmp.run("build.py", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0 error(s), 0 warning(s)", r.stderr)
        self.assertEqual(tmp.run("build.py", "new", "docs", tmp.dir / "x.bluedoc.json", "--icons").returncode, 2)


class NewPresentation(unittest.TestCase):
    """`build.py new presentation`: the stub deck, filled in, its speaker notes, and slides-only."""

    def setUp(self) -> None:
        self.tmp = TempHome()
        self.addCleanup(self.tmp.cleanup)
        self.doc_path = self.tmp.dir / "deck.bluedoc.json"
        r = self.tmp.run("build.py", "new", "presentation", self.doc_path, "--title", "Acme Fit launch")
        self.assertEqual(r.returncode, 0, r.stderr)
        # every <<placeholder>> filled, as the agent would
        raw = build.PLACEHOLDER.sub("Acme Fit launch", self.doc_path.read_text(encoding="utf-8"))
        self.doc_path.write_text(raw, encoding="utf-8")
        self.doc = load_json(self.doc_path)

    def check(self, doc: dict):
        self.doc_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return self.tmp.run("build.py", self.doc_path, "--check")

    def test_the_stub_deck_is_three_slides_in_a_column_and_builds_clean(self) -> None:
        self.assertEqual((self.doc["meta"]["type"], self.doc["meta"]["kind"]), ("presentation", "Presentation"))
        board = board_of(self.doc)
        self.assertEqual(board["targets"], ["presentation"])
        self.assertEqual([(a["id"], a["device"]) for a in board["artboards"]],
                         [("title", "slide"), ("content", "slide"), ("closing", "slide")])
        self.assertEqual(build.DEVICES["slide"], {"w": 1920, "h": 1080, "safe": [0, 0, 0, 0]})
        layout = build.board_layout(board)
        self.assertEqual([layout[k][:2] for k in ("title", "content", "closing")], [(0, 0), (0, 1360), (0, 2720)])
        for a in board["artboards"]:
            html = (self.tmp.dir / "deck.design" / f"{a['id']}.html").read_text(encoding="utf-8")
            self.assertIn('class="slide', html)
        r = self.tmp.run("build.py", self.doc_path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0 error(s), 0 warning(s)", r.stderr)

    def test_notes_over_2_kb_are_an_error(self) -> None:
        d = copy.deepcopy(self.doc)
        board_of(d)["artboards"][1]["notes"] = "Acme Fit doubled weekly actives. " * 70
        r = self.check(d)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertTrue(any("artboards[1].notes" in e and "2048" in e for e in errors(r.stderr)), r.stderr)
        board_of(d)["artboards"][1]["notes"] = "Acme Fit doubled weekly actives."
        self.assertEqual(errors(self.check(d).stderr), [])

    def test_a_phone_artboard_in_a_presentation_is_an_error(self) -> None:
        d = copy.deepcopy(self.doc)
        board_of(d)["artboards"][1]["device"] = "phone"
        r = self.check(d)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertTrue(any("a presentation holds slides only; use a design doc for screens" in e for e in errors(r.stderr)), r.stderr)

    def test_a_design_may_hold_a_slide(self) -> None:
        d = copy.deepcopy(self.doc)
        d["meta"]["type"] = "design"
        self.assertEqual(errors(self.check(d).stderr), [])
        board_of(d)["artboards"][1]["device"] = "phone"
        self.assertEqual(build.check_contract(d), [])

    def test_new_design_refuses_the_presentation_target(self) -> None:
        r = self.tmp.run("build.py", "new", "design", self.tmp.dir / "old.bluedoc.json", "--target", "presentation")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("build.py new presentation", r.stderr)
        self.assertFalse((self.tmp.dir / "old.bluedoc.json").exists())

    def test_on_a_mixed_board_the_slide_column_sits_right_of_the_other_artboards(self) -> None:
        board = {"artboards": [{"id": "title", "device": "slide"}, {"id": "home", "device": "phone"},
                               {"id": "home-b", "device": "phone", "variantOf": "home"},
                               {"id": "web", "device": "browser", "x": 0, "y": 1000}, {"id": "ask", "device": "slide"}]}
        layout = build.board_layout(board)
        self.assertEqual(list(layout), ["title", "home", "home-b", "web", "ask"])
        self.assertEqual([layout[k][:2] for k in ("home", "home-b", "web")], [(0, 0), (470, 0), (0, 1000)])
        self.assertEqual([layout[k][:2] for k in ("title", "ask")], [(1520, 0), (1520, 1360)])


class DeckExample(unittest.TestCase):
    """The bundled deck, acme-fit-deck: a presentation of five hi-fi plain-kit slides in one column, notes on some, one
    revision."""

    STEM = "acme-fit-deck"

    def test_the_deck_builds_clean(self) -> None:
        tmp = TempHome()
        self.addCleanup(tmp.cleanup)
        docs = tmp.copy_examples()
        r = tmp.run("build.py", docs / f"{self.STEM}.bluedoc.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0 error(s), 0 warning(s)", r.stderr)

    def test_deck_shape(self) -> None:
        doc_path = EXAMPLES / f"{self.STEM}.bluedoc.json"
        doc = load_json(doc_path)
        self.assertEqual(doc["meta"]["type"], "presentation")
        board = board_of(doc)
        self.assertEqual(board["targets"], ["presentation"])
        self.assertFalse(board.get("frameworks"), "the deck must need nothing the reader provides")
        arts = board["artboards"]
        self.assertEqual([a["id"] for a in arts], ["title", "shipped", "actives", "quote", "ask"])
        self.assertEqual({(a["device"], a["fidelity"], a.get("framework", board["framework"])) for a in arts},
                         {("slide", "hifi", "plain")})
        self.assertGreaterEqual(sum(bool(a.get("notes")) for a in arts), 2)
        layout = build.board_layout(board)
        self.assertEqual({layout[a["id"]][0] for a in arts}, {0}, "the deck lays out in one column")
        ys = [layout[a["id"]][1] for a in arts]
        self.assertEqual(ys, sorted(set(ys)), "slides stack top to bottom in deck order")
        html = "".join((EXAMPLES / f"{self.STEM}.design" / f"{a['id']}.html").read_text(encoding="utf-8") for a in arts)
        for cls in ("slide-cols", "slide-big", "slide-quote"):
            self.assertIn(cls, html)
        h = load_json(EXAMPLES / f"{self.STEM}.bluedoc.history.json")
        self.assertEqual([r["rev"] for r in h["revs"]], ["A"])
        self.assertEqual(h["revs"][0]["screens"], build.screen_hashes(doc, doc_path))


DECK_IDS = ["title", "shipped", "actives", "quote", "ask"]


def deck_data(html: str) -> dict:
    """The deck file's JSON: {w, h, assets, slides}."""
    return json.loads(re.search(r'<script type="application/json" id="deck">(.*?)</script>', html, re.S)[1])


def slide_page(data: dict, slide: dict) -> str:
    """A slide's whole document, as the player puts it back together."""
    return "".join(p if isinstance(p, str) else data["assets"][p] for p in slide["parts"])


def check_deck_pdf(t: unittest.TestCase, data: bytes) -> None:
    """data is acme-fit-deck as Export to… PDF makes it: one 16:9 page per slide, drawing text (a blank page has no
    font). Chrome writes the page and font objects uncompressed."""
    t.assertTrue(data.startswith(b"%PDF-"), data[:20])
    t.assertEqual(len(re.findall(rb"/Type\s*/Page\b", data)), len(DECK_IDS))
    boxes = [[float(x) for x in m.split()] for m in re.findall(rb"/MediaBox\s*\[([^\]]*)\]", data)]
    t.assertEqual(len(boxes), len(DECK_IDS))
    for x0, y0, x1, y1 in boxes:
        t.assertAlmostEqual((x1 - x0) / (y1 - y0), 16 / 9, places=3)
    t.assertTrue(re.search(rb"/Type\s*/Font\b", data), "the pages draw no text")


class DeckFile(unittest.TestCase):
    """`build.py <deck> --deck out.html`: acme-fit-deck as one HTML file that plays offline, every slide in deck order
    wrapped in its kit with the brief's theme, its notes as HTML, nothing from the network; other doc types refused.
    `--deck out.pdf` (or `--format pdf`): one 16:9 page per slide through headless Chrome; without Chrome, exit 1 naming
    BLUEDOC_CHROME and no file."""

    def setUp(self) -> None:
        self.tmp = TempHome()
        self.addCleanup(self.tmp.cleanup)
        self.docs = self.tmp.copy_examples()
        self.doc_path = self.docs / "acme-fit-deck.bluedoc.json"
        self.out = self.tmp.dir / "out" / "acme-fit-deck.html"

    def test_every_slide_in_order_with_notes_and_nothing_external(self) -> None:
        r = self.tmp.run("build.py", self.doc_path, "--deck", self.out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("5 slides", r.stderr)
        html = self.out.read_text(encoding="utf-8")
        data = deck_data(html)
        self.assertEqual((data["w"], data["h"]), (1920, 1080))
        self.assertEqual([s["id"] for s in data["slides"]], DECK_IDS)
        doc = load_json(self.doc_path)
        self.assertIn(f"<title>{doc['title']}</title>", html)
        for a, s in zip(board_of(doc)["artboards"], data["slides"]):
            page = slide_page(data, s)
            fragment = (self.docs / "acme-fit-deck.design" / f"{a['id']}.html").read_text(encoding="utf-8")
            self.assertIn(fragment, page, a["id"])
            self.assertIn("--accent: #4f46e5;", page, "the brief's pick, Indigo")
            self.assertIn(build.STANDALONE_SCREEN_CSP, page)
            self.assertEqual(s["title"], a["title"])
            self.assertEqual(bool(s["notes"]), bool(a.get("notes")), a["id"])
        self.assertIn("<strong>41,800</strong>", data["slides"][2]["notes"])
        self.assertIn("<li>Passkeys halved the time to sign in.</li>", data["slides"][1]["notes"])
        self.assertIsNone(re.search(r"(?i)\b(?:https?:)?//[a-z0-9]", html), "the file must not reach the network")
        self.assertNotIn("/__bluedoc/", html)
        self.assertNotIn("bluedoc inspector", html, "no editor code in the slides")
        self.assertEqual(html.count("bluedoc wireframe kit"), 1, "the kit the slides share is stored once")
        self.assertLess(len(html.encode()), 100_000)

    def test_other_doc_types_are_refused(self) -> None:
        for stem in ("acme-fit-design", "acme-status"):
            r = self.tmp.run("build.py", self.docs / f"{stem}.bluedoc.json", "--deck", self.out)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("only a presentation exports as a deck", r.stderr)
            self.assertFalse(self.out.exists())

    def test_a_pdf_without_chrome_says_how_to_name_it(self) -> None:
        self.tmp.env["BLUEDOC_CHROME"] = str(self.tmp.dir / "no-chrome")
        pdf = self.out.with_suffix(".pdf")
        for args in (("--deck", pdf), ("--deck", self.out, "--format", "pdf")):
            r = self.tmp.run("build.py", self.doc_path, *args)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("a PDF needs Chrome or Chromium: set BLUEDOC_CHROME to its path", r.stderr)
            self.assertFalse(pdf.exists() or self.out.exists())
        r = self.tmp.run("build.py", self.doc_path, "--format", "pdf")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--format goes with --deck", r.stderr)

    @unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
    def test_the_deck_as_a_pdf(self) -> None:
        self.tmp.env["BLUEDOC_CHROME"] = CHROME
        pdf = self.out.with_suffix(".pdf")
        r = self.tmp.run("build.py", self.doc_path, "--deck", pdf, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("5 slides", r.stderr)
        check_deck_pdf(self, pdf.read_bytes())
        r = self.tmp.run("build.py", self.doc_path, "--deck", self.out, "--format", "pdf", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.out.read_bytes().startswith(b"%PDF-"), "--format pdf beats the .html name")


class DeckRoute(unittest.TestCase):
    """GET /__bluedoc/deck?path=…&rev=…&theme=…&format=…: the same file as an attachment, a read with no key; the
    revision and theme asked for; 400 for another doc type, an unknown revision or format. format=pdf: the PDF as an
    attachment (headless Chrome), 501 naming BLUEDOC_CHROME without it; format=print: the file in the tab, sandboxed."""

    def setUp(self) -> None:
        self.tmp = TempHome()
        self.addCleanup(self.tmp.cleanup)
        self.docs = self.tmp.copy_examples()
        self.doc_path = self.docs / "acme-fit-deck.bluedoc.json"
        self.assertEqual(self.tmp.run("serve.py", "add", self.docs).returncode, 0)
        self.server = Server(self.tmp)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.url = self.server.url_for(self.doc_path)

    def deck(self, url: str, **q: str) -> tuple[int, dict, bytes]:
        query = "&".join(f"{k}={quote(v)}" for k, v in {"path": url, **q}.items())
        return self.server.exchange("GET", f"/__bluedoc/deck?{query}", timeout=120)

    def test_the_deck_downloads_as_an_attachment(self) -> None:
        status, headers, body = self.deck(self.url)
        self.assertEqual(status, 200, body[:300])
        self.assertTrue(headers["content-disposition"].startswith('attachment; filename="acme-fit-deck.html"'), headers)
        self.assertTrue(headers["content-type"].startswith("text/html"))
        data = deck_data(body.decode("utf-8"))
        self.assertEqual([s["id"] for s in data["slides"]], DECK_IDS)
        self.assertIn("--accent: #4f46e5;", slide_page(data, data["slides"][0]))
        _, _, forest = self.deck(self.url, theme="forest")
        self.assertIn("--accent: #15803d;", slide_page(deck_data(forest.decode("utf-8")), deck_data(forest.decode("utf-8"))["slides"][0]))

    def test_an_earlier_revision_is_the_one_asked_for(self) -> None:
        title = self.docs / "acme-fit-deck.design" / "title.html"
        title.write_text(title.read_text(encoding="utf-8").replace("Q3 launch review", "Q3 launch recap"), encoding="utf-8")
        doc = load_json(self.doc_path)
        doc["meta"]["rev"] = "B"
        self.doc_path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        self.assertEqual(self.tmp.run("build.py", self.doc_path).returncode, 0)
        pages = {}
        for rev in ("A", "B", None):
            status, _, body = self.deck(self.url, **({"rev": rev} if rev else {}))
            self.assertEqual(status, 200, body[:300])
            data = deck_data(body.decode("utf-8"))
            pages[rev] = slide_page(data, data["slides"][0])
        self.assertIn(">Q3 launch review</h1>", pages["A"])
        self.assertNotIn(">Q3 launch review</h1>", pages["B"])
        self.assertIn(">Q3 launch recap</h1>", pages["B"])
        self.assertEqual(pages[None], pages["B"])
        status, _, body = self.deck(self.url, rev="Z")
        self.assertEqual(status, 400)
        self.assertIn("no revision Z", json.loads(body)["error"])

    def test_other_doc_types_unknown_docs_and_foreign_hosts_are_refused(self) -> None:
        status, _, body = self.deck(self.server.url_for(self.docs / f"{STEM}.bluedoc.json"))
        self.assertEqual(status, 400)
        self.assertIn("only a presentation exports as a deck", json.loads(body)["error"])
        self.assertEqual(self.deck(self.url.replace("acme-fit-deck", "acme-gone"))[0], 404)
        status, _, _ = self.server.exchange("GET", f"/__bluedoc/deck?path={quote(self.url)}", headers={"Host": "evil.example:80"})
        self.assertEqual(status, 403)
        self.assertEqual(self.deck(self.url, format="docx")[0], 400)

    def test_print_and_a_pdf_without_chrome(self) -> None:
        self.server.stop()
        self.tmp.env["BLUEDOC_CHROME"] = str(self.tmp.dir / "no-chrome")
        self.server.start()
        status, _, body = self.deck(self.url, format="pdf")
        self.assertEqual(status, 501, body[:300])
        self.assertIn("a PDF needs Chrome or Chromium: set BLUEDOC_CHROME to its path", json.loads(body)["error"])
        status, headers, body = self.deck(self.url, format="print")
        self.assertEqual(status, 200, body[:300])
        self.assertNotIn("content-disposition", headers, "the print view shows in its tab")
        self.assertEqual(headers["content-security-policy"], "sandbox allow-scripts allow-modals; frame-ancestors 'none'")
        self.assertEqual([s["id"] for s in deck_data(body.decode("utf-8"))["slides"]], DECK_IDS)
        status, headers, _ = self.deck(self.url, format="html")
        self.assertEqual(status, 200)
        self.assertTrue(headers["content-disposition"].startswith('attachment; filename="acme-fit-deck.html"'), headers)

    @unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
    def test_the_pdf_downloads_as_an_attachment(self) -> None:
        status, headers, body = self.deck(self.url, format="pdf", theme="forest")
        self.assertEqual(status, 200, body[:300])
        self.assertEqual(headers["content-type"], "application/pdf")
        self.assertTrue(headers["content-disposition"].startswith('attachment; filename="acme-fit-deck.pdf"'), headers)
        check_deck_pdf(self, body)


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class DeckPlayer(unittest.TestCase):
    """The deck file over file:// in headless Chrome: the first slide renders in its sandboxed frame, → steps to #2,
    N shows the notes, a click on the slide steps to #3."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.profile = Path(tempfile.mkdtemp(prefix="bluedoc-chrome-"))
        cls.browser = Browser(cls.profile)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        shutil.rmtree(cls.profile, ignore_errors=True)

    def setUp(self) -> None:
        self.tmp = TempHome()
        self.addCleanup(self.tmp.cleanup)
        docs = self.tmp.copy_examples()
        self.out = self.tmp.dir / "acme-fit-deck.html"
        r = self.tmp.run("build.py", docs / "acme-fit-deck.bluedoc.json", "--deck", self.out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.browser.errors.clear()

    def key(self, tab: Tab, key: str, code: str, vk: int) -> None:
        for typ in ("keyDown", "keyUp"):
            self.browser.call("Input.dispatchKeyEvent", {"type": typ, "key": key, "code": code, "windowsVirtualKeyCode": vk,
                                                         **({"text": key} if typ == "keyDown" and len(key) == 1 else {})}, tab.session)

    def slide_text(self, slide: str) -> str | None:
        """The headline of the frame showing slide (sandboxed frames are targets of their own), once it has loaded."""
        for t in self.browser.call("Target.getTargets")["targetInfos"]:
            if t["type"] != "iframe" or t["url"] != "about:srcdoc":
                continue
            s = self.browser.call("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})["sessionId"]
            r = self.browser.call("Runtime.evaluate", {"expression": "[document.documentElement.dataset.bdArtboard, "
                                  "(document.querySelector('.slide-title') || {}).textContent, getComputedStyle(document.querySelector('.slide-kicker') || document.body).color]",
                                  "returnByValue": True}, s)
            self.browser.call("Target.detachFromTarget", {"sessionId": s})
            aid, text, kicker = (r.get("result") or {}).get("value") or [None, None, None]
            if aid == slide and text:
                return f"{text} {kicker}"
        return None

    def test_the_deck_plays_from_a_file(self) -> None:
        tab = Tab(self.browser)
        self.browser.call("Page.navigate", {"url": self.out.as_uri()}, tab.session)
        tab.wait_for("document.readyState === 'complete' && location.hash === '#1' && !!document.querySelector('iframe.fr.on')")
        self.assertEqual(tab.ev("document.title"), "Acme Fit: Q3 launch review deck")
        self.assertEqual(until(lambda: self.slide_text("title")), "Q3 launch review rgb(79, 70, 229)", "the title slide in Indigo")
        self.assertTrue(tab.ev("document.getElementById('notes').hidden"))
        self.key(tab, "ArrowRight", "ArrowRight", 39)
        tab.wait_for("location.hash === '#2'")
        self.assertTrue(tab.ev("document.getElementById('cap').textContent.startsWith('2 / 5')"))
        self.key(tab, "n", "KeyN", 78)
        tab.wait_for("!document.getElementById('notes').hidden")
        self.assertIn("Three launches this quarter", tab.ev("document.getElementById('notes').textContent"))
        self.assertTrue(until(lambda: self.slide_text("shipped")), "the second slide's frame loaded")
        tab.ev("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")   # the slide laid out above the notes
        for typ in ("mousePressed", "mouseReleased"):   # on the slide, inside its frame
            self.browser.call("Input.dispatchMouseEvent", {"type": typ, "x": 720, "y": 300, "button": "left", "clickCount": 1}, tab.session)
        tab.wait_for("location.hash === '#3'")
        self.assertEqual(self.browser.errors, [])

    def test_the_print_view_puts_every_slide_on_a_page(self) -> None:
        tab = Tab(self.browser)
        self.browser.call("Page.enable", session=tab.session)
        self.browser.call("Emulation.setFocusEmulationEnabled", {"enabled": True}, tab.session)
        self.browser.call("Page.addScriptToEvaluateOnNewDocument", {"source": "window.print = () => { window.__printed = (window.__printed || 0) + 1; };"},
                          tab.session)
        self.browser.call("Page.navigate", {"url": self.out.as_uri() + "#print"}, tab.session)
        tab.wait_for("document.documentElement.dataset.printReady === '1' && window.__printed === 1")
        titles = [s["title"] for s in deck_data(self.out.read_text(encoding="utf-8"))["slides"]]
        self.assertEqual(tab.ev("[...document.querySelectorAll('#pages > .pg > iframe')].map(f => f.title)"), titles)
        self.assertEqual(tab.ev("getComputedStyle(document.getElementById('stage')).display"), "none")
        self.key(tab, "Escape", "Escape", 27)
        tab.wait_for("!document.documentElement.classList.contains('pv') && location.hash === '#1' && !document.querySelector('#pages iframe')")
        for typ in ("keyDown", "keyUp"):   # Ctrl+P: the print view again, then print()
            self.browser.call("Input.dispatchKeyEvent", {"type": typ, "key": "p", "code": "KeyP", "windowsVirtualKeyCode": 80, "modifiers": 2}, tab.session)
        tab.wait_for("document.documentElement.dataset.printReady === '1' && window.__printed === 2")
        self.assertEqual(self.browser.errors, [])


KEYS = {"Enter": ("Enter", 13, "\r"), " ": ("Space", 32, " "), "Escape": ("Escape", 27, None), "ArrowDown": ("ArrowDown", 40, None),
        "ArrowUp": ("ArrowUp", 38, None), "Home": ("Home", 36, None), "End": ("End", 35, None)}
# the page's fetches, the blobs it saves (type, size, download name) and the windows it opens (a stand-in, whose
# location the page sets), instead of real downloads and tabs
EXPORT_SPY = """(() => { window.__fetched = []; window.__saved = []; window.__opened = [];
  const f = window.fetch; window.fetch = (u, o) => { __fetched.push(String(u)); return f(u, o); };
  const mk = URL.createObjectURL; URL.createObjectURL = b => { __saved.push({type: b.type, size: b.size}); return mk(b); };
  HTMLAnchorElement.prototype.click = function () { if (this.download && __saved.length) __saved.at(-1).name = this.download; };
  window.open = () => { const w = {location: {}}; __opened.push(w); return w; };
  return true; })()"""
DECK_FETCHES = "__fetched.map(u => new URL(u, location.href)).filter(u => u.pathname === '/__bluedoc/deck')"


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class ExportMenu(ChromePage):
    """Export to… on the served acme-fit-deck, in the board's toolbar and in Present's bar: a menu button (a click, Enter
    or ↓ opens it on HTML, ↑ ↓ move, Esc closes it back to the button, and the board's arrow keys leave the selected
    slide alone) with HTML and PDF. HTML fetches the deck file and saves acme-fit-deck.html; PDF saves
    acme-fit-deck.pdf; with no Chrome on the server, PDF opens the print view in a new tab and says why."""

    BTN, MENU = "document.querySelector('{} .bd-expb')", "document.querySelector('{} .bd-expm')"

    def setUp(self) -> None:
        super().setUp()
        self.deck = self.docs / "acme-fit-deck.bluedoc.json"

    def page(self) -> Tab:
        a = self.open(self.server.url_for(self.deck))
        self.browser.call("Emulation.setFocusEmulationEnabled", {"enabled": True}, a.session)
        a.wait_for("!!document.querySelector('.bd-btb .bd-expb')")
        self.assertTrue(a.ev(EXPORT_SPY))
        return a

    def press(self, tab: Tab, key: str) -> None:
        code, vk, text = KEYS[key]
        for typ in ("keyDown", "keyUp"):
            self.browser.call("Input.dispatchKeyEvent", {"type": typ, "key": key, "code": code, "windowsVirtualKeyCode": vk,
                                                         **({"text": text} if typ == "keyDown" and text else {})}, tab.session)

    def menu_state(self, tab: Tab, where: str) -> list:
        """[aria-expanded, menu shown, the focused item's format ('menuitemcheckbox' for Include unapplied edits), or
        'button' when the button has focus]."""
        btn, menu = self.BTN.format(where), self.MENU.format(where)
        return tab.ev(f"[{btn}.getAttribute('aria-expanded'), !{menu}.hidden, document.activeElement === {btn} ? 'button' "
                      ": document.activeElement.dataset.format || document.activeElement.getAttribute('role')]")

    def test_the_toolbar_menu_by_click_and_by_keyboard_and_html_downloads(self) -> None:
        a, tb = self.page(), ".bd-btb"
        btn = self.BTN.format(tb)
        self.assertEqual(a.ev(f"[{btn}.textContent, {btn}.getAttribute('aria-haspopup'), {btn}.nextElementSibling.getAttribute('role')]"),
                         ["Export to…", "menu", "menu"])
        self.assertEqual(a.ev(f"[...{self.MENU.format(tb)}.querySelectorAll('[role=menuitem]')].map(b => [b.dataset.format, b.querySelector('b').textContent])"),
                         [["html", "HTML"], ["pdf", "PDF"]])
        self.assertTrue(a.ev(f"{btn}.nextElementSibling === {btn}.parentElement.querySelector('.bd-expm') && {btn}.matches('.pri') && "
                             f"!{btn}.parentElement.nextElementSibling"), "Export to… is the toolbar's last key, its primary")
        a.ev(f"{btn}.click()")
        self.assertEqual(self.menu_state(a, tb), ["true", True, "html"])
        self.press(a, "Escape")
        self.assertEqual(self.menu_state(a, tb), ["false", False, "button"])
        a.ev("BP.board({focus: 'title'})")
        self.assertEqual(a.ev("BP.board().selected"), "title")
        before = a.ev("JSON.stringify(BP.boardEdit().positions)")
        a.ev(f"{btn}.focus()")
        self.press(a, "ArrowDown")
        self.assertEqual(self.menu_state(a, tb), ["true", True, "html"])
        for key, on in (("ArrowDown", "pdf"), ("ArrowDown", "menuitemcheckbox"), ("ArrowDown", "html"), ("ArrowUp", "menuitemcheckbox"),
                        ("Home", "html"), ("End", "menuitemcheckbox")):
            self.press(a, key)
            self.assertEqual(self.menu_state(a, tb)[2], on, key)
        self.press(a, "Escape")
        self.assertEqual(self.menu_state(a, tb), ["false", False, "button"])
        self.assertEqual(a.ev("JSON.stringify(BP.boardEdit().positions)"), before, "the arrow keys moved the selected slide")
        self.press(a, "Enter")
        self.assertEqual(self.menu_state(a, tb), ["true", True, "html"])
        self.press(a, "Enter")
        saved = a.wait_for("__saved.length && __saved[0].name && __saved")
        self.assertEqual([(s["type"].split(";")[0], s["name"]) for s in saved], [("text/html", "acme-fit-deck.html")])
        self.assertGreater(saved[0]["size"], 10_000)
        self.assertEqual(a.ev(DECK_FETCHES + ".map(u => [u.searchParams.get('format'), u.searchParams.get('path')])"),
                         [["html", a.ev("location.pathname")]])
        self.assertEqual(self.menu_state(a, tb), ["false", False, "button"])
        self.assertEqual(self.browser.errors, [])

    def test_present_has_the_menu_and_the_pdf_downloads(self) -> None:
        a, bar = self.page(), ".bd-pres .bar"
        a.ev("BP.board({present: 'title'})")
        a.wait_for(f"!!{self.BTN.format(bar)}")
        self.assertTrue(a.ev(f"{self.MENU.format(bar)}.classList.contains('up')"), "the menu rises over Present's bar")
        a.ev(f"{self.BTN.format(bar)}.focus()")
        self.press(a, " ")
        self.assertEqual(self.menu_state(a, bar), ["true", True, "html"])
        self.press(a, "ArrowDown")
        self.press(a, "Escape")   # closes the menu, not Present
        self.assertEqual(self.menu_state(a, bar), ["false", False, "button"])
        self.assertTrue(a.ev("BP.board().present"))
        a.ev(f"{self.BTN.format(bar)}.click()")
        self.press(a, "ArrowDown")
        self.press(a, "Enter")
        saved = a.wait_for("__saved.length && __saved[0].name && __saved", timeout=90)
        self.assertEqual([(s["type"], s["name"]) for s in saved], [("application/pdf", "acme-fit-deck.pdf")])
        self.assertEqual(a.ev(DECK_FETCHES + ".map(u => u.searchParams.get('format'))"), ["pdf"])
        self.assertTrue(a.ev("BP.board().present"))
        self.assertEqual(self.browser.errors, [])

    def test_without_chrome_the_pdf_opens_the_print_view(self) -> None:
        self.server.stop()
        self.tmp.env["BLUEDOC_CHROME"] = str(self.tmp.dir / "no-chrome")
        self.server.start()
        a, tb = self.page(), ".bd-btb"
        a.ev(f"{self.BTN.format(tb)}.click()")
        a.ev(f"{self.MENU.format(tb)}.querySelector('[data-format=pdf]').click()")
        href = a.wait_for("__opened.length && __opened[0].location.href")
        q = a.ev(f"Object.fromEntries(new URL({json.dumps(href)}, location.href).searchParams)")
        self.assertEqual((q["format"], q["path"], href.endswith("#print")), ("print", a.ev("location.pathname"), True))
        self.assertIsNone(a.ev("__opened[0].opener"), "the print tab can reach this page")
        self.assertIn("no chrome here for a pdf", self.toast(a, "no chrome here").lower())
        a.ev(f"{self.BTN.format(tb)}.click()")   # known now: straight to the print view, no second try
        a.ev(f"{self.MENU.format(tb)}.querySelector('[data-format=pdf]').click()")
        a.wait_for("__opened.length === 2")
        self.assertEqual(a.ev(DECK_FETCHES + ".length"), 1)
        status, _ = self.server.req("GET", href.split("#")[0])
        self.assertEqual(status, 200)


class FrameworkFallback(unittest.TestCase):
    """The screen route: declared framework files are served, undeclared ones are not, a missing one falls back."""

    def setUp(self) -> None:
        self.tmp = TempHome()
        self.addCleanup(self.tmp.cleanup)
        self.docs = self.tmp.copy_examples()
        self.doc_path = self.docs / f"{STEM}.bluedoc.json"
        vendor = self.docs / "vendor"
        vendor.mkdir()
        (vendor / "acme-web.css").write_text(".btn{border-radius:2px}\n", encoding="utf-8")
        (vendor / "private.css").write_text(".secret{}\n", encoding="utf-8")
        doc = load_json(self.doc_path)
        board = board_of(doc)
        board["frameworks"] = [{"id": "acme-web", "label": "Acme web CSS", "files": ["vendor/acme-web.css"]},
                               {"id": "acme-gone", "label": "Acme gone CSS", "files": ["vendor/gone.css"]}]
        board["artboards"][1]["framework"] = "acme-web"
        board["artboards"][2]["framework"] = "acme-gone"
        self.doc_path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        self.assertEqual(self.tmp.run("serve.py", "add", self.docs).returncode, 0)
        self.server = Server(self.tmp)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.url = self.server.url_for(self.doc_path)
        self.base = self.url.rsplit("/", 1)[0]

    def screen(self, artboard: str) -> tuple[int, str]:
        status, body = self.server.req("GET", f"{self.base}/{STEM}.design/{artboard}.html")
        return status, body.decode("utf-8", "replace")

    def test_the_build_warns_with_the_missing_path(self) -> None:
        r = self.tmp.run("build.py", self.doc_path, "--check")
        self.assertTrue(any("vendor/gone.css" in w for w in warnings(r.stderr)), r.stderr)

    def test_a_declared_file_is_linked_and_served(self) -> None:
        status, html = self.screen("login")
        self.assertEqual(status, 200)
        self.assertIn("vendor/acme-web.css", html)
        self.assertEqual(self.server.req("GET", f"{self.base}/vendor/acme-web.css")[0], 200)

    def test_an_undeclared_file_is_404(self) -> None:
        self.assertEqual(self.server.req("GET", f"{self.base}/vendor/private.css")[0], 404)

    def test_a_missing_framework_shows_the_plain_kit_with_a_notice(self) -> None:
        status, html = self.screen("login-b")
        self.assertEqual(status, 200)
        self.assertIn('id="bd-notice"', html)
        self.assertIn("Acme gone CSS not found: showing the plain kit", html)
        self.assertIn("/__bluedoc/kit/base.css", html, "the fallback must load the plain kit")
        self.assertNotIn("vendor/gone.css", html)


class ShippedFrameworks(unittest.TestCase):
    """heroui and tailwind ship in assets/vendor/heroui: `new design --framework heroui` builds with no warning in a
    BLUEDOC_HOME with no frameworks folder, a doc naming the old heroui store still builds clean and loads the shipped
    copy, and the screen route links the vendored files and Tailwind's compile step."""

    PINNED = {"heroui/heroui.min.css": "95ac190a78f5f7c2126f365096fdf08326cf206cd0c8fdf0e8532e7185f32a2e",
              "heroui/tailwind.js": "a60c785630a06196808cbe79e6f7bdb4abcc8f4421a47b56f29338fc84805e3b"}

    def setUp(self) -> None:
        self.tmp = TempHome()
        self.addCleanup(self.tmp.cleanup)

    def test_new_design_with_heroui_builds_with_no_warning(self) -> None:
        doc_path = self.tmp.dir / "s.bluedoc.json"
        r = self.tmp.run("build.py", "new", "design", doc_path, "--target", "mobile,web", "--framework", "heroui")
        self.assertEqual(r.returncode, 0, r.stderr)
        doc_path.write_text(build.PLACEHOLDER.sub("Acme Fit", doc_path.read_text(encoding="utf-8")), encoding="utf-8")
        doc = load_json(doc_path)
        board = board_of(doc)
        self.assertEqual(board["framework"], "heroui")
        self.assertFalse(board.get("frameworks"), "a shipped framework needs no frameworks[] entry")
        item = next(it for b in build.all_blocks(doc) if b.get("id") == "brief" and b.get("type") == "checklist"
                    for it in b["items"] if it["id"] == "framework")
        self.assertEqual((item["recommend"], item["choices"][0]),
                         ("heroui", {"id": "heroui", "label": "Tailwind + HeroUI", "md": build.FRAMEWORK_MD["heroui"]}))
        r = self.tmp.run("build.py", doc_path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0 error(s), 0 warning(s)", r.stderr)
        self.assertFalse((self.tmp.home / "frameworks").exists())

    def test_a_doc_naming_the_heroui_store_checks_clean(self) -> None:
        docs = self.tmp.copy_examples()
        doc_path = docs / f"{STEM}.bluedoc.json"
        doc = load_json(doc_path)
        board = board_of(doc)
        legacy = {"id": "heroui", "label": "Tailwind + HeroUI", "store": "heroui"}
        cases = {"legacy store": ([legacy], None), "builtin id": ([{**legacy, "id": "plain"}], "is built in"),
                 "duplicate": ([legacy, legacy], "is a duplicate")}
        for name, (fws, err) in cases.items():
            with self.subTest(case=name):
                board["frameworks"] = fws
                board["artboards"][1]["framework"] = "heroui"
                doc_path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
                r = self.tmp.run("build.py", doc_path, "--check")
                if err is None:
                    self.assertEqual(errors(r.stderr) + warnings(r.stderr), [], r.stderr)
                else:
                    self.assertTrue(any(err in e for e in errors(r.stderr)), r.stderr)

    def test_add_framework_heroui_needs_nothing(self) -> None:
        r = self.tmp.run("serve.py", "add-framework", "heroui")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ships with bluedoc", r.stdout)
        self.assertFalse((self.tmp.home / "frameworks").exists())
        self.assertEqual(self.tmp.run("serve.py", "add-framework", "plain").returncode, 2)

    def test_the_screen_route_loads_the_vendored_files(self) -> None:
        docs = self.tmp.copy_examples()
        doc_path = docs / f"{STEM}.bluedoc.json"
        doc = load_json(doc_path)
        board = board_of(doc)
        board["frameworks"] = [{"id": "hero-old", "label": "Tailwind + HeroUI", "store": "heroui"}]
        arts = board["artboards"]
        arts[0]["framework"], arts[1]["framework"], arts[2]["framework"] = "heroui", "tailwind", "hero-old"
        doc_path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        self.assertEqual(self.tmp.run("serve.py", "add", docs).returncode, 0)
        server = Server(self.tmp)
        server.start()
        self.addCleanup(server.stop)
        base = server.url_for(doc_path).rsplit("/", 1)[0]
        for a, files in ((arts[0], self.PINNED), (arts[1], ["heroui/tailwind.js"]), (arts[2], self.PINNED)):
            with self.subTest(artboard=a["id"]):
                status, body = server.req("GET", f"{base}/{STEM}.design/{a['id']}.html")
                html = body.decode("utf-8", "replace")
                self.assertEqual(status, 200)
                self.assertNotIn('id="bd-notice"', html)
                self.assertIn('<style type="text/tailwindcss">@import "tailwindcss";', html)
                self.assertEqual(sorted(re.findall(r'/__bluedoc/vendor/(heroui/[^"?]+)', html)), sorted(files))
        for rel, sha in self.PINNED.items():
            status, body = server.req("GET", f"/__bluedoc/vendor/{rel}")
            self.assertEqual((status, hashlib.sha256(body).hexdigest()), (200, sha), rel)


class ThemeScheme(unittest.TestCase):
    """A screen whose kit has a dark palette (HorizonUI: data-hz-theme, HeroUI: data-theme) carries its theme's scheme
    on <html>: tokens.scheme, else the theme's id when that's dark or light, else light; ?theme=, else the brief's
    pick. A kit without one gets neither. In the frame, a tokens message from the page switches it."""

    def setUp(self) -> None:
        self.tmp = TempHome()
        self.addCleanup(self.tmp.cleanup)
        docs = self.tmp.copy_examples()
        doc_path = docs / f"{STEM}.bluedoc.json"
        doc = load_json(doc_path)
        board = board_of(doc)
        board["themes"][0]["tokens"]["scheme"] = "dark"     # indigo, the brief's pick
        board["themes"].append({"id": "dark", "label": "Dark", "tokens": {"accent": "#5b9cf5"}})
        item = next(it for b in build.all_blocks(doc) if b.get("type") == "checklist" for it in b["items"] if it["id"] == "theme")
        item["choices"].append({"id": "dark", "label": "Dark", "md": "Dark."})
        board["artboards"][1]["framework"] = "heroui"     # login
        doc_path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        # the dashboard as a screen draws it: HorizonUI classes, no provider and no script of its own setting a theme
        (docs / f"{STEM}.design" / "dashboard.html").write_text(
            '<main class="hz-root bg-hz-canvas text-hz-fg" data-bd="main" style="min-height: 100vh; padding: 24px">'
            '<h1 data-bd="title">Steps this week</h1></main>\n', encoding="utf-8")
        self.assertEqual(self.tmp.run("serve.py", "add", docs).returncode, 0)
        self.server = Server(self.tmp)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.base = self.server.url_for(doc_path).rsplit("/", 1)[0]

    def html_tag(self, artboard: str, theme: str | None = None) -> str:
        status, body = self.server.req("GET", f"{self.base}/{STEM}.design/{artboard}.html" + (f"?theme={theme}" if theme else ""))
        self.assertEqual(status, 200, body[:300])
        return re.search(r"<html\b[^>]*>", body.decode("utf-8")).group(0)

    def test_the_html_carries_the_scheme(self) -> None:
        for artboard, attr in (("dashboard", "data-hz-theme"), ("login", "data-theme")):
            for theme, scheme in ((None, "dark"), ("indigo", "dark"), ("forest", "light"), ("dark", "dark")):
                with self.subTest(artboard=artboard, theme=theme):
                    self.assertIn(f' {attr}="{scheme}" ', self.html_tag(artboard, theme))
        tag = self.html_tag("today", "indigo")   # the plain kit
        self.assertNotIn("data-hz-theme", tag)
        self.assertNotIn("data-theme", tag)

    @unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
    def test_a_horizon_screen_draws_dark_and_switches(self) -> None:
        profile = Path(tempfile.mkdtemp(prefix="bluedoc-chrome-"))
        self.addCleanup(shutil.rmtree, profile, True)
        browser = Browser(profile)
        self.addCleanup(browser.close)
        # full motion: HorizonUI's reduced-motion rule gives every property a 1 ms transition, so a switch read at once
        # would land mid-way (an oklab blend); with motion the canvas has no transition and switches at once
        t = Tab(browser, True)
        browser.call("Page.navigate", {"url": f"http://{self.server.host}{self.base}/{STEM}.design/dashboard.html"}, t.session)
        t.wait_for("document.readyState === 'complete'")
        # the canvas's oklch lightness: 15.5 % in HorizonUI's dark palette, 96.4 % in its light one
        lightness = "parseFloat(getComputedStyle(document.querySelector('main')).backgroundColor.match(/oklch\\(([\\d.]+)/)[1])"
        self.assertLess(t.ev(lightness), 0.3)
        # what the board's theme pill posts: the theme's tokens and its id
        for tid, tokens, scheme in (("forest", {"accent": "#15803d"}, "light"), ("indigo", {"accent": "#4f46e5", "scheme": "dark"}, "dark"),
                                    ("forest", {"accent": "#15803d"}, "light"), ("dark", {"accent": "#5b9cf5"}, "dark")):
            t.ev(f"window.postMessage({{bd: 'tokens', theme: {json.dumps(tokens)}, id: {json.dumps(tid)}, motion: null}}, '*')")
            t.wait_for(f"document.documentElement.dataset.hzTheme === {json.dumps(scheme)}")
            self.assertEqual(t.ev(lightness) < 0.3, scheme == "dark", tid)
        self.assertEqual(browser.errors, [])


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class KitCompare(ChromePage):
    """Compare (?diff=1) after an edit to the kit three screens load (the board's framework files) and nothing else:
    all three are Changed and the revision list names them; against a revision recorded before kit hashes were,
    nothing is."""

    TITLES = {"orders": "Acme orders", "order": "Acme order", "account": "Acme account"}

    def setUp(self) -> None:
        super().setUp()
        self.doc = self.docs / "acme-kit.bluedoc.json"
        design = self.docs / "acme-kit.design"
        design.mkdir()
        for aid in self.TITLES:
            (design / f"{aid}.html").write_text(f'<main data-bd="{aid}"><span data-logo></span>{aid}</main>\n', encoding="utf-8")
        (design / "kit.css").write_text("[data-logo] { display: block; width: 24px; height: 24px; background: url(logo.svg) }\n", encoding="utf-8")
        (design / "logo.svg").write_text(SVG.format("<circle cx='54' cy='54' r='40'/>"), encoding="utf-8")
        self.kit = design / "kit.js"
        self.kit.write_text("document.querySelectorAll('[data-logo]').forEach(e => e.title = 'Acme');\n", encoding="utf-8")
        board = {"type": "board", "id": "main", "targets": ["web"], "framework": "acme",
                 "frameworks": [{"id": "acme", "label": "Acme kit", "files": ["acme-kit.design/kit.css", "acme-kit.design/kit.js"]}],
                 "artboards": [{"id": aid, "title": t, "fidelity": "hifi", "w": 600, "h": 400} for aid, t in self.TITLES.items()]}
        self.data = {"id": "acme-kit", "title": "Acme kit", "changes": ["First."],
                     "meta": {"org": "Acme Corp", "kind": "Design", "type": "design", "rev": "1", "date": "2026-11-25"},
                     "sections": [{"id": "brief", "title": "Brief", "blocks": [{"type": "text", "md": "The Acme kit."}]},
                                  {"id": "screens", "title": "Screens", "blocks": [board]}]}
        self.write_and_build()

    def write_and_build(self) -> None:
        self.doc.write_text(json.dumps(self.data), encoding="utf-8")
        r = self.tmp.run("build.py", self.doc)
        self.assertEqual(r.returncode, 0, r.stderr)

    def to_rev2(self) -> None:
        """Rev 2: only kit.js changes (the logo's new title)."""
        self.kit.write_text(self.kit.read_text(encoding="utf-8").replace("'Acme'", "'Acme Corp'"), encoding="utf-8")
        self.data["meta"]["rev"], self.data["changes"] = "2", ["New logo."]
        self.write_and_build()

    def compare(self) -> tuple[list, list]:
        status, raw = self.server.req("POST", "/__bluedoc/unlock", b"{}", {"Content-Type": "application/json", "X-Bluedoc": "1"})
        self.assertEqual(status, 200, raw)
        t = Tab(self.browser)
        t.go(f"{self.base}{self.server.url_for(self.doc)}?diff=1&key={json.loads(raw)['token']}")
        t.wait_for("(b => b && b.artboards.length === 3)(BP.board()) && !!BP.compare()")
        time.sleep(0.5)
        changes = t.ev("BP.compare().changes")
        t.ev("BP.revisionsRail({open: true})")
        scr = t.ev("[...document.querySelectorAll('.bd-rvr .rv-scr')].map(p => p.textContent)")
        return changes, scr

    def test_a_kit_only_edit_marks_every_screen_that_loads_it(self) -> None:
        self.to_rev2()
        h = build.load_history(build.history_path(self.doc))
        self.assertEqual(h["revs"][0]["screens"], h["revs"][1]["screens"], "no screen file changed")
        changes, scr = self.compare()
        self.assertEqual(sorted(c["label"] for c in changes if c["kind"] == "mod"), sorted(self.TITLES.values()), changes)
        self.assertEqual(scr, ["Screens changed: Acme orders, Acme order, Acme account"])
        self.assertEqual(self.browser.errors, [])

    def test_a_revision_without_kit_hashes_marks_nothing_extra(self) -> None:
        hp = build.history_path(self.doc)
        h = json.loads(hp.read_text(encoding="utf-8"))
        h["revs"][0].pop("kit")   # rev 1 as recorded before kit hashes were
        hp.write_text(json.dumps(h), encoding="utf-8")
        self.to_rev2()
        self.assertNotIn("kit", build.load_history(hp)["revs"][0])
        changes, scr = self.compare()
        self.assertEqual(changes, [])
        self.assertEqual(scr, [])
        self.assertEqual(self.browser.errors, [])


if __name__ == "__main__":
    unittest.main()
