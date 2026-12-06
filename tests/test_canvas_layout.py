"""Blueprint canvases laid out and routed as the page does it (board-geo.js's canvasLayout, canvasFit, canvasFrame,
canvasRoutes, under node), over every canvas of every example and tests/fixtures/canvas-tight.bluedoc.json (a col/row
canvas with long labels between neighbours and on frame ports), at every scope:
- no two nodes nearer each other than the base gap (CANVAS.gap) across or down;
- no edge through a node, its own two aside;
- no edge label on a node or on another label;
- no edge label on another edge's line.
build.py's canvas_layout (the validator's, and serve.py's home cards') places nodes where the page does. In Chrome
(BLUEDOC_BROWSER_TESTS=1) the drawn canvas keeps the same rules: its edges, sampled along their paths, stay off the
nodes and the other edges' labels; an edge a flow's ball runs on still draws its line (a straight one too); and a lit
node (a proposed one, one the ball has reached) keeps its box, its glow no wider than the node's own region. Skipped
without node."""
from __future__ import annotations

import base64
import json
import shutil
import subprocess
import tempfile
import time
import unittest
import zlib
from pathlib import Path

from _support import EXAMPLES, EXAMPLE_STEMS, REPO, SKILL, load_json, template_text

import build

NODE = shutil.which("node")
GEO = SKILL / "assets" / "board-geo.js"
TIGHT = REPO / "tests" / "fixtures" / "canvas-tight.bluedoc.json"
GAP = 80   # board-geo.js CANVAS.gap: the least space between two nodes of a scope, across or down

# stdin: [[name, canvas]]; stdout: per scope {where, gap, nodes: [{id, x, y, w, h}], edges: [{id, from, to, points,
# label: {x, y, w, h} | null}]}, every scope of every canvas, laid out and routed as the page's prepScope and
# buildScope do it
RUNNER = """
const G = require(process.argv[1]);
const canvases = JSON.parse(require('fs').readFileSync(0, 'utf8')), out = [];
const sys = n => !!(n.children && n.children.nodes && n.children.nodes.length);
function scope(s, owner, where) {
  const boxes = G.canvasLayout(s);
  const frame = owner ? G.canvasFrame(owner.w, owner.h, G.canvasFit(owner.w, owner.h, G.canvasBounds(boxes), G.canvasRoom(s))) : null;
  const edges = G.canvasRoutes(s, boxes, frame).map(({ id, edge, route }) => {
    const w = edge.label ? G.canvasLabelW(edge.label) : 0, h = G.CANVAS.labelH;
    return { id, from: edge.from, to: edge.to, points: route.points,
      label: edge.label ? { x: route.label.x - w / 2, y: route.label.y - h / 2, w, h } : null };
  });
  out.push({ where, gap: G.CANVAS.gap, nodes: (s.nodes || []).map((n, k) => ({ id: n.id, ...boxes[k] })), edges });
  (s.nodes || []).forEach((n, k) => { if (sys(n)) scope(n.children, boxes[k], `${where}/${n.id}`); });
}
for (const [name, c] of canvases) scope(c, null, name);
process.stdout.write(JSON.stringify(out));
"""


def canvases(stem_paths: list[Path]) -> list[tuple[str, dict]]:
    out = []
    for p in stem_paths:
        for b in build.all_blocks(load_json(p)):
            if b.get("type") == "canvas":
                out.append((f"{p.name.split('.')[0]}#{b['id']}", b))
    return out


def scopes(cs: list[tuple[str, dict]]) -> list[dict]:
    r = subprocess.run([NODE, "-e", RUNNER, str(GEO)], input=json.dumps(cs), capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def overlap(a: dict, b: dict) -> float:
    return max(0, min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])) * max(0, min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]))


def through(a: list, b: list, r: dict) -> bool:
    """Does segment a-b pass through the inside of r (running along its border is not through)."""
    return max(a[0], b[0]) > r["x"] and min(a[0], b[0]) < r["x"] + r["w"] and max(a[1], b[1]) > r["y"] and min(a[1], b[1]) < r["y"] + r["h"]


