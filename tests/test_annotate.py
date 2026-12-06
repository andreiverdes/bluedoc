"""The comment tools in the dock in Chrome (BLUEDOC_BROWSER_TESTS=1): View, Element, Region, Text and Pen are dock keys
(no Annotate key, no A or E); C M T D pick a tool from any mode, Esc and V go back to View. Pen shows its colours and
widths in a pill above the dock, over the tools; the pick survives a reload, a stroke is drawn in it and the drawing
records it, and the custom colour comes from the picker. A Region drag becomes a note on the smallest element holding
it (a click makes none). Text selected in View gets a Comment button that makes the note Text makes. At 390 px the four
tools fold into one key with a menu above it, and with Pen on a strip above the dock holds a colour key and a width
key, each opening a menu that Esc closes first; Custom opens the picker, inside the window."""
from __future__ import annotations

import json
import time
import unittest

from test_page_state import CHROME, ChromePage, Tab, until
from test_inline_edit import frame_eval

# the dock's mode and its pressed keys
STATE = """(() => { const tb = document.querySelector('.bd-anntb');
  return [tb.dataset.m, [...tb.querySelectorAll(':scope > .bd-key[data-m]')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.getAttribute('aria-label')).join()]; })()"""
CENTRE = "(r => [r.left + r.width / 2, r.top + r.height / 2])(document.querySelector({}).getBoundingClientRect())"
SHOWN = "(e => !!e && e.getClientRects().length > 0)(document.querySelector({}))"
FOLD = ".bd-anntb > .bd-key.fold"
# the page has settled: no finite animation or transition runs (closing the sidebar slides the dock, and the pen's
# pill with it, to the column's new centre over ~150 ms; a click measured mid-slide lands on the next swatch)
SETTLED = "document.getAnimations().every(a => a.playState !== 'running' || a.effect.getComputedTiming().iterations === Infinity)"


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class CommentTools(ChromePage):
    def key(self, tab: Tab, k: str) -> None:
        code = {"Escape": (27, "Escape", ""), "Enter": (13, "Enter", "\r")}.get(k) or (ord(k.upper()), "Key" + k.upper(), k)
        for kind in ("keyDown", "keyUp"):
            self.browser.call("Input.dispatchKeyEvent", {"type": kind, "key": k, "code": code[1], "windowsVirtualKeyCode": code[0],
                                                         **({"text": code[2]} if kind == "keyDown" and code[2] else {})}, tab.session)

    def mouse(self, tab: Tab, kind: str, x: float, y: float, buttons: int = 0) -> None:
        self.browser.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "buttons": buttons, "clickCount": 1}, tab.session)

    def click(self, tab: Tab, sel: str) -> None:
        x, y = tab.ev(CENTRE.format(json.dumps(sel)))
        self.mouse(tab, "mousePressed", x, y, 1)
        self.mouse(tab, "mouseReleased", x, y)

    def drag(self, tab: Tab, x0: float, y0: float, x1: float, y1: float) -> None:
        self.mouse(tab, "mousePressed", x0, y0, 1)
        for i in range(1, 9):
            self.mouse(tab, "mouseMoved", x0 + (x1 - x0) * i / 8, y0 + (y1 - y0) * i / 8, 1)
        self.mouse(tab, "mouseReleased", x1, y1)

    def save_note(self, tab: Tab, note: str) -> None:
        tab.wait_for("!!document.querySelector('.bd-cmp:not([hidden]) textarea')")
        tab.ev(f"(ta => {{ ta.value = {json.dumps(note)}; ta.dispatchEvent(new Event('input', {{bubbles: true}})); }})(document.querySelector('.bd-cmp textarea'))")
        tab.ev("[...document.querySelectorAll('.bd-cmp .bp-btn.primary')].find(b => b.textContent === 'Save').click()")
        tab.wait_for("document.querySelector('.bd-cmp').hidden")

    def page(self, width: int = 1440) -> Tab:
        t = self.open(self.server.url_for(self.plan))
        self.browser.call("Page.bringToFront", {}, t.session)   # the earlier tests' tabs stay open: this one must paint (rAF)
        if width != 1440:
            self.browser.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 844, "deviceScaleFactor": 1, "mobile": False}, t.session)
        t.ev("BP.sidebar({open: false}), scrollTo(0, 0)")
        t.wait_for(SETTLED)
        return t

    def test_the_tools_are_dock_keys_their_keys_switch_and_esc_returns_to_view(self) -> None:
        t = self.page()
        keys = "[...document.querySelectorAll('.bd-anntb > .bd-key')].filter(b => b.getClientRects().length).map(b => b.getAttribute('aria-label'))"
        self.assertEqual(t.ev(keys)[:6], ["View", "Element", "Region", "Text", "Pen", "Hide comment marks"])
        self.assertEqual(t.ev("document.querySelectorAll('.bd-key.ann, .bd-annrow, .bd-anntb > .sw').length"), 0, "the Annotate key and its bar are gone")
        self.assertEqual(t.ev(STATE), ["view", "View"])
        for k, mode, name in (("m", "region", "Region"), ("t", "select", "Text"), ("d", "draw", "Pen"), ("c", "point", "Element"), ("d", "draw", "Pen")):
            self.key(t, k)
            self.assertEqual(t.ev(STATE), [mode, name], k)
        self.key(t, "Escape")
        self.assertEqual(t.ev(STATE), ["view", "View"])
        for k in ("a", "e", "i"):   # the old Annotate, Edit and Interact keys do nothing
            self.key(t, k)
            self.assertEqual(t.ev(STATE), ["view", "View"], k)
        self.key(t, "t")
        self.assertEqual(t.ev(STATE), ["select", "Text"])
        self.key(t, "v")
        self.assertEqual(t.ev(STATE), ["view", "View"])
        self.click(t, ".bd-anntb > [data-m=region]")
        self.assertEqual(t.ev(STATE), ["region", "Region"])
        self.click(t, ".bd-anntb > [data-m=view]")
        self.assertEqual(t.ev(STATE), ["view", "View"])
        self.assertFalse(t.ev(SHOWN.format(json.dumps(FOLD))), "the fold key shows on phones only")
        self.assertEqual(self.browser.errors, [])

    def test_pen_colour_and_width_persist_and_a_drawing_records_them(self) -> None:
        t = self.page()
        self.key(t, "c")
        self.assertFalse(t.ev(SHOWN.format(json.dumps(".bd-annb.opt"))), "the pen's pill shows with Pen only")
        self.key(t, "d")
        self.assertTrue(t.ev(SHOWN.format(json.dumps(".bd-annb.opt"))))
        # above the dock, its left edge over Element
        self.assertEqual(t.ev("(p => Math.round(p.left - document.querySelector('.bd-anntb > [data-m=point]').getBoundingClientRect().left))(document.querySelector('.bd-annb.opt').getBoundingClientRect())"), 1)
        self.assertLess(t.ev("document.querySelector('.bd-annb.opt').getBoundingClientRect().bottom"), t.ev("document.querySelector('.bd-anntb').getBoundingClientRect().top"))
        t.wait_for(SETTLED)   # the pill has settled under the pointer: its own entrance and the dock under it
        self.click(t, ".bd-annb.opt [data-pen=violet]")
        self.click(t, ".bd-annb.opt [data-w='7']")
        self.assertEqual(t.ev("[localStorage.getItem('bluedoc:pen'), localStorage.getItem('bluedoc:pen-width')]"), ["violet", "7"])
        t.go(t.ev("location.href"))
        t.ev("BP.sidebar({open: false}), scrollTo(0, 0)")
        t.wait_for(SETTLED)
        self.key(t, "d")
        self.assertEqual(t.ev("[...document.querySelectorAll('.bd-annb.opt [aria-pressed=true]')].map(b => b.dataset.pen || b.dataset.w)"), ["violet", "7"])
        x, y = t.ev("(r => [r.left + 40, r.bottom + 60])(document.querySelector('h1').getBoundingClientRect())")
        self.drag(t, x, y, x + 240, y + 50)
        t.wait_for("!!document.querySelector('.bd-cmp:not([hidden])') && !!document.querySelector('.bd-ann-ink path')")
        # the drawing being written shows in its pen, 2 px wider while it is on
        ink = "getComputedStyle(document.querySelector('.bd-ann-ink path'))"
        self.assertEqual(t.ev(f"{ink}.strokeWidth"), "9px")
        self.assertEqual(t.ev(f"{ink}.stroke"), t.ev("getComputedStyle(document.querySelector('.bd-annb.opt [data-pen=violet]')).backgroundColor"))
        self.save_note(t, "Acme: circle the title")
        a = t.ev("BP.annotations()")[0]
        self.assertEqual([a["type"], a["color"], a["width"]], ["draw", "violet", 7])
        # the custom colour: the picker's hex, then Use (Enter); the swatch shows it, the next drawing records it
        self.click(t, ".bd-annb.opt .cust")
        t.wait_for("document.activeElement === document.querySelector('.bd-cpick .f')")
        t.ev("(f => { f.value = '#12ab34'; f.dispatchEvent(new Event('input', {bubbles: true})); })(document.querySelector('.bd-cpick .f'))")
        self.key(t, "Enter")
        t.wait_for("document.querySelector('.bd-annpop').hidden")
        self.assertEqual(t.ev("[localStorage.getItem('bluedoc:pen'), localStorage.getItem('bluedoc:pen-custom')]"), ["#12ab34", "#12ab34"])
        self.assertEqual(t.ev("(b => [b.getAttribute('aria-pressed'), b.classList.contains('set')])(document.querySelector('.bd-annb.opt .cust'))"), ["true", True])
        self.drag(t, x, y + 120, x + 200, y + 150)
        self.save_note(t, "Acme: and this")
        self.assertEqual(t.ev("BP.annotations().map(a => a.color)"), ["violet", "#12ab34"])
        self.assertEqual(self.browser.errors, [])

    def test_a_region_drag_makes_a_note_on_the_smallest_element_holding_it(self) -> None:
        t = self.page()
        self.key(t, "m")
        l, top = t.ev("(r => [r.left, r.top])(document.querySelector('.bd-tldr-card').getBoundingClientRect())")
        self.drag(t, l + 100, top + 30, l + 104, top + 33)   # under 8 px: nothing
        time.sleep(0.3)
        self.assertIsNone(t.ev("BP.comments().draft"))
        self.drag(t, l + 100, top + 30, l + 400, top + 90)
        t.wait_for("!!document.querySelector('.bd-cmp:not([hidden])')")
        self.assertEqual(t.ev("document.querySelector('.bd-cmp .lb').textContent"), "Region on TL;DR")
        t.wait_for(SHOWN.format(json.dumps(".bd-ann-rgn")))
        self.save_note(t, "Acme: say which step comes first")
        a = t.ev("BP.annotations()")[0]
        self.assertEqual([a["type"], a["target"]["key"]], ["region", "tldr"])
        self.assertEqual(len(a["box"]), 4)
        self.assertTrue(all(-0.1 <= v <= 1.1 for v in a["box"]), a["box"])
        self.assertTrue(t.ev(SHOWN.format(json.dumps(".bd-ann-rgn"))), "a saved region keeps its box")
        md = t.ev("BP.changesPayload().markdown")
        self.assertIn("**Region on TL;DR** (region) `tldr`", md)
        self.assertEqual(t.ev("BP.changesPayload().annotations[0].type"), "region")
        # the server keeps it (state.db): a reload draws it again
        key = "__ann:" + a["id"]
        self.assertTrue(until(lambda: key in self.state(self.server.url_for(self.plan))), "the server dropped the region")
        t.go(t.ev("location.href"))
        t.wait_for(SHOWN.format(json.dumps(".bd-ann-rgn")))
        self.assertEqual(self.browser.errors, [])

    def test_text_selected_in_view_gets_a_comment_button(self) -> None:
        t = self.page()
        # the TL;DR's first line of text
        x0, y, x1 = t.ev("""(() => { const w = document.createTreeWalker(document.querySelector('.bd-tldr-card'), NodeFilter.SHOW_TEXT); let n;
          while ((n = w.nextNode()) && n.data.trim().length < 20); const r = document.createRange(); r.selectNodeContents(n);
          const b = r.getClientRects()[0]; return [b.left + 2, b.top + b.height / 2, b.left + Math.min(220, b.width - 2)]; })()""")
        self.drag(t, x0, y, x1, y)
        t.wait_for(SHOWN.format(json.dumps(".bd-selc")))
        quote = t.ev("getSelection().toString().trim()")
        self.assertTrue(quote)
        self.key(t, "Escape")   # Esc hides it and leaves the selection
        self.assertFalse(t.ev(SHOWN.format(json.dumps(".bd-selc"))))
        self.assertEqual(t.ev("getSelection().toString().trim()"), quote)
        t.ev("getSelection().removeAllRanges()")   # a press on selected text would drag it, not select
        self.drag(t, x0, y, x1, y)
        t.wait_for(SHOWN.format(json.dumps(".bd-selc")))
        self.click(t, ".bd-selc")
        t.wait_for("!!document.querySelector('.bd-cmp:not([hidden])')")
        self.assertEqual(t.ev("document.querySelector('.bd-anntb').dataset.m"), "view", "the page stays in View")
        self.save_note(t, "Acme: shorter, please")
        a = t.ev("BP.annotations()")[0]
        self.assertEqual([a["type"], a["target"]["key"], a["quote"]], ["text", "tldr", quote])
        self.assertFalse(t.ev(SHOWN.format(json.dumps(".bd-selc"))))
        self.assertEqual(self.browser.errors, [])

    def test_at_390_px_the_tools_fold_into_one_key_and_pen_gets_a_strip(self) -> None:
        t = self.page(390)
        shown = lambda sel: t.ev(SHOWN.format(json.dumps(sel)))   # noqa: E731
        rect = "(r => [r.left, r.top, r.right, r.bottom].map(Math.round))(document.querySelector({}).getBoundingClientRect())"
        box = lambda sel: t.ev(rect.format(json.dumps(sel)))   # noqa: E731
        fold = f"(k => [k.getAttribute('aria-pressed'), k.getAttribute('aria-expanded'), k.dataset.ic])(document.querySelector({json.dumps(FOLD)}))"
        keys = "[...document.querySelectorAll('.bd-anntb > .bd-key')].filter(b => b.getClientRects().length).map(b => b.getAttribute('aria-label'))"
        self.assertEqual(t.ev(keys)[:3], ["View", "Comment tools", "Hide comment marks"])
        self.assertEqual(t.ev(fold), ["false", "false", "element"], "in View the fold key shows Element's icon")
        # its menu: the four tools above it; a pick closes it
        self.click(t, FOLD)
        t.wait_for(SHOWN.format(json.dumps(".bd-annb.menu")))
        self.assertEqual(t.ev("[...document.querySelectorAll('.bd-annb.menu .bd-key')].map(b => b.getAttribute('aria-label'))"), ["Element", "Region", "Text", "Pen"])
        self.assertLess(box(".bd-annb.menu")[3], box(FOLD)[1])
        self.assertEqual(t.ev(fold)[1], "true")
        self.click(t, ".bd-annb.menu [data-m=region]")
        self.assertFalse(shown(".bd-annb.menu"))
        self.assertEqual(t.ev(STATE), ["region", "Region"])
        self.assertEqual(t.ev(fold), ["true", "false", "region"])
        self.click(t, FOLD)   # Esc closes the menu first; the tool stays
        t.wait_for(SHOWN.format(json.dumps(".bd-annb.menu")))
        self.key(t, "Escape")
        t.wait_for("document.querySelector('.bd-annb.menu').hidden")
        self.assertEqual(t.ev(STATE)[0], "region")
        # Pen: a strip above the dock, centred, with the colour key and the width key; no pill
        self.assertFalse(shown(".bd-annb.strip"))
        self.key(t, "d")
        self.assertEqual(t.ev(fold)[2], "pencil")
        self.assertTrue(shown(".bd-annb.strip"))
        self.assertFalse(shown(".bd-annb.opt"))
        s, tb = box(".bd-annb.strip"), box(".bd-anntb")
        self.assertLessEqual(abs((s[0] + s[2]) - (tb[0] + tb[2])), 2, "the strip is centred over the dock")
        self.assertLess(s[3], tb[1])
        self.click(t, ".bd-key.sty[aria-label='Pen colour']")
        t.wait_for(SHOWN.format(json.dumps(".bd-annpop")))
        self.assertEqual(t.ev("document.querySelectorAll('.bd-annpop .sw button').length"), 7)
        self.assertLess(box(".bd-annpop")[3], s[1], "the menu opens above the strip")
        self.click(t, ".bd-annpop [data-pen=warn]")
        t.wait_for("document.querySelector('.bd-annpop').hidden")
        self.assertEqual(t.ev("[localStorage.getItem('bluedoc:pen'), document.querySelector('.bd-key.sty .dot').classList.contains('bd-pen-warn')]"), ["warn", True])
        self.click(t, ".bd-key.sty[aria-label='Stroke width']")
        t.wait_for(SHOWN.format(json.dumps(".bd-annpop")))
        self.assertEqual(t.ev("document.querySelectorAll('.bd-annpop .bd-wt button').length"), 3)
        self.key(t, "Escape")   # the menu first, the tool stays
        t.wait_for("document.querySelector('.bd-annpop').hidden")
        self.assertEqual(t.ev(STATE)[0], "draw")
        self.click(t, ".bd-key.sty[aria-label='Stroke width']")
        self.click(t, ".bd-annpop [data-w='2']")
        self.assertEqual(t.ev("localStorage.getItem('bluedoc:pen-width')"), "2")
        self.assertEqual(t.ev("document.querySelector('.bd-key.sty svg.w line').getAttribute('stroke-width')"), "2")
        # Custom: the picker takes the colour menu's place, inside the window, the hex field in its row
        self.click(t, ".bd-key.sty[aria-label='Pen colour']")
        t.wait_for(SHOWN.format(json.dumps(".bd-annpop .cust")))
        self.click(t, ".bd-annpop .cust")
        t.wait_for("document.activeElement === document.querySelector('.bd-cpick .f')")
        p, hx = box(".bd-cpick"), box(".bd-cpick .hex")
        self.assertEqual(p[2] - p[0], 204, "the picker keeps its width")
        self.assertTrue(p[0] >= 0 and p[2] <= 390, p)
        self.assertLessEqual(hx[2], p[2] - 10, "the hex row overflows the picker")
        self.key(t, "Escape")
        t.wait_for("document.querySelector('.bd-annpop').hidden")
        self.key(t, "Escape")
        self.assertEqual(t.ev(STATE), ["view", "View"])
        self.assertFalse(shown(".bd-annb.strip"))
        self.assertEqual(self.browser.errors, [])