def apart(a: dict, b: dict) -> float:
    """The space between two boxes: across when they share rows, down when they share columns, else the larger."""
    return max(b["x"] - (a["x"] + a["w"]), a["x"] - (b["x"] + b["w"]), b["y"] - (a["y"] + a["h"]), a["y"] - (b["y"] + b["h"]))


def problems(sc: dict) -> list[str]:
    """Every broken rule in one routed scope, as text."""
    out, nodes, edges = [], sc["nodes"], sc["edges"]
    for i, a in enumerate(nodes):
        for b in nodes[i + 1:]:
            if apart(a, b) < GAP - 1e-6:
                out.append(f"nodes {a['id']} and {b['id']} are {apart(a, b):.0f} apart (< {GAP})")
    for e in edges:
        segs = list(zip(e["points"], e["points"][1:]))
        for n in nodes:
            if n["id"] not in (e["from"], e["to"]) and any(through(a, b, n) for a, b in segs):
                out.append(f"edge {e['id']} runs through node {n['id']}")
        lr = e["label"]
        if not lr:
            continue
        for n in nodes:
            if overlap(lr, n) > 1e-6:
                out.append(f"edge {e['id']}'s label is on node {n['id']}")
        for f in edges:
            if f is e:
                continue
            if f["label"] and f["id"] > e["id"] and overlap(lr, f["label"]) > 1e-6:
                out.append(f"the labels of {e['id']} and {f['id']} overlap")
            if any(through(a, b, lr) for a, b in zip(f["points"], f["points"][1:])):
                out.append(f"edge {e['id']}'s label is on edge {f['id']}'s line")
    return [f"{sc['where']}: {p}" for p in out]


@unittest.skipUnless(NODE, "node not installed")
class CanvasInvariants(unittest.TestCase):
    def test_the_tight_canvas_keeps_nodes_edges_and_labels_apart(self) -> None:
        found = scopes(canvases([TIGHT]))
        self.assertEqual(len(found), 6, "the root and its five systems")
        self.assertEqual({sc["gap"] for sc in found}, {GAP})
        self.assertEqual([p for sc in found for p in problems(sc)], [])

    def test_every_example_canvas_keeps_nodes_edges_and_labels_apart(self) -> None:
        cs = canvases([EXAMPLES / f"{s}.bluedoc.json" for s in EXAMPLE_STEMS])
        self.assertTrue(cs, "no example has a canvas")
        self.assertEqual([p for sc in scopes(cs) for p in problems(sc)], [])

    def test_build_places_nodes_where_the_page_does(self) -> None:
        """build.canvas_layout (the validator's overlap check, serve.py's home card) and board-geo.js's canvasLayout
        give every node of every scope the same box."""
        cs = canvases([TIGHT] + [EXAMPLES / f"{s}.bluedoc.json" for s in EXAMPLE_STEMS])
        page = {sc["where"]: [[n["x"], n["y"], n["w"], n["h"]] for n in sc["nodes"]] for sc in scopes(cs)}

        def walk(s: dict, where: str):
            yield where, s
            for n in s.get("nodes") or []:
                if (n.get("children") or {}).get("nodes"):
                    yield from walk(n["children"], f"{where}/{n['id']}")
        for name, c in cs:
            for where, s in walk(c, name):
                got = [[round(v, 6) for v in b] for b in build.canvas_layout(s)]
                self.assertEqual(got, [[round(v, 6) for v in b] for b in page[where]], where)


class CanvasValidation(unittest.TestCase):
    def test_the_tight_canvas_validates(self) -> None:
        rep = build.validate(load_json(TIGHT))
        self.assertEqual((rep.errors, rep.warnings), ([], []))

    def test_placed_nodes_nearer_than_the_gap_warn(self) -> None:
        doc = load_json(TIGHT)
        c = next(b for b in build.all_blocks(doc) if b.get("type") == "canvas")
        c["nodes"] = [{"id": "a", "label": "A", "x": 0, "y": 0}, {"id": "b", "label": "B", "x": 230, "y": 0}]
        c["edges"], c["flows"] = [{"from": "a", "to": "b", "label": "call"}], []
        rep = build.validate(doc)
        self.assertEqual(rep.errors, [])
        self.assertTrue(any("'a' and 'b' are 50 px apart" in w for w in rep.warnings), rep.warnings)
        c["nodes"][1]["x"] = 150
        self.assertTrue(any("'a' and 'b' overlap" in e for e in build.validate(doc).errors))


try:
    from test_page_state import CHROME, Browser, Tab
except ImportError:   # pragma: no cover
    CHROME = None

# in the page: for the canvas `cid`, every scope's nodes (canvas px) and, per edge, points sampled every 2 px along
# its drawn path and its label's box, all in the root's units
PAGE_SCOPES = """(cid => {
  const cv = BP.canvases[cid], out = [];
  const walk = s => {
    const a = s._abs, m = a.s;
    const nodes = s.nodes.map(n => ({ id: n.id, x: n._abs.x, y: n._abs.y, w: n._abs.w, h: n._abs.h }));
    const edges = Object.entries(s._edgeEls).map(([id, { path, e }]) => {
      const len = path.getTotalLength(), pts = [];
      for (let d = 0; d <= len; d += 2) { const p = path.getPointAtLength(d); pts.push([a.x + p.x * m, a.y + p.y * m]); }
      const g = s._g.querySelector(`.bp-elbl[data-edge="${CSS.escape(id)}"] rect`);
      const r = g && g.getBBox(), t = g && g.parentNode.transform.baseVal.consolidate().matrix;
      return { id, from: e.from, to: e.to, pts, label: r ? { x: a.x + (t.e + r.x) * m, y: a.y + (t.f + r.y) * m, w: r.width * m, h: r.height * m } : null, scale: m };
    });
    out.push({ nodes, edges });
    for (const n of s.nodes) if (n._sys) walk(n.children);
  };
  walk(cv.root);
  return out;
})"""

# in the page: every element of the canvas drawn through an SVG filter, with its class, its box and the filter's region
# (both in the element's user units). The region of a filter in user space is the filter's own x/y/width/height, else
# those fractions of the element's bounding box
FILTERED = """(() => [...document.querySelectorAll('.bp-canvas svg *')].flatMap(el => {
  const m = /url\\("?#([^")]+)"?\\)/.exec(getComputedStyle(el).filter);
  if (!m) return [];
  const f = document.getElementById(m[1]), b = el.getBBox(), user = f.getAttribute('filterUnits') === 'userSpaceOnUse';
  const len = (a, d, of) => { const v = f.getAttribute(a) ?? d; return user ? parseFloat(v) : (v.endsWith('%') ? parseFloat(v) / 100 : parseFloat(v)) * of; };
  return [{ el: (el.closest('.bp-node') || {}).dataset?.key || el.getAttribute('data-edge') || el.tagName, cls: el.getAttribute('class'), box: [b.width, b.height],
            region: [len('width', '120%', b.width), len('height', '120%', b.height)] }];
}))()"""


def flow_page(test: unittest.TestCase, canvas: dict) -> tuple:
    """Chrome (closed when the test ends) on a page of one Acme canvas, scrolled to it; (browser, tab)."""
    tmp = Path(tempfile.mkdtemp(prefix="bluedoc-canvas-"))
    test.addCleanup(shutil.rmtree, tmp, True)
    browser = Browser(tmp / "profile")
    test.addCleanup(browser.close)
    tab = Tab(browser)
    doc = {"id": f"acme-{canvas['id']}", "title": canvas["title"], "meta": {"kind": "Architecture", "date": "2026-11-24"},
           "sections": [{"id": "arch", "title": "Architecture", "blocks": [canvas]}]}
    page = tmp / f"{canvas['id']}.html"
    page.write_text(build.build(doc, template_text(), None, problems=[]), encoding="utf-8")
    browser.call("Emulation.setDeviceMetricsOverride", {"width": 1200, "height": 900, "deviceScaleFactor": 1, "mobile": False}, tab.session)
    tab.go(page.as_uri())
    tab.wait_for(f"!!BP.canvases[{json.dumps(canvas['id'])}] && !!BP.canvases[{json.dumps(canvas['id'])}].focusPlayer")
    tab.ev("document.querySelector('.bp-canvas').scrollIntoView({ block: 'center' })")
    return browser, tab