# the first shown match's box, rounded: [left, top, width, height]
BOX = "(sel => (e => e && (r => [r.left, r.top, r.width, r.height].map(Math.round))(e.getBoundingClientRect()))([...document.querySelectorAll(sel)].find(e => e.checkVisibility())))"
# the cursor of what is under a point
CURSOR_AT = "((x, y) => (e => e ? getComputedStyle(e).cursor : null)(document.elementFromPoint(x, y)))"


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class BoardMarksAndToolbars(ChromePage):
    """On a board a Region drawn beside the screens lives on the board: it pans and zooms with it (in the board's marks
    layer, in board px, not the window). In every tool the toolbars and trays keep the default arrow, step after step.
    Element shows its cursor and outlines the element under the pointer, with its label, on a doc page and inside a
    board's screen, and a click pins a comment there; a pin in the board's marks layer keeps the pointer in every tool
    (out of the drawing layer, a click opens its comment), as the page's pins do."""
    mouse, drag, save_note = CommentTools.mouse, CommentTools.drag, CommentTools.save_note

    def board(self, doc: str = "acme-fit-design.bluedoc.json") -> Tab:
        t = self.open(self.server.url_for(self.docs / doc))
        self.browser.call("Page.bringToFront", {}, t.session)
        t.wait_for("!!BP.board()", 20)
        t.ev("BP.sidebar({open: false}), 1")
        time.sleep(0.6)
        return t

    def wheel(self, t: Tab, x: float, y: float, dy: float, ctrl: bool = False) -> None:
        self.browser.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": x, "y": y, "deltaX": 0, "deltaY": dy, **({"modifiers": 2} if ctrl else {})}, t.session)

    def test_a_region_beside_the_screens_pans_and_zooms_with_the_board(self) -> None:
        t = self.board()
        t.ev("BP.setMode('region')")
        # the board's room clear of the left pane, which lies over the board
        b = t.ev("(r => [Math.max(r.left, document.documentElement.classList.contains('bd-lp-open') ? document.querySelector('.bd-lp').getBoundingClientRect().right : 0), r.top, r.right, r.bottom])"
                 "(document.querySelector('.bd-board').getBoundingClientRect())")
        x0, y0 = b[0] + 100, b[3] - 250   # empty board, below and left of the screens
        self.assertFalse(t.ev(f"!!document.elementsFromPoint({x0}, {y0}).find(e => e.closest('.bd-ab'))"), "the spot isn't on a screen")
        self.drag(t, x0, y0, x0 + 160, y0 + 110)
        t.wait_for("!!document.querySelector('.bd-cmp:not([hidden])')")
        self.assertEqual(t.ev("document.querySelector('.bd-cmp .lb').textContent"), "Region on Board")
        rgn, world = f"{BOX}({json.dumps('.bd-bmk .bd-ann-rgn')})", f"{BOX}({json.dumps('.bd-ab[data-ab=login]')})"   # a screen: the board's pan and zoom
        before, w0 = t.wait_for(rgn), t.ev(world)
        # a pan: the box moves with the board, by the same delta
        self.wheel(t, b[0] + 400, b[1] + 300, 160)
        t.wait_for(f"{world}[1] !== {w0[1]}")
        w1 = t.ev(world)
        after = t.wait_for(f"(r => r && r[1] !== {before[1]} && r)({rgn})", 4)
        self.assertNotEqual(w1[1] - w0[1], 0)
        self.assertLessEqual(abs((after[1] - before[1]) - (w1[1] - w0[1])), 1, (before, after, w0, w1))
        self.assertEqual(after[0], before[0])
        # a zoom: the box scales with the board
        cx, cy = after[0] + after[2] / 2, after[1] + after[3] / 2   # zoom about the box, so it stays in view
        k1 = t.ev("BP.board().k")
        for _ in range(2):
            self.wheel(t, cx, cy, -120, ctrl=True)
        t.wait_for(f"{world}[2] !== {w1[2]}")
        time.sleep(0.8)   # the zoom settles
        zoomed, k = t.wait_for(rgn), t.ev("BP.board().k") / k1
        self.assertLessEqual(abs(zoomed[2] - after[2] * k), 2, (after, zoomed, k))
        self.save_note(t, "Acme: a step count card here")
        # what goes to the agent: the key names the board, and the region's box comes with it, in board px and on the
        # screens under it (none here: it is beside them)
        p = t.ev("BP.changesPayload()")
        a = next(x for x in p["annotations"] if x["type"] == "region")
        self.assertEqual(a["target"]["key"], "board:main")   # the Acme Fit board's id
        self.assertEqual(len(a["box"]), 4)
        self.assertEqual(set(a["where"]), {"board", "on"})
        self.assertEqual(a["where"]["on"], [])
        self.assertGreater(a["where"]["board"]["w"], 100)
        self.assertIn(f"   Where: on the board at x {a['where']['board']['x']}, y {a['where']['board']['y']}", p["markdown"])
        # one across a screen: its part on that screen, in the screen's own px
        t.ev("BP.board({focus: 'login'}), 1")
        time.sleep(0.8)
        sb = t.ev("(r => [r.left, r.top, r.right, r.bottom])(document.querySelector('.bd-ab[data-ab=login]').getBoundingClientRect())")
        self.drag(t, sb[0] - 30, sb[1] + 10, sb[0] + (sb[2] - sb[0]) / 2, sb[1] + 40)
        t.wait_for("!!document.querySelector('.bd-cmp:not([hidden])')")
        self.save_note(t, "Acme: the logo sits too close to the edge")
        p = t.ev("BP.changesPayload()")
        a = [x for x in p["annotations"] if x["type"] == "region"][-1]
        self.assertEqual([o["artboard"] for o in a["where"]["on"]], ["login"], a)
        self.assertEqual(a["where"]["on"][0]["x"], 0)
        self.assertIn("on `artboard:login` at x 0,", p["markdown"])
        self.assertEqual(self.browser.errors, [])

    def test_toolbars_keep_the_default_arrow_in_every_tool(self) -> None:
        bars = {"dock": ".bd-anntb", "board toolbar": ".bd-btb", "left tray": ".bd-stripe.l", "right tray": ".bd-stripe.r", "app bar": ".bd-bar",
                "pane header": ".bd-lp .bd-pane-h"}
        t = self.board()
        t.ev("BP.board().panel || document.querySelector('.bd-stripe.l .bd-sk[data-f]').click(), 1")
        time.sleep(0.5)
        for mode in ("point", "region", "select", "draw", "link", "frame"):
            self.assertTrue(t.ev(f"BP.setMode({mode!r})"), mode)
            for name, sel in bars.items():
                box = t.ev(f"{BOX}({json.dumps(sel)})")
                if not box:
                    continue
                with self.subTest(mode=mode, bar=name):
                    seen = []
                    for i in range(6):   # across the bar, a pointermove each step
                        x, y = box[0] + box[2] * (0.1 + 0.8 * i / 5), box[1] + box[3] / 2
                        self.mouse(t, "mouseMoved", x, y)
                        seen.append(t.ev(f"{CURSOR_AT}({x}, {y})"))
                    self.assertEqual(set(seen), {"default"}, seen)
        self.assertEqual(self.browser.errors, [])

    def test_element_shows_its_cursor_and_outline_on_the_page_and_in_a_screen_and_board_pins_keep_the_pointer(self) -> None:
        el_cur = 'url("data:image/svg+xml,'
        hov = "(h => h && !h.hidden ? [(r => [r.left, r.top, r.width, r.height].map(Math.round))(h.getBoundingClientRect()), h.textContent] : null)(document.querySelector({}))"
        # a doc page: a section title, clear of the app bar and the dock
        t = self.open(self.server.url_for(self.plan))
        self.browser.call("Page.bringToFront", {}, t.session)
        t.ev("BP.sidebar({open: false}), scrollTo(0, 0)")
        self.assertTrue(t.ev("BP.setMode('point')"))
        h2 = t.wait_for("(e => e && (r => [r.left, r.top, r.width, r.height])(e.getBoundingClientRect()))([...document.querySelectorAll('.bp-sec > h2')]"
                        ".find(e => e.checkVisibility() && e.getBoundingClientRect().top > 100 && e.getBoundingClientRect().bottom < innerHeight - 140))")
        x, y = h2[0] + min(40, h2[2] / 2), h2[1] + h2[3] / 2
        self.mouse(t, "mouseMoved", x - 2, y - 2)
        self.mouse(t, "mouseMoved", x, y)
        self.assertTrue(t.ev(f"{CURSOR_AT}({x}, {y})").startswith(el_cur))
        box, label = t.wait_for(hov.format(json.dumps(".bd-ann-hov")))
        self.assertEqual(label, "Section title")
        for got, want in zip(box, [h2[0] - 3, h2[1] - 3, h2[2] + 6, h2[3] + 6]):
            self.assertLessEqual(abs(got - want), 1, (box, h2))
        self.mouse(t, "mousePressed", x, y, 1)
        self.mouse(t, "mouseReleased", x, y)
        self.assertTrue(t.wait_for("(c => !c.hidden && c.querySelector('.lb').textContent)(document.querySelector('.bd-cmp'))"))
        # a board's screen: its frame shows Element's cursor and outlines the element, the board labels it
        t = self.board()
        t.wait_for("(a => a && a.ready)(BP.board().artboards.find(a => a.id === 'login'))", 20)
        t.ev("BP.board({focus: 'login'}), 1")
        time.sleep(0.8)
        self.assertTrue(t.ev("BP.setMode('point')"))
        screen = f"{self.server.host}*acme-fit-design.design/login.html"
        fr = until(lambda: frame_eval(t, screen, "(e => e && (r => [r.left, r.top, r.width, r.height])(e.getBoundingClientRect()))"
                                                 "([...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Sign in'))"))
        self.assertTrue(fr, "the screen has no Sign in key")
        f = t.ev("(f => (r => [r.left, r.top, r.width / f.offsetWidth])(f.getBoundingClientRect()))(document.querySelector('iframe.bd-ab-fr[data-ab=login]'))")
        fx, fy = fr[0] + fr[2] / 2, fr[1] + fr[3] / 2
        x, y = f[0] + fx * f[2], f[1] + fy * f[2]
        # the frame has Element's mode once its cursor shows (Element's, not the key's own pointer); then a move outlines
        cur = until(lambda: frame_eval(t, screen, f"(c => c.startsWith({json.dumps(el_cur)}) && c)(getComputedStyle(document.elementFromPoint({fx}, {fy})).cursor)"))
        self.assertTrue(cur, frame_eval(t, screen, f"getComputedStyle(document.elementFromPoint({fx}, {fy})).cursor"))

        page_hov, screen_hov = hov.format(json.dumps(".bd-ann-hov")), hov.format(json.dumps(".bd-ab[data-ab=login] .bd-ab-hov"))
        frame_ol = "(o => o && o.style.display === 'block' && (r => [r.left, r.top, r.width, r.height])(o.getBoundingClientRect()))(document.getElementById('bd-inspect'))"
        bezel = f[0] - 4   # the screen's edge, beside its frame: the page outlines the screen

        def outlined():
            self.mouse(t, "mouseMoved", bezel, y)
            self.mouse(t, "mouseMoved", x - 2, y - 2)
            self.mouse(t, "mouseMoved", x, y)
            return frame_eval(t, screen, frame_ol)
        self.mouse(t, "mouseMoved", bezel, y)
        self.assertEqual(t.wait_for(page_hov)[1], "Screen")
        ol = until(outlined)
        self.assertTrue(ol, "no outline in the screen")
        for got, want in zip(ol, [fr[0] - 2, fr[1] - 2, fr[2] + 4, fr[3] + 4]):
            self.assertLessEqual(abs(got - want), 1, (ol, fr))
        self.assertTrue(t.wait_for(screen_hov)[1])
        # in the frame the page's own outline (the screen's, as the pointer crossed its edge) is gone
        self.assertTrue(t.wait_for(f"!{page_hov}"))
        # out of it, the screen's label and the frame's outline go; the page outlines the screen again
        self.mouse(t, "mouseMoved", bezel, y)
        self.assertTrue(t.wait_for(f"!{screen_hov}"))
        self.assertTrue(until(lambda: frame_eval(t, screen, f"!{frame_ol}")), "the frame kept its outline")
        self.assertEqual(t.wait_for(page_hov)[1], "Screen")
        self.assertTrue(until(outlined))
        self.mouse(t, "mousePressed", x, y, 1)
        self.mouse(t, "mouseReleased", x, y)
        self.save_note(t, "Acme: Sign in, bolder")
        n = len(t.ev("BP.annotations()"))
        # its pin, in the board's marks layer: the pointer in every tool (Region's and Pen's layer leaves it out), and in
        # Element a click opens its comment
        pin = t.wait_for(f"{BOX}('.bd-bmk .bd-ann-pin')")
        px, py = pin[0] + pin[2] / 2, pin[1] + pin[3] / 2
        for mode in ("point", "select", "region", "draw"):
            self.assertTrue(t.ev(f"BP.setMode({mode!r})"), mode)
            self.mouse(t, "mouseMoved", px, py)
            self.assertEqual(t.ev(f"{CURSOR_AT}({px}, {py})"), "pointer", mode)
        self.assertTrue(t.ev("BP.setMode('point')"))
        self.mouse(t, "mousePressed", px, py, 1)
        self.mouse(t, "mouseReleased", px, py)
        time.sleep(0.3)
        self.assertTrue(t.ev("document.querySelector('.bd-cmp').hidden"), "a click on a pin made a new comment")
        self.assertEqual(len(t.ev("BP.annotations()")), n)
        self.assertEqual(self.browser.errors, [])



if __name__ == "__main__":
    unittest.main()