def pixel(browser, tab, x: float, y: float) -> tuple:
    """The page's colour at (x, y), from a 1 px screenshot (its PNG's one row: a filter byte, then RGB(A))."""
    png = base64.b64decode(browser.call("Page.captureScreenshot", {"format": "png", "clip": {"x": x, "y": y, "width": 1, "height": 1, "scale": 1}}, tab.session)["data"])
    i, idat = 8, b""
    while i < len(png):
        n = int.from_bytes(png[i:i + 4], "big")
        if png[i + 4:i + 8] == b"IDAT":
            idat += png[i + 8:i + 8 + n]
        i += 12 + n
    return tuple(zlib.decompress(idat)[1:4])


@unittest.skipUnless(CHROME, "set BLUEDOC_BROWSER_TESTS=1 to run the browser tests (BLUEDOC_CHROME: Chrome's path)")
class CanvasInChrome(unittest.TestCase):
    def test_drawn_edges_stay_off_nodes_and_labels(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="bluedoc-canvas-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        browser = Browser(tmp / "profile")
        self.addCleanup(browser.close)
        tab = Tab(browser)
        for doc in (TIGHT, EXAMPLES / "acme-orders.bluedoc.json", EXAMPLES / "acme-saved-carts-plan.bluedoc.json"):
            page = tmp / f"{doc.name}.html"
            page.write_text(build.build(load_json(doc), template_text(), None, problems=[]), encoding="utf-8")
            tab.go(page.as_uri())
            ids = tab.wait_for("Object.keys(BP.canvases).length && Object.keys(BP.canvases)")
            for cid in ids:
                for sc in tab.ev(f"{PAGE_SCOPES}({json.dumps(cid)})"):
                    for e in sc["edges"]:
                        inset = 1.5 * e["scale"]   # a drawn line is ~1.5 px wide: a sample on a border isn't inside
                        for n in sc["nodes"]:
                            if n["id"] in (e["from"], e["to"]):
                                continue
                            inside = [p for p in e["pts"] if n["x"] + inset < p[0] < n["x"] + n["w"] - inset and n["y"] + inset < p[1] < n["y"] + n["h"] - inset]
                            self.assertEqual(inside, [], f"{doc.name} {cid}: edge {e['id']} is drawn through node {n['id']}")
                        for f in sc["edges"]:
                            lr = f["label"]
                            if f is e or not lr:
                                continue
                            on = [p for p in e["pts"] if lr["x"] + inset < p[0] < lr["x"] + lr["w"] - inset and lr["y"] + inset < p[1] < lr["y"] + lr["h"] - inset]
                            self.assertEqual(on, [], f"{doc.name} {cid}: edge {e['id']} is drawn under {f['id']}'s label")
            self.assertEqual(browser.errors, [], doc.name)

    def test_an_edge_a_flow_runs_on_draws_its_line_straight_across_or_down(self) -> None:
        """The active edge glows. A filter region in the bounding box is empty for a straight line (no height across,
        no width down), and Chrome then drew nothing: the ball ran on no line."""
        canvas = {"type": "canvas", "id": "flowline", "title": "Acme calls", "height": 520,
                  "nodes": [{"id": "app", "label": "Acme mobile app", "col": 0, "row": 0, "kind": "client"},
                            {"id": "hub", "label": "Acme hub", "col": 1.3, "row": 0, "kind": "service"},
                            {"id": "voice", "label": "Voice relay", "col": 1.3, "row": 1.3, "kind": "process"}],
                  "edges": [{"from": "app", "to": "hub", "kind": "data", "label": "WebRTC + contract", "dir": "both"},
                            {"from": "hub", "to": "voice", "kind": "data", "label": "PCM + turns", "dir": "both"}],
                  "flows": [{"id": "call", "label": "A call", "steps": [{"edge": "app->hub", "label": "The call reaches the hub.", "payload": "audio"},
                                                                          {"edge": "hub->voice", "label": "The relay answers."}]}]}
        browser, tab = flow_page(self, canvas)

        for step, eid in ((0, "app->hub"), (1, "hub->voice")):
            # the step shown (Next): its edge active, the ball at its end
            tab.ev(f"(p => {{ p.mode = 'step'; p.si = {step}; p.render(1); }})(BP.canvases.flowline.focusPlayer)")
            time.sleep(.4)   # .bp-edge's stroke transition (.2s) to the active white
            path = f"document.querySelector('.bp-edge[data-edge=\"{eid}\"]')"
            self.assertTrue(tab.ev(f"{path}.classList.contains('act')"), eid)
            length = tab.ev(f"{path}.getTotalLength()")
            self.assertGreater(length, 40, eid)
            self.assertEqual(tab.ev(f"(s => [s.stroke, s.opacity, s.visibility])(getComputedStyle({path}))"), ["rgb(255, 255, 255)", "1", "visible"], eid)
            # a point on the line a fifth of the way along (clear of the label in the middle and the ball at the end): lit
            x, y = tab.ev(f"(p => {{ const q = p.getPointAtLength(p.getTotalLength() * .2), m = p.getScreenCTM(); return [m.a * q.x + m.c * q.y + m.e + scrollX, m.b * q.x + m.d * q.y + m.f + scrollY]; }})({path})")
            self.assertGreater(min(pixel(browser, tab, round(x), round(y))), 160, f"{eid}: no line drawn under the ball")
            # its glow is no filter region in the line's bounding box (empty across or down)
            self.assertEqual([f for f in tab.ev(FILTERED) if f["el"] == eid], [], eid)
            # the ball moves along it
            at = []
            for p in (.25, .75):
                tab.ev(f"BP.canvases.flowline.focusPlayer.render({p})")
                at.append(tab.ev("(t => t.getAttribute('transform'))(document.querySelector('.bp-tok'))"))
                want = tab.ev(f"(q => `translate(${{q.x}},${{q.y}})`)({path}.getPointAtLength({p} * {path}.getTotalLength()))")
                self.assertEqual(at[-1], want, eid)
            self.assertNotEqual(at[0], at[1], eid)
        self.assertEqual(browser.errors, [])

    def test_a_lit_node_keeps_its_box_and_a_glow_its_own_size(self) -> None:
        """A node the step lights (a proposed hub, a live node the ball has reached) glows through #bp-glow. Its region
        was once in user space, 400000 units across: WebKit draws a filter's whole region at a resolution it caps, so
        the lit node lost its box and showed its text on a pale blurred rectangle (Chrome drew it right). And the light
        lies on the border only: a lit node's whole box once took a pale fill and its text the glow, unreadable. Every
        filter region stays within twice its element's box, only a node's outline (.bp-ring) is filtered, each lit node
        draws its box stroke, its fill and text are as unlit (no filter, no opacity on the text or above it), and
        nothing is filtered while nothing is lit."""
        canvas = {"type": "canvas", "id": "litnodes", "title": "Acme orders", "height": 420,
                  "nodes": [{"id": "app", "label": "Acme mobile app", "col": 0, "row": 0, "kind": "client", "state": "live"},
                            {"id": "hub", "label": "Acme order hub", "sub": "orders, carts, refunds", "col": 1, "row": 0, "kind": "service", "state": "proposed"},
                            {"id": "store", "label": "Acme store", "sub": "live orders", "col": 2, "row": 0, "kind": "external", "state": "live"}],
                  "edges": [{"from": "app", "to": "hub", "kind": "control", "label": "order"},
                            {"from": "hub", "to": "store", "kind": "data", "label": "orders"}],
                  "flows": [{"id": "order", "label": "An order", "steps": [{"edge": "app->hub", "label": "The app sends the order.", "payload": "order"},
                                                                             {"edge": "hub->store", "label": "The hub books it.", "payload": "live order"}]}]}
        browser, tab = flow_page(self, canvas)
        shape = lambda k: f"document.querySelector('.bp-node[data-key=\"{k}\"] .bp-shape')"

        def text(k: str) -> list:
            """Each text of node k: its class, fill and opacity, and the filter and opacity of it and every element
            above it up to the node."""
            return tab.ev(f"""[...document.querySelectorAll('.bp-node[data-key="{k}"] text')].map(t => {{
              const up = []; for (let e = t; e; e = e.classList.contains('bp-node') ? null : e.parentElement) {{ const s = getComputedStyle(e); up.push([s.filter, s.opacity]); }}
              const s = getComputedStyle(t); return [t.getAttribute('class'), s.fill, s.opacity, up];
            }})""")

        def box(k: str) -> dict:
            return tab.ev(f"(r => ({{ x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height }}))({shape(k)}.getBoundingClientRect())")

        def stroke(k: str) -> int:
            """The brightest channel along the node's top edge, left of its badge: its box stroke, dashed or not."""
            b = box(k)
            return max(max(pixel(browser, tab, round(b["x"] + b["w"] * f / 100), y)) for f in range(8, 48, 3) for y in (int(b["y"]) - 1, int(b["y"]), int(b["y"]) + 1))

        def outside(k: str) -> tuple:
            """The page 20 px above the node's top edge: the canvas, unless a glow spills that far."""
            b = box(k)
            return pixel(browser, tab, round(b["x"] + b["w"] * .25), round(b["y"] - 20))

        # nothing playing (reduced motion) or picked: nothing filtered, every box stroked
        self.assertFalse(tab.ev("BP.canvases.litnodes.animOn"))
        self.assertEqual(tab.ev(FILTERED), [])
        idle = {k: outside(k) for k in ("hub", "store")}
        idle_text = {k: text(k) for k in ("hub", "store")}
        idle_fill = {k: tab.ev(f"getComputedStyle({shape(k)}).fill") for k in ("hub", "store")}
        for k in ("hub", "store"):
            self.assertGreater(stroke(k), 140, f"{k}: no box stroke")
        # the second step shown: hub and store lit, the ball ("live order") at the store
        tab.ev("(p => { p.mode = 'step'; p.si = 1; p.render(1); })(BP.canvases.litnodes.focusPlayer)")
        time.sleep(.4)   # .bp-shape's stroke transition (.2s) to the lit cyan
        self.assertEqual(tab.ev("[...document.querySelectorAll('.bp-node.hl')].map(n => n.dataset.key).sort()"), ["hub", "store"])
        self.assertEqual(tab.ev("document.querySelector('.bp-tok') && document.querySelector('.bp-tok').textContent"), "live order")
        filtered = tab.ev(FILTERED)
        self.assertEqual(sorted({f["el"] for f in filtered}), ["hub", "store"], filtered)
        for f in filtered:
            self.assertEqual(f["cls"], "bp-ring", f"{f['el']}: a lit node's {f['cls']} is filtered, not only its outline")
            self.assertTrue(f["box"][0] > 0 and f["box"][1] > 0, f)
            self.assertTrue(f["region"][0] <= 2 * f["box"][0] + 1 and f["region"][1] <= 2 * f["box"][1] + 1, f"{f['el']}: a glow region past twice its box: {f}")
        unlit_label = [t[1:3] for t in text("app") if t[0] == "bp-lbl"][0]
        for k in ("hub", "store"):
            self.assertGreater(stroke(k), 140, f"{k}: lit, with no box stroke")
            self.assertLess(max(abs(a - b) for a, b in zip(outside(k), idle[k])), 24, f"{k}: its glow spills 20 px past its box")
            self.assertEqual(tab.ev(f"getComputedStyle({shape(k)}).fill"), idle_fill[k], f"{k}: lit, its box's fill changed")
            lit = text(k)
            self.assertEqual(lit, idle_text[k], f"{k}: lit, its text drawn otherwise")
            self.assertEqual([t[1:3] for t in lit if t[0] == "bp-lbl"][0], unlit_label, f"{k}: lit, its label unlike an unlit one's")
            for cls, _, _, up in lit:
                self.assertEqual(up, [["none", "1"]] * len(up), f"{k}: a filter or an opacity on its {cls} text")
        self.assertEqual(browser.errors, [])


if __name__ == "__main__":
    unittest.main()
