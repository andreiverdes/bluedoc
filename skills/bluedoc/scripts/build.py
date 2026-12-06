#!/usr/bin/env python3
"""Validate a bluedoc JSON document, record its revision, optionally write standalone HTML.

Usage:
  build.py doc.json                 validate, lint, record the revision (view it with serve.py)
  build.py doc.json -o out.html     same, plus a standalone HTML file for sharing offline (media and diffs inlined)
  build.py deck.json --deck out.html   same, plus a presentation as one HTML file that plays its slides offline
                                    (serve.py deck_html; any other doc type is refused)
  build.py deck.json --deck out.pdf    same, plus the deck as a PDF, one 16:9 page per slide, no notes (serve.py
                                    deck_pdf: needs Chrome or Chromium, BLUEDOC_CHROME); --format html|pdf
                                    overrides the extension
  build.py doc.json --check         validate and lint only; writes nothing (no history, no diff cache)
  build.py doc.json --strict        treat lint warnings as errors
  build.py doc.json --show-rev B    print revision B, rebuilt from the history, as JSON
  build.py doc.json --check-code [--repo DIR]
                                    also compare each pinned evidence entry with its repo now (codepin.py: current,
                                    moved, stale, unknown) and list the stale ones; with -o the page shows it. Without
                                    it an -o page shows each pin's commit only (the goldens have no repo state)
  build.py new TYPE out.bluedoc.json [--title T] [--kind K] [--shape pr|area] [--of post|threads|local] [--target T,…]
                                    [--framework F] [--icons] [--url URL]
                                    write the fill-in skeleton of a docs|review|plan|design|presentation|website|
                                    other doc (--shape area: a review by area of a codebase, not by PR; --of: a
                                    review's meta.review, who owns the change: post writes Post/Don't post options; design: one
                                    wireframe screen file per --target watch|mobile|tablet|desktop|web, --icons
                                    adds an app icon with stub layers; presentation: a deck of three stub slides;
                                    website: a home page, live from --url (a loopback dev server) or a stub file)
  build.py patch doc.json KEY [--set f=v|a/b/f=v ...] [--json OBJ] [--append OBJ [--at N]] [--move N] [--delete]
                              [--html FILE|-] [--reply MD [--on ID]] [--change LINE ...] [--resolves ID ...] [--no-bump] [--pin]
                              [--repo DIR] [--paths PATH ...]
                                    change one object by its annotator key, bump meta.rev, validate, record
  build.py get doc.json [KEY]       print the object KEY names as one line of JSON; no KEY: the outline, one line per
                                    object with its patch key, type and label
  build.py migrate DOC|FOLDER ... [--dry-run]
                                    rewrite older pretty-printed docs minified (content, rev and history unchanged)
  build.py schema [BLOCK|PART|TYPE]  print a block type's fields and a minified example (schema checklist), a part's
                                    (item, node, …) or a doc type's required blocks and sections; no name: the list
  build.py from-md PLAN.md out.bluedoc.json [--org O] [--project DIR] [--change LINE ...]
                                    import a Markdown plan as a plan doc (mdplan.py) and build it; an existing out
                                    keeps its id and gets the next meta.rev
  build.py export doc.json [FORMAT]   write the doc's shareable file next to it, <stem>.<ext>: a presentation's deck
                                    (html|pdf), a storelisting's listing (zip|folders|pdf|html), any other doc as
                                    one standalone HTML page (html)

serve.py renders the JSON with assets/template.html on every request, so normal work needs no
HTML file at all: write the JSON, run build.py, open the serve.py URL.

Revisions: every build (and every patch) records the document under its `meta.rev` in
<doc>.history.json next to the JSON (doc.bluedoc.json -> doc.bluedoc.history.json). A new rev
appends; the same rev replaces that entry. A design doc's screen files and icon layers join the revision:
their text sits in the history's `html` pool by hash, and the entry lists the board's links. The page
embeds the history (screens as hashes only, links as they are), so readers can switch revisions and
compare two. --no-history skips reading and writing it.

Type contracts: each meta.type needs its data (review: a diff and sized findings; plan: steps and
files blocks; docs: a canvas or a hero; design: one board with an artboard; presentation: one board of
slide artboards only; website: one board of page artboards only). Missing data is an error on the doc
being built: a new meta.rev, or a recorded rev whose text changed (an edit in place). It is a warning only
while the doc is exactly the revision its history recorded, so old revisions keep rendering.

Screens (design, presentation and website docs): each artboard's HTML is a body fragment in <stem>.design/<id>.html. The build
fails on a missing file, a network URL, <base>, <iframe>, <object>, <embed>, <meta http-equiv>,
<form action> or a whole document; it warns above 24 KB and when no element has a data-bd name.
An element's data-nav ("[kind:]artboard" or "back") is a link; the build checks its target and name,
and the screens no board.entry reaches. An `icons` artboard has SVG layers in <stem>.design/<id>/
instead (fg.svg required), checked for a square viewBox, the safe circle and what a canvas can't draw.
A website page with `url` has no screen file: serve.py proxies that loopback dev server (any other host is
an error). Its `source` and its sections' `source` hints are checked against board.root when it is set.
A live page shows the site as it is now, so an earlier revision shows its snapshot instead: a static copy of the
page per revision and width in <name>.snapshots/rev-<rev>/<page>@<width>.html, which serve.py records when the
reader sends feedback (or a live page first loads at a rev without one) and `serve.py snapshot` on demand. A
patch that bumps the rev warns when the revision it replaces has none.

Diff refs: a diff block with base and head and no files is expanded from git (cache file
<name>.diffcache.json, then `git diff`, then `gh pr diff`) by scripts/diffref.py when validating,
serving and writing -o. A build (not --check) drops the cache entries and source lines that no ref
in the doc or its history reads.

patch keys: doc, meta, header, tldr, status, section:<sec>, heading:<sec>, lead:<sec>,
  block:<blockPath>, item:<checklist>/<item>, row:<blockPath>/<r>, card:<blockPath>/<i>,
  step:<blockPath>/<step>, file:<blockPath>/<path>, node:<canvas>/<node>[/<child>…],
  comment:<diff>/<i>, para:<blockPath>/<i>, media:<blockPath>, compare:<blockPath>/<before|after>,
  ann:<comment id> (a reader's pin or general comment; --reply only),
  line:<diff>/<path>:<n> (o<n> for an old-side line): the diff comment on <path> whose lines cover n;
  a diff ref's code comes from git, so with no such comment patch exits 2 (change the code, patch
  the finding with item:<checklist>/<item>, or add a comment). A key may keep the backticks the
  reply Markdown puts around it.
  Design keys: artboard:<id> (the artboard; --html FILE replaces its screen file), el:<id>/<path>
  (an element: data-bd names joined by '/', else a CSS path; --set 'text="<text>"' rewrites its one text
  run, HTML-escaped, --delete removes it from its screen file; the artboard stays. Live pages and icons
  artboards refuse both), frame:<device or WxH>@<x>,<y> (appends
  an artboard there and writes a stub screen file), link:<id>/<element> (the element's link: --set
  to=<artboard> kind=<push|modal|tab|replace|back> label=<text>, or --delete, rewrite its start tag in
  place; an element no name finds becomes a hidden gesture link), layout:<board> (--json
  '{"<artboard>": [x, y]}' sets positions). artboard:, el: and link: with no --set/--json/--html
  print the screen file and the element's selector (link: also its data-nav); with only --change
  they record a hand edit of the screen file as the next rev. board:<board> is a Region or drawing on the
  board itself, beside or across its screens: with no option patch says so; the reply's Where: line gives its
  box in board px and its part on each screen or page under it, which their artboard: keys change.
  Storelisting keys: field:<locale>/<platform>/<field> (a store text) and field:<locale>/strings/<key> (a
  caption string): --set <field>=<text> writes it, --delete drops it, no option prints it with its count and limit.
  brand:<listing id> is listing.brand: --json '{"font": …, "palette": …, "image": …}' merges it (null deletes one);
  font is {family, weight, italic, size, lineHeight, letterSpacing, align, valign, source, fsType} (schema.md).
  On a storelisting shot, artboard: and el: with no option also print its recipe per target, each locale's capture
  with its time, and the `capture.py` command that re-shoots it (an uploaded shot: its PNG, which has none).
  <blockPath> is <section>/<index> or <checklist>/<item>/<index>. header, tldr and status address
  the doc's top level. --set and --json values parse as JSON when they can; null deletes the field.
  --set a/b/f=v sets a nested field: each segment is a dict key, or in a list the element whose id is
  it, else its index (choices/d90/md=…). --append adds to the target's list (doc: sections, section and
  item: blocks, table: rows, canvas: nodes, diff: comments, board: artboards, other blocks: items);
  --at N inserts there instead. --move N moves the target to position N of its list. The rev bumps (A->B, 3->4,
  v1->v2) and meta.date becomes today unless --no-bump; on a bump `changes` becomes the --change lines
  (default: "Updated `KEY`.") and `resolves` the --resolves ids (none: removed), with --no-bump both are
  appended.
  Evidence a patch adds or changes is pinned to the code revision it checked (codepin.py): `pin` {repo, commit,
  dirty, tree?, paths?, at} from the doc's git repo (else the current folder's; --repo DIR picks one), or
  {commit: null, reason, at} without one. --paths narrows what it covers (paths or globs from the repo root).
  --pin on a step: or item: key re-pins its evidence after its checks ran again.
  --reply "md" answers a reader's comment in its conversation, one reply per call: item:<checklist>/<item> appends
  {rev, md} to the item's `replies`, ann:<comment id> (a pin or general comment, by the id the reply Markdown shows)
  to the doc's `threads[<id>]`. rev is the rev the patch writes (the bumped one; with --no-bump the current one). It
  goes with --resolves, --change and --no-bump, and on an item: key with --set/--json; ann: takes no other option.
  --on ID (with --reply on a question) names the answer the reply is about: one of the item's option ids, or custom
  (the reader's Other); it is stored as the reply's `about` and the page marks the reply "On <answer>". Without it
  the reply is about the whole question. An id the item doesn't have is an error.

Explanations: on a doc whose history file says which bluedoc created it (`created`, written into every new history
file) or that has no history yet, every option (`choices[].md`) needs its explanation: an error names the item and
the option. A doc whose history predates `created` builds as before, with no error and no warning.

Exit codes: 0 ok, 1 validation errors (or warnings with --strict), 2 usage/IO error.
Python 3.9+ standard library only.
"""
from __future__ import annotations

import argparse
import base64
import copy
import datetime as dt
import hashlib
import ipaddress
import json
import math
import os
import re
import shlex
import sys
from html import escape as escape_html
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import listing   # noqa: E402 — the storelisting rules and checks (scripts/listing.py)
import codepin   # noqa: E402 — evidence pinned to a code revision, and its staleness (scripts/codepin.py)

TEMPLATE = HERE.parent / "assets" / "template.html"
SKELETONS = HERE.parent / "assets" / "skeletons"
HISTORY_VERSION = 1


def skill_version() -> str:
    """The plugin's version from its plugin.json, or '' for a skill installed without one."""
    root = HERE.parent.parent.parent
    for f in (root / ".claude-plugin" / "plugin.json", root / "plugin.json"):
        try:
            return str(json.loads(f.read_text(encoding="utf-8")).get("version") or "")
        except (OSError, ValueError, AttributeError):
            continue
    return ""


# the agent's answers in a conversation: an item's `replies` and the doc's `threads` (per reader comment id), each
# [{rev, md}]; a reply's md is block Markdown of 1 to MAX_REPLY_MD characters
MAX_REPLY_MD, MAX_REPLY_REV = 8192, 40

BLOCK_TYPES = {"text", "callout", "table", "code", "terms", "cards", "checklist", "canvas", "diff", "steps", "files", "media", "compare",
               "chart", "board", "listing"}
FILE_STATUSES = {"added", "modified", "deleted", "renamed", "context"}
ITEM_BLOCK_TYPES = {"text", "callout", "table", "code", "terms", "cards", "checklist", "files", "media", "compare", "chart"}
# a chart block: the page draws it from these numbers in HorizonUI's look. Each kind reads one data list (CHART_DATA:
# its field and the fewest and most entries); line and bar plot `series` over the `x` labels (CHART_X: how many);
# colours are tones (the page's theme tokens), never hex
CHART_KINDS = ("stat", "line", "bar", "hbar", "donut", "progress")
CHART_DATA = {"stat": ("stats", 1, 4), "line": ("series", 1, 4), "bar": ("series", 1, 4), "hbar": ("items", 1, 20),
              "donut": ("items", 2, 8), "progress": ("items", 1, 12)}
CHART_X = {"line": (2, 60), "bar": (1, 24)}
CHART_SPARK = (2, 60)
CHART_TONES = ("accent", "success", "warning", "danger", "violet", "teal", "rose", "lime", "cyan", "muted")
CHART_TRENDS = ("up", "down", "flat")
MAX_TITLE, MAX_SUB = 90, 120   # characters that fit the collapsed checklist row
MAX_CHOICES, MAX_CHOICE_LABEL = 6, 28
# a skeleton placeholder: <<words>>, with no space right inside the brackets and at least one letter or
# digit, so C shifts (`x << 4 >> 2`) and heredocs (`cat <<EOF >> log`) don't count
PLACEHOLDER = re.compile(r"<<(?=[^<>\n]*\w)[^<>\s](?:[^<>\n]{0,118}[^<>\s])?>>")
CODE_SPAN = re.compile(r"`([^`\n]*)`")
# what the page's safeUrl lets through: no scheme (relative paths, #fragments), http, https or mailto,
# after dropping U+0000-U+0020 as browsers do
URL_SCHEME = re.compile(r"^([a-z][a-z\d+.-]*):", re.I)
SAFE_SCHEMES = re.compile(r"^(https?|mailto)$", re.I)
# a markdown link as the page's inline() reads it (serve.py MD_LINK)
MD_LINK = re.compile(r"\[([^\[\]]+)\]\(([^)\[\]\x00 \t\n]+)\)")
MD_FENCE_LINE = re.compile(r" {0,3}(`{3,}|~{3,})")
MD_TABLE_SEP = re.compile(r"[ \t]*\|?(?:[ \t]*:?-+:?[ \t]*\|)*[ \t]*:?-+:?[ \t]*\|?[ \t]*")
CALLOUT_KINDS = {"note", "caution", "warning", "risk", "decision"}
STATE_KINDS = {"ok", "warn", "risk", "info", "todo"}
RESOLVES_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")   # a reader comment's id, as `resolves` lists it (the page writes c<base36>)
DOC_TYPES = {"docs", "review", "plan", "design", "presentation", "website", "storelisting", "other"}   # meta.type: the home page's grouping; unset = derived from meta.kind
# the types the reader approves as a whole: the page's Approve key, the home page's Awaiting approval and serve.py's
# /__bluedoc/approve all follow this (serve.py puts each doc's `approvable` in the home page's index; template.html's
# APPROVABLE_TYPES must equal it, test_end_keys checks). A presentation's and a storelisting's picks go with Request changes
APPROVABLE_TYPES = ("plan", "design", "website")
# the types whose page is one board (a presentation: of slides only; a website: of pages only; a storelisting: of shots,
# assets and an icon, shown as platform pages by its listing block)
BOARD_TYPES = ("design", "presentation", "website", "storelisting")
# meta.kind words that make a doc type "docs" when meta.type is unset (after the plan and review rules)
DOCS_KINDS = {"architecture", "walkthrough", "runbook", "setup", "reference", "proposal", "change", "changes", "plan",
              "status", "guide", "design", "spec", "rfc", "adr", "overview", "tutorial", "onboarding", "explainer", "playbook"}
FINDING_SIZES = ("blocker", "major", "minor", "nit")   # a review finding's state
# a review's meta.review: what the reader's answers become, which names the page's send key (types/review.md). Who
# owns the change decides it: local (your own change before any PR: Apply decisions), threads (peers' comments on your
# own PR: Reply and fix), post (someone else's PR, or your own PR when you asked for a review: Post review, whose
# findings can only be posted or not: POST_CHOICES)
REVIEW_OF = ("local", "threads", "post")
REVIEW_RENAMED = {"theirs": "post", "mine": "threads"}   # 1.0.19's words, refused with the new one named
POST_CHOICES = ("post", "skip")
# hero: the home card's element for docs without a canvas and for other docs
HERO_ICONS = ["chart", "doc", "flag", "bolt", "clock", "users", "bug", "box", "check", "globe", "lock", "list"]
MAX_HERO_VALUE, MAX_HERO_LABEL = 8, 28
# a doc's emoji: the agent's top-level `emoji`, the reader's `__emoji` (serve.py), else its type's (template.html and
# the home page show the one serve.py's index names). One emoji: ZWJ sequences, skin tones and flags are several
# characters, so up to MAX_EMOJI of them, none an ASCII letter or digit, whitespace or a control character.
TYPE_EMOJI = {"plan": "📋", "review": "🔎", "docs": "📘", "design": "🎨", "presentation": "🖥️", "website": "🌐",
              "storelisting": "🛍️", "other": "📄"}
MAX_EMOJI = 16
# a reader's title (`__title`, serve.py): at most this many characters, as the page caps it
MAX_READER_TITLE = 200
STEP_STATUSES = {"todo", "doing", "done", "blocked"}
STEP_EFFORTS = {"S", "M", "L"}
FILE_ACTIONS = {"add", "edit", "delete", "rename", "move"}
# media a page may show: extension -> MIME type (serve.py serves these; -o inlines them as data URIs)
MEDIA_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
               ".svg": "image/svg+xml", ".mp4": "video/mp4", ".webm": "video/webm"}
MAX_MEDIA_BYTES = 2 * 1024 * 1024
NODE_KINDS = {"service", "process", "function", "store", "db", "cache", "stream", "queue", "device", "hardware",
              "actor", "user", "person", "client", "app", "ui", "external", "cloud", "note", "port"}
NODE_STATES = {"live", "local", "proposed", "unverified", "removed", "replaced"}
EDGE_KINDS = {"data", "control", "async", "power", "dep", "replaced"}
PORTS = {"@left", "@right", "@top", "@bottom"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")   # a GitHub login (meta.copiedFrom.by)
# design docs: one board block of artboards; each artboard's HTML is a body fragment in <stem>.design/<id>.html
# device -> CSS px size and the safe area the kit exposes [top, right, bottom, left]; serve.py and the page read this
# table (watch-round: the kit derives --safe-inset, the inscribed square, from the diameter)
DEVICES = {"watch-round": {"w": 240, "h": 240, "safe": [0, 0, 0, 0]}, "watch-square": {"w": 198, "h": 242, "safe": [8, 8, 8, 8]},
           "phone": {"w": 390, "h": 844, "safe": [47, 0, 34, 0]}, "tablet": {"w": 820, "h": 1180, "safe": [24, 0, 20, 0]},
           "desktop": {"w": 1280, "h": 800, "safe": [32, 0, 0, 0]}, "browser": {"w": 1440, "h": 900, "safe": [72, 0, 0, 0]},
           "slide": {"w": 1920, "h": 1080, "safe": [0, 0, 0, 0]}, "icons": {"w": 1280, "h": 860, "safe": [0, 0, 0, 0]},
           "page": {"w": 1440, "h": 900, "safe": [0, 0, 0, 0]},
           # a storelisting's shot and asset: their size on a board, which the platform pages don't use (they size each
           # shot by the set it fills, store px / scale: listing.frame_size); the iPhone 6.9" frame and the feature graphic
           "shot": {"w": 440, "h": 956, "safe": [0, 0, 0, 0]}, "asset": {"w": 1024, "h": 500, "safe": [0, 0, 0, 0]}}
# board.targets: what the board is for. `build.py new design --target` takes each but presentation and listing, which
# are `build.py new presentation` (the skeleton's stub deck, its slides in deck order) and `new storelisting`
TARGET_DEVICES = {"watch": "watch-round", "mobile": "phone", "tablet": "tablet", "desktop": "desktop", "web": "browser",
                  "presentation": "slide", "listing": "shot"}
MAX_NOTES_BYTES = 2 * 1024        # an artboard's speaker notes, shown under the slide in Present
FIDELITIES = ("sketch", "wireframe", "hifi")
# what ships with bluedoc (assets/kits, assets/vendor), by id: its label in the brief
BUILTIN_FRAMEWORKS = {"plain": "Plain kit", "horizon": "HorizonUI", "heroui": "Tailwind + HeroUI", "tailwind": "Tailwind CSS"}
# a framework option's explanation in the brief `build.py new design --framework` writes
FRAMEWORK_MD = {
    "plain": "bluedoc's own wireframe classes: nothing to install, quickest to change. The screens look like no product yet.",
    "horizon": "HorizonUI ships with bluedoc, so the screens render with nothing to install. They look like a finished "
               "dashboard, in a framework the app may not use.",
    "heroui": "Tailwind with HeroUI's components, as many React apps use. The screens match such an app; each one is "
              "written in Tailwind classes.",
    "tailwind": "Tailwind's utility classes with no component library. The screens match a Tailwind codebase; every "
                "component is drawn by hand.",
}
# were `serve.py add-framework` presets until they shipped: a board may still declare them in frameworks[] (its files
# or store copy load instead), and a `store` of that name with no copy loads the shipped one
SHIPPED_PRESETS = ("heroui", "tailwind")
FRAMEWORK_EXTS = {".css", ".js", ".mjs"}
BOARD_GAP = 80                    # px between artboards placed without x/y
SLIDE_GAP = 280                   # px between slides in the slide column: clears their labels down to ~10% zoom
FLOW_GAP_X, FLOW_GAP_Y = 200, 120  # layout "flow": px between depth columns, and between screens in a column
BOARD_LAYOUTS = ("rows", "flow")
# a blueprint canvas (board-geo.js's CANVAS, GAP, ARROW, LABEL_GAP): node sizes w, h (a node with children: a system),
# the clearance edges keep round nodes, the least gap between grid columns (rows) and between any two nodes, an edge
# label's height, the spacing of parallel edges, an arrowhead's length, the space kept round a label
CANVAS_NODE, CANVAS_SYSTEM = (180, 80), (240, 140)
CANVAS_PAD, CANVAS_GAP, CANVAS_LABEL_H = 16, 80, 18
ROUTE_LANE, ROUTE_ARROW, ROUTE_LABEL_GAP = 12, 10, 3
# links: an element's data-nav is "[kind:]artboard" (no kind: push) or "back"; data-nav-label names the action
NAV_KINDS = ("push", "modal", "tab", "replace", "back")
MAX_NAV_LABEL = 40                # characters a label pill on an arrow fits
# an `icons` artboard: SVG layers in <stem>.design/<id>/ instead of a screen file; fg.svg is required
ICON_LAYERS = ("fg.svg", "bg.svg", "mono.svg", "ios-dark.svg", "ios-tinted.svg", "play.svg")
ICON_SIZE, ICON_SAFE_R = 108, 33  # Android's adaptive layer (dp) and the safe circle every launcher mask shows
MAX_ICON_NAME = 30
HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
MAX_SCREEN_BYTES = 24 * 1024      # a screen file above this is a warning: edit fragments in place, don't regrow them
TOKEN_KEY = re.compile(r"^[a-z][a-z0-9-]*$")
TOKEN_VALUE = re.compile(r"^[^;{}<>\\]*$")
MOTION_KEYS = ("fast", "base", "slow", "ease")
SCREEN_SRC = re.compile(r"^(?:[\w.-]+/)*[\w.-]+\.design/[\w.-]+\.html$")
# website docs: every artboard a `page` (the browser bar sits above it, so its safe area is none) at a breakpoint the
# reader switches; a page with `url` shows a loopback dev server through serve.py's proxy instead of a screen file
BREAKPOINTS = (1440, 768, 390)    # board.breakpoints' default: desktop, tablet, mobile widths in CSS px
MIN_BREAKPOINT, MAX_BREAKPOINT, MAX_BREAKPOINTS = 240, 3840, 6
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")   # and every 127.x.y.z
MAX_SECTIONS, MAX_VARIANT_EDITS, MAX_EDIT_HTML = 40, 20, 8 * 1024
MAX_SOURCES, MAX_SOURCE = 3, 200
# a source hint: a path in the site's repo, then #symbol or :line (or :start-end); checked when board.root names the repo
SOURCE_HINT = re.compile(r"^(?P<path>[^\s#:][^\s#:]*?)(?:#(?P<sym>[\w$.-]+)|:(?P<line>\d+)(?:-(?P<end>\d+))?)?$")

# Mechanical CRISP checks. They catch common slips; they do not replace the CRISP pass.
FILLER = ["very", "really", "just", "simply", "basically", "actually", "quite", "extremely", "incredibly",
          "robust", "seamless", "seamlessly", "leverage", "utilize", "powerful", "comprehensive", "delve",
          "crucial", "cutting-edge", "game-changer", "in order to", "it's worth noting", "it is worth noting",
          "please note", "note that", "feel free", "let me know", "as mentioned", "needless to say",
          "at the end of the day", "in conclusion", "to summarize", "in summary"]
VAGUE = ["soon", "usually", "often", "sometimes", "appropriate", "appropriately", "various", "a number of",
         "as needed", "if necessary", "etc", "and so on", "some time", "a while", "fast enough", "properly"]
NON_IMPERATIVE_START = {"the", "a", "an", "this", "it", "you", "we", "there", "make sure", "ensure that", "should"}
MAX_WORDS = 32
# answer first: a tldr or lead states the conclusion, not what the text is about
ABOUT_OPENING = re.compile(r"^\s*(in )?this (section|doc|document|page)\b", re.I)
# no closing summary: the last section repeats nothing
CLOSING_TITLES = {"summary", "conclusion", "conclusions", "wrap-up", "wrap up", "recap", "closing thoughts"}
# the reader chooses through decision items, not by being asked to agree
ASK_AGREE = re.compile(r"\b(if you agree|do you agree|confirm whether|check if you agree)\b", re.I)


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.store: list[str] = []   # the errors from a storelisting's store rules (listing.store_checks), in errors too

    def err(self, where: str, msg: str) -> None:
        self.errors.append(f"ERROR {where}: {msg}")

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"WARN  {where}: {msg}")

    def finding(self, f: dict) -> None:
        """A store-rule finding (listing._finding): an error fails the build, but the doc stays drawable, so serve.py
        shows the page with it in the Checks tab, and a patch may write while it is there (blocking)."""
        if f["level"] == "err":
            self.err(f["where"], f["msg"])
            self.store.append(self.errors[-1])
        else:
            self.warn(f["where"], f["msg"])

    @property
    def blocking(self) -> list[str]:
        """The errors that keep the page from drawing the doc: all but the store-rule ones."""
        return [e for e in self.errors if e not in self.store]


def find_placeholders(text: str) -> list[str]:
    """The <<placeholders>> left in text. Inline code counts only when the whole span is one placeholder
    (skeletons write `<<path:line>>`), so a quoted shift or heredoc in backticks never does."""
    spans = [m.group(1) for m in CODE_SPAN.finditer(text) if PLACEHOLDER.fullmatch(m.group(1))]
    return spans + PLACEHOLDER.findall(CODE_SPAN.sub(" ", text))


def unsafe_scheme(url: str) -> str | None:
    """The scheme of a URL the page refuses to link (javascript:, data:, …), else None."""
    m = URL_SCHEME.match(re.sub(r"[\x00-\x20]", "", url))
    return m.group(1) if m and not SAFE_SCHEMES.match(m.group(1)) else None


def check_url(rep: Report, where: str, url) -> None:
    scheme = unsafe_scheme(url) if isinstance(url, str) else None
    if scheme:
        rep.err(where, f"URL {url!r} uses the scheme '{scheme}:': links take http, https, mailto, "
                       "a relative path or a #fragment")


def md_prose(text: str) -> str:
    """md text as the linter reads it: fenced code goes, and so does a table's delimiter row; each other table row
    becomes one line per cell, so a row is never read as one long sentence."""
    out: list[str] = []
    lines = text.split("\n")
    fence, table = None, False
    for i, line in enumerate(lines):
        f = MD_FENCE_LINE.match(line)
        if fence:
            if f and f[1][0] == fence[0] and len(f[1]) >= len(fence) and not line[f.end():].strip():
                fence = None
            continue
        if f:
            fence = f[1]
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        table = "|" in line and (table or ("|" in nxt and bool(MD_TABLE_SEP.fullmatch(nxt))))
        if not table:
            out.append(line)
        elif not MD_TABLE_SEP.fullmatch(line):
            out.extend(c.strip() for c in re.split(r"(?<!\\)\|", line) if c.strip())
    return "\n".join(out)


def lint_text(rep: Report, where: str, text: str | None, *, imperative: bool = False) -> None:
    if not isinstance(text, str):
        if text is not None:
            rep.err(where, f"{_shown(text)} is {_json_type(text)}: must be a string")
        return
    if not text:
        return
    plain = re.sub(r"`[^`]*`", "", md_prose(text))
    plain = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", plain)
    low = " " + plain.lower() + " "
    for w in FILLER:
        if re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", low):
            rep.warn(where, f"filler/ceremony word '{w}' (CRISP rule 3/9)")
    for w in VAGUE:
        if re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", low):
            rep.warn(where, f"vague word '{w}': use a number, name, condition, or 'unknown' (CRISP rule 6)")
    for sentence in re.split(r"(?<=[.!?])\s+|\n", plain):
        n = len(sentence.split())
        if n > MAX_WORDS:
            rep.warn(where, f"sentence has {n} words (> {MAX_WORDS}): split it")
    if imperative:
        first = plain.strip().lower()
        for bad in NON_IMPERATIVE_START:
            if first.startswith(bad + " "):
                rep.warn(where, f"checklist item starts with '{bad}': start with a verb (\"Run …\", \"Open …\")")
                break
        if first.endswith("?"):
            rep.warn(where, "checklist item is a question: write one action")


def lint_opening(rep: Report, where: str, text: str | None) -> None:
    if isinstance(text, str) and ABOUT_OPENING.match(text):
        rep.warn(where, "opens by saying what the text is about: state the conclusion first")


def need(rep: Report, where: str, obj: dict, *keys: str) -> bool:
    ok = True
    for k in keys:
        if k not in obj or obj[k] in (None, "", []):
            rep.err(where, f"missing required field '{k}'")
            ok = False
    return ok


def check_id(rep: Report, where: str, value) -> None:
    if not isinstance(value, str) or not ID_RE.match(value):
        rep.err(where, f"id {value!r} must match {ID_RE.pattern} (stable ids keep checklist progress)")


# The JSON type of every field validate() reads as more than text (a key, a number, a list it walks).
# check_shape reports each mismatch at its path before anything reads it, so a wrong type is an ERROR
# line, not a traceback. NUMBER: an int or float, not true/false; SCOPE: a canvas level, recursively
# through node children; BLOCK: a block, checked against BLOCK_SHAPES[its type].
NUMBER, SCOPE, BLOCK = "number", "scope", "block"
SCOPE_SHAPE = {"nodes": [{"id": str, "label": str, "kind": str, "state": str, "x": NUMBER, "y": NUMBER,
                          "col": NUMBER, "row": NUMBER, "w": NUMBER, "h": NUMBER, "children": SCOPE}],
               "edges": [{"id": str, "from": str, "to": str, "kind": str, "label": str}],
               "flows": [{"steps": [{"edge": str, "edges": [str]}]}]}
EVIDENCE_SHAPE = [{"label": str, "md": str, "code": str, "lang": str, "src": str, "href": str, "pin": dict}]
# `recommend` and `choice` are a string, or with `multi` a list of strings: the checklist check reads them
ITEM_SHAPE = {"id": str, "text": str, "sub": str, "refs": [str], "blocks": [BLOCK],
              "choices": [{"id": str, "label": str}], "evidence": EVIDENCE_SHAPE, "replies": [dict]}
BLOCK_SHAPES = {
    "text": {"md": str}, "callout": {"md": str, "kind": str}, "code": {"code": str},
    "table": {"columns": list, "rows": [list]}, "terms": {"items": [dict]}, "cards": {"items": [dict]},
    "checklist": {"id": str, "items": [ITEM_SHAPE]}, "canvas": {"id": str, **SCOPE_SHAPE},
    "diff": {"id": str, "base": str, "head": str, "headRef": str, "baseRef": str, "files": [{"path": str, "status": str}],
             "comments": [{"file": str, "item": str}]},
    "steps": {"id": str, "items": [{"id": str, "title": str, "status": str, "effort": str, "refs": [str],
                                    "evidence": EVIDENCE_SHAPE}]},
    "files": {"items": [{"path": str, "action": str, "step": str}]},
    "chart": {"kind": str, "title": str, "unit": str, "sub": str, "caption": str, "x": [str],
              "series": [{"id": str, "label": str, "values": [NUMBER], "tone": str}],
              "items": [{"label": str, "value": NUMBER, "max": NUMBER, "unit": str, "note": str, "tone": str}],
              "stats": [{"label": str, "value": NUMBER, "unit": str, "delta": str, "trend": str, "good": str,
                         "spark": [NUMBER]}]},
    "board": {"id": str, "targets": [str], "framework": str, "entry": [str], "layout": str, "viewport": dict,
              "frameworks": [{"id": str, "label": str, "files": [str], "store": str}],
              "themes": [{"id": str, "label": str, "tokens": dict}], "motion": dict,
              "artboards": [{"id": str, "title": str, "device": str, "fidelity": str, "x": NUMBER, "y": NUMBER,
                             "w": NUMBER, "h": NUMBER, "variantOf": str, "framework": str, "src": str, "notes": str,
                             "icon": {"bg": str, "name": str}, "sets": list, "locale": str, "asset": str,
                             "recipe": dict, "style": dict, "credits": str}]},
    # a storelisting's listing block: listing.validate_listing checks the rest against assets/store-rules.json
    "listing": {"id": str, "app": dict, "platforms": list, "rows": list, "locales": list, "defaultLocale": str,
                "text": dict, "strings": dict, "mt": dict, "style": dict, "brand": dict, "icon": str, "video": dict,
                "order": dict, "capture": dict, "variants": list, "translatedFrom": dict},
}
DOC_SHAPE = {"title": str, "meta": {"type": str}, "state": [{"kind": str}],
             "sections": [{"id": str, "title": str, "blocks": [BLOCK]}], "threads": dict}
JSON_TYPES = {dict: "an object", list: "a list", str: "a string", NUMBER: "a number"}

# `build.py schema` prints a card per block type and per part from this table: (purpose, fields, example). A field row is
# (name, type, req, notes): req is "req" (need() checks it), "opt", or "ref" (a diff reference's own); notes is text or a
# list of text and value collections (the validator's own sets, shown a|b|c; a callable is read when the card prints).
# check_block, validate_board and validate() take their required fields from it (BLOCK_REQUIRED, DOC_REQUIRED);
# tests/test_schema_cards.py checks that every field the validator reads is on a card and every block's example validates.
SCHEMA_CARDS = {
    "text": ("prose in block Markdown", [
        ("md", "md", "req", "paragraphs, lists, GFM tables, fenced code, quotes")],
        {"type": "text", "md": "Orders reach `orders-api`, which writes them to **Postgres**."}),
    "callout": ("a boxed note, risk or decision with its reason", [
        ("kind", "str", "opt", [CALLOUT_KINDS, "; default note; caution: data, warning: people"]),
        ("md", "md", "req", ""),
        ("title", "inline", "opt", "")],
        {"type": "callout", "kind": "decision", "title": "Keep Postgres", "md": "One store keeps the rollback simple."}),
    "table": ("2+ items sharing 2+ attributes", [
        ("columns", "[inline]", "req", ""),
        ("rows", "[[inline]]", "req", "each row has len(columns) cells"),
        ("caption", "inline", "opt", "")],
        {"type": "table", "columns": ["Risk", "Mitigation"], "rows": [["Cache stampede", "Jittered TTL"]]}),
    "code": ("a copyable command or file", [
        ("code", "str", "req", ""),
        ("lang", "str", "opt", "highlight language"),
        ("title", "inline", "opt", "")],
        {"type": "code", "lang": "sh", "code": "pnpm test"}),
    "terms": ("glossary: define each term once", [
        ("items", "[object]", "opt", ""),
        ("items[].term", "inline", "req", ""),
        ("items[].md", "md", "req", "")],
        {"type": "terms", "items": [{"term": "Saved cart", "md": "A cart the shopper keeps for later."}]}),
    "cards": ("options or components side by side", [
        ("items", "[object]", "opt", ""),
        ("items[].title", "inline", "req", ""),
        ("items[].md", "md", "req", ""),
        ("items[].tag", "inline", "opt", "chip text"),
        ("items[].kind", "str", "opt", ["chip colour: ", STATE_KINDS])],
        {"type": "cards", "items": [{"title": "Postgres", "md": "One store.", "tag": "pick", "kind": "ok"}]}),
    "checklist": ("a progress list to tick, or a decision list to pick (never both)", [
        ("id", "id", "req", "unique in the doc; progress key bp:<doc>:<id>:<item>"),
        ("title", "inline", "req", ""),
        ("items", "[item]", "req", "build.py schema item"),
        ("numbered", "bool", "opt", "default true")],
        {"type": "checklist", "id": "verify", "title": "Verification",
         "items": [{"id": "unit", "text": "Run the unit tests", "code": "pnpm test", "verify": "`48 passed`"}]}),
    "canvas": ("a blueprint drawing: nodes, edges, flows; nodes nest", [
        ("id", "id", "req", "refs name nodes as <id>/<node>"),
        ("title", "inline", "req", ""),
        ("nodes", "[node]", "req", "build.py schema node"),
        ("edges", "[edge]", "opt", "build.py schema edge"),
        ("flows", "[flow]", "opt", "build.py schema flow"),
        ("rootLabel", "inline", "opt", "root crumb"),
        ("height", "number", "opt", "px"),
        ("caption", "inline", "opt", "")],
        {"type": "canvas", "id": "arch", "title": "Data path", "nodes": [
            {"id": "web", "label": "Web app", "kind": "client", "col": 0, "row": 0},
            {"id": "api", "label": "orders-api", "col": 1, "row": 0}],
         "edges": [{"from": "web", "to": "api", "label": "POST /orders", "kind": "data"}]}),
    "diff": ("a code change with line comments; gitdiff.py writes it", [
        ("id,title", "inline", "req", ""),
        ("repo,base,head", "str", "ref", "a ref: checkout from the doc's folder (or pr) and commits; no files"),
        ("paths,pr", "str", "opt", "pathspecs; owner/repo#N for gh"),
        ("headRef,baseRef", "str", "opt", "the PR's branch names (gitdiff.py --pr)"),
        ("url,note", "str", "opt", "link; md under the header"),
        ("comments", "[object]", "opt", "{file,line,end,side | at:\"f:3-5\" | label} + item:\"<list>/<item>\" or title,md,kind"),
        ("files", "[object]", "opt", ["embedded {path,status,add,del,hunks:[{old,new,lines}]}; status ", FILE_STATUSES])],
        {"type": "diff", "id": "pr-4", "title": "acme#4", "files": [
            {"path": "a.ts", "hunks": [{"old": 3, "new": 3, "lines": ["-a<9", "+a<=9"]}]}],
         "comments": [{"file": "a.ts", "line": 3, "title": "Edge moved", "md": "9 now passes."}]}),
    "steps": ("a plan's implementation order, a numbered timeline", [
        ("id", "id", "req", ""),
        ("title", "inline", "opt", ""),
        ("items", "[object]", "req", ""),
        ("items[].id,title", "inline", "req", "id unique in the doc; title imperative, <=90 chars"),
        ("items[].status", "str", "opt", [STEP_STATUSES, "; default todo"]),
        ("items[].effort", "str", "opt", STEP_EFFORTS),
        ("items[].md,files,refs", "", "opt", "md shown open; paths; <canvas>/<node>"),
        ("items[].evidence", "[evidence]", "opt", "build.py schema evidence")],
        {"type": "steps", "id": "plan", "items": [{"id": "table", "title": "Add the `carts` table", "status": "todo",
                                                   "effort": "S", "files": ["db/0012.sql"]}]}),
    "files": ("the files a plan touches, as a folder tree", [
        ("title", "inline", "opt", ""),
        ("items", "[object]", "req", ""),
        ("items[].path", "str", "req", "from the repo root"),
        ("items[].action", "str", "req", FILE_ACTIONS),
        ("items[].why", "inline", "req", "one line"),
        ("items[].from", "str", "opt", "old path; rename and move only"),
        ("items[].step", "id", "opt", "a steps item id")],
        {"type": "files", "items": [{"path": "src/carts/repo.ts", "action": "add", "why": "Reads and writes saved carts."}]}),
    "media": ("an image or video beside the doc", [
        ("src", "str", "req", ["path from the doc's folder or data: URI, no URLs; ", sorted(MEDIA_TYPES)]),
        ("alt", "inline", "req", "what it shows"),
        ("caption", "inline", "opt", ""),
        ("width", "number", "opt", "most px wide")],
        {"type": "media", "src": "media/cart.png", "alt": "The cart page with the Saved carts panel.", "width": 960}),
    "compare": ("two panes: before and after code, text or images", [
        ("before,after", "object", "req", "{label, md | code,lang | src,alt}: one of md, code, src"),
        ("title", "inline", "opt", "")],
        {"type": "compare", "before": {"label": "Today", "lang": "http", "code": "GET /v1/cart"},
         "after": {"label": "Proposed", "lang": "http", "code": "GET /v1/saved-carts"}}),
    "chart": ("numbers the page draws as a chart: stat cards, line, bars, ranked bars, donut, progress rows; never an image", [
        ("kind", "str", "req", CHART_KINDS),
        ("title", "inline", "req", "what it shows and over when"),
        ("unit", "inline", "opt", "the values' unit (ms, %, orders); a unit of 3 characters or fewer also follows each value"),
        ("sub", "inline", "opt", "beside the title instead of the unit (a period: Oct 1-14)"),
        ("caption", "inline", "opt", "under it: what's shaded, the source"),
        ("x", "[inline]", "opt", ["line, bar: the labels along x, line ", f"{CHART_X['line'][0]}-{CHART_X['line'][1]}",
                                  ", bar ", f"{CHART_X['bar'][0]}-{CHART_X['bar'][1]}", "; stat: each spark's, for its tooltip"]),
        ("series", "[object]", "opt", "line, bar: 1-4 {label, values: one number per x, tone?, id?}; the legend toggles them"),
        ("series[].area", "bool", "opt", "line: shade under it"),
        ("stacked", "bool", "opt", "bar: stack the series (default side by side)"),
        ("items", "[object]", "opt", "hbar 1-20, donut 2-8, progress 1-12: {label, value >= 0, tone?}; hbar sorts them"),
        ("items[].max,unit,note", "", "opt", "progress: the whole (required), this row's unit, words instead of the %"),
        ("stats", "[object]", "opt", "stat: 1-4 cards {label, value, unit?, delta?, trend?, good?, spark?}"),
        ("stats[].delta,trend,good", "str", "opt", ["the change, shown in a pill (+4.1%); trend ", CHART_TRENDS,
                                                    ", default from delta's sign; good: the better way, up|down, default up"]),
        ("stats[].spark", "[number]", "opt", f"{CHART_SPARK[0]}-{CHART_SPARK[1]} numbers, oldest first"),
        ("tone", "str", "opt", ["series, items: ", CHART_TONES, "; default in turn"])],
        {"type": "chart", "kind": "line", "title": "Orders per day", "unit": "orders", "x": ["Mon", "Tue", "Wed"],
         "series": [{"label": "Week 41", "values": [2510, 2630, 2702], "area": True},
                    {"label": "Week 40", "values": [2440, 2480, 2530], "tone": "muted"}]}),
    "board": ("design, presentation, website, storelisting: artboards on a pan/zoom board", [
        ("id", "id", "req", ""),
        ("artboards", "[artboard]", "req", "build.py schema artboard"),
        ("targets", "[str]", "opt", TARGET_DEVICES),
        ("framework", "str", "opt", [BUILTIN_FRAMEWORKS, " or a frameworks[].id"]),
        ("frameworks", "[object]", "opt", "{id,label,files:[.css|.js]} or {id,label,store}"),
        ("themes", "[object]", "opt", "{id,label,tokens:{name:css value}}"),
        ("motion", "object", "opt", ["keys ", MOTION_KEYS]),
        ("entry,layout", "", "opt", ["start artboard ids; ", BOARD_LAYOUTS]),
        ("breakpoints,viewport,root", "", "opt", "website only")],
        {"type": "board", "id": "main", "targets": ["mobile"],
         "artboards": [{"id": "login", "title": "Sign in", "device": "phone", "fidelity": "wireframe"}]}),
    "listing": ("a storelisting's store text, locales, captions, brand and style", [
        ("id", "id", "req", ""),
        ("app", "object", "req", "{name, company}"),
        ("platforms", "[str]", "req", [lambda: [p["id"] for p in listing.load_rules()["platforms"]]]),
        ("rows", "[str]", "opt", [lambda: [r["id"] for r in listing.load_rules()["rows"]]]),
        ("locales", "[str]", "req", "locale codes"),
        ("defaultLocale", "str", "opt", "default: the first locale"),
        ("text,strings,mt", "object", "opt", "per locale: {platform:{field:text}}; {key:caption}; [MT keys]"),
        ("style,brand", "object", "opt", "{message m1-m5, layout l1-l5}; {font, palette, image}"),
        ("icon", "str", "opt", "icons artboard id, or <doc>#<id>"),
        ("video,order,capture", "object", "opt", "previews; {set:[shot ids]}; {devices, apps}"),
        ("variants", "[object]", "opt", ["kind ", lambda: sorted({v["kind"] for v in listing.load_rules()["variants"]})]),
        ("ipad,watchFace", "bool", "opt", "require that set"),
        ("translatedFrom", "object", "opt", "l10n --import writes it")],
        {"type": "listing", "id": "main", "app": {"name": "Acme Fit", "company": "Acme"}, "platforms": ["play"],
         "locales": ["en-US"], "text": {"en-US": {"play": {"name": "Acme Fit"}}}}),
    # parts: the objects inside blocks, and the doc itself
    "item": ("a checklist row: a progress item, or a decision with choices", [
        ("id", "id", "req", "stable"),
        ("text", "inline", "req", "<=90 chars: an action, or the question"),
        ("sub,detail,verify", "", "opt", "row line 2, <=120 chars; md shown open; success check"),
        ("state,stateKind", "str", "opt", ["chip; kind ", STATE_KINDS, "; findings ", FINDING_SIZES]),
        ("code,lang,refs", "", "opt", "command with Copy; <canvas>/<node>"),
        ("blocks", "[block]", "opt", ["any but ", lambda: BLOCK_TYPES - ITEM_BLOCK_TYPES]),
        ("done,evidence", "", "opt", "progress items: initial tick; schema evidence"),
        ("choices", "[object]", "opt", ["2-", str(MAX_CHOICES), " {id, label <=28, md}: a decision"]),
        ("multi,recommend,choice", "", "opt", "several answers; starred id; pre-picked id"),
        ("replies", "[object]", "opt", "{rev, md, about?}: patch --reply [--on <option id>] writes them")],
        {"id": "ttl", "text": "Keep carts how long?", "recommend": "d90", "choices": [
            {"id": "d90", "label": "90 days", "md": "Half the rows."}, {"id": "ever", "label": "Forever", "md": "No sweeper."}]}),
    "evidence": ("proof a step or progress item landed", [
        ("label", "inline", "req", ["plus one of ", lambda: EVIDENCE_BODY]),
        ("md", "md", "opt", "output or result"),
        ("code,lang", "str", "opt", "the command"),
        ("src", "str", "opt", "image or video beside the doc"),
        ("href", "str", "opt", "path from the doc's folder or http(s) URL"),
        ("pin", "object", "opt", "patch stamps it; never write it")],
        {"label": "Unit tests", "code": "pnpm test", "md": "`48 passed`"}),
    "node": ("a canvas node; with children, a system", [
        ("id,label", "inline", "req", "label <=40 chars"),
        ("x,y | col,row", "number", "req", "centre, or grid place"),
        ("sub", "inline", "opt", "second line"),
        ("w,h", "number", "opt", "default 180x80"),
        ("kind", "str", "opt", NODE_KINDS),
        ("state", "str", "opt", NODE_STATES),
        ("md", "md", "opt", "detail panel"),
        ("refs", "[inline]", "opt", "source anchors"),
        ("children", "object", "opt", "{nodes, edges, flows}, own space")],
        {"id": "api", "label": "orders-api", "sub": "Node 20", "kind": "service", "state": "live", "col": 1, "row": 0}),
    "edge": ("a canvas edge between nodes of one scope", [
        ("from,to", "id", "req", ["node ids; in children also ", PORTS]),
        ("id", "str", "opt", "default <from>-><to>"),
        ("label", "inline", "opt", "<=28 chars"),
        ("kind", "str", "opt", EDGE_KINDS),
        ("dir", "str", "opt", "none|both; default arrow at to")],
        {"from": "web", "to": "api", "label": "POST /orders", "kind": "data"}),
    "flow": ("a token stepping along a scope's edges", [
        ("id,label", "inline", "req", ""),
        ("steps", "[object]", "req", "{edge | edges:[..], label, payload, ms, reverse}"),
        ("loop", "bool", "opt", ""),
        ("color", "str", "opt", "hex")],
        {"id": "order", "label": "Place an order", "steps": [{"edge": "web->api", "label": "The web app posts the cart."}]}),
    "artboard": ("one screen, slide or page on a board", [
        ("id", "id", "req", "names <stem>.design/<id>.html"),
        ("title", "inline", "req", ""),
        ("fidelity", "str", "req", FIDELITIES),
        ("device", "str", "opt", [DEVICES, "; or w,h"]),
        ("x,y,w,h", "number", "opt", "board px; unset: placed for you"),
        ("variantOf", "id", "opt", "the screen it varies"),
        ("framework,src", "str", "opt", "overrides"),
        ("notes", "md", "opt", "speaker notes, <=2 KB"),
        ("url,source,sections", "", "opt", "website pages"),
        ("icon", "object", "opt", "device icons: {bg, name}"),
        ("sets,locale,asset,recipe,style,credits", "", "opt", "storelisting shots")],
        {"id": "login", "title": "Sign in", "device": "phone", "fidelity": "hifi"}),
    "doc": ("the document's top level", [
        ("id", "id", "req", "never change it once read"),
        ("title", "inline", "req", ""),
        ("sections", "[object]", "req", "{id, title, lead, blocks}"),
        ("meta", "object", "opt", "{org, kind, dwg, rev, date, type, review}"),
        ("meta.review", "str", "opt", [REVIEW_OF, "; review docs only (new review --of): the send key, Apply decisions | Post review | Reply and fix"]),
        ("meta.copiedFrom", "object", "opt", "{by, rev, at}: serve.py import writes it; leave it as it is"),
        ("subtitle,tldr", "md", "opt", "one sentence; the answer in 1-3"),
        ("emoji", "str", "opt", "one emoji"),
        ("state,links", "[object]", "opt", ["{label, kind ", STATE_KINDS, "}; {label, href}"]),
        ("hero", "object", "opt", "{icon, value <=8 chars, label <=28}"),
        ("changes,resolves", "[str]", "opt", "this rev's change lines; comment ids it resolves"),
        ("threads", "object", "opt", "{comment id: [{rev, md}]}: patch --reply writes them")],
        {"id": "acme-status", "title": "Checkout status", "meta": {"type": "other"},
         "sections": [{"id": "outages", "title": "Outages", "blocks": [{"type": "text", "md": "One 21-minute outage."}]}]}),
}
BLOCK_REQUIRED = {t: tuple(f for name, _, req, _ in SCHEMA_CARDS[t][1] if req == "req" and "[" not in name
                           for f in name.split(",")) for t in BLOCK_TYPES}
DOC_REQUIRED = tuple(f for name, _, req, _ in SCHEMA_CARDS["doc"][1] if req == "req" for f in name.split(","))


def _json_type(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true/false"
    return next((name for t, name in JSON_TYPES.items() if t != NUMBER and isinstance(v, t)), "a number")


def _shown(v) -> str:
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= 40 else s[:39] + "…"


def check_shape(rep: Report, where: str, value, spec) -> None:
    """Report every field of value whose JSON type isn't the one spec names (DOC_SHAPE's notation).
    A null field counts as absent, except a NUMBER: validate() reads positions when the key is there."""
    if spec == SCOPE:
        spec = SCOPE_SHAPE
    elif spec == BLOCK:
        t = value.get("type") if isinstance(value, dict) else None
        spec = {"type": str, **(BLOCK_SHAPES.get(t, {}) if isinstance(t, str) else {})}
    if isinstance(spec, dict):
        if not isinstance(value, dict):
            rep.err(where, f"{_shown(value)} is {_json_type(value)}: must be an object")
            return
        for k, sub in spec.items():
            if k in value and (value[k] is not None or sub == NUMBER):
                check_shape(rep, f"{where}.{k}", value[k], sub)
    elif isinstance(spec, list):
        if not isinstance(value, list):
            rep.err(where, f"{_shown(value)} is {_json_type(value)}: must be a list")
            return
        for i, v in enumerate(value):
            check_shape(rep, f"{where}[{i}]", v, spec[0])
    elif not (isinstance(value, (int, float)) and not isinstance(value, bool) if spec == NUMBER else isinstance(value, spec)):
        rep.err(where, f"{_shown(value)} is {_json_type(value)}: must be {JSON_TYPES[spec]}")


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def canvas_label_w(text: str) -> float:
    """An edge label's width on a canvas: 5.9 px a character (UTF-16 units, as the page counts) and 7 px either side."""
    return len(str(text).encode("utf-16-le")) // 2 * 5.9 + 14


def canvas_label_run(length: float) -> float:
    """The length of line a canvas edge label needs between two nodes: its own, the clearance either side, and an
    arrowhead and the label's gap at each end."""
    return length + 2 * CANVAS_PAD + 2 * (ROUTE_ARROW + ROUTE_LABEL_GAP)


def canvas_size(n: dict) -> tuple[float, float]:
    """A canvas node's w, h: its own, else a system's (a node with children) or a node's."""
    kids = n.get("children")
    w, h = CANVAS_SYSTEM if isinstance(kids, dict) and kids.get("nodes") else CANVAS_NODE
    return n.get("w") or w, n.get("h") or h


def canvas_tracks(nodes: list[dict], edges: list[dict], size: list[tuple[float, float]], ax: int) -> list[float]:
    """One axis of a canvas scope's grid (ax 0: columns, x; 1: rows, y): each node's centre on it. board-geo.js's
    canvasTracks, line for line: the nodes without x (y) form the columns (rows), one per distinct col (row), each as
    wide (tall) as its widest (tallest) node; between neighbours the most of CANVAS_GAP, the clearance round both plus a
    lane per edge crossing between them (and one more), and for an edge between neighbours level on the other axis
    its label's run; a skipped number leaves a default node and a gap; the lowest column k is centred on
    k × (default size + gap)."""
    pos, key, opos, okey = ("y", "row", "x", "col") if ax else ("x", "col", "y", "row")
    grid = [n.get(pos) is None for n in nodes]
    at = [n[key] if _is_num(n.get(key)) else 0 for n in nodes]
    vals = sorted({at[k] for k, n in enumerate(nodes) if grid[k]})
    idx = {v: k for k, v in enumerate(vals)}
    ext = [0.0] * len(vals)
    for k in range(len(nodes)):
        if grid[k]:
            ext[idx[at[k]]] = max(ext[idx[at[k]]], size[k][ax])
    by_id = {n.get("id"): k for k, n in enumerate(nodes)}
    first, last = ("@top", "@bottom") if ax else ("@left", "@right")

    def track(end):
        if end == first:
            return -1
        if end == last:
            return len(vals)
        k = by_id.get(end)
        return idx[at[k]] if k is not None and grid[k] else None

    def across(k: int):
        n = nodes[k]
        return ("p", float(n[opos])) if n.get(opos) is not None else ("g", float(n[okey]) if _is_num(n.get(okey)) else 0.0)
    lanes, run = [0] * len(vals), [0.0] * len(vals)
    for e in edges:
        a, b = track(e.get("from")), track(e.get("to"))
        if a is None or b is None or a == b:
            continue
        lo, hi = min(a, b), max(a, b)
        for k in range(max(lo, 0), min(hi, len(vals) - 1)):
            lanes[k] += 1
        if e.get("label") and hi == lo + 1 and lo >= 0 and hi < len(vals) and across(by_id[e["from"]]) == across(by_id[e["to"]]):
            run[lo] = max(run[lo], canvas_label_run(CANVAS_LABEL_H if ax else canvas_label_w(e["label"])))
    step = (CANVAS_NODE[1] if ax else CANVAS_NODE[0]) + CANVAS_GAP
    c: list[float] = []
    for k, v in enumerate(vals):
        if not k:
            c.append(v * step)
            continue
        gap = max(CANVAS_GAP, 2 * CANVAS_PAD + (lanes[k - 1] + 1) * ROUTE_LANE, run[k - 1])
        c.append(c[k - 1] + ext[k - 1] / 2 + gap + ext[k] / 2 + max(0, v - vals[k - 1] - 1) * step)
    return [c[idx[at[k]]] if grid[k] else n[pos] for k, n in enumerate(nodes)]


def canvas_layout(scope: dict) -> list[tuple[float, float, float, float]]:
    """Where each node of a canvas scope sits, as the page places it (board-geo.js's canvasLayout): (x, y, w, h), the
    top left and size, in node order. A node's x, y is its centre; else its col, row on the grid (canvas_tracks)."""
    nodes, edges = scope.get("nodes") or [], scope.get("edges") or []
    size = [canvas_size(n) for n in nodes]
    cx, cy = canvas_tracks(nodes, edges, size, 0), canvas_tracks(nodes, edges, size, 1)
    return [(cx[k] - w / 2, cy[k] - h / 2, w, h) for k, (w, h) in enumerate(size)]



def validate_scope(rep: Report, where: str, scope: dict, depth: int, node_keys: set[str], prefix: str,
                   is_child: bool) -> None:
    nodes = scope.get("nodes") or []
    edges = scope.get("edges") or []
    flows = scope.get("flows") or []
    if not nodes:
        rep.err(where, "scope has no nodes")
    if len(nodes) > 12:
        rep.warn(where, f"{len(nodes)} nodes in one level: group them into systems with children (aim for <= 9)")
    if depth > 4:
        rep.warn(where, "nesting deeper than 4 levels is hard to navigate")
    ids: set[str] = set()
    for i, n in enumerate(nodes):
        w = f"{where}.nodes[{i}]"
        if not need(rep, w, n, "id", "label"):
            continue
        check_id(rep, w, n["id"])
        if n["id"] in ids:
            rep.err(w, f"duplicate node id '{n['id']}' in this scope")
        ids.add(n["id"])
        key = f"{prefix}{n['id']}"
        node_keys.add(key)
        if n.get("kind") and n["kind"] not in NODE_KINDS:
            rep.err(w, f"kind '{n['kind']}' not in {sorted(NODE_KINDS)}")
        if n.get("state") and n["state"] not in NODE_STATES:
            rep.err(w, f"state '{n['state']}' not in {sorted(NODE_STATES)}")
        has_pos = ("x" in n and "y" in n) or ("col" in n or "row" in n)
        if not has_pos:
            rep.err(w, "node needs a position: x and y (centre), or col and row")
        if len(n.get("label", "")) > 40:
            rep.warn(w, "label longer than 40 characters: move detail to 'sub' or 'md'")
        lint_text(rep, w + ".md", n.get("md"))
        if n.get("children"):
            validate_scope(rep, w + ".children", n["children"], depth + 1, node_keys, key + "/", True)
    # nodes as the page places them: none on another, and none nearer another than the grid's least gap, which
    # edges and their labels need between them (only placed x/y can be nearer: the grid sizes its own gaps)
    placeable = all(isinstance(n, dict) and isinstance(n.get("id"), str) and isinstance(n.get("children") or {}, dict)
                    and all(n.get(f) is None or _is_num(n[f]) for f in ("x", "y", "col", "row", "w", "h")) for n in nodes) \
        and all(isinstance(e, dict) and all(isinstance(e.get(f), str) for f in ("from", "to")) for e in edges)
    boxes = [(n.get("id"), *b) for n, b in zip(nodes, canvas_layout(scope))] if placeable else []
    for a in range(len(boxes)):
        for b in range(a + 1, len(boxes)):
            (ia, ax, ay, aw, ah), (ib, bx, by, bw, bh) = boxes[a], boxes[b]
            apart = max(bx - (ax + aw), ax - (bx + bw), by - (ay + ah), ay - (by + bh))
            if apart < 0:
                rep.err(where, f"nodes '{ia}' and '{ib}' overlap: move one, or place both with col/row")
            elif apart < CANVAS_GAP:
                rep.warn(where, f"nodes '{ia}' and '{ib}' are {apart:.0f} px apart: keep them {CANVAS_GAP} apart so edges "
                                "and their labels fit between, or place them with col/row")
    edge_ids: set[str] = set()
    for i, e in enumerate(edges):
        w = f"{where}.edges[{i}]"
        if not need(rep, w, e, "from", "to"):
            continue
        for end in ("from", "to"):
            v = e[end]
            if v in PORTS:
                if not is_child:
                    rep.err(w, f"{end}='{v}': ports exist only inside a node's children")
            elif v not in ids:
                rep.err(w, f"{end}='{v}' is not a node id in this scope")
        eid = e.get("id") or f"{e['from']}->{e['to']}"
        if eid in edge_ids:
            rep.err(w, f"duplicate edge id '{eid}': give parallel edges explicit ids")
        edge_ids.add(eid)
        if e.get("kind") and e["kind"] not in EDGE_KINDS:
            rep.err(w, f"kind '{e['kind']}' not in {sorted(EDGE_KINDS)}")
        if e.get("label") and len(e["label"]) > 28:
            rep.warn(w, "edge label longer than 28 characters")
        if "bend" in e:
            rep.warn(w, "`bend` is ignored: edges route themselves")
    for i, f in enumerate(flows):
        w = f"{where}.flows[{i}]"
        if not need(rep, w, f, "id", "label", "steps"):
            continue
        for j, st in enumerate(f.get("steps") or []):
            sw = f"{w}.steps[{j}]"
            refs = st.get("edges") or ([st["edge"]] if st.get("edge") else [])
            if not refs:
                rep.err(sw, "step needs 'edge' or 'edges'")
            for r in refs:
                if r not in edge_ids:
                    rep.err(sw, f"edge '{r}' not found in this scope (edge id defaults to 'from->to')")
            if not st.get("label"):
                rep.warn(sw, "step has no label: the caption bar will be empty")
            lint_text(rep, sw + ".label", st.get("label"))


def diff_lines(f: dict) -> tuple[set[int], set[int]]:
    """Line numbers a file's hunks display, per side (old, new)."""
    old: set[int] = set()
    new: set[int] = set()
    for h in f.get("hunks") or []:
        o, n = h.get("old", 1), h.get("new", 1)
        for l in h.get("lines") or []:
            if l[:1] != "+":
                old.add(o)
                o += 1
            if l[:1] != "-":
                new.add(n)
                n += 1
    return old, new


def is_count(v) -> bool:
    """A non-negative int; JSON true/false parse as bool, which Python counts as int."""
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def validate_diff(rep: Report, where: str, b: dict) -> dict[str, tuple[set[int], set[int]]]:
    """Every number the page draws into a diff must be an int: the template builds its rows as HTML."""
    files: dict[str, tuple[set[int], set[int]]] = {}
    for fi, f in enumerate(b.get("files") or []):
        fw = f"{where}.files[{fi}]"
        if not need(rep, fw, f, "path"):
            continue
        if f["path"] in files:
            rep.err(fw, f"duplicate file '{f['path']}'")
        if f.get("status", "modified") not in FILE_STATUSES:
            rep.err(fw, f"status '{f.get('status')}' not in {sorted(FILE_STATUSES)}")
        numbers_ok = True
        for k in ("add", "del"):
            if k in f and not is_count(f[k]):
                rep.err(f"{fw}.{k}", f"{f[k]!r}: a count of lines, an integer 0 or more")
        for hi, h in enumerate(f.get("hunks") or []):
            hw = f"{fw}.hunks[{hi}]"
            if not isinstance(h, dict):
                rep.err(hw, 'a hunk is an object {"old", "new", "lines"}')
                numbers_ok = False
                continue
            for k in ("old", "new"):
                if k in h and not is_count(h[k]):
                    rep.err(f"{hw}.{k}", f"{h[k]!r}: a line number, an integer 0 or more")
                    numbers_ok = False
            if not isinstance(h.get("lines"), list) or not all(isinstance(l, str) and l[:1] in ("+", "-", " ") for l in h["lines"]):
                rep.err(hw, "every line must be a string starting with '+', '-' or ' '")
                numbers_ok = False
        files[f["path"]] = diff_lines(f) if numbers_ok else (set(), set())
    return files


def check_media_src(rep: Report, where: str, src, base: Path | None) -> None:
    """A media src: a data: URI, or a path relative to the doc's folder with a known extension.
    base is the doc's folder; without it the file itself isn't checked."""
    if not isinstance(src, str) or not src.strip():
        rep.err(where, "src must be a non-empty string: a path relative to the doc's folder, or a data: URI")
        return
    if src.startswith("data:"):
        if not re.match(r"data:[\w.+-]+/[\w.+-]+[;,]", src):
            rep.err(where, "data: URI needs a MIME type, e.g. data:image/png;base64,…")
        return
    bare = re.sub(r"[\x00-\x20]", "", src)   # what a browser reads the scheme from
    if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", bare) or bare.startswith("//"):
        what = "http(s) sources" if re.match(r"(https?:)?//", bare, re.I) else "URLs with a scheme"
        rep.err(where, f"{what} aren't allowed (pages make no network calls): save the file next to the doc and use a relative path")
        return
    if bare.startswith("/"):
        rep.err(where, f"src '{src}' is absolute: use a path relative to the doc's folder, e.g. media/{Path(src).name}")
        return
    path = src.split("?", 1)[0].split("#", 1)[0]
    if Path(path).suffix.lower() not in MEDIA_TYPES:
        rep.err(where, f"'{src}': extension not in {' '.join(sorted(MEDIA_TYPES))}")
        return
    if base is None:
        return
    f = base / path
    if not f.is_file():
        rep.err(where, f"'{src}' not found (looked for {f})")
    elif f.stat().st_size > MAX_MEDIA_BYTES:
        rep.warn(where, f"'{src}' is {f.stat().st_size / 1048576:.1f} MB (> {MAX_MEDIA_BYTES // 1048576} MB): compress or crop it; -o embeds it in the page")
    # an image the agent drew stays an SVG: a raster with its SVG beside it was converted from it
    if f.is_file() and f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif") and f.with_suffix(".svg").is_file():
        rep.warn(where, f"'{src}' has {f.with_suffix('.svg').name} beside it: use the SVG itself (src '{Path(path).with_suffix('.svg').as_posix()}'), never a PNG made from it")


def checklist_kind(b: dict) -> str:
    """'decisions' when every item has choices (the reader answers it), 'progress' when none has (ticks track work),
    'mixed' when both (a build error), 'empty' without items."""
    flags = {bool(it.get("choices")) for it in b.get("items") or [] if isinstance(it, dict)}
    return {frozenset({True}): "decisions", frozenset({False}): "progress"}.get(frozenset(flags), "mixed" if flags else "empty")


EVIDENCE_BODY = ("md", "code", "src", "href")


def check_pin(rep: Report, where: str, pin) -> None:
    """An evidence entry's `pin`, the code revision it checked (codepin.py, which `build.py patch` stamps it with):
    {repo, commit: full sha, dirty, tree when dirty, paths?, at}, or {commit: null, reason, at} when there was none."""
    if not isinstance(pin, dict):
        rep.err(where, "{repo, commit, dirty, tree?, paths?, at} or {commit: null, reason, at}: build.py patch stamps it")
        return
    at = pin.get("at")
    if not isinstance(at, str) or not re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", at):
        rep.err(where + ".at", "when the evidence was recorded, as an ISO time (2026-10-17T09:30:00Z)")
    commit = pin.get("commit")
    if commit is None:
        if not isinstance(pin.get("reason"), str) or not pin["reason"].strip():
            rep.err(where + ".reason", "an unpinned record says why there is no commit (no git, not in a repository)")
        return
    if not isinstance(commit, str) or not codepin.SHA_RE.match(commit):
        rep.err(where + ".commit", f"{json.dumps(commit)}: a full commit sha (40 hex characters), or null")
    repo = pin.get("repo")
    if not isinstance(repo, str) or not repo.strip():
        rep.err(where + ".repo", "the repo root relative to the doc's folder, or its folder name")
    elif repo.startswith(("/", "~")) or re.match(r"[A-Za-z]:[\\/]", repo):
        rep.err(where + ".repo", f"'{repo}' is absolute: use the path relative to the doc's folder, or the repo's folder name")
    if not isinstance(pin.get("dirty"), bool):
        rep.err(where + ".dirty", "true when the covered files had uncommitted changes, else false")
    elif pin["dirty"] and not (isinstance(pin.get("tree"), str) and codepin.TREE_RE.match(pin["tree"])):
        rep.err(where + ".tree", "a dirty pin fingerprints its changes: a sha256 (64 hex characters)")
    paths = pin.get("paths")
    if paths is not None and not (isinstance(paths, list) and paths and all(isinstance(p, str) and p.strip() for p in paths)):
        rep.err(where + ".paths", "a non-empty list of paths or globs from the repo root")


def check_evidence(rep: Report, where: str, ev, base: Path | None) -> None:
    """A step's or progress item's `evidence`: entries of a label and at least one of md, code (lang), src (a media
    file beside the doc, embedded) or href (a relative path or http(s) URL, linked), and optionally the code revision
    it checked (pin). Optional; never hashed."""
    if ev is None:
        return
    if not isinstance(ev, list):
        rep.err(where, "list of {label, md?, code?, lang?, src?, href?, pin?}: what shows the work landed")
        return
    for i, e in enumerate(ev):
        ew = f"{where}[{i}]"
        if not isinstance(e, dict) or not need(rep, ew, e, "label"):
            continue
        if not any(e.get(k) for k in EVIDENCE_BODY):
            rep.err(ew, f"give at least one of {', '.join(EVIDENCE_BODY)}: a label alone shows nothing")
        lint_text(rep, ew + ".md", e.get("md"))
        if e.get("lang") and not e.get("code"):
            rep.err(ew + ".lang", "'lang' names the language of 'code'; this entry has no code")
        if e.get("src") is not None:
            check_media_src(rep, ew + ".src", e["src"], base)
        if e.get("pin") is not None:
            check_pin(rep, ew + ".pin", e["pin"])
        href = e.get("href")
        if href is None:
            continue
        bare = re.sub(r"[\x00-\x20]", "", href) if isinstance(href, str) else ""
        if not bare:
            rep.err(ew + ".href", "href must be a non-empty string: a path relative to the doc's folder or an http(s) URL")
        elif re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", bare) and not re.match(r"https?:", bare, re.I):
            rep.err(ew + ".href", f"'{href}': evidence links take a path relative to the doc's folder or an http(s) URL")
        elif bare.startswith("/") and not bare.startswith("//"):
            rep.err(ew + ".href", f"'{href}' is absolute: use a path relative to the doc's folder")
        elif base is not None and not re.match(r"(https?:)?//|#", bare, re.I):
            path = href.split("?", 1)[0].split("#", 1)[0]
            if not (base / path).exists():
                rep.warn(ew + ".href", f"'{href}' not found (looked for {base / path}): the page's link would be dead")


def doc_type(meta: dict) -> str:
    """docs | review | plan | design | presentation | website | other: meta.type when set, else read from meta.kind (a
    design, presentation or website only by meta.type: a kind like 'Design' stays docs). template.html follows the same
    rule; serve.py puts the result in the home page's index."""
    if meta.get("type") in DOC_TYPES:
        return meta["type"]
    kind = str(meta.get("kind") or "").strip().lower()
    if kind.startswith("plan") or kind == "implementation plan":
        return "plan"
    if "review" in kind:
        return "review"
    return "docs" if set(re.findall(r"[a-z]+", kind)) & DOCS_KINDS else "other"


def emoji_ok(v) -> bool:
    return (isinstance(v, str) and 0 < len(v) <= MAX_EMOJI
            and not any(c.isascii() and c.isalnum() or c.isspace() or ord(c) < 32 or ord(c) == 127 for c in v))


def reader_title_ok(v) -> bool:
    return isinstance(v, str) and "\n" not in v and "\r" not in v and 0 < len(v.strip()) <= MAX_READER_TITLE


def shown_title(doc: dict, reader: dict | None) -> str:
    """The title bluedoc shows for doc: the reader's `__title` (reader: the doc's state.db values), else its own."""
    t = (reader or {}).get("__title")
    return t.strip() if reader_title_ok(t) else doc.get("title") or ""


def shown_emoji(doc: dict, reader: dict | None) -> str:
    """The emoji bluedoc shows for doc: the reader's `__emoji`, else the doc's `emoji`, else its type's."""
    for v in ((reader or {}).get("__emoji"), doc.get("emoji")):
        if emoji_ok(v):
            return v
    return TYPE_EMOJI[doc_type(doc.get("meta") or {})]


def all_blocks(doc: dict):
    """Every block, depth-first, including the blocks inside checklist items."""
    def walk(blocks):
        for b in blocks or []:
            if isinstance(b, dict):
                yield b
                if b.get("type") == "checklist":
                    for it in b.get("items") or []:
                        if isinstance(it, dict):
                            yield from walk(it.get("blocks"))
    for s in doc.get("sections") or []:
        if isinstance(s, dict):
            yield from walk(s.get("blocks"))


def board_of(doc: dict) -> dict | None:
    """The design doc's board block (the first, if a doc wrongly has more), or None."""
    return next((b for b in all_blocks(doc) if b.get("type") == "board"), None) if isinstance(doc, dict) else None


def has_canvas(doc: dict, hist: dict | None = None) -> bool:
    """Whether the doc, or a revision of it the page carries (embed_history's blocks), has a canvas block."""
    older = list(((hist or {}).get("blocks") or {}).values())
    return any(b.get("type") == "canvas" for d in (doc, {"sections": [{"blocks": older}]}) for b in all_blocks(d))


def _screen_src_ok(src) -> bool:
    return isinstance(src, str) and bool(SCREEN_SRC.match(src)) and ".." not in src.split("/")


def screen_rel(doc_path: Path, a: dict) -> str:
    """An artboard's screen file relative to the doc's folder: its src, else <stem>.design/<id>.html. An invalid
    src (validate reports it) falls back to the default."""
    return a["src"] if _screen_src_ok(a.get("src")) else f"{doc_stem(Path(doc_path))}.design/{a['id']}.html"


def is_icons(a) -> bool:
    return isinstance(a, dict) and a.get("device") == "icons"


def is_live(a) -> bool:
    """A website page shown from a dev server (its `url`) instead of a screen file."""
    return isinstance(a, dict) and "url" in a


def live_url_problem(url) -> str | None:
    """Why url can't be a live page, or None: it must be http(s) on a loopback host (localhost, 127.x.y.z, ::1),
    without credentials. serve.py proxies only such URLs, so a doc can't make the reader's server fetch the network."""
    if not isinstance(url, str) or not url or len(url) > 2000:
        return "a URL as a string, e.g. http://localhost:4321/"
    try:
        u = urlsplit(url)
        u.port   # noqa: B018 — raises on a bad port
    except ValueError:
        return f"'{url}' is no URL"
    if u.scheme not in ("http", "https") or not u.hostname:
        return f"'{url}': an http:// or https:// URL of a local dev server"
    if u.username or u.password:
        return f"'{url}': no credentials in the URL"
    if not is_loopback(u.hostname):
        return f"'{u.hostname}' is not a loopback host: a live page is a dev server on this machine ({', '.join(LOOPBACK_HOSTS)} or 127.x.y.z)"
    return None


def is_loopback(host: str) -> bool:
    host = host.strip("[]").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def sources_of(x) -> list[str]:
    """A page's or a section's `source` hints as a list (it may be one string)."""
    s = x.get("source") if isinstance(x, dict) else None
    return [s] if isinstance(s, str) else [v for v in s if isinstance(v, str)] if isinstance(s, list) else []


def site_root(board: dict, doc_path: Path | None) -> Path | None:
    """The site's repo folder a website board's `root` names (relative to the doc), or None."""
    r = board.get("root") if isinstance(board, dict) else None
    return (Path(doc_path).parent / r).resolve() if isinstance(r, str) and r and doc_path is not None else None


def icon_dir(doc_path: Path, a: dict) -> Path:
    """An icons artboard's layer folder: <stem>.design/<id>/ beside the doc."""
    return Path(doc_path).parent / f"{doc_stem(Path(doc_path))}.design" / a["id"]


def _artboards(doc: dict) -> list[dict]:
    """The board's artboards with a valid id; [] for a doc without a board."""
    b = board_of(doc)
    arts = b.get("artboards") if isinstance(b, dict) else None
    return [a for a in arts if isinstance(a, dict) and isinstance(a.get("id"), str) and ID_RE.match(a["id"])] \
        if isinstance(arts, list) else []


def icon_layers(doc: dict, doc_path: Path) -> dict[str, dict[str, Path]]:
    """{icons artboard id: {layer file name: its path}} in ICON_LAYERS order: the layers that exist, and fg.svg always
    (it is required; validate reports it missing)."""
    out = {}
    for a in _artboards(doc):
        if is_icons(a):
            folder = icon_dir(doc_path, a)
            out[a["id"]] = {n: folder / n for n in ICON_LAYERS if n == "fg.svg" or (folder / n).is_file()}
    return out


# the icon sheet's tiles (their data-bd names) -> the layers each is drawn from, in order of preference: the first
# that exists wins; "bg" is bg.svg and/or icon.bg. A panel (sheet, ios, android, home) shows every layer.
_FULL = (("fg.svg",), ("bg",))
ICON_TILES = {**{t: _FULL for t in ("ios-master", "ios-light", "ios-sizes", "home-ios-light", "android-layers",
                                    "android-circle", "android-squircle", "android-rounded", "android-teardrop",
                                    "home-android-light")},
              **{t: (("ios-dark.svg", "fg.svg"),) for t in ("ios-dark", "home-ios-dark")},
              "ios-tinted": (("ios-tinted.svg", "mono.svg", "fg.svg"),),
              **{t: (("mono.svg", "fg.svg"),) for t in ("android-themed", "home-android-dark")},
              "play": (("play.svg", "fg.svg"), ("bg",))}


def icon_tile_layers(tile: str, layers: dict[str, Path], a: dict) -> list[str]:
    """The layer files (and `icon.bg`) a sheet tile is drawn from; every layer for a panel or an unknown name.
    Android's themed tiles fall back to fg + the background when there is no mono.svg."""
    bg = [n for n in ("bg.svg",) if n in layers] + (["icon.bg"] if (a.get("icon") or {}).get("bg") else [])
    if tile not in ICON_TILES:
        return list(layers) + [n for n in bg if n not in layers]
    out: list[str] = []
    for options in ICON_TILES[tile]:
        pick = bg if options == ("bg",) else [next((n for n in options if n in layers), options[-1])]
        out += pick + (bg if options[0] == "mono.svg" and pick == ["fg.svg"] else [])
    return out


def screen_paths(doc: dict, doc_path: Path) -> dict[str, Path]:
    """{artboard id: its screen file}, and for an icons artboard {"<id>/<layer>": its layer file} instead: every file
    whose text belongs to the revision. A website's live page (`url`) has none. {} for a doc without a board."""
    folder, out = Path(doc_path).parent, {}
    layers = icon_layers(doc, doc_path)
    for a in _artboards(doc):
        if a["id"] in layers:
            out.update({f"{a['id']}/{n}": f for n, f in layers[a["id"]].items()})
        elif not is_live(a) and not listing.is_image_shot(a):   # a storelisting's uploaded shot is a PNG, no screen file
            out[a["id"]] = folder / screen_rel(doc_path, a)
    return out


def _read_text(f: Path) -> str | None:
    try:
        return f.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def read_screens(doc: dict, doc_path: Path) -> dict[str, str | None]:
    """{artboard id or "<id>/<layer>": the file's text, None when unreadable}; {} for a doc without a board."""
    return {aid: _read_text(f) for aid, f in screen_paths(doc, doc_path).items()}


def screen_hashes(doc: dict, doc_path: Path) -> dict[str, str | None]:
    """{artboard id or "<id>/<layer>": _hash of the file's text, None when unreadable}: the keys of the history's
    html pool. A storelisting's captures add "<shot>/capture/<target>/<locale>": their PNG's hash (listing.file_hashes)."""
    out = {aid: None if text is None else _hash(text) for aid, text in read_screens(doc, doc_path).items()}
    return {**out, **listing.file_hashes(doc, doc_path)} if listing.listing_of(doc) else out


# screen_deps: how deep it follows references from a screen, and how many files it hashes for one artboard
DEP_DEPTH, DEP_FILES = 12, 500
DEP_EXTERNAL = re.compile(r"(?i)^(?:[a-z][a-z0-9+.-]*:|//|#|/)")   # http(s), data:, //host, #frag, /absolute
CSS_DEP = re.compile(r"""@import\s+(?:url\(\s*)?(['"]?)([^'"()\s;]+)\1|url\(\s*(['"]?)([^'")]+?)\3\s*\)""")
JS_DEP = re.compile(r"""\bimport\s*(?:[\w$*{}\s,]+?\s*from\s*)?(['"])([^'"\n]+)\1"""
                    r"""|\bexport\s*(?:\*(?:\s*as\s+[\w$]+)?|\{[^}]*\})\s*from\s*(['"])([^'"\n]+)\3""")


def _css_deps(text: str) -> list[str]:
    return [m[2] or m[4] for m in CSS_DEP.finditer(text)]


def _js_deps(text: str) -> list[str]:
    return [m[2] or m[4] for m in JS_DEP.finditer(text)]


class _ScreenRefs(HTMLParser):
    """A screen fragment's references to other files: elements' src, href, srcset and poster, url() and @import in its
    style attributes and <style> elements, and the static imports of its inline module scripts."""
    ATTRS = {"script": ("src",), "link": ("href",), "img": ("src", "srcset"), "source": ("src", "srcset"),
             "video": ("src", "poster"), "audio": ("src",), "track": ("src",), "image": ("href",), "use": ("href",)}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs: list[str] = []
        self._in: str | None = None

    def handle_starttag(self, tag, attrs):
        d = {k: v for k, v in attrs if v}
        for k in self.ATTRS.get(tag, ()):
            if k in d:
                self.refs += [c.split()[0] for c in d[k].split(",") if c.strip()] if k == "srcset" else [d[k]]
        if "style" in d:
            self.refs += _css_deps(d["style"])
        module = tag == "script" and "src" not in d and d.get("type", "").strip().lower() == "module"
        self._in = "css" if tag == "style" else "js" if module else None

    def handle_endtag(self, tag):
        self._in = None

    def handle_data(self, data):
        if self._in:
            self.refs += _css_deps(data) if self._in == "css" else _js_deps(data)


def _local_dep(ref: str, base: Path, root: Path) -> Path | None:
    """The file ref names, relative to the file base, when it is an existing file inside root; else None."""
    ref = ref.strip()
    if not ref or DEP_EXTERNAL.match(ref):
        return None
    rel = unquote(ref.split("#", 1)[0].split("?", 1)[0])
    if not rel:
        return None
    f = (base.parent / rel).resolve()
    return f if root in f.parents and f.is_file() else None


def _dep_file(f: Path) -> tuple[str, list[str]] | None:
    """(the hash of f's bytes, the references it makes: a stylesheet's url() and @import, a script's static imports);
    None when f is unreadable."""
    try:
        data = f.read_bytes()
    except OSError:
        return None
    suf = f.suffix.lower()
    text = data.decode("utf-8", errors="replace") if suf in (".css", ".js", ".mjs") else ""
    return hashlib.sha1(data).hexdigest()[:16], _css_deps(text) if suf == ".css" else _js_deps(text)


def screen_deps(doc: dict, doc_path: Path, texts: dict[str, str | None] | None = None) -> dict[str, str]:
    """{artboard id: one hash of the local files its screen loads}: the framework files the board declares for it, and
    what its screen file references (scripts, stylesheets, images, media, inline url()), followed through linked CSS
    (url(), @import) and scripts (static import/export ... from), each resolved relative to the file naming it. Only
    files inside the doc's folder count (no http(s), data:, # or absolute URLs); the screen file itself is screen_hashes'.
    The hash covers the sorted (path relative to the doc's folder, hash of its bytes) pairs. Artboards without local
    files are absent, as are icon artboards, live pages, uploaded shots and every storelisting (their own hashes).
    texts ({artboard id: text}) stands in for the screen files."""
    if listing.listing_of(doc):
        return {}
    doc_path = Path(doc_path)
    root = doc_path.parent.resolve()
    board = board_of(doc) or {}
    fws = {f["id"]: f["files"] for f in board.get("frameworks") or []
           if isinstance(f, dict) and isinstance(f.get("files"), list) and "store" not in f}
    cache: dict[Path, tuple[str, list[str]] | None] = {}
    out: dict[str, str] = {}
    for a in _artboards(doc):
        if is_icons(a) or is_live(a) or listing.is_image_shot(a):
            continue
        screen = (doc_path.parent / screen_rel(doc_path, a)).resolve()
        fw = fws.get(str(a.get("framework") or board.get("framework") or "plain")) or []
        todo = [(_local_dep(f, doc_path, root), 0) for f in fw if isinstance(f, str)]
        text = texts[a["id"]] if texts is not None and a["id"] in texts else _read_text(screen)
        if text is not None:
            p = _ScreenRefs()
            p.feed(text)
            p.close()
            todo += [(_local_dep(r, screen, root), 0) for r in p.refs]
        seen: dict[Path, str] = {}
        while todo and len(seen) < DEP_FILES:
            f, depth = todo.pop(0)
            if f is None or f == screen or f in seen:
                continue
            if f not in cache:
                cache[f] = _dep_file(f)
            if cache[f] is None:
                continue
            h, refs = cache[f]
            seen[f] = h
            if depth < DEP_DEPTH:
                todo += [(_local_dep(r, f, root), depth + 1) for r in refs]
        if seen:
            out[a["id"]] = _hash(sorted([f.relative_to(root).as_posix(), h] for f, h in seen.items()))
    return out


def approval_hash(doc, doc_path: Path | None = None, screens: dict[str, str | None] | None = None) -> str:
    """The docHash an approval carries: sha256 of the doc's canonical JSON (sorted keys, no spaces), and for a doc
    with a board also of its screen and icon layer hashes, so editing a screen or a layer asks for approval again.
    screens (a history revision's) stands in for reading the files under doc_path."""
    canon = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if screens is None:
        screens = screen_hashes(doc, doc_path) if doc_path is not None and isinstance(doc, dict) else {}
    if screens:
        canon += "\n" + json.dumps(screens, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode()).hexdigest()


# the agent's answers (items' `replies`, the doc's `threads`) are progress too: replying never asks for approval again
PROGRESS_FIELDS, PROGRESS_META = ("changes", "resolves", "state", "threads"), ("rev", "date")


def same_pick(a, b) -> bool:
    """Whether two picks are the same answer: equal ids, or with several answers the same ids in any order."""
    if isinstance(a, list) and isinstance(b, list):
        return sorted(map(str, a)) == sorted(map(str, b))
    return a == b


def without_progress(doc: dict, picks: dict[str, str | list[str]] | None = None,
                     approved: dict[str, object] | None = None) -> dict:
    """A copy of doc without what may change after an approval and keep it: meta.rev and meta.date, `changes`,
    `resolves`, the `state` labels, the agent's replies (`threads`, items' `replies`), steps' `status` and `evidence`,
    and progress items' `done` and `evidence`. With picks ({"<checklist>:<item>": the reader's approved pick, a list
    of ids for a `multi` item}) a decision's `choice` set to its pick reads as the approved doc's (approved:
    {"<checklist>:<item>": that doc's item, for its `choice` or its absence})."""
    d = copy.deepcopy(doc)
    for k in PROGRESS_FIELDS:
        d.pop(k, None)
    if isinstance(d.get("meta"), dict):
        for k in PROGRESS_META:
            d["meta"].pop(k, None)
    for b in all_blocks(d):
        if b.get("type") not in ("steps", "checklist"):
            continue
        for it in b.get("items") or []:
            if not isinstance(it, dict):
                continue
            if b["type"] == "steps":
                it.pop("status", None)
                it.pop("evidence", None)
                continue
            it.pop("done", None)
            it.pop("replies", None)
            if not it.get("choices"):
                it.pop("evidence", None)
            k = f"{b.get('id')}:{it.get('id')}"
            if picks and it.get("choice") and same_pick(it.get("choice"), picks.get(k)):
                was = (approved or {}).get(k) or {}
                if "choice" in was:
                    it["choice"] = was["choice"]
                else:
                    del it["choice"]
    return d


def approval_carries(h: dict, rev: str, approved_hash: str, doc: dict, doc_path: Path, picks: dict[str, str]) -> bool:
    """Whether an approval of revision rev still holds for doc as it is now: the history's rev is the JSON and screens
    the reader approved (approved_hash), and every change since is progress (without_progress; picks: the decisions
    the approval carried). Any other change, a screen file or an icon layer included, asks for approval again."""
    entry = next((e for e in h.get("revs") or [] if e.get("rev") == rev), None)
    if entry is None:
        return False
    old, old_screens = restore(h, entry), entry.get("screens") or {}
    if approval_hash(old, screens=old_screens) != approved_hash or old_screens != screen_hashes(doc, doc_path):
        return False
    items = {f"{b.get('id')}:{it.get('id')}": it for b in all_blocks(old) if b.get("type") == "checklist"
             for it in b.get("items") or [] if isinstance(it, dict)}
    canon = lambda d: json.dumps(d, ensure_ascii=False, sort_keys=True)  # noqa: E731
    return canon(without_progress(old)) == canon(without_progress(doc, picks, items))


def screen_source(doc_path: Path, artboard_id: str, rev: str | None = None) -> str | None:
    """A screen's HTML fragment: the file as it is now, or the text the history recorded for revision rev.
    None when the doc, the artboard, the revision or the text isn't there."""
    doc_path = Path(doc_path)
    if rev is None:
        try:
            doc = json.loads(doc_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        f = screen_paths(doc, doc_path).get(artboard_id)
        return _read_text(f) if f else None
    try:
        h = load_history(history_path(doc_path))
    except (OSError, ValueError):
        return None
    entry = next((e for e in h["revs"] if e.get("rev") == rev), None)
    k = ((entry or {}).get("screens") or {}).get(artboard_id)
    return (h.get("html") or {}).get(k) if k else None


def artboard_size(a: dict) -> tuple[float, float] | None:
    """(w, h) in CSS px: the device's, else the artboard's w and h; None when neither is valid."""
    dev = DEVICES.get(a.get("device")) if isinstance(a.get("device"), str) else None
    if dev:
        return dev["w"], dev["h"]
    w, h = a.get("w"), a.get("h")
    ok = all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in (w, h))
    return (w, h) if ok and "device" not in a else None


def _placed(a: dict) -> bool:
    return all(isinstance(a.get(k), (int, float)) and not isinstance(a.get(k), bool) for k in ("x", "y"))


def flow_places(board: dict, links: list[dict] | None) -> dict[str, tuple[float, float, float, float]]:
    """layout "flow": {artboard id: (x, y, w, h)} for the unplaced screens the entries reach; {} on other boards. Breadth-
    first from board.entry (in its order) over links of every kind but back, in link order; a screen reached first
    brings its unvisited variants (board order, recursively) along at its depth, so each sits right under its source.
    Slides take no part. The reached, unplaced screens go in columns by depth (empty depths dropped), FLOW_GAP_X
    apart from x 0, each column as wide as its widest; in a column they stack in visit order from y 0, FLOW_GAP_Y
    apart. template.html places them by the same rule."""
    if board.get("layout") != "flow":
        return {}
    arts: dict[str, dict] = {}
    for a in board.get("artboards") or []:
        if isinstance(a, dict) and isinstance(a.get("id"), str) and a["id"] not in arts and artboard_size(a):
            arts[a["id"]] = a
    ok = {aid for aid, a in arts.items() if a.get("device") != "slide"}
    variants: dict[str, list[str]] = {}
    for aid in arts:
        if aid in ok and isinstance(arts[aid].get("variantOf"), str):
            variants.setdefault(arts[aid]["variantOf"], []).append(aid)
    out_links: dict[str, list[str]] = {}
    for ln in links or []:
        if ln.get("kind") != "back" and ln.get("to") in ok:
            out_links.setdefault(ln.get("from"), []).append(ln["to"])
    depth: dict[str, int] = {}
    visit: list[str] = []
    queue: list[str] = []

    def reach(aid: str, d: int) -> None:
        depth[aid] = d
        visit.append(aid)
        queue.append(aid)
        for v in variants.get(aid, []):
            if v not in depth:
                reach(v, d)

    for e in board.get("entry") or []:
        if e in ok and e not in depth:
            reach(e, 0)
    i = 0
    while i < len(queue):
        u = queue[i]
        i += 1
        for t in out_links.get(u, []):
            if t not in depth:
                reach(t, depth[u] + 1)
    flow = [aid for aid in visit if not _placed(arts[aid])]
    out: dict[str, tuple[float, float, float, float]] = {}
    x = 0
    for d in sorted({depth[aid] for aid in flow}):
        col = [aid for aid in flow if depth[aid] == d]
        y = 0
        for aid in col:
            w, h = artboard_size(arts[aid])
            out[aid] = (x, y, w, h)
            y += h + FLOW_GAP_Y
        x += max(out[aid][2] for aid in col) + FLOW_GAP_X
    return out


def board_layout(board: dict, links: list[dict] | None = None) -> dict[str, tuple[float, float, float, float]]:
    """{artboard id: (x, y, w, h)} in board order. An artboard with x and y sits there. On a `layout: "flow"` board
    the unplaced screens the entries reach through links go where flow_places puts them. An unplaced `slide`
    artboard goes in the slide column, y 0 for the first and SLIDE_GAP below the previous one after that; the
    column's x is 0 on a board of only slides, else BOARD_GAP right of the rightmost artboard outside it. Any other
    unplaced artboard joins a row and goes BOARD_GAP right of the rightmost artboard already in it (x 0 in an empty
    row): its variantOf source's (when placed before it), else the row of the artboard before it in board order
    (flow-placed ones and slides skipped), else row 0. So an artboard with x and y starts a row, and the unplaced ones
    after it follow on that row until the next one with x and y. Row 0 is y 0, or FLOW_GAP_Y below the flow's lowest
    screen when flow placed any. links: board_links(); board-geo.js's boardLayout places them by the same rule."""
    flow = flow_places(board, links)
    y0 = max((fy + fh for _, fy, _, fh in flow.values()), default=-FLOW_GAP_Y) + FLOW_GAP_Y
    at: dict[str, tuple[float, float, float, float]] = {}
    order: list[str] = []
    column: list[tuple[str, tuple[float, float]]] = []
    only_slides = True
    row_y = None   # the row of the last artboard placed by x, y or in a row: the next unplaced one's
    for a in board.get("artboards") or []:
        if not isinstance(a, dict) or not isinstance(a.get("id"), str) or a["id"] in order:
            continue
        size = artboard_size(a)
        if not size:
            continue
        order.append(a["id"])
        only_slides = only_slides and a.get("device") == "slide"
        x, y = a.get("x"), a.get("y")
        if a["id"] in flow:
            x, y = flow[a["id"]][:2]
        elif _placed(a):
            row_y = y
        else:
            if a.get("device") == "slide":
                column.append((a["id"], size))
                continue
            src = at.get(a.get("variantOf")) if isinstance(a.get("variantOf"), str) else None
            y = row_y = src[1] if src else y0 if row_y is None else row_y
            row = [bx + bw for bx, by, bw, _ in at.values() if by == y]
            x = max(row) + BOARD_GAP if row else 0
        at[a["id"]] = (x, y, *size)
    cx = 0 if only_slides else max(bx + bw for bx, _, bw, _ in at.values()) + BOARD_GAP
    cy = 0
    for aid, (w, h) in column:
        at[aid] = (cx, cy, w, h)
        cy += h + SLIDE_GAP
    return {aid: at[aid] for aid in order}


def frameworks_dir() -> Path:
    """Where `serve.py add-framework` copies frameworks: $BLUEDOC_HOME/frameworks, ~/.bluedoc by default."""
    return Path(os.environ.get("BLUEDOC_HOME") or "~/.bluedoc").expanduser() / "frameworks"


# a network URL in a URL attribute, CSS or an event handler: a scheme that fetches, or a scheme-relative //host
NET_URL = re.compile(r"(?i)\b(?:https?|wss?|ftp):|(?:^|[\s'\"(=,])//[\w.-]")
# in a <script>: a fetching scheme, or a quoted //host (a bare // starts a comment)
SCRIPT_NET_URL = re.compile(r"(?i)\b(?:https?|wss?|ftp):|['\"`]//[\w.-]")
URL_ATTRS = {"href", "src", "srcset", "imagesrcset", "action", "formaction", "poster", "data", "background", "cite",
             "ping", "manifest", "xlink:href", "codebase", "longdesc", "lowsrc", "dynsrc", "icon", "archive", "profile"}
BANNED_TAGS = {"base": "it re-points every relative URL", "iframe": "screens can't nest frames",
               "frame": "screens can't nest frames", "object": "it loads external content", "embed": "it loads external content"}
DOC_TAGS = {"html", "head", "body"}


class _ScreenLint(HTMLParser):
    """A screen fragment's problems, one per construct, as (line, message); whether any data-bd is set; how often
    each data-bd name occurs; and every element with data-nav or data-nav-label (navs, in document order)."""
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.errors: list[tuple[int, str]] = []
        self.whole_doc = False
        self.has_bd = False
        self.bd_count: dict[str, int] = {}
        self.navs: list[dict] = []   # {line, bd, nav, label, hidden}; nav or label None when the attribute is absent
        self._raw: str | None = None   # "style" or "script" while inside one

    def _doc(self) -> None:
        if not self.whole_doc:
            self.whole_doc = True
            self.errors.append((self.getpos()[0], "a whole document (<!doctype>, <html>, <head> or <body>): write only "
                                "the body's content; the server adds the shell"))

    def handle_decl(self, decl: str) -> None:
        if decl.lower().startswith("doctype"):
            self._doc()

    def handle_starttag(self, tag: str, attrs) -> None:
        names = {k for k, _ in attrs}
        if "data-bd" in names:
            self.has_bd = True
            bd = dict(attrs)["data-bd"] or ""
            self.bd_count[bd] = self.bd_count.get(bd, 0) + 1
        if "data-nav" in names or "data-nav-label" in names:
            at = dict(attrs)
            self.navs.append({"line": self.getpos()[0], "bd": at.get("data-bd"), "hidden": "hidden" in names,
                              "nav": (at["data-nav"] or "") if "data-nav" in at else None,
                              "label": (at["data-nav-label"] or "") if "data-nav-label" in at else None})
        if tag in ("style", "script"):
            self._raw = tag
        line = self.getpos()[0]
        if tag in DOC_TAGS:
            self._doc()
        elif tag in BANNED_TAGS:
            self.errors.append((line, f"<{tag}>: {BANNED_TAGS[tag]}"))
        elif tag == "meta" and "http-equiv" in names:
            self.errors.append((line, "<meta http-equiv>: it can refresh or redirect the frame, which the CSP can't stop"))
        elif tag == "form" and "action" in names:
            self.errors.append((line, "<form action>: a screen posts nowhere; drop 'action'"))
        else:
            bad = next((k for k, v in attrs if v and (k in URL_ATTRS or k == "style" or k.startswith("on"))
                        and NET_URL.search(v)), None)
            if bad:
                self.errors.append((line, f"<{tag} {bad}>: a network URL; screens load nothing from the network: "
                                    "put the file beside the screen or use a data: URI"))

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag: str) -> None:
        if tag == self._raw:
            self._raw = None

    def handle_data(self, data: str) -> None:
        pattern = {"style": NET_URL, "script": SCRIPT_NET_URL}.get(self._raw or "")
        if pattern and pattern.search(data):
            self.errors.append((self.getpos()[0], f"<{self._raw}>: a network URL; screens load nothing from the network"))


def parse_screen(text: str) -> _ScreenLint:
    p = _ScreenLint()
    p.feed(text)
    p.close()
    return p


def lint_screen(rep: Report, where: str, f: Path, shown: str) -> _ScreenLint | None:
    """A screen file: an ERROR when it is missing or holds a network URL, a banned tag or a whole document; a WARN
    above MAX_SCREEN_BYTES or without any data-bd (the annotator's element names). Returns the parsed file (its
    links go through lint_links), None when it is unreadable."""
    text = _read_text(f)
    if text is None:
        rep.err(where, f"screen file {shown} is missing or unreadable: write the artboard's HTML fragment there")
        return None
    size = len(text.encode("utf-8"))
    if size > MAX_SCREEN_BYTES:
        rep.warn(where, f"{shown} is {size // 1024} KB (> {MAX_SCREEN_BYTES // 1024} KB): use kit classes, split it into "
                 "artboards, and edit it in place rather than rewriting it")
    p = parse_screen(text)
    for line, msg in p.errors:
        rep.err(f"{where} {shown}:{line}", msg)
    if not p.has_bd:
        rep.warn(where, f"{shown} has no data-bd: name the elements a reader may point at (data-bd=\"submit\")")
    return p


BD_NAME = re.compile(r"^[A-Za-z0-9_-]+$")   # a data-bd name the inspector reports (its link key and Present's tap)


def parse_nav(value: str) -> tuple[str, str | None] | str:
    """A data-nav value as (kind, target artboard; None for back), else the reason it is malformed."""
    v = value.strip()
    if v == "back":
        return "back", None
    kind, colon, to = v.partition(":")
    if not colon:
        kind, to = "push", v
    if kind == "back":
        return "`back` takes no target: write data-nav=\"back\""
    if kind not in NAV_KINDS or not to.strip():
        return f"write [kind:]artboard or back; kinds {', '.join(k for k in NAV_KINDS if k != 'back')} (none: push)"
    return kind, to.strip()


def screen_links(p: _ScreenLint, aid: str, art_ids: set[str]) -> tuple[list[dict], list[tuple[str, int, str]]]:
    """One screen's links ({from, el, to, kind, label?, edge?} in document order; only valid ones) and its link
    problems as (ERROR|WARN, line, message), per *Navigation › Lint* in references/schema.md."""
    links, probs = [], []
    for n in p.navs:
        line, nav, label = n["line"], n["nav"], n["label"]
        if nav is None:
            probs.append(("ERROR", line, "data-nav-label without data-nav: a label names a link; add data-nav or drop it"))
            continue
        parsed = parse_nav(nav)
        if isinstance(parsed, str):
            probs.append(("ERROR", line, f"data-nav=\"{nav}\": {parsed}"))
            continue
        kind, to = parsed
        if to is not None and to not in art_ids:
            probs.append(("ERROR", line, f"data-nav=\"{nav}\": no artboard '{to}' on this board"))
            continue
        bd = n["bd"]
        if not bd or not BD_NAME.match(bd) or p.bd_count.get(bd, 0) != 1:
            why = "has no data-bd" if not bd else f"data-bd \"{bd}\" is {'not unique in this file' if BD_NAME.match(bd) else 'not letters, digits, - and _'}"
            probs.append(("ERROR", line, f"data-nav=\"{nav}\" {why}: name the element uniquely (data-bd=\"start\"); the "
                          "link's key and Present's tap use the name"))
            continue
        if to == aid:
            probs.append(("WARN", line, f"data-nav=\"{nav}\" leads to its own screen: a typo? (a tab bar's current tab has "
                          "no data-nav)"))
        if n["hidden"] and not label:
            probs.append(("WARN", line, f"hidden link \"{bd}\" has no data-nav-label: Present shows a gesture link by its "
                          "label (\"Swipe left\")"))
        if label and len(label) > MAX_NAV_LABEL:
            probs.append(("WARN", line, f"data-nav-label is {len(label)} characters (> {MAX_NAV_LABEL}): a label pill on "
                          "an arrow fits about 40"))
        ln = {"from": aid, "el": bd, "to": to, "kind": kind}
        if label:
            ln["label"] = label
        if n["hidden"]:
            ln["edge"] = True
        links.append(ln)
    return links, probs


def links_of(board: dict, texts: dict[str, str | None]) -> list[dict]:
    """The board's links from its screens' text ({artboard id: text}, read_screens' shape), in board order then
    document order: [{from, el, to, kind, label?, edge?}]. to is None for back; label is data-nav-label; edge marks a
    gesture link (a hidden element: its arrow starts at the screen's border)."""
    arts = [a for a in (board or {}).get("artboards") or [] if isinstance(a, dict) and isinstance(a.get("id"), str)]
    art_ids = {a["id"] for a in arts}
    out, seen = [], set()
    for a in arts:
        text = texts.get(a["id"]) if not is_icons(a) and a["id"] not in seen else None
        seen.add(a["id"])
        if text and "data-nav" in text:
            out += screen_links(parse_screen(text), a["id"], art_ids)[0]
    return out


def board_links(doc: dict, doc_path: Path) -> list[dict]:
    """The design doc's links as its screen files have them now (links_of); [] for a doc without a board."""
    b = board_of(doc)
    return links_of(b, read_screens(doc, doc_path)) if b else []


def lint_links(rep: Report, bw: str, b: dict, parsed: dict[str, tuple[str, str, _ScreenLint]]) -> None:
    """The board's links: each screen's link problems (screen_links), board.entry and board.layout, and the screens
    no entry reaches. parsed: {artboard id: (where, shown file, its parse)} for the readable screens."""
    arts = {a["id"]: a for a in b["artboards"] if isinstance(a, dict) and isinstance(a.get("id"), str)}
    links = []
    for aid, (where, shown, p) in parsed.items():
        found, probs = screen_links(p, aid, set(arts))
        links += found
        for level, line, msg in probs:
            (rep.err if level == "ERROR" else rep.warn)(f"{where} {shown}:{line}", msg)
    if b.get("layout") is not None and b["layout"] not in BOARD_LAYOUTS:
        rep.err(bw + ".layout", f"'{b['layout']}' not in {list(BOARD_LAYOUTS)}")
    entry = b.get("entry") or []
    for i, e in enumerate(entry):
        if e not in arts:
            rep.err(f"{bw}.entry[{i}]", f"'{e}' is no artboard in this board: reach is counted from the entries")
    if not links:
        return
    if not entry:
        rep.warn(bw, "the screens link to each other but the board has no entry: list the screens a flow starts from "
                 "(\"entry\": [\"login\"])")
        return
    nexts: dict[str, list[str]] = {}
    for ln in links:
        if ln["kind"] != "back":
            nexts.setdefault(ln["from"], []).append(ln["to"])
    reached, queue = set(), [e for e in entry if e in arts]
    while queue:
        u = queue.pop()
        if u not in reached:
            reached.add(u)
            queue += nexts.get(u, [])
    linked_devices = {arts[ln[k]].get("device") for ln in links for k in ("from", "to") if ln[k]}
    for aid, a in arts.items():
        if (aid in reached or a.get("variantOf") is not None or a.get("device") in ("slide", "icons")
                or a.get("device") not in linked_devices):
            continue
        rep.warn(f"{bw} artboard '{aid}'", f"no entry reaches it ({', '.join(entry)}): link to it with data-nav, add it to "
                 "entry, or drop it")


# icon layers: what an SVG drawn as an <img> or on a canvas can't use, and the drawing elements the safe-circle
# check reads (subtrees of SVG_UNDRAWN are definitions, not drawing)
SVG_UNDRAWN = {"defs", "clipPath", "mask", "symbol", "pattern", "marker", "linearGradient", "radialGradient", "filter",
               "metadata", "title", "desc", "style"}
SVG_NUMBER = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
SVG_TRANSFORM = re.compile(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)")
SVG_PATH_TOKEN = re.compile(r"[MmZzLlHhVvCcSsQqTtAa]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")


def _svg_tree(text: str):
    """An SVG layer as nested (tag, attrs, line, children), tags and attributes without namespace processing (svg,
    xlink:href); or the reason it isn't usable XML. A DOCTYPE or an entity is refused: layers need neither."""
    import xml.parsers.expat
    root: list = []
    stack: list = []
    texts: list[str] = []
    p = xml.parsers.expat.ParserCreate()

    def start(tag, attrs):
        node = (tag, attrs, p.CurrentLineNumber, [])
        (stack[-1][3] if stack else root).append(node)
        stack.append(node)

    def doctype(*_):
        raise ValueError(f"line {p.CurrentLineNumber}: a DOCTYPE; drop it (a layer needs no DTD or entities)")

    p.StartElementHandler = start
    p.EndElementHandler = lambda tag: stack.pop()
    p.StartDoctypeDeclHandler = doctype
    p.EntityDeclHandler = doctype
    p.CharacterDataHandler = lambda d: texts.append(d) if stack and stack[-1][0].split(":")[-1] == "style" else None
    try:
        p.Parse(text, True)
    except xml.parsers.expat.ExpatError as e:
        return f"not XML: {e}"
    except ValueError as e:
        return str(e)
    return root[0], "".join(texts)


def _mul(m, n):
    a, b, c, d, e, f = m
    a2, b2, c2, d2, e2, f2 = n
    return (a * a2 + c * b2, b * a2 + d * b2, a * c2 + c * d2, b * c2 + d * d2, a * e2 + c * f2 + e, b * e2 + d * f2 + f)


def _transform(s: str | None):
    """An SVG transform attribute as a matrix (a, b, c, d, e, f)."""
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    for name, args in SVG_TRANSFORM.findall(s or ""):
        v = [float(x) for x in SVG_NUMBER.findall(args)]
        if name == "matrix" and len(v) == 6:
            t = tuple(v)
        elif name == "translate" and v:
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale" and v:
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate" and v:
            r = math.radians(v[0])
            t = (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0)
            if len(v) == 3:
                t = _mul(_mul((1, 0, 0, 1, v[1], v[2]), t), (1, 0, 0, 1, -v[1], -v[2]))
        elif name in ("skewX", "skewY") and v:
            k = math.tan(math.radians(v[0]))
            t = (1, 0, k, 1, 0, 0) if name == "skewX" else (1, k, 0, 1, 0, 0)
        else:
            continue
        m = _mul(m, t)
    return m


def _num(attrs: dict, k: str) -> float:
    m = SVG_NUMBER.match((attrs.get(k) or "0").strip())
    return float(m.group(0)) if m else 0.0


def _path_points(d: str) -> list[tuple[float, float]]:
    """The points a path's outline passes through: every segment's end, and three points along each curve (an
    arc: its ends only). Stops at the first token it can't read."""
    toks = SVG_PATH_TOKEN.findall(d or "")
    pts, i, cmd = [], 0, None
    x = y = sx = sy = 0.0
    prev_ctrl = None
    arity = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}

    def bez(p0, ctrl, p3):
        for t in (0.25, 0.5, 0.75):
            ps = [p0, *ctrl, p3]
            while len(ps) > 1:
                ps = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(ps, ps[1:])]
            pts.append(ps[0])

    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                x, y = sx, sy
                pts.append((x, y))
                continue
        if cmd is None or cmd in "Zz":
            break
        n = arity[cmd.upper()]
        try:
            v = [float(t) for t in toks[i:i + n]]
        except ValueError:
            break
        if len(v) < n:
            break
        i += n
        rel = cmd.islower()
        ox, oy = (x, y) if rel else (0.0, 0.0)
        C = cmd.upper()
        if C == "H":
            x = v[0] + (x if rel else 0)
        elif C == "V":
            y = v[0] + (y if rel else 0)
        elif C == "A":
            x, y = v[5] + ox, v[6] + oy
        else:
            xy = [(v[k] + ox, v[k + 1] + oy) for k in range(0, n, 2)]
            if C == "S":
                xy.insert(0, prev_ctrl or (x, y))
            elif C == "T":
                xy.insert(0, prev_ctrl or (x, y))
            if C in ("C", "S", "Q", "T"):
                bez((x, y), xy[:-1], xy[-1])
                c = xy[-2]
                prev_ctrl = (2 * xy[-1][0] - c[0], 2 * xy[-1][1] - c[1])
            x, y = xy[-1]
        if C not in ("C", "S", "Q", "T"):
            prev_ctrl = None
        if C == "M":
            sx, sy = x, y
            cmd = "l" if rel else "L"   # further pairs after a moveto are linetos
        pts.append((x, y))
    return pts


def _shape_points(tag: str, at: dict) -> list[tuple[float, float]]:
    """The points that bound one drawing element, in its own coordinates."""
    if tag in ("rect", "image", "use", "foreignObject"):
        x, y, w, h = _num(at, "x"), _num(at, "y"), _num(at, "width"), _num(at, "height")
        return [(x, y), (x + w, y), (x, y + h), (x + w, y + h)] if w > 0 and h > 0 else []
    if tag in ("circle", "ellipse"):
        cx, cy = _num(at, "cx"), _num(at, "cy")
        rx = _num(at, "r") if tag == "circle" else _num(at, "rx")
        ry = rx if tag == "circle" else _num(at, "ry")
        return [(cx + rx * math.cos(k * math.pi / 16), cy + ry * math.sin(k * math.pi / 16)) for k in range(32)]
    if tag == "line":
        return [(_num(at, "x1"), _num(at, "y1")), (_num(at, "x2"), _num(at, "y2"))]
    if tag in ("polyline", "polygon"):
        v = [float(t) for t in SVG_NUMBER.findall(at.get("points") or "")]
        return list(zip(v[0::2], v[1::2]))
    if tag == "path":
        return _path_points(at.get("d") or "")
    return []


def _view_box(at: dict) -> tuple[float, float, float] | str:
    """(min x, min y, size) of a square viewBox, else why it doesn't do."""
    v = [float(t) for t in SVG_NUMBER.findall(at.get("viewBox") or "")]
    if len(v) != 4:
        return "no viewBox: give it a square one, viewBox=\"0 0 108 108\""
    if v[2] <= 0 or v[2] != v[3]:
        return f"viewBox \"{at.get('viewBox')}\" is not square: every output is a square render (0 0 108 108)"
    return v[0], v[1], v[2]


def lint_icon(rep: Report, where: str, a: dict, doc_path: Path) -> None:
    """An icons artboard's layers (*App icons › Lint* in references/schema.md): fg.svg is required; every layer is
    XML with a square viewBox and nothing a canvas can't draw or that reaches the network; fg stays in the safe
    circle; mono.svg and a background are expected; text should be paths."""
    folder = icon_dir(doc_path, a)
    rel = f"{doc_stem(Path(doc_path))}.design/{a['id']}/"
    icon = a.get("icon") or {}
    for name in ICON_LAYERS:
        f = folder / name
        if not f.is_file():
            if name == "fg.svg":
                rep.err(where, f"{rel}fg.svg is missing: write the logo layer there (an SVG, viewBox 0 0 108 108)")
            continue
        shown = rel + name
        text = _read_text(f)
        tree = _svg_tree(text) if text is not None else "unreadable as UTF-8 text"
        if isinstance(tree, str):
            rep.err(f"{where} {shown}", tree)
            continue
        (tag, at, line, kids), style = tree
        if tag.split(":")[-1] != "svg":
            rep.err(f"{where} {shown}:{line}", f"the root is <{tag}>, not <svg>")
            continue
        vb = _view_box(at)
        if isinstance(vb, str):
            rep.err(f"{where} {shown}:{line}", vb)
        if NET_URL.search(style):
            rep.err(f"{where} {shown}", "<style>: a network URL; a layer loads nothing")
        text_line, far = None, None   # far: (distance from the centre in dp, line, tag)
        scale = ICON_SIZE / vb[2] if not isinstance(vb, str) else None
        root_m = (scale, 0.0, 0.0, scale, -vb[0] * scale, -vb[1] * scale) if scale else None

        def walk(node, m, drawn: bool) -> None:
            nonlocal text_line, far
            ntag, nat, nline, nkids = node
            local = ntag.split(":")[-1]
            if local in ("script", "foreignObject"):
                rep.err(f"{where} {shown}:{nline}", f"<{local}>: not allowed in a layer (an image runs no script and draws "
                        "no HTML)")
            bad = next((k for k in nat if k.lower().startswith("on")), None)
            if bad:
                rep.err(f"{where} {shown}:{nline}", f"<{local} {bad}>: no event handlers in a layer")
            net = next((k for k, v in nat.items() if NET_URL.search(v)), None)
            if net:
                rep.err(f"{where} {shown}:{nline}", f"<{local} {net}>: a network URL; a layer loads nothing (inline it)")
            if local == "text" and text_line is None:
                text_line = nline
            drawn = drawn and local not in SVG_UNDRAWN and nat.get("display") != "none"
            if m is not None and drawn:
                m = _mul(m, _transform(nat.get("transform")))
                for px, py in _shape_points(local, nat):
                    gx, gy = m[0] * px + m[2] * py + m[4], m[1] * px + m[3] * py + m[5]
                    dist = math.hypot(gx - ICON_SIZE / 2, gy - ICON_SIZE / 2)
                    if far is None or dist > far[0]:
                        far = (dist, nline, local)
            for k in nkids:
                walk(k, m, drawn)

        for k in kids:
            walk(k, root_m if name == "fg.svg" else None, True)
        if text_line is not None:
            rep.warn(f"{where} {shown}:{text_line}", "<text>: fonts don't load in an image or a canvas; convert the text "
                     "to paths")
        if far and far[0] > ICON_SAFE_R + 0.5:
            rep.warn(f"{where} {shown}:{far[1]}", f"<{far[2]}> reaches {far[0]:.1f} dp from the centre, outside the "
                     f"{2 * ICON_SAFE_R} dp safe circle (r {ICON_SAFE_R} of {ICON_SIZE}): launcher masks cut it; keep "
                     "the logo inside, with a margin")
    if not (folder / "mono.svg").is_file():
        rep.warn(where, f"no {rel}mono.svg: Android 13 themed icons fall back to the full-colour icon; draw the mark in "
                 "one colour there")
    if not icon.get("bg") and not (folder / "bg.svg").is_file():
        rep.warn(where, f"no background (icon.bg or {rel}bg.svg): the iOS light icon would have alpha, which App Store "
                 "Connect rejects")



def validate_site_board(rep: Report, bw: str, b: dict, doc_path: Path | None) -> Path | None:
    """A website board's breakpoints, viewport heights and root; returns the root folder when it exists (source hints
    are checked against it), else None."""
    bps = b.get("breakpoints")
    if bps is not None:
        ok = isinstance(bps, list) and 0 < len(bps) <= MAX_BREAKPOINTS and len(set(map(str, bps))) == len(bps) and all(
            isinstance(v, int) and not isinstance(v, bool) and MIN_BREAKPOINT <= v <= MAX_BREAKPOINT for v in bps)
        if not ok:
            rep.err(bw + ".breakpoints", f"1 to {MAX_BREAKPOINTS} distinct widths in CSS px, {MIN_BREAKPOINT} to "
                    f"{MAX_BREAKPOINT} (default {list(BREAKPOINTS)})")
    vps = b.get("viewport")
    if isinstance(vps, dict) and not all(re.fullmatch(r"[1-9]\d{2,3}", k) and MIN_BREAKPOINT <= int(k) <= MAX_BREAKPOINT
                                         and isinstance(v, int) and not isinstance(v, bool)
                                         and MIN_BREAKPOINT <= v <= MAX_BREAKPOINT for k, v in vps.items()):
        rep.err(bw + ".viewport", f"{{\"<width>\": <height>}} in CSS px, both {MIN_BREAKPOINT} to {MAX_BREAKPOINT} "
                f"(e.g. {{\"1440\": 900}}): each width's design viewport height")
    if "root" not in b:
        return None
    if not isinstance(b["root"], str) or not b["root"] or URL_SCHEME.match(b["root"]):
        rep.err(bw + ".root", "the site's repo folder, a path relative to the doc (e.g. \"..\")")
        return None
    root = site_root(b, doc_path)
    if root is not None and not root.is_dir():
        rep.warn(bw + ".root", f"'{b['root']}' is no folder (from {Path(doc_path).parent}): source hints go unchecked")
        return None
    return root


def validate_sources(rep: Report, where: str, x: dict, root: Path | None) -> None:
    """`source`: one hint or a list of up to MAX_SOURCES, each `path`, `path#symbol` or `path:line`. With root, a file
    that isn't there, a symbol the file doesn't name and a line past its end are warnings."""
    if "source" not in x:
        return
    s = x["source"]
    hints = [s] if isinstance(s, str) else s if isinstance(s, list) else None
    if not hints or len(hints) > MAX_SOURCES or not all(isinstance(h, str) for h in hints):
        rep.err(where, f"a source hint (\"src/content/site.ts#hero\") or a list of up to {MAX_SOURCES}")
        return
    for h in hints:
        if PLACEHOLDER.search(h):   # the placeholder check names it
            continue
        m = SOURCE_HINT.match(h) if len(h) <= MAX_SOURCE else None
        if not m or URL_SCHEME.match(h) or ".." in m["path"].split("/") or m["path"].startswith("/"):
            rep.err(where, f"'{h[:80]}': a path in the site's repo, then #symbol or :line (\"src/components/Hero.astro\", "
                    "\"src/content/site.ts#hero\", \"src/pages/index.astro:12\")")
            continue
        if root is None:
            continue
        f = root / m["path"]
        text = _read_text(f) if f.is_file() else None
        if text is None:
            rep.warn(where, f"'{m['path']}' not found under {root}")
        elif m["sym"] and not re.search(rf"(?<![\w$]){re.escape(m['sym'])}(?![\w$])", text):
            rep.warn(where, f"'{m['path']}' never names '{m['sym']}'")
        elif m["line"] and int(m["end"] or m["line"]) > text.count("\n") + 1:
            rep.warn(where, f"'{m['path']}' has {text.count(chr(10)) + 1} lines; '{h}' points past them")


def validate_page(rep: Report, aw: str, a: dict, root: Path | None, decisions: dict[str, dict]) -> None:
    """A website page: its live `url` (a loopback dev server; no screen file then), `source`, and `sections`, each a
    CSS selector with source hints and optionally the variants a brief decision picks between, shown in place."""
    if "url" in a:
        why = live_url_problem(a["url"])
        if why:
            rep.err(aw + ".url", why)
        if "src" in a:
            rep.err(aw + ".src", "a live page (url) has no screen file: drop src")
    validate_sources(rep, aw + ".source", a, root)
    secs = a.get("sections")
    if secs is None:
        return
    if not isinstance(secs, list) or len(secs) > MAX_SECTIONS:
        rep.err(aw + ".sections", f"a list of up to {MAX_SECTIONS} sections")
        return
    ids: set[str] = set()
    for j, s in enumerate(secs):
        sw = f"{aw}.sections[{j}]"
        if not isinstance(s, dict) or not need(rep, sw, s, "id", "title", "sel"):
            continue
        check_id(rep, sw, s["id"])
        if s["id"] in ids:
            rep.err(sw, f"duplicate section id '{s['id']}'")
        ids.add(s["id"])
        lint_text(rep, sw + ".title", s["title"])
        if not isinstance(s["sel"], str) or not s["sel"].strip() or len(s["sel"]) > 200 or (
                re.search(r"[<{};]", s["sel"]) and not PLACEHOLDER.search(s["sel"])):
            rep.err(sw + ".sel", "the section's CSS selector in the page, e.g. \"section.hero\" or \"#faq\" (at most 200 characters)")
        validate_sources(rep, sw + ".source", s, root)
        if "variants" in s and "decision" not in s:
            rep.err(sw + ".variants", "variants need a `decision`: the brief item whose choices they show")
        if "decision" not in s:
            continue
        it = decisions.get(s["decision"])
        if it is None:
            rep.err(sw + ".decision", f"'{s['decision']}' is no decision item of the checklist `brief`")
            continue
        if it.get("multi"):
            rep.err(f"item brief/{s['decision']}", "a section shows one version: drop `multi`")
        choices = {c.get("id") for c in it["choices"] if isinstance(c, dict)}
        if len(choices) > 3:
            rep.warn(f"item brief/{s['decision']}", f"{len(choices)} versions of one section: offer 2 or 3")
        var = s.get("variants", {})
        if not isinstance(var, dict):
            rep.err(sw + ".variants", "{choice id: [edits]}: what each choice changes in the section")
            continue
        for cid, edits in var.items():
            vw = f"{sw}.variants.{cid}"
            if cid not in choices:
                rep.err(vw, f"'{cid}' is no choice of brief/{s['decision']} ({', '.join(sorted(map(str, choices)))})")
            if not isinstance(edits, list) or len(edits) > MAX_VARIANT_EDITS:
                rep.err(vw, f"a list of up to {MAX_VARIANT_EDITS} edits, each {{sel?, text | html}}")
                continue
            for k, e in enumerate(edits):
                ew = f"{vw}[{k}]"
                if not isinstance(e, dict) or set(e) - {"sel", "text", "html"} or ("text" in e) == ("html" in e):
                    rep.err(ew, "{sel?, text} or {sel?, html}: the element in the section (the section without sel) and "
                            "its new text or HTML")
                    continue
                if "sel" in e and (not isinstance(e["sel"], str) or not e["sel"] or len(e["sel"]) > 200):
                    rep.err(ew + ".sel", "a CSS selector inside the section, at most 200 characters")
                v = e.get("text", e.get("html"))
                if not isinstance(v, str):
                    rep.err(ew, "text and html are strings")
                elif "html" in e:
                    if len(v.encode("utf-8")) > MAX_EDIT_HTML:
                        rep.err(ew + ".html", f"over {MAX_EDIT_HTML // 1024} KB: edit a smaller element")
                    for _, msg in parse_screen(v).errors:
                        rep.err(ew + ".html", msg)
                else:
                    lint_text(rep, ew + ".text", v)


def validate_board(rep: Report, bw: str, b: dict, doc: dict, doc_path: Path | None) -> None:
    """A board block: its frameworks, themes, motion and artboards, the brief's options against them, and the
    screen files (when doc_path is known)."""
    if not need(rep, bw, b, *BLOCK_REQUIRED["board"]):
        return
    check_id(rep, bw, b["id"])
    base = Path(doc_path).resolve().parent if doc_path else None
    for i, t in enumerate(b.get("targets") or []):
        if t not in TARGET_DEVICES:
            rep.err(f"{bw}.targets[{i}]", f"'{t}' not in {sorted(TARGET_DEVICES)}")
    fw_ids, declared = set(BUILTIN_FRAMEWORKS), set()
    for i, fw in enumerate(b.get("frameworks") or []):
        fwh = f"{bw}.frameworks[{i}]"
        if not need(rep, fwh, fw, "id", "label"):
            continue
        check_id(rep, fwh, fw["id"])
        if fw["id"] in declared or (fw["id"] in BUILTIN_FRAMEWORKS and fw["id"] not in SHIPPED_PRESETS):
            rep.err(fwh, f"framework id '{fw['id']}' is {'a duplicate' if fw['id'] in declared else 'built in'}")
        declared.add(fw["id"])
        fw_ids.add(fw["id"])
        if ("files" in fw) == ("store" in fw):
            rep.err(fwh, "give 'files' (paths from the doc's folder) or 'store' (a `serve.py add-framework` name), not both")
            continue
        if "store" in fw:
            check_id(rep, fwh + ".store", fw["store"])
            man = frameworks_dir() / fw["store"] / "manifest.json"
            if ID_RE.match(fw["store"]) and not man.is_file() and fw["store"] not in SHIPPED_PRESETS:
                rep.warn(fwh + ".store", f"{man.parent} not found: its screens show the plain kit until the reader runs "
                         f"`serve.py add-framework {fw['store']} <path|url>`")
            continue
        if not fw["files"]:
            rep.err(fwh + ".files", "list the framework's .css/.js/.mjs files")
        for j, path in enumerate(fw["files"]):
            fp = f"{fwh}.files[{j}]"
            if not path or URL_SCHEME.match(path) or path.startswith(("/", "\\")) or NET_URL.search(path):
                rep.err(fp, f"'{path}': a path relative to the doc's folder, no URL")
            elif Path(path).suffix.lower() not in FRAMEWORK_EXTS:
                rep.err(fp, f"'{path}': a framework file is one of {sorted(FRAMEWORK_EXTS)}")
            elif base is not None and not (base / path).is_file():
                rep.warn(fp, f"'{path}' not found (from {base}): screens using '{fw['id']}' show the plain kit")
    if b.get("framework") is not None and b["framework"] not in fw_ids:
        rep.err(bw + ".framework", f"'{b['framework']}' not in {sorted(fw_ids)}")
    theme_ids: set[str] = set()
    for i, th in enumerate(b.get("themes") or []):
        thw = f"{bw}.themes[{i}]"
        if not need(rep, thw, th, "id", "label", "tokens"):
            continue
        check_id(rep, thw, th["id"])
        if th["id"] in theme_ids:
            rep.err(thw, f"duplicate theme id '{th['id']}'")
        theme_ids.add(th["id"])
        for k, v in th["tokens"].items():
            if not TOKEN_KEY.match(k):
                rep.err(f"{thw}.tokens", f"token '{k}' must match {TOKEN_KEY.pattern} (it becomes the CSS variable --{k})")
            elif not isinstance(v, str) or not TOKEN_VALUE.match(v) or "url(" in v.lower():
                rep.err(f"{thw}.tokens.{k}", f"{_shown(v)}: a CSS value as a string, without ; {{ }} < > \\ or url()")
    for k, v in (b.get("motion") or {}).items():
        if k not in MOTION_KEYS:
            rep.err(f"{bw}.motion", f"'{k}' not in {list(MOTION_KEYS)}")
        elif not isinstance(v, str) or not TOKEN_VALUE.match(v) or "url(" in v.lower():
            rep.err(f"{bw}.motion.{k}", f"{_shown(v)}: a CSS time or easing as a string")
    if not b["artboards"]:
        rep.err(bw + ".artboards", "a board needs at least one artboard")
    site = doc_type(doc.get("meta") or {}) == "website"
    brief = next((c for c in all_blocks(doc) if c.get("type") == "checklist" and c.get("id") == "brief"), None)
    if site:
        root = validate_site_board(rep, bw, b, doc_path)
        decisions = {it.get("id"): it for it in (brief or {}).get("items") or []
                     if isinstance(it, dict) and isinstance(it.get("choices"), list)}
    else:
        for k in ("breakpoints", "viewport", "root"):
            if k in b:
                rep.err(f"{bw}.{k}", "only a website's board has it: set meta.type to 'website'")
    art_ids: set[str] = set()
    variants: list[tuple[str, str, str]] = []
    parsed: dict[str, tuple[str, str, _ScreenLint]] = {}
    for i, a in enumerate(b["artboards"]):
        aw = f"{bw}.artboards[{i}]"
        if not isinstance(a, dict) or not need(rep, aw, a, "id", "title", "fidelity"):
            continue
        check_id(rep, aw, a["id"])
        if a["id"] in art_ids:
            rep.err(aw, f"duplicate artboard id '{a['id']}'")
        art_ids.add(a["id"])
        lint_text(rep, aw + ".title", a["title"])
        if isinstance(a.get("notes"), str):
            size = len(a["notes"].encode("utf-8"))
            if size > MAX_NOTES_BYTES:
                rep.err(aw + ".notes", f"{size} bytes (at most {MAX_NOTES_BYTES}): speaker notes are a few talking "
                        "points; put the rest in the slide or the brief")
            lint_text(rep, aw + ".notes", a["notes"])
        if "device" in a:
            if a["device"] not in DEVICES:
                rep.err(aw + ".device", f"'{a['device']}' not in {sorted(DEVICES)}; or drop it and give w and h")
            elif "w" in a or "h" in a:
                rep.err(aw, "give 'device' or 'w' and 'h', not both")
        elif artboard_size(a) is None:
            rep.err(aw, f"give 'device' (one of {sorted(DEVICES)}) or 'w' and 'h', positive CSS px")
        if a["fidelity"] not in FIDELITIES:
            rep.err(aw + ".fidelity", f"'{a['fidelity']}' not in {list(FIDELITIES)}")
        if ("x" in a) != ("y" in a):
            rep.err(aw, "give both 'x' and 'y', or neither (the board places it)")
        if a.get("framework") is not None and a["framework"] not in fw_ids:
            rep.err(aw + ".framework", f"'{a['framework']}' not in {sorted(fw_ids)}")
        if a.get("variantOf") is not None:
            variants.append((aw + ".variantOf", a["id"], a["variantOf"]))
        image = listing.is_image_shot(a) and doc_type(doc.get("meta") or {}) == "storelisting"   # checked by validate_listing
        if "src" in a and not image and not _screen_src_ok(a["src"]):
            rep.err(aw + ".src", f"'{a['src']}': a relative path to an .html file in a <name>.design/ folder, no '..'")
        if is_icons(a):
            if "src" in a:
                rep.err(aw + ".src", "an icons artboard has no screen file: its layers sit in <stem>.design/<id>/")
            bg = (a.get("icon") or {}).get("bg")
            if bg is not None and not HEX_COLOR.match(bg):
                rep.err(aw + ".icon.bg", f"{_shown(bg)}: a hex colour, #rgb or #rrggbb")
            name = (a.get("icon") or {}).get("name")
            if isinstance(name, str) and len(name) > MAX_ICON_NAME:
                rep.warn(aw + ".icon.name", f"{len(name)} characters (> {MAX_ICON_NAME}): a home screen shows about 12")
        elif "icon" in a:
            rep.err(aw + ".icon", "only an artboard with device \"icons\" has an icon")
        if site:
            validate_page(rep, aw, a, root, decisions)
        else:
            for k in ("url", "source", "sections"):
                if k in a:
                    rep.err(f"{aw}.{k}", "only a website's page has it: set meta.type to 'website'")
        if doc_path is not None and ID_RE.match(a["id"]) and not is_live(a) and not image:
            if is_icons(a):
                lint_icon(rep, aw, a, doc_path)
            else:
                rel = screen_rel(doc_path, a)
                p = lint_screen(rep, aw, Path(doc_path).parent / rel, rel)
                if p is not None:
                    parsed.setdefault(a["id"], (aw, rel, p))
    for where, aid, src in variants:
        if src == aid or src not in art_ids:
            rep.err(where, f"'{src}' is {'the artboard itself' if src == aid else 'no artboard in this board'}")
    lint_links(rep, bw, b, parsed)
    for it in (brief or {}).get("items") or []:
        if not isinstance(it, dict) or not isinstance(it.get("choices"), list):
            continue
        ids = {c.get("id") for c in it["choices"] if isinstance(c, dict)}
        iw = f"item brief/{it.get('id')}"
        if it.get("id") in ("framework", "theme") and it.get("multi"):
            rep.err(iw, f"the screens use one {it['id']}: drop `multi`")
        if it.get("id") == "framework":
            for c in sorted(ids - fw_ids, key=str):
                rep.err(iw, f"option '{c}' is no framework: add it to {bw}.frameworks or use one of {sorted(fw_ids)}")
        elif it.get("id") == "theme":
            for c in sorted(ids - theme_ids, key=str):
                rep.err(iw, f"option '{c}' has no theme in {bw}.themes: picking it couldn't re-skin the screens")
            for t in sorted(theme_ids - ids):
                rep.err(f"{bw}.themes", f"theme '{t}' is no option of {iw}: the reader couldn't pick it")


def check_contract(doc: dict) -> list[str]:
    """The data the doc's type requires and the doc lacks: its home card and page draw from it."""
    t = doc_type(doc.get("meta") or {})
    blocks = list(all_blocks(doc))
    types = {b.get("type") for b in blocks}
    out: list[str] = []
    review = (doc.get("meta") or {}).get("review")
    if t == "review":
        if "diff" not in types:
            out.append("a review needs a diff block (gitdiff.py writes one)")
        for b in blocks:
            if b.get("type") != "checklist":
                continue
            for it in b.get("items") or []:
                if isinstance(it, dict) and it.get("choices") and it.get("state") not in FINDING_SIZES:
                    has = f"state {it['state']!r}" if it.get("state") else "no state"
                    out.append(f"finding '{b.get('id')}/{it.get('id')}' has {has}: give it one of {'|'.join(FINDING_SIZES)}")
                # someone else's PR: the reader can only post a comment or not, never fix, ticket or decline it
                bad = [str(c.get("id")) for c in it.get("choices") or [] if isinstance(c, dict) and c.get("id") not in POST_CHOICES] \
                    if isinstance(it, dict) and it.get("choices") and review == "post" else []
                if bad:
                    out.append(f"finding '{b.get('id')}/{it.get('id')}' offers {', '.join(bad)}: a post review's findings "
                               "are only posted or not (choices post \"Post\", skip \"Don't post\")")
        # a review of a PR (a diff block naming one, or a pr-<n> section) says whose PR it is
        if review is None and (any(b.get("type") == "diff" and b.get("pr") for b in blocks)
                               or any(re.fullmatch(r"pr-\d+", str(s.get("id") or "")) for s in doc.get("sections") or [])):
            out.append("a review of a PR needs meta.review: post (someone else's PR, or your own PR you were asked to "
                       "review) or threads (peers' comments on your own PR); check the PR's author first")
    elif t == "plan":
        out += [f"a plan needs a {bt} block" for bt in ("steps", "files") if bt not in types]
    elif t == "docs" and "canvas" not in types and not doc.get("hero"):
        out.append("a docs page needs a canvas block or a top-level hero")
    elif t == "storelisting":
        out += listing.contract(doc)
    elif t in BOARD_TYPES:
        boards = [b for b in blocks if b.get("type") == "board"]
        if len(boards) != 1:
            out.append(f"a {t} needs exactly one board block (it has {len(boards)})")
        elif not boards[0].get("artboards"):
            out.append(f"a {t}'s board needs at least one artboard")
        elif t in ("presentation", "website") and isinstance(boards[0]["artboards"], list):
            want = "slide" if t == "presentation" else "page"
            other = [f"{a.get('id')}: {a.get('device') or 'no device'}" for a in boards[0]["artboards"]
                     if isinstance(a, dict) and a.get("device") != want]
            if other and t == "presentation":
                out.append(f"a presentation holds slides only; use a design doc for screens ({', '.join(other)})")
            elif other:
                out.append(f"a website holds pages only (device \"page\"); use a design doc for app screens ({', '.join(other)})")
    return out


def explanations_required(doc: dict, doc_path: Path | None, hist: dict | None) -> bool:
    """Whether every option needs its `md` explanation: on a doc created by a bluedoc that writes `created` into a new
    history file (sync_history), and on one with no history yet (without doc_path: every doc with a meta.rev). A doc
    whose history predates `created` keeps building as it did, with no error and no warning; so does a doc without
    meta.rev, which keeps no history. hist: the doc's history (load_history), None when it can't be read."""
    if not (doc.get("meta") or {}).get("rev"):
        return False
    if doc_path is None:
        return True
    return hist is not None and ("created" in hist or not hist["revs"])


def contract_level(doc: dict, doc_path: Path | None) -> str:
    """'warn' only while the doc is exactly the revision its history recorded under meta.rev, so
    revisions written before a contract existed keep rendering; 'error' on the doc being built: a new
    meta.rev, or a recorded rev whose text changed in place. A doc without meta.rev keeps no history
    and counts as recorded; without doc_path every rev counts as new."""
    rev = str((doc.get("meta") or {}).get("rev") or "")
    if not rev:
        return "warn"
    if doc_path is None:
        return "error"
    try:
        h = load_history(history_path(Path(doc_path)))
        entry = next((r for r in h["revs"] if r.get("rev") == rev), None)
        same = (entry is not None and json.dumps(restore(h, entry), sort_keys=True) == json.dumps(doc, sort_keys=True)
                and entry.get("screens") == (screen_hashes(doc, doc_path) or None)
                and ("kit" not in entry or entry["kit"] == screen_deps(doc, doc_path)))
    except (OSError, ValueError, KeyError, TypeError):
        return "error"
    return "warn" if same else "error"


def _diffref():
    """scripts/diffref.py, imported on first use: docs without diff refs never load it."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import diffref
    return diffref


def _ref_candidates(doc: dict) -> list[dict]:
    """diff blocks without embedded files: the refs, plus malformed blocks validate reports."""
    return [b for b in all_blocks(doc) if b.get("type") == "diff" and "files" not in b]


def chart_slug(label: str) -> str:
    """A chart series' default id, as the page derives it: its label in lower case, runs of other characters a dash."""
    return re.sub(r"[^a-z0-9]+", "-", str(label).lower()).strip("-") or "s"


def validate_chart(rep: Report, bw: str, b: dict) -> None:
    """A chart block past its shape check (kind and title present): a known kind reading its one data list with as many
    entries as it draws, x labels and values in step, finite numbers (none below 0 where a bar or ring starts at 0),
    tones from the palette."""
    kind = b["kind"]
    if kind not in CHART_KINDS:
        rep.err(bw + ".kind", f"'{kind}' is no chart kind: {'|'.join(CHART_KINDS)}")
        return
    field, lo, hi = CHART_DATA[kind]
    for other in sorted({f for f, _, _ in CHART_DATA.values()} - {field}):
        if b.get(other) is not None:
            rep.err(f"{bw}.{other}", f"a {kind} chart reads '{field}', not '{other}'")
    if b.get("x") is not None and kind not in ("line", "bar", "stat"):
        rep.err(bw + ".x", f"a {kind} chart has no x labels: each entry of '{field}' has its own label")
    if b.get("stacked") is not None and (kind != "bar" or not isinstance(b["stacked"], bool)):
        rep.err(bw + ".stacked", "true or false, on a bar chart only")
    data = b.get(field)
    if not isinstance(data, list) or not lo <= len(data) <= hi:
        has = f"; it has {len(data)}" if isinstance(data, list) else ""
        rep.err(f"{bw}.{field}", f"a {kind} chart draws {lo} to {hi} entries in '{field}'{has}")
        return

    def tone(w: str, x: dict) -> None:
        if x.get("tone") is not None and x["tone"] not in CHART_TONES:
            rep.err(w + ".tone", f"'{x['tone']}' is no tone: {'|'.join(CHART_TONES)} (the theme's colours, never hex)")

    def nums(w: str, vals: list, positive: bool) -> None:
        bad = [str(j) for j, v in enumerate(vals) if not _is_num(v)]
        if bad:
            rep.err(w, f"not a finite number at {', '.join(bad[:5])}")
        elif positive and any(v < 0 for v in vals):
            rep.err(w, f"a {kind} chart starts at 0: no value below it")

    x = b.get("x")
    if kind in ("line", "bar"):
        xl, xh = CHART_X[kind]
        if not isinstance(x, list) or not xl <= len(x) <= xh:
            has = f"; it has {len(x)}" if isinstance(x, list) else ""
            rep.err(bw + ".x", f"a {kind} chart takes {xl} to {xh} labels along x{has}")
            return
        ids: set[str] = set()
        for i, s in enumerate(data):
            sw = f"{bw}.series[{i}]"
            if not need(rep, sw, s, "label", "values"):
                continue
            if s.get("id") is not None:
                check_id(rep, sw + ".id", s["id"])
            sid = s.get("id") or chart_slug(s["label"])
            if sid in ids:
                rep.err(sw, f"two series share the id '{sid}': give one its own 'id'")
            ids.add(sid)
            if len(s["values"]) != len(x):
                rep.err(sw + ".values", f"{len(s['values'])} values for {len(x)} x labels: one value per label")
            nums(sw + ".values", s["values"], kind == "bar")
            if s.get("area") is not None and (kind != "line" or not isinstance(s["area"], bool)):
                rep.err(sw + ".area", "true or false, on a line chart's series only")
            tone(sw, s)
            lint_text(rep, sw + ".label", s.get("label"))
    elif kind == "stat":
        for i, st in enumerate(data):
            sw = f"{bw}.stats[{i}]"
            if not need(rep, sw, st, "label", "value"):
                continue
            nums(sw + ".value", [st["value"]], False)
            if st.get("trend") is not None and st["trend"] not in CHART_TRENDS:
                rep.err(sw + ".trend", f"'{st['trend']}': one of {'|'.join(CHART_TRENDS)}")
            if st.get("good") is not None and st["good"] not in ("up", "down"):
                rep.err(sw + ".good", f"'{st['good']}': the better way, up or down")
            spark = st.get("spark")
            if spark is not None:
                sl, sh = CHART_SPARK
                if not sl <= len(spark) <= sh:
                    rep.err(sw + ".spark", f"{sl} to {sh} numbers; it has {len(spark)}")
                elif isinstance(x, list) and len(x) != len(spark):
                    rep.err(sw + ".spark", f"{len(spark)} numbers for {len(x)} x labels: one per label")
                nums(sw + ".spark", spark, False)
            lint_text(rep, sw + ".label", st.get("label"))
    else:
        for i, it in enumerate(data):
            iw = f"{bw}.items[{i}]"
            if not need(rep, iw, it, "label", "value", *(("max",) if kind == "progress" else ())):
                continue
            nums(iw + ".value", [it["value"]], True)
            if kind == "progress":
                if _is_num(it["max"]) and it["max"] <= 0:
                    rep.err(iw + ".max", "the whole the value counts towards: above 0")
            else:
                for k in ("max", "unit", "note"):
                    if it.get(k) is not None:
                        rep.err(f"{iw}.{k}", f"'{k}' is for progress rows, not a {kind} chart")
            tone(iw, it)
            lint_text(rep, iw + ".label", it.get("label"))
        if kind == "donut" and all(_is_num(it.get("value")) for it in data) and not sum(it["value"] for it in data) > 0:
            rep.err(bw + ".items", "a donut's parts add up to 0: nothing to draw")


def validate(doc: dict, doc_path: Path | None = None, *, allow_remote: bool = False, write_cache: bool = True) -> Report:
    """doc_path, when given, is the doc's JSON file: media srcs are checked against its folder, diff refs
    expand relative to it and the type contract is a warning only while the doc is the revision its history
    recorded. allow_remote lets a diff ref whose repo is missing fall back to `gh pr diff`; write_cache=False
    leaves <name>.diffcache.json as it is. Never raises: a wrong-typed field is an ERROR with its path."""
    rep = Report()
    if not isinstance(doc, dict):
        rep.err("doc", f"{_shown(doc)} is {_json_type(doc)}: a doc is an object")
        return rep
    for k, spec in DOC_SHAPE.items():
        if k in doc and doc[k] is not None:
            check_shape(rep, k if k == "sections" else f"doc.{k}", doc[k], spec)
    if rep.errors:
        return rep   # the checks below read these fields as the types DOC_SHAPE names
    try:
        _validate(rep, doc, doc_path, allow_remote=allow_remote, write_cache=write_cache)
    except Exception as e:   # a field DOC_SHAPE doesn't describe: still an ERROR line, not a crash
        rep.err("doc", f"stopped validating at a wrong-typed field ({type(e).__name__}: {e}); see references/schema.md")
    return rep


def _validate(rep: Report, doc: dict, doc_path: Path | None, *, allow_remote: bool, write_cache: bool) -> None:
    base = Path(doc_path).resolve().parent if doc_path else None
    need(rep, "doc", doc, *DOC_REQUIRED)
    if "id" in doc:
        check_id(rep, "doc", doc["id"])
    lint_text(rep, "doc.subtitle", doc.get("subtitle"))
    lint_text(rep, "doc.tldr", doc.get("tldr"))
    lint_opening(rep, "doc.tldr", doc.get("tldr"))
    if "emoji" in doc and not emoji_ok(doc["emoji"]):
        rep.err("doc.emoji", f"{doc['emoji']!r} is no emoji: one emoji, e.g. \"🛒\" (at most {MAX_EMOJI} characters, "
                "no letters, digits or spaces); leave it out for the type's")
    hero = doc.get("hero")
    if hero is not None:
        if not isinstance(hero, dict):
            rep.err("doc.hero", 'an object {"icon", "value", "label"}')
        else:
            need(rep, "doc.hero", hero, "icon", "value", "label")
            if hero.get("icon") is not None and hero["icon"] not in HERO_ICONS:
                rep.err("doc.hero.icon", f"{hero['icon']!r} not in {HERO_ICONS}")
            for k, most in (("value", MAX_HERO_VALUE), ("label", MAX_HERO_LABEL)):
                v = hero.get(k)
                if v is not None and not isinstance(v, str):
                    rep.err(f"doc.hero.{k}", "a string")
                elif isinstance(v, str) and not find_placeholders(v) and len(v) > most:
                    rep.err(f"doc.hero.{k}", f"{len(v)} characters (at most {most}): the home card draws it large")
    # diff refs: check them against a filled-in copy, so the doc keeps only the reference
    ref_ids: set[int] = set()            # id() of the ref blocks
    expanded: dict[int, dict] = {}       # id() of a ref block -> its copy filled from git or the cache
    candidates = _ref_candidates(doc)
    dr = None
    if candidates:
        try:
            dr = _diffref()
        except ImportError:
            for b in candidates:
                rep.err(f"diff '{b.get('id')}'", "scripts/diffref.py is missing: it expands diff refs (base, head, no files)")
    if dr:
        refs = [b for b in candidates if dr.is_ref(b)]
        ref_ids = {id(b) for b in refs}
        # a ref still holding a <<placeholder>> is reported as one, not expanded
        live = [b for b in refs if not find_placeholders(json.dumps(b, ensure_ascii=False))]
        if live:
            probe = {"sections": [{"id": "refs", "blocks": copy.deepcopy(live)}]}
            for p in dr.expand_doc(probe, Path(doc_path) if doc_path else None, allow_remote=allow_remote,
                                   write_cache=write_cache):
                (rep.errors if p.startswith("ERROR") else rep.warnings).append(p)
            expanded = {id(b): e for b, e in zip(live, probe["sections"][0]["blocks"])}
    ch = doc.get("changes")
    if ch is not None:
        if not isinstance(ch, list) or not all(isinstance(x, str) and x.strip() for x in ch):
            rep.err("doc.changes", "list of non-empty inline-md strings: what changed in this revision")
        else:
            for i, x in enumerate(ch):
                lint_text(rep, f"doc.changes[{i}]", x)
    res = doc.get("resolves")
    if res is not None and not (isinstance(res, list) and all(isinstance(x, str) and RESOLVES_ID.fullmatch(x) for x in res)):
        rep.err("doc.resolves", "list of comment ids (as the reply Markdown shows them, e.g. c…): the comments this revision addresses")
    dtype = (doc.get("meta") or {}).get("type")
    if dtype is not None and dtype not in DOC_TYPES:
        rep.err("doc.meta.type", f"'{dtype}' not in {sorted(DOC_TYPES)}")
    review = (doc.get("meta") or {}).get("review")
    if review is not None and doc_type(doc.get("meta") or {}) != "review":
        rep.err("doc.meta.review", "only a review doc has it: set meta.type to 'review', or drop it")
    elif review is not None and review not in REVIEW_OF:
        hint = f"'{review}' is now '{REVIEW_RENAMED[review]}'" if review in REVIEW_RENAMED else f"'{review}' not in {list(REVIEW_OF)}"
        rep.err("doc.meta.review", f"{hint}: local (your own change, no PR), threads (peers' comments on your own PR), "
                                   "post (someone else's PR, or a review of your own PR you were asked for)")
    cf = (doc.get("meta") or {}).get("copiedFrom")
    if cf is not None and not (isinstance(cf, dict) and isinstance(cf.get("by"), str) and LOGIN.fullmatch(cf["by"])
                               and (cf.get("rev") is None or isinstance(cf.get("rev"), str) and len(cf["rev"]) <= 40)
                               and (cf.get("at") is None or isinstance(cf.get("at"), str) and len(cf["at"]) <= 40)
                               and set(cf) <= {"by", "rev", "at"}):
        rep.err("doc.meta.copiedFrom", "{by: the sharer's GitHub login, rev, at}: serve.py import writes it; leave it as it is")
    for i, s in enumerate(doc.get("state") or []):
        if s.get("kind") and s["kind"] not in STATE_KINDS:
            rep.err(f"doc.state[{i}]", f"kind '{s['kind']}' not in {sorted(STATE_KINDS)}")
    sec_ids: set[str] = set()
    titles: set[str] = set()
    checklist_ids: set[str] = set()
    canvas_nodes: dict[str, set[str]] = {}
    refs_to_check: list[tuple[str, str]] = []
    checklist_items: dict[str, set[str]] = {}
    diffs: dict[str, dict[str, tuple[set[int], set[int]]]] = {}
    unexpanded: set[str] = set()               # diff refs with no files to check lines against
    ref_diffs: set[str] = set()                # diff ids that are refs
    comments_to_check: list[tuple[str, str, dict]] = []
    steps_blocks: set[str] = set()
    step_ids: set[str] = set()
    step_files: list[tuple[str, str]] = []     # (where, path) a step names in 'files'
    file_rows: set[str] = set()                # paths listed by files blocks
    file_steps: list[tuple[str, str]] = []     # (where, step id) a files row points to
    boards: list[tuple[str, dict]] = []        # (where, block): checked once the brief is known
    mixed: list[tuple[str, str]] = []          # (where, message): checklists holding decisions and progress items
    top_lists: list[tuple[str, str, str]] = [] # (where, id, kind) of section-level checklists, in page order
    hist = None   # the doc's history file (a fresh one when there's none yet); None without doc_path or when unreadable
    if doc_path is not None:
        try:
            hist = load_history(history_path(Path(doc_path)))
        except (OSError, ValueError):
            hist = None
    explain = explanations_required(doc, doc_path, hist)
    rev_now = str((doc.get("meta") or {}).get("rev") or "")
    known_revs = {str(r.get("rev")) for r in hist["revs"] if isinstance(r, dict)} | {rev_now} if hist is not None else None

    def check_replies(where: str, replies, abouts: list[str] | None = None) -> None:
        """The agent's answers in a conversation: [{rev, md, about?}], md block Markdown; a rev the history lacks warns.
        abouts: on a decision item, the answers a reply may name (`about`, what `patch --reply --on` writes)."""
        if replies is None:
            return
        if not isinstance(replies, list) or not replies:
            rep.err(where, '[{"rev": "<meta.rev>", "md": "<answer>"}, …]: the agent\'s answers, oldest first')
            return
        for i, r in enumerate(replies):
            rw = f"{where}[{i}]"
            if not isinstance(r, dict) or set(r) - {"rev", "md", *(("about",) if abouts else ())}:
                rep.err(rw, '{"rev": "<meta.rev>", "md": "<answer>"' + (', "about": "<option id>"' if abouts else '')
                        + '}: build.py patch <doc> <key> --reply "…"' + (' [--on <option id>]' if abouts else '') + ' writes it')
                continue
            if "about" in r and r["about"] not in abouts:
                rep.err(rw + ".about", f"the answer this reply is about: one of {', '.join(abouts)}")
            rev, md = r.get("rev"), r.get("md")
            if not (isinstance(rev, str) and 0 < len(rev) <= MAX_REPLY_REV):
                rep.err(rw + ".rev", f"the meta.rev it was written in: 1 to {MAX_REPLY_REV} characters")
            elif known_revs is not None and rev not in known_revs:
                rep.warn(rw + ".rev", f"rev '{rev}' is not in the doc's history: the page can't place this reply by revision")
            if not (isinstance(md, str) and md.strip() and len(md) <= MAX_REPLY_MD):
                rep.err(rw + ".md", f"the answer: block Markdown of 1 to {MAX_REPLY_MD} characters")
            else:
                lint_text(rep, rw + ".md", md)

    for cid, replies in (doc.get("threads") or {}).items():
        if not RESOLVES_ID.fullmatch(cid):
            rep.err(f"doc.threads.{cid}", "key: a reader comment's id, as the reply Markdown shows it (e.g. c…)")
        check_replies(f"doc.threads.{cid}", replies if replies is not None else [])

    def check_block(bw: str, b: dict, depth: int) -> None:
        """depth 0 = section block, 1 = inside a checklist item, 2 = inside a nested checklist's item."""
        t = b.get("type")
        if t not in BLOCK_TYPES:
            rep.err(bw, f"type {t!r} not in {sorted(BLOCK_TYPES)}")
            return
        if depth and t not in ITEM_BLOCK_TYPES:
            rep.err(bw, f"type {t!r} can't sit inside a checklist item; use one of {sorted(ITEM_BLOCK_TYPES)}")
            return
        if depth >= 2 and t == "checklist":
            rep.err(bw, "checklists nest one level only: a nested checklist's items can't hold another checklist")
            return
        if t in ("text", "callout"):
            need(rep, bw, b, *BLOCK_REQUIRED[t])
            lint_text(rep, bw, b.get("md"))
            if t == "text" and isinstance(b.get("md"), str) and len(re.findall(r"^\s*\d+[.)]\s", md_prose(b["md"]), re.M)) >= 3:
                rep.warn(bw, "a procedure as a numbered list: make it a checklist, one action per item")
            if t == "callout" and b.get("kind", "note") not in CALLOUT_KINDS:
                rep.err(bw, f"callout kind '{b.get('kind')}' not in {sorted(CALLOUT_KINDS)}")
        elif t == "table":
            if need(rep, bw, b, *BLOCK_REQUIRED[t]):
                for ri, row in enumerate(b["rows"]):
                    if len(row) != len(b["columns"]):
                        rep.err(f"{bw}.rows[{ri}]", f"{len(row)} cells, {len(b['columns'])} columns")
        elif t == "code":
            need(rep, bw, b, *BLOCK_REQUIRED[t])
        elif t == "terms":
            for ti, it in enumerate(b.get("items") or []):
                need(rep, f"{bw}.items[{ti}]", it, "term", "md")
                lint_text(rep, f"{bw}.items[{ti}]", it.get("md"))
        elif t == "cards":
            for ci, it in enumerate(b.get("items") or []):
                need(rep, f"{bw}.items[{ci}]", it, "title", "md")
                lint_text(rep, f"{bw}.items[{ci}]", it.get("md"))
        elif t == "checklist":
            if not need(rep, bw, b, *BLOCK_REQUIRED[t]):
                return
            check_id(rep, bw, b["id"])
            if b["id"] in checklist_ids:
                rep.err(bw, f"duplicate checklist id '{b['id']}'")
            checklist_ids.add(b["id"])
            checklist_items[b["id"]] = {it.get("id") for it in b["items"]}
            item_ids: set[str] = set()
            for ii, it in enumerate(b["items"]):
                iw = f"{bw}.items[{ii}]"
                if not need(rep, iw, it, "id", "text"):
                    continue
                check_id(rep, iw, it["id"])
                if it["id"] in item_ids:
                    rep.err(iw, f"duplicate item id '{it['id']}'")
                item_ids.add(it["id"])
                choices = it.get("choices")
                # a decision item's title names the question or finding, so it need not be imperative
                lint_text(rep, iw + ".text", it.get("text"), imperative=not choices)
                if choices is not None:
                    if not isinstance(choices, list) or not 2 <= len(choices) <= MAX_CHOICES:
                        rep.err(iw + ".choices", f"give 2 to {MAX_CHOICES} options, each {{id, label}}")
                    else:
                        cids: set[str] = set()
                        for ci, c in enumerate(choices):
                            cw = f"{iw}.choices[{ci}]"
                            if not isinstance(c, dict) or not need(rep, cw, c, "id", "label"):
                                continue
                            check_id(rep, cw, c["id"])
                            if c["id"] in cids:
                                rep.err(cw, f"duplicate option id '{c['id']}'")
                            cids.add(c["id"])
                            if len(re.sub(r"`", "", c["label"])) > MAX_CHOICE_LABEL:
                                rep.warn(cw, f"option label over {MAX_CHOICE_LABEL} characters: the row shows it on one line; put the explanation in 'md'")
                            lint_text(rep, cw + ".md", c.get("md"))
                            if explain and not (isinstance(c.get("md"), str) and c["md"].strip()):
                                rep.err(cw + ".md", f"option '{c['id']}' of item '{b['id']}/{it['id']}' has no explanation: give it "
                                        "`md`, 1 to 3 sentences on what picking it means and what it costs")
                        multi = it.get("multi")
                        if multi is not None and not isinstance(multi, bool):
                            rep.err(iw + ".multi", f"{_shown(multi)} is {_json_type(multi)}: true (several answers) or leave it out")
                        for field in ("recommend", "choice"):
                            v = it.get(field)
                            if v is None:
                                continue
                            if isinstance(v, list):
                                if multi is not True:
                                    rep.err(f"{iw}.{field}", "a list of ids needs `multi: true` (several answers); one answer is one id")
                                elif not v or not all(isinstance(x, str) for x in v) or len(set(v)) != len(v):
                                    rep.err(f"{iw}.{field}", "a list of distinct option ids, at least one")
                                else:
                                    for x in v:
                                        if x not in cids:
                                            rep.err(f"{iw}.{field}", f"'{x}' is not one of the option ids {sorted(cids)}")
                            elif not isinstance(v, str):
                                rep.err(f"{iw}.{field}", f"{_shown(v)} is {_json_type(v)}: an option id"
                                        + (", or a list of them" if multi is True else ""))
                            elif v not in cids:
                                rep.err(f"{iw}.{field}", f"'{v}' is not one of the option ids {sorted(cids)}")
                    if it.get("done"):
                        rep.err(iw + ".done", "a decision item is answered by 'choice', not 'done'")
                    if it.get("evidence") is not None:
                        rep.err(iw + ".evidence", "a decision item is answered by 'choice'; evidence belongs on steps and progress items")
                elif it.get("recommend") or it.get("choice") or it.get("multi") is not None:
                    rep.err(iw, "'recommend', 'choice' and 'multi' need 'choices'")
                ids = [c.get("id") for c in choices if isinstance(c, dict) and isinstance(c.get("id"), str)] if isinstance(choices, list) else []
                check_replies(iw + ".replies", it.get("replies"), ids + ["custom"] if ids else None)   # a reply on Other: custom
                title = re.sub(r"`([^`]*)`", r"\1", it.get("text", ""))
                if len(title) > MAX_TITLE:
                    rep.warn(iw + ".text", f"{len(title)} characters: the collapsed row shows one line (about {MAX_TITLE}); "
                             "keep the action there and move the rest to 'sub', 'detail' or 'blocks'")
                if "\n" in (it.get("sub") or "") or len(it.get("sub") or "") > MAX_SUB:
                    rep.warn(iw + ".sub", f"the subtitle shows one line (about {MAX_SUB} characters); move the rest to 'detail'")
                lint_text(rep, iw + ".sub", it.get("sub"))
                lint_text(rep, iw + ".detail", it.get("detail"))
                for field in ("text", "sub"):
                    m = ASK_AGREE.search(it.get(field) or "")
                    if m:
                        rep.warn(f"{iw}.{field}", f"'{m.group(0)}': let the reader choose with 'choices' instead of asking for agreement")
                for r in it.get("refs") or []:
                    refs_to_check.append((iw, r))
                for ki, kb in enumerate(it.get("blocks") or []):
                    check_block(f"{iw}.blocks[{ki}]", kb, depth + 1)
                if not choices:
                    check_evidence(rep, iw + ".evidence", it.get("evidence"), base)
            kind = checklist_kind(b)
            if kind == "mixed":
                its = [it for it in b["items"] if isinstance(it, dict)]
                dec = [str(it.get("id")) for it in its if it.get("choices")]
                act = [str(it.get("id")) for it in its if not it.get("choices")]
                mixed.append((bw, f"checklist '{b['id']}' mixes decisions ({', '.join(dec)}) and progress items "
                                  f"({', '.join(act)}): split it into a decision list and a progress list"))
            elif depth == 0 and kind != "empty":
                top_lists.append((bw, b["id"], kind))
        elif t == "canvas":
            if not need(rep, bw, b, *BLOCK_REQUIRED[t]):
                return
            check_id(rep, bw, b["id"])
            if b["id"] in canvas_nodes:
                rep.err(bw, f"duplicate canvas id '{b['id']}'")
            keys: set[str] = set()
            validate_scope(rep, bw, b, 0, keys, "", False)
            canvas_nodes[b["id"]] = keys
            lint_text(rep, bw + ".caption", b.get("caption"))
        elif t == "diff":
            ref = id(b) in ref_ids
            if not need(rep, bw, b, *BLOCK_REQUIRED[t], *(("base", "head") if ref else ("files",))):
                return
            check_id(rep, bw, b["id"])
            if b["id"] in diffs:
                rep.err(bw, f"duplicate diff id '{b['id']}'")
            src = b
            if ref:
                if not (b.get("repo") or b.get("pr")):
                    rep.err(bw, "a diff ref needs 'repo' (the repo's path from the doc's folder) or 'pr' (owner/repo#N, for gh)")
                paths = b.get("paths")
                if paths is not None and not (isinstance(paths, list) and all(isinstance(p, str) and p for p in paths)):
                    rep.err(bw + ".paths", "a list of paths that limit the diff")
                src = expanded.get(id(b)) or b
                ref_diffs.add(b["id"])
                if not src.get("files"):
                    unexpanded.add(b["id"])
            diffs[b["id"]] = validate_diff(rep, bw, src)
            lint_text(rep, bw + ".note", b.get("note"))
            check_url(rep, bw + ".url", b.get("url"))
            # the PR's branch names (gitdiff.py --pr): the findings header shows head → base
            for k in ("headRef", "baseRef"):
                v = b.get(k)
                if isinstance(v, str) and not (0 < len(v) <= 255 and not any(ch.isspace() or ord(ch) < 32 for ch in v)):
                    rep.err(f"{bw}.{k}", "a branch name: 1-255 characters, no spaces")
            for ci, c in enumerate(src.get("comments") or []):
                comments_to_check.append((f"{bw}.comments[{ci}]", b["id"], c))
        elif t == "steps":
            if not need(rep, bw, b, *BLOCK_REQUIRED[t]):
                return
            check_id(rep, bw, b["id"])
            if b["id"] in steps_blocks:
                rep.err(bw, f"duplicate steps id '{b['id']}'")
            steps_blocks.add(b["id"])
            lint_text(rep, bw + ".title", b.get("title"))
            for ii, it in enumerate(b["items"]):
                iw = f"{bw}.items[{ii}]"
                if not isinstance(it, dict) or not need(rep, iw, it, "id", "title"):
                    continue
                check_id(rep, iw, it["id"])
                if it["id"] in step_ids:
                    rep.err(iw, f"duplicate step id '{it['id']}' (step ids are unique in the doc: files rows point to them)")
                step_ids.add(it["id"])
                if it.get("status", "todo") not in STEP_STATUSES:
                    rep.err(iw + ".status", f"'{it.get('status')}' not in {sorted(STEP_STATUSES)}")
                if it.get("effort") is not None and it["effort"] not in STEP_EFFORTS:
                    rep.err(iw + ".effort", f"'{it['effort']}' not in {sorted(STEP_EFFORTS)}")
                title = re.sub(r"`([^`]*)`", r"\1", it["title"])
                if len(title) > MAX_TITLE:
                    rep.warn(iw + ".title", f"{len(title)} characters: the step row shows one line (about {MAX_TITLE}); move the rest to 'md'")
                lint_text(rep, iw + ".title", it["title"], imperative=True)
                lint_text(rep, iw + ".md", it.get("md"))
                files = it.get("files")
                if files is not None and not (isinstance(files, list) and all(isinstance(f, str) and f for f in files)):
                    rep.err(iw + ".files", "list of file paths")
                else:
                    step_files.extend((iw + ".files", f) for f in files or [])
                refs = it.get("refs")
                if refs is not None and not isinstance(refs, list):
                    rep.err(iw + ".refs", "list of '<canvas>/<node>' refs")
                else:
                    refs_to_check.extend((iw, r) for r in refs or [])
                check_evidence(rep, iw + ".evidence", it.get("evidence"), base)
        elif t == "files":
            if not need(rep, bw, b, *BLOCK_REQUIRED[t]):
                return
            lint_text(rep, bw + ".title", b.get("title"))
            seen: set[str] = set()
            for fi, f in enumerate(b["items"]):
                fw = f"{bw}.items[{fi}]"
                if not isinstance(f, dict):
                    rep.err(fw, "a row is an object {path, action, why}")
                    continue
                if isinstance(f.get("path"), str):
                    file_rows.add(f["path"])   # even an incomplete row is a target for step chips
                if not need(rep, fw, f, "path", "action", "why"):
                    continue
                if f["path"] in seen:
                    rep.warn(fw, f"'{f['path']}' is listed twice in this block")
                seen.add(f["path"])
                act = f["action"]
                if act not in FILE_ACTIONS:
                    rep.err(fw + ".action", f"'{act}' not in {sorted(FILE_ACTIONS)}")
                elif act in ("rename", "move") and not f.get("from"):
                    rep.warn(fw, f"a {act} names the old path in 'from'")
                elif act not in ("rename", "move") and f.get("from"):
                    rep.err(fw + ".from", f"'from' is for rename and move, not {act}")
                lint_text(rep, fw + ".why", f.get("why"))
                if f.get("step"):
                    file_steps.append((fw + ".step", f["step"]))
        elif t == "media":
            need(rep, bw, b, *BLOCK_REQUIRED[t])
            if "src" in b:
                check_media_src(rep, bw + ".src", b["src"], base)
            if b.get("width") is not None and not (isinstance(b["width"], (int, float)) and not isinstance(b["width"], bool) and b["width"] > 0):
                rep.err(bw + ".width", "a positive number: the most pixels wide it shows")
            lint_text(rep, bw + ".alt", b.get("alt"))
            lint_text(rep, bw + ".caption", b.get("caption"))
        elif t == "compare":
            if not need(rep, bw, b, *BLOCK_REQUIRED[t]):
                return
            lint_text(rep, bw + ".title", b.get("title"))
            for side in ("before", "after"):
                sd, sw_ = b[side], f"{bw}.{side}"
                if not isinstance(sd, dict):
                    rep.err(sw_, "an object with 'md', 'code' or 'src'")
                    continue
                if not any(sd.get(k) for k in ("md", "code", "src")):
                    rep.err(sw_, "give one of 'md', 'code' or 'src'")
                if sd.get("src"):
                    check_media_src(rep, sw_ + ".src", sd["src"], base)
                    if not sd.get("alt"):
                        rep.warn(sw_, "an image side needs 'alt'")
                lint_text(rep, sw_ + ".md", sd.get("md"))
                lint_text(rep, sw_ + ".label", sd.get("label"))
        elif t == "chart":
            if need(rep, bw, b, *BLOCK_REQUIRED[t]):
                validate_chart(rep, bw, b)
            for k in ("title", "unit", "sub", "caption"):
                lint_text(rep, f"{bw}.{k}", b.get(k))
        elif t == "board":
            if doc_type(doc.get("meta") or {}) not in BOARD_TYPES:
                rep.err(bw, "a board block is for design, presentation, website and storelisting docs: set meta.type to one of them")
            boards.append((bw, b))
        elif t == "listing":
            if doc_type(doc.get("meta") or {}) != "storelisting":
                rep.err(bw, "a listing block is for storelisting docs: set meta.type to 'storelisting'")

    for si, sec in enumerate(doc.get("sections") or []):
        sw = f"sections[{si}]"
        if not need(rep, sw, sec, "id", "title"):
            continue
        check_id(rep, sw, sec["id"])
        if sec["id"] in sec_ids:
            rep.err(sw, f"duplicate section id '{sec['id']}'")
        sec_ids.add(sec["id"])
        if sec["title"].lower() in titles:
            rep.warn(sw, f"duplicate section title '{sec['title']}'")
        titles.add(sec["title"].lower())
        lint_text(rep, sw + ".lead", sec.get("lead"))
        lint_opening(rep, sw + ".lead", sec.get("lead"))
        blocks = sec.get("blocks") or []
        if not blocks:
            rep.warn(sw, "section has no blocks")
        for bi, b in enumerate(blocks):
            check_block(f"{sw}.blocks[{bi}]", b, 0)
    secs = [s for s in doc.get("sections") or [] if isinstance(s, dict)]
    if len(secs) > 1 and str(secs[-1].get("title", "")).strip().lower() in CLOSING_TITLES:
        rep.warn(f"sections[{len(secs) - 1}]", f"a closing '{secs[-1]['title']}' repeats the page: cut it, the tldr is the summary")

    for bw, b in boards:
        validate_board(rep, bw, b, doc, doc_path)
    for where, r in refs_to_check:
        cid, _, key = r.partition("/")
        if cid not in canvas_nodes:
            rep.err(where, f"ref '{r}': no canvas '{cid}'")
        elif key not in canvas_nodes[cid] and not any(k.split("/")[-1] == key for k in canvas_nodes[cid]):
            rep.err(where, f"ref '{r}': no node '{key}' in canvas '{cid}' (use 'canvas/parent/child' for inner nodes)")
    for where, path in step_files:
        if file_rows and path not in file_rows:
            rep.warn(where, f"'{path}' is in no files block: its chip has no row to jump to")
    for where, sid in file_steps:
        if sid not in step_ids:
            rep.warn(where, f"step '{sid}' is in no steps block")
    for where, did, c in comments_to_check:
        files = diffs[did]
        if c.get("item"):
            cid, _, iid = c["item"].partition("/")
            if iid not in checklist_items.get(cid, set()):
                rep.err(where, f"item '{c['item']}' is not a checklist item ('checklist-id/item-id')")
        elif not (c.get("md") or c.get("title")):
            rep.err(where, "comment needs 'item', or 'title'/'md'")
        lint_text(rep, where + ".md", c.get("md"))
        bad = [k for k in ("line", "end") if k in c and not (is_count(c[k]) and c[k] > 0)]
        for k in bad:
            rep.err(f"{where}.{k}", f"{c[k]!r}: a line number, an integer 1 or more")
        if bad or did in unexpanded:
            continue
        if not c.get("file"):
            if c.get("line"):
                rep.err(where, "a comment with 'line' needs 'file'")
            continue
        if c["file"] not in files:
            rep.err(where, f"file '{c['file']}' is not in diff '{did}'")
            continue
        if c.get("line"):
            side = c.get("side", "new")
            shown = files[c["file"]][0 if side == "old" else 1]
            end = c.get("end", c["line"])
            if end not in shown:
                fix = ("check its 'at': the file at head has no such line" if did in ref_diffs
                       else "add an excerpt hunk (gitdiff.py does)")
                rep.err(where, f"line {end} ({side} side) of '{c['file']}' is not shown in the diff: {fix}")
    for did, path, line in re.findall(r"#code:([\w-]+)(?:/([^\s)\"]+?))?(?::(\d+))?(?=[)\"\s])", json.dumps(doc)):
        if did not in diffs:
            rep.err("links", f"#code:{did} points to no diff block")
        elif path and did not in unexpanded and path not in diffs[did]:
            rep.err("links", f"#code:{did}/{path} points to no file in that diff")
    md_links = re.findall(r"#node:([\w-]+)/([\w/-]+)", json.dumps(doc))
    for cid, key in md_links:
        if cid not in canvas_nodes or (key not in canvas_nodes[cid] and not any(k.split('/')[-1] == key for k in canvas_nodes[cid])):
            rep.err("links", f"#node:{cid}/{key} points to no node")
    item_anchors = {f"item-{cid}-{iid}" for cid, iids in checklist_items.items() for iid in iids}
    for anchor in re.findall(r"\]\(#(item-[\w-]+)\)", json.dumps(doc)):
        if anchor not in item_anchors:
            rep.err("links", f"#{anchor} points to no checklist item (#item-<checklist>-<item>)")

    def texts(node, where: str) -> None:
        # skeletons (build.py new) and ghthreads.py stubs carry <<...>> where the author's text goes;
        # code (diff files, code blocks) is quoted source and may legitimately contain << >> or [x](y)
        if isinstance(node, dict):
            for k, v in node.items():
                if k not in ("files", "code"):
                    texts(v, f"{where}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                texts(v, f"{where}[{i}]")
        elif isinstance(node, str):
            for m in find_placeholders(node):
                rep.err(where, f"unfilled placeholder {m}: replace it with what it names")
            for _, url in MD_LINK.findall(CODE_SPAN.sub(" ", md_prose(node))):
                check_url(rep, where, url)
    for k, v in doc.items():
        texts(v, k if k == "sections" else f"doc.{k}")
    for i, link in enumerate(doc.get("links") or []):
        if isinstance(link, dict):
            check_url(rep, f"doc.links[{i}].href", link.get("href"))

    if doc_type(doc.get("meta") or {}) == "storelisting":
        try:
            listing.validate_listing(rep, doc, doc_path)
        except (listing.RulesError, OSError, ValueError) as e:
            rep.err("listing", f"cannot read the store rules: {e}")
    gaps = check_contract(doc)
    level = contract_level(doc, doc_path) if gaps or mixed else "warn"
    if gaps:
        where = f"contract ({doc_type(doc.get('meta') or {})})"
        if level == "error":
            for m in gaps:
                rep.err(where, m)
        else:
            for m in gaps:
                rep.warn(where, m + " (an error as soon as the doc changes)")
    for where, m in mixed:
        if level == "error":
            rep.err(where, m)
        else:
            rep.warn(where, m + " (an error as soon as the doc changes)")
    first_progress = None
    for where, cid, kind in top_lists:
        if kind == "progress":
            first_progress = first_progress or cid
        elif first_progress:
            rep.warn(where, f"decision list '{cid}' comes after progress list '{first_progress}': "
                            "put what needs the reader's answer first")


def history_path(doc_path: Path) -> Path:
    name = doc_path.name[:-5] if doc_path.name.endswith(".json") else doc_path.name
    return doc_path.with_name(name + ".history.json")


# A website's live pages, recorded per revision (serve.py writes them: POST /__bluedoc/snapshot, `serve.py snapshot`):
# <name>.snapshots/rev-<rev>/<page id>@<width>.html beside the doc, each a whole document whose head carries
# <meta name="bluedoc-snapshot" content="external=<images still on the dev server>; at=<UTC time>">.
SNAP_REV = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
SNAP_FILE = re.compile(r"^([a-z0-9][a-z0-9-]*)@(\d{3,4})\.html$")
SNAP_META = re.compile(r'<meta name="bluedoc-snapshot" content="external=(\d+)[^"]*">')


def snapshots_dir(doc_path: Path) -> Path:
    """site.bluedoc.json -> site.bluedoc.snapshots/ beside it."""
    name = doc_path.name[:-5] if doc_path.name.endswith(".json") else doc_path.name
    return doc_path.with_name(name + ".snapshots")


def snapshot_path(doc_path: Path, rev: str, page: str, width: int) -> Path | None:
    """Where page's snapshot at width for revision rev goes; None for a rev, page id or width it can't be."""
    if not (isinstance(rev, str) and SNAP_REV.match(rev) and isinstance(page, str) and ID_RE.match(page)
            and isinstance(width, int) and not isinstance(width, bool) and 240 <= width <= 3840):
        return None
    return snapshots_dir(Path(doc_path)) / f"rev-{rev}" / f"{page}@{width}.html"


def snapshot_index(doc_path: Path) -> dict[str, dict[str, dict[str, int]]]:
    """{rev: {page id: {width: images it left on the dev server}}} of the snapshots beside the doc; {} without any."""
    out: dict[str, dict[str, dict[str, int]]] = {}
    base = snapshots_dir(Path(doc_path))
    try:
        revs = sorted(p for p in base.iterdir() if p.is_dir() and not p.is_symlink() and p.name.startswith("rev-"))
    except OSError:
        return out
    for d in revs:
        rev = d.name[4:]
        if not SNAP_REV.match(rev):
            continue
        for f in sorted(d.iterdir()):
            m = SNAP_FILE.match(f.name)
            if not m or not f.is_file() or f.is_symlink() or not 240 <= int(m[2]) <= 3840:
                continue
            try:
                with f.open("rb") as fh:
                    head = fh.read(4096).decode("utf-8", "replace")
            except OSError:
                continue
            ext = SNAP_META.search(head)
            out.setdefault(rev, {}).setdefault(m[1], {})[str(int(m[2]))] = int(ext[1]) if ext else 0
    return out


def live_pages(doc: dict) -> list[str]:
    """The ids of a website doc's live pages (`url`); [] on any other doc."""
    if doc_type((doc or {}).get("meta") or {}) != "website":
        return []
    return [a["id"] for a in _artboards(doc) if is_live(a)]


def _canon(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def _hash(x) -> str:
    return hashlib.sha1(json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def load_history(path: Path) -> dict:
    if not path.exists():
        return {"bluedoc_history": HISTORY_VERSION, "revs": [], "blocks": {}}
    h = json.loads(path.read_text(encoding="utf-8"))
    if h.get("bluedoc_history") != HISTORY_VERSION or not isinstance(h.get("revs"), list):
        raise ValueError(f"{path} is not a bluedoc history file")
    h.setdefault("blocks", {})
    return h


def snapshot(doc: dict, pool: dict) -> dict:
    """One revision: the document without section blocks, plus block hashes into the shared pool."""
    head = {k: v for k, v in doc.items() if k != "sections"}
    sections = []
    for s in doc.get("sections") or []:
        refs = []
        for b in s.get("blocks") or []:
            k = _hash(b)
            pool[k] = b
            refs.append(k)
        sections.append({**{k: v for k, v in s.items() if k != "blocks"}, "blocks": refs})
    return {"head": head, "sections": sections}


def restore(h: dict, entry: dict) -> dict:
    return {**entry["head"], "sections": [{**s, "blocks": [h["blocks"][r] for r in s["blocks"]]} for s in entry["sections"]]}


def record(h: dict, doc: dict, doc_path: Path | None = None, *, keep_screens: bool = False,
           texts: dict[str, str | None] | None = None) -> str:
    """Put doc into the history under its meta.rev. Returns what happened, for the build log. With doc_path, a
    design doc's screen files and icon layers join the revision: their text goes into the history's html pool, by
    _hash, and the entry maps artboard ids (a layer: "<id>/<file>") to those hashes (screens) and lists the board's
    links (links_of; no key when there are none), and maps artboard ids to the hash of the local files their screens
    load (screen_deps: kit; no key when none do), so a change to a shared script, stylesheet or image changes the
    revision too. texts ({artboard id: text}) stands in for the files.
    keep_screens keeps the screens, links and kit the history already holds for this rev: cmd_patch records the version a
    patch replaces, whose files the reader's change may already have rewritten."""
    meta = doc.get("meta") or {}
    rev = str(meta.get("rev") or "")
    snap = snapshot(doc, h["blocks"])
    entry = {"rev": rev, "date": meta.get("date") or "", "built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **snap}
    revs = h["revs"]
    last = revs[-1] if revs and revs[-1]["rev"] == rev else None
    if keep_screens and last and "screens" in last:
        entry["screens"] = last["screens"]
        if last.get("links"):
            entry["links"] = last["links"]
        if last.get("kit"):
            entry["kit"] = last["kit"]
    else:
        if texts is None:
            texts = read_screens(doc, doc_path) if doc_path is not None else {}
        if texts:
            pool = h.setdefault("html", {})
            entry["screens"] = {}
            for aid, text in texts.items():
                entry["screens"][aid] = None if text is None else _hash(text)
                if text is not None:
                    pool[entry["screens"][aid]] = text
            links = links_of(board_of(doc), texts)
            if links:
                entry["links"] = links
        if doc_path is not None and listing.listing_of(doc):   # a storelisting's captures: their PNG's hash, no text
            caps = listing.file_hashes(doc, doc_path)
            if caps:
                entry["screens"] = {**entry.get("screens", {}), **caps}
        kit = screen_deps(doc, doc_path, texts) if doc_path is not None else {}
        if kit:
            entry["kit"] = kit
    if last:
        same = json.dumps(restore(h, last), sort_keys=True) == json.dumps(doc, sort_keys=True)
        moved = sorted(a for a in set(last.get("screens") or {}) | set(entry.get("screens") or {})
                       if (last.get("screens") or {}).get(a) != (entry.get("screens") or {}).get(a))
        # a revision recorded before kit hashes were has no `kit`: it gets this build's, as unchanged
        was_kit, kit = last.get("kit"), entry.get("kit") or {}
        kit_moved = [] if was_kit is None else sorted(a for a in set(was_kit) | set(kit) if was_kit.get(a) != kit.get(a))
        if same and not moved and not kit_moved:
            msg = f"rev {rev} unchanged"
            if last.get("links") != entry.get("links"):   # recorded before links were: add them, keep the rest
                last.pop("links", None)
                last.update({"links": entry["links"]} if "links" in entry else {})
            if was_kit is None and kit:
                last["kit"] = kit
        else:
            revs[-1] = entry
            parts = ([f"screens {', '.join(moved)}"] if moved else []) + ([f"files loaded by {', '.join(kit_moved)}"] if kit_moved else [])
            what = "; ".join(parts) if same else "text"
            msg = f"rev {rev} updated in place ({what}; bump meta.rev to keep the previous version as its own revision)"
    elif any(r["rev"] == rev for r in revs):
        return f"ERROR history: meta.rev {rev} is an earlier revision of this doc; bump it past {revs[-1]['rev']}"
    else:
        revs.append(entry)
        msg = f"recorded rev {rev}"
    # drop pool blocks and screen HTML no revision uses any more
    used = {r for e in revs for s in e["sections"] for r in s["blocks"]}
    h["blocks"] = {k: v for k, v in h["blocks"].items() if k in used}
    if "html" in h:
        used = {k for e in revs for k in (e.get("screens") or {}).values() if k}
        h["html"] = {k: v for k, v in h["html"].items() if k in used}
    out = f"history: {msg}; {len(revs)} revision(s)"
    if len(revs) > 1:
        prev = revs[-2]["head"].get("changes")
        if not doc.get("changes"):
            out += f"\nWARN  doc.changes: say what changed since rev {revs[-2]['rev']} (shown in the revision list and the diff)"
        elif prev == doc.get("changes"):
            out += f"\nWARN  doc.changes: same as rev {revs[-2]['rev']}; describe this revision"
        if doc.get("resolves") and revs[-2]["head"].get("resolves") == doc.get("resolves"):
            out += f"\nWARN  doc.resolves: same as rev {revs[-2]['rev']}; list only the comments this revision addresses"
    return out


def embed_history(h: dict | None, doc: dict, links: list[dict] | None = None) -> dict | None:
    """The history as the page needs it: blocks the current doc also has become '@section/block'
    references into the page's own document, so the page carries each block once. Each revision carries its
    `links`; links, when given, are the current revision's (read from the files now). A doc with one revision
    gets None, or with links only its current entry, {rev, links}, so the page reads every revision's links alike."""
    cur_rev = str((doc.get("meta") or {}).get("rev") or "")
    if not h or len(h["revs"]) < 2:
        if links is None and h and h["revs"] and h["revs"][-1]["rev"] == cur_rev:
            links = h["revs"][-1].get("links")
        return {"revs": [{"rev": cur_rev, "links": links}], "blocks": {}} if links else None
    here = {}
    for i, s in enumerate(doc.get("sections") or []):
        for j, b in enumerate(s.get("blocks") or []):
            here.setdefault(_hash(b), f"@{i}/{j}")
    revs, blocks = [], {}
    for idx, e in enumerate(h["revs"]):
        out = {"rev": e["rev"], "date": e.get("date", ""), "built": e.get("built", "")}
        if "screens" in e:   # a design's {artboard id: screen hash}; the HTML stays in the history file (?rev=)
            out["screens"] = e["screens"]
        if "kit" in e:   # {artboard id: hash of the local files its screen loads} (screen_deps)
            out["kit"] = e["kit"]
        if e.get("links"):
            out["links"] = e["links"]
        if not (idx == len(h["revs"]) - 1 and e["rev"] == cur_rev):   # the current rev is the page's own doc
            secs = []
            for s in e["sections"]:
                refs = []
                for r in s["blocks"]:
                    if r in here:
                        refs.append(here[r])
                    else:
                        blocks[r] = h["blocks"][r]
                        refs.append(r)
                secs.append({**s, "blocks": refs})
            out.update(head=e["head"], sections=secs)
        elif links is not None:
            out["links"] = links
        revs.append(out)
    if links is not None and not any("head" not in r for r in revs):   # no entry for this rev: links only
        revs.append({"rev": cur_rev, "links": links})
    return {"revs": revs, "blocks": blocks}


def _script_json(x) -> str:
    """x as JSON the page's <script type="application/json"> blocks hold: every '<' becomes \\u003c, which
    JSON.parse reads back, so no '</script' or '<!--' in a doc's text reaches the HTML parser."""
    return _canon(x).replace("<", "\\u003c")


def inline_media(x, base: Path, missing: list[str], cache: dict[str, str] | None = None):
    """A copy of x (doc, or embedded history) with every relative media src (media blocks, compare sides, evidence)
    replaced by a data: URI read from base, the doc's folder. Srcs whose file is gone go into missing."""
    cache = {} if cache is None else cache

    def uri(src):
        if not isinstance(src, str) or src.startswith("data:") or re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:|/", src):
            return src
        path = src.split("?", 1)[0].split("#", 1)[0]
        if path not in cache:
            f, mime = base / path, MEDIA_TYPES.get(Path(path).suffix.lower())
            if not mime or not f.is_file():
                missing.append(src)
                cache[path] = src
            else:
                cache[path] = f"data:{mime};base64," + base64.b64encode(f.read_bytes()).decode("ascii")
        return cache[path]

    if isinstance(x, list):
        return [inline_media(v, base, missing, cache) for v in x]
    if not isinstance(x, dict):
        return x
    out = {k: inline_media(v, base, missing, cache) for k, v in x.items()}
    if out.get("type") == "media" and "src" in out:
        out["src"] = uri(out["src"])
    elif out.get("type") == "compare":
        for side in ("before", "after"):
            if isinstance(out.get(side), dict) and out[side].get("src"):
                out[side] = {**out[side], "src": uri(out[side]["src"])}
    if isinstance(out.get("evidence"), list):
        out["evidence"] = [{**e, "src": uri(e["src"])} if isinstance(e, dict) and e.get("src") else e for e in out["evidence"]]
    return out


def expand_diff_refs(doc: dict, hist: dict | None, doc_path: Path, problems: list[str]) -> tuple[dict, dict | None]:
    """Copies of the page's doc and embedded history (embed_history's shape) with every diff ref filled
    from the cache, git or gh by diffref.py; the doc file keeps only the reference."""
    pool = (hist or {}).get("blocks") or {}
    old = [k for k, b in pool.items() if isinstance(b, dict) and b.get("type") == "diff" and "files" not in b]
    if not old and not _ref_candidates(doc):
        return doc, hist
    try:
        dr = _diffref()
    except ImportError:
        problems.append("ERROR diff refs: scripts/diffref.py is missing, so they show no files")
        return doc, hist
    doc, probs = dr.expanded_copy(doc, doc_path)
    problems += probs
    old = [k for k in old if dr.is_ref(pool[k])]
    if old:
        blocks = {**pool, **{k: copy.deepcopy(pool[k]) for k in old}}
        problems += dr.expand_doc({"sections": [{"id": "history", "blocks": [blocks[k] for k in old]}]}, doc_path)
        hist = {**hist, "blocks": blocks}
    return doc, hist


def prune_diff_cache(doc: dict, history: dict | None, doc_path: Path) -> list[str]:
    """Drop the <name>.diffcache.json entries and source lines that no diff ref in doc or its history
    (load_history's shape) reads; refs validate has expanded come from the cache, not git."""
    if not _ref_candidates(doc) and not (history or {}).get("blocks"):
        return []
    try:
        dr = _diffref()
    except ImportError:
        return []
    if not dr.cache_path(doc_path).exists():
        return []
    probe = copy.deepcopy({"doc": doc, "history": list(((history or {}).get("blocks") or {}).values())})
    return [p for p in dr.expand_doc(probe, doc_path, allow_remote=False, prune=True) if p.startswith("WARN  diffcache")]


# the screen route's CSP for a srcdoc frame in an -o file, as a <meta>: everything is inline there, so no 'self';
# frame-ancestors and sandbox can't sit in a <meta> (the frame's sandbox attribute carries the sandbox)
STANDALONE_SCREEN_CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; "
                         "media-src data: blob:; font-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'")
MAX_STANDALONE_BYTES = 10 * 1024 * 1024


def with_screen_csp(page: str) -> str:
    """A whole screen document with STANDALONE_SCREEN_CSP as a <meta> first in its <head>."""
    meta = f'<meta http-equiv="Content-Security-Policy" content="{STANDALONE_SCREEN_CSP}">'
    return re.sub(r"(?i)<head[^>]*>", lambda m: m.group(0) + meta, page, count=1)


def _serve():
    """serve.py, which wraps screens (wrap_screen) and builds deck files (deck_html)."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import serve
    return serve


def standalone_screens(doc: dict, doc_path: Path, rev: str | None = None) -> dict[str, str] | None:
    """{artboard id: its screen as a whole document with the kit inlined} for an -o file; None for a doc without
    a board. serve.py's wrap_screen fills the shell (an icons artboard: with serve.icon_fragment, the sheet with its
    layers inline); unreadable screens are left out (validate reported them). rev: an earlier revision's screens, as
    its history entry recorded them (doc is that revision's), instead of the files now."""
    if rev is None:
        texts = read_screens(doc, doc_path)
    else:
        texts = {aid: screen_source(doc_path, aid, rev) for aid in screen_paths(doc, doc_path)}
    if not texts:
        return None
    serve = _serve()
    out = {}
    for a in _artboards(doc):
        aid = a["id"]
        text = serve.icon_fragment(doc, Path(doc_path), aid, rev) if is_icons(a) else texts.get(aid)
        if text is not None and aid not in out:
            out[aid] = with_screen_csp(serve.wrap_screen(doc, Path(doc_path), aid, text, inline=True))
    return out


def standalone_fill(doc: dict, doc_path: Path, history: dict | None, *, rev: str | None = None,
                    pins: dict | None = None, problems: list[str] | None = None) -> dict[str, str]:
    """What the -o file fills its template with (page_fill): media and diffs inline and, for a board, each screen
    inline (standalone_screens), reader state left to localStorage. history (sync_history's, or serve.py's in memory)
    gives it its revisions. rev, an earlier revision in history: the fill as -o wrote it at that revision (its doc, the
    revisions up to it, its recorded screens and links); the current one, or None: the doc as it is. standalone fills
    the page with it; share.py puts it in a gist's bluedoc-page.json. ValueError: rev isn't in history."""
    if rev is not None and rev != str((doc.get("meta") or {}).get("rev") or ""):
        revs = (history or {}).get("revs") or []
        at = next((i for i, e in enumerate(revs) if isinstance(e, dict) and e.get("rev") == rev), None)
        if at is None:
            raise ValueError(f"no revision {rev} in the doc's history")
        doc, history = restore(history, revs[at]), {**history, "revs": revs[:at + 1]}
    else:
        rev = None
    return page_fill(doc, history, Path(doc_path).resolve().parent, doc_path, problems=problems,
                     screens=standalone_screens(doc, doc_path, rev), pins=pins, rev=rev)


def standalone(doc: dict, doc_path: Path, history: dict | None, template: str, *, rev: str | None = None,
               pins: dict | None = None, problems: list[str] | None = None) -> str:
    """The -o file: the page filled with standalone_fill. serve.py's GET /__bluedoc/export sends it. ValueError: rev
    isn't in history."""
    check_template(template)
    return fill_page(template, standalone_fill(doc, doc_path, history, rev=rev, pins=pins, problems=problems))


BOARD_GEO = HERE.parent / "assets" / "board-geo.js"   # the board's router and layouts, inlined into design pages
BOARD_GEO_SLOT = "/*__BOARD_GEO__*/"
# the reader's answers a shared page shows (share.answers_slot): a gist's bluedoc-page.json fills it, and serve.py on a
# copy of a shared doc (its sharer's, from copies.json); other served pages
# and -o files carry null
ANSWERS_SLOT = "__BLUEDOC_ANSWERS__"


def check_template(template: str) -> None:
    if "__BLUEDOC_DOC__" not in template:
        raise SystemExit("template is missing the __BLUEDOC_DOC__ placeholder")


def board_geo_text() -> str:
    """assets/board-geo.js as the page carries it at BOARD_GEO_SLOT: every '</script' escaped."""
    geo = _read_text(BOARD_GEO)
    if geo is None:
        raise SystemExit(f"cannot read {BOARD_GEO}: pages with a board or a canvas need it")
    return re.sub(r"(?i)</(script)", r"<\\/\1", geo)


def page_fill(doc: dict, history: dict | None = None, media_base: Path | None = None,
              diff_path: Path | None = None, problems: list[str] | None = None, state: dict | None = None,
              screens: dict[str, str] | None = None, live: dict[str, int] | None = None,
              snaps: dict[str, dict[str, dict[str, int]]] | None = None, pins: dict | None = None,
              rev: str | None = None, answers: dict | None = None) -> dict[str, str]:
    """{template placeholder: its text} for the page (build's arguments, without the template): the __BLUEDOC_*__
    values and, at BOARD_GEO_SLOT, assets/board-geo.js (board_geo_text) for a page with a board or a canvas (in any
    revision it carries), else ''. fill_page puts them in a template."""
    title = (shown_title(doc, (state or {}).get("state")) or "bluedoc").replace("&", "&amp;").replace("<", "&lt;")
    board = board_of(doc)
    links = board_links(doc, Path(diff_path)) if board is not None and diff_path is not None and rev is None else None
    hist = embed_history(history, doc, links)   # before expanding and inlining: it matches blocks by their JSON
    geo = board_geo_text() if board is not None or has_canvas(doc, hist) else ""
    if diff_path is not None:
        found: list[str] = []
        doc, hist = expand_diff_refs(doc, hist, Path(diff_path), found)
        if problems is None:
            for p in found:
                print(p, file=sys.stderr)
        else:
            problems += found
    if media_base is not None:
        missing: list[str] = []
        cache: dict[str, str] = {}
        doc = inline_media(doc, media_base, missing, cache)
        hist = inline_media(hist, media_base, missing, cache)
        for src in sorted(set(missing)):
            print(f"WARN  media '{src}': file not found, left as a relative path (it won't show from file://)", file=sys.stderr)
    # a storelisting's page: the store rules, each shot's caption keys, its captures and the icon (listing.page_data);
    # an -o file carries its PNGs inline
    lst = None
    if doc_type(doc.get("meta") or {}) == "storelisting":
        lst = listing.page_data(doc, Path(diff_path) if diff_path is not None else None, inline=media_base is not None)
    return {"__BLUEDOC_TITLE__": title, "__BLUEDOC_HISTORY__": _script_json(hist) if hist else "null",
            "__BLUEDOC_STATE__": _script_json(state) if state is not None else "null", "__BLUEDOC_DOC__": _script_json(doc),
            "__BLUEDOC_SCREENS__": _script_json(screens) if screens is not None else "null",
            "__BLUEDOC_LIVE__": _script_json(live) if live is not None else "null",
            "__BLUEDOC_SNAPS__": _script_json(snaps) if snaps is not None else "null",
            "__BLUEDOC_LISTING__": _script_json(lst) if lst is not None else "null",
            "__BLUEDOC_PINS__": _script_json(pins) if pins is not None else "null",
            ANSWERS_SLOT: _script_json(answers) if answers else "null", BOARD_GEO_SLOT: geo}


def fill_page(template: str, fill: dict[str, str]) -> str:
    """template with each of fill's placeholders replaced by its text, in one pass, so a placeholder's name inside a
    filled value (a doc's text, a reader's note) stays text."""
    return re.sub("|".join(map(re.escape, fill)), lambda m: fill[m.group(0)], template)


def build(doc: dict, template: str, history: dict | None = None, media_base: Path | None = None,
          diff_path: Path | None = None, problems: list[str] | None = None, state: dict | None = None,
          screens: dict[str, str] | None = None, live: dict[str, int] | None = None,
          snaps: dict[str, dict[str, dict[str, int]]] | None = None, pins: dict | None = None, rev: str | None = None,
          answers: dict | None = None) -> str:
    """The page: template filled with page_fill. media_base (the doc's folder) makes it standalone: media files become
    data: URIs. diff_path (the doc's JSON file) fills its diff refs, in the doc and in earlier revisions, and gives the
    current revision its links from the screen files; their problems go into problems, or to stderr when it is None.
    state is the reader state serve.py seeds the page with ({version, state}); None (an -o file) leaves the page on
    localStorage. screens ({artboard id: a whole screen document}, from standalone_screens) makes a design page draw
    its frames from srcdoc; None (serve.py) loads them from the screen route. live ({dev server origin: proxy port},
    serve.py's) is where a website page frames its live pages; None shows them as a placeholder. snaps (serve.py's
    snapshot_index) lists the live pages' snapshots, which earlier revisions show; None: none. A page with a board
    or a canvas (in any revision it carries) gets assets/board-geo.js, the connector router, at the template's
    BOARD_GEO_SLOT; other pages get nothing there. pins (codepin.evaluate: serve.py's, or -o with --check-code) is how
    each pinned evidence entry compares with its repo now; None (an -o file, the goldens) shows the pins without it.
    rev (standalone's earlier revision, which doc and history end at): the board's links are the ones its history
    entry recorded, not the screen files' now. answers: a copy's sharer's answers (importer.py; serve.py fills them
    from copies.json), at ANSWERS_SLOT; None leaves it null."""
    check_template(template)
    return fill_page(template, page_fill(doc, history, media_base, diff_path, problems, state, screens, live, snaps, pins, rev, answers))


def history_now(doc_path: Path, doc: dict) -> dict | None:
    """The doc's history with doc recorded under its meta.rev in memory, as the page shows it (the file isn't
    written); None for a doc without meta.rev. serve.py's export and share.py's gist use it. HistoryError: the file is
    unreadable, or meta.rev names an earlier revision."""
    if not (doc.get("meta") or {}).get("rev"):
        return None
    hpath = history_path(doc_path)
    try:
        history = load_history(hpath)
    except (OSError, ValueError) as e:
        raise HistoryError(f"cannot read {hpath.name}: {e}") from e
    log = record(history, doc, doc_path)
    if log.startswith("ERROR"):
        raise HistoryError(log)
    return history


class HistoryError(Exception):
    pass


def sync_history(doc_path: Path, doc: dict, *, keep_screens: bool = False,
                 texts: dict[str, str | None] | None = None) -> tuple[dict | None, str]:
    """Record doc in its history file under meta.rev (keep_screens, texts: see record); returns (history or
    None, log line). A new history file records the bluedoc version that created it (`created`), which marks the
    doc as held to the rules of that version on (explanations_required). Raises HistoryError when meta.rev names an
    earlier revision or the file is unreadable."""
    if not (doc.get("meta") or {}).get("rev"):
        return None, "history: off (set meta.rev to keep revisions)"
    hpath = history_path(doc_path)
    try:
        history = load_history(hpath)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        raise HistoryError(f"cannot read {hpath}: {e}") from e
    if not hpath.exists():
        history = {"bluedoc_history": history.pop("bluedoc_history"), "created": skill_version() or "unknown", **history}
    before = _canon(history)
    log = record(history, doc, doc_path, keep_screens=keep_screens, texts=texts)
    if log.startswith("ERROR"):
        raise HistoryError(log)
    if _canon(history) != before:
        tmp = hpath.with_name(hpath.name + ".tmp")
        tmp.write_text(json.dumps(history, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        tmp.replace(hpath)
    return history, log


# a doc file's suffixes, the one list: serve.py lists and renders these, diffref.py and migrate.py import it
DOC_SUFFIXES = (".bluedoc.json", ".blueprint.json")


def doc_stem(path: Path) -> str:
    """The doc's name without its suffix: acme-orders.bluedoc.json -> acme-orders."""
    name = path.name
    return next((name[:-len(s)] for s in DOC_SUFFIXES if name.endswith(s)), path.stem)


def dump_doc(doc) -> str:
    """The one layout bluedoc writes a doc in: minified JSON on one line, with a final newline."""
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n"


def write_doc(path: Path, doc: dict) -> None:
    """Write doc atomically, minified (dump_doc)."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(dump_doc(doc), encoding="utf-8")
    tmp.replace(path)


def migrate_layout(path: Path) -> bool:
    """Rewrite a doc in an older layout (pretty-printed) minified, content unchanged and no rev bump; True when it
    did. The history hashes canonical content, so this records no revision. Unreadable files are left alone."""
    try:
        raw = path.read_text(encoding="utf-8")
        doc = json.loads(raw)
    except (OSError, ValueError):
        return False
    if raw == dump_doc(doc):
        return False
    write_doc(path, doc)
    return True


def cmd_migrate(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="build.py migrate", description="Rewrite docs in the minified layout bluedoc "
                                 "writes (content unchanged, no rev bump, no new revision).")
    ap.add_argument("paths", type=Path, nargs="+", metavar="DOC|FOLDER", help="a doc, or a folder searched for docs")
    ap.add_argument("--dry-run", action="store_true", help="list the docs it would rewrite; write nothing")
    a = ap.parse_args(argv)
    docs: list[Path] = []
    for p in a.paths:
        docs += sorted(f for s in DOC_SUFFIXES for f in p.rglob("*" + s)) if p.is_dir() else [p]
    n = 0
    for f in docs:
        try:
            raw = f.read_text(encoding="utf-8")
            doc = json.loads(raw)
        except (OSError, ValueError) as e:
            print(f"skip {f}: {e}", file=sys.stderr)
            continue
        if raw == dump_doc(doc):
            continue
        n += 1
        if not a.dry_run:
            write_doc(f, doc)
        print(f"{'would rewrite' if a.dry_run else 'rewrote'} {f}")
    print(f"{n} doc{'' if n == 1 else 's'} {'to rewrite' if a.dry_run else 'rewritten'}; {len(docs) - n} already minified")
    return 0


def _label(x) -> str:
    """A short one-line label for an outline row: its title, label, text… (a table row: its cells), ~60 chars."""
    if isinstance(x, list):
        s = " | ".join(str(c if not isinstance(c, (dict, list)) else _label(c)) for c in x)
    elif isinstance(x, dict):
        s = next((str(x[k]) for k in ("title", "label", "text", "name", "q", "md", "path", "at", "alt", "caption", "src")
                  if isinstance(x.get(k), (str, int, float)) and str(x[k]).strip()), "")
    else:
        s = str(x)
    s = " ".join(s.split())
    return s if len(s) <= 60 else s[:59] + "…"


def outline(doc: dict) -> list[str]:
    """One line per addressable object: its patch key, its type and its label (`build.py get` with no key)."""
    out = [f"doc  doc  {_label(doc)}", f"meta  meta  rev {(doc.get('meta') or {}).get('rev', '-')}"]

    def nodes(cv: str, ns, trail: str, indent: str) -> None:
        for n in ns or []:
            if isinstance(n, dict) and n.get("id"):
                out.append(f"{indent}node:{cv}/{trail}{n['id']}  node  {_label(n)}")
                nodes(cv, (n.get("children") or {}).get("nodes"), f"{trail}{n['id']}/", indent + "  ")

    def blocks(bs, prefix: str, indent: str) -> None:
        for i, b in enumerate(bs or []):
            if not isinstance(b, dict):
                continue
            bp, ty = f"{prefix}/{i}", b.get("type", "?")
            out.append(f"{indent}block:{bp}  {ty}" + (f"#{b['id']}" if b.get("id") else "") + f"  {_label(b)}")
            sub = indent + "  "
            items = b.get("items") if isinstance(b.get("items"), list) else []
            if ty == "checklist" and b.get("id"):
                for it in items:
                    if isinstance(it, dict) and it.get("id"):
                        out.append(f"{sub}item:{b['id']}/{it['id']}  item  {_label(it)}")
                        blocks(it.get("blocks"), f"{b['id']}/{it['id']}", sub + "  ")
            elif ty == "steps":
                out.extend(f"{sub}step:{bp}/{it['id']}  step  {_label(it)}" for it in items if isinstance(it, dict) and it.get("id"))
            elif ty == "files":
                out.extend(f"{sub}file:{bp}/{it['path']}  file  {it.get('action', '')} {_label(it.get('why') or '')}".rstrip()
                           for it in items
                           if isinstance(it, dict) and it.get("path"))
            elif ty == "cards":
                out.extend(f"{sub}card:{bp}/{j}  card  {_label(it)}" for j, it in enumerate(items))
            elif ty == "table":
                out.extend(f"{sub}row:{bp}/{j}  row  {_label(r)}" for j, r in enumerate(b.get("rows") or []))
            elif ty == "compare":
                out.extend(f"{sub}compare:{bp}/{s}  side  {_label(b[s])}" for s in ("before", "after") if isinstance(b.get(s), dict))
            elif ty == "canvas" and b.get("id"):
                nodes(b["id"], b.get("nodes"), "", sub)
            elif ty == "diff" and b.get("id"):
                out.extend(f"{sub}comment:{b['id']}/{j}  comment  {_label(c)}" for j, c in enumerate(b.get("comments") or []))
            elif ty == "board":
                out.extend(f"{sub}artboard:{x['id']}  artboard  {_label(x)}" for x in b.get("artboards") or []
                           if isinstance(x, dict) and x.get("id"))

    for s in doc.get("sections") or []:
        if isinstance(s, dict) and s.get("id"):
            out.append(f"section:{s['id']}  section  {_label(s)}")
            blocks(s.get("blocks"), s["id"], "  ")
    return out


def cmd_get(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="build.py get", description="Print one object of a doc by its patch key as one "
                                 "line of JSON; with no key, the doc's outline: each object's patch key, type and label.")
    ap.add_argument("doc", type=Path)
    ap.add_argument("key", nargs="?", help="any key build.py patch takes (e.g. item:t412/tier-boundary, section:risks)")
    a = ap.parse_args(argv)
    try:
        doc = json.loads(a.doc.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"cannot read {a.doc}: {e}", file=sys.stderr)
        return 2
    if not isinstance(doc, dict):
        print(f"{a.doc} is no doc: its JSON isn't an object", file=sys.stderr)
        return 2
    if a.key is None:
        print("\n".join(outline(doc)))
        return 0
    if a.key.partition(":")[0].strip("` ") == "frame":
        ap.error("a frame: key adds a frame; there is nothing to get")
    try:
        t = resolve_key(doc, a.key)
    except PatchError as e:
        print(f"get: {e}", file=sys.stderr)
        return 2
    obj = ((doc.get("threads") or {}).get(t.key) if t.kind == "ann" else t.obj.get(t.key) if t.kind == "field"
           else t.obj)
    print(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
    return 0


def cmd_new(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="build.py new", description="Write the fill-in skeleton of a doc type. "
                                 "Replace every <<…>>; the build fails while one is left.")
    ap.add_argument("type", choices=sorted(DOC_TYPES))
    ap.add_argument("out", type=Path, help="the new <name>.bluedoc.json; its name becomes the doc id")
    ap.add_argument("--title", help="the doc's title")
    ap.add_argument("--kind", help="meta.kind, the eyebrow word (e.g. Architecture, Runbook)")
    ap.add_argument("--shape", choices=("pr", "area"), default="pr",
                    help="review only: one section per PR (pr), or per area of a codebase review (area)")
    ap.add_argument("--of", choices=REVIEW_OF, help="review only: meta.review, what the answers become: local (your own "
                    "change, no PR), threads (peers' comments on your own PR), post (someone else's PR, or your own PR "
                    "you were asked to review: findings are only posted or not); it names the page's send key")
    design_targets = [t for t in TARGET_DEVICES if t not in ("presentation", "listing")]
    ap.add_argument("--target", help=f"design only: comma list of {','.join(design_targets)}; one starter artboard "
                    "and wireframe screen file each (default mobile). A deck is `new presentation`")
    ap.add_argument("--framework", help="design only: plain | horizon | heroui | tailwind | <a `serve.py add-framework` "
                    "name> | auto (default: you fill the brief's framework pick from the project's files; see types/design.md)")
    ap.add_argument("--icons", action="store_true", help="design only: add an `app-icon` artboard (device icons) with stub "
                    "fg.svg and mono.svg layers")
    ap.add_argument("--url", help="website only: the home page's live URL on a local dev server (http://localhost:4321/); "
                    "without it the home page is a stub screen file")
    a = ap.parse_args(argv)
    if a.shape != "pr" and a.type != "review":
        ap.error("--shape is for review docs")
    if a.of and a.type != "review":
        ap.error("--of is for review docs")
    if (a.target or a.framework or a.icons) and a.type != "design":
        ap.error("--target, --framework and --icons are for design docs")
    if a.url is not None and a.type != "website":
        ap.error("--url is for website docs")
    if a.url is not None and live_url_problem(a.url):
        ap.error(f"--url: {live_url_problem(a.url)}")
    targets = [t.strip() for t in (a.target or "mobile").split(",") if t.strip()]
    if "presentation" in targets:
        ap.error("--target presentation is gone: a deck is its own type, `build.py new presentation <path> --title …`")
    bad = [t for t in targets if t not in design_targets]
    if bad or not targets or len(set(targets)) != len(targets):
        ap.error(f"--target: a comma list of distinct {', '.join(design_targets)}")
    if a.framework and a.framework != "auto" and not ID_RE.match(a.framework):
        ap.error("--framework: plain, horizon, heroui, tailwind, auto or a store name (lowercase letters, digits, -)")
    if not a.out.name.endswith(DOC_SUFFIXES):
        ap.error(f"name it <name>{DOC_SUFFIXES[0]}: serve.py lists those files")
    if a.out.exists():
        print(f"{a.out} exists; not overwriting it (edit it, or change it with build.py patch)", file=sys.stderr)
        return 2
    skel = SKELETONS / (f"{a.type}.json" if a.shape == "pr" else f"{a.type}-{a.shape}.json")
    try:
        raw = skel.read_text(encoding="utf-8")
        doc = json.loads(raw)
    except (OSError, json.JSONDecodeError) as e:
        print(f"cannot read skeleton {skel}: {e}", file=sys.stderr)
        return 2
    doc["id"] = re.sub(r"[^a-z0-9-]+", "-", doc_stem(a.out).lower()).strip("-") or "doc"
    if a.title:
        doc["title"] = a.title
    meta = doc.setdefault("meta", {})
    meta.update(rev="1", date=dt.date.today().isoformat(), type=a.type)
    if a.kind:
        meta["kind"] = a.kind
    if a.of:
        meta["review"] = a.of
        if a.of == "post":
            scaffold_post_review(doc)
        key = {"local": "Apply decisions", "threads": "Reply and fix", "post": "Post review"}[a.of]
        for s in doc.get("sections") or []:
            if isinstance(s.get("lead"), str):
                s["lead"] = s["lead"].replace("**Send answers**", f"**{key}**")
    stubs = (scaffold_design(doc, a.out, targets, a.framework or "auto", a.icons) if a.type == "design"
             else scaffold_deck(doc, a.out) if a.type == "presentation"
             else scaffold_site(doc, a.out, a.url) if a.type == "website"
             else scaffold_listing(doc, a.out) if a.type == "storelisting" else {})
    for f in stubs:
        if f.exists():
            print(f"{f} exists; not overwriting it", file=sys.stderr)
            return 2
    a.out.parent.mkdir(parents=True, exist_ok=True)
    write_doc(a.out, doc)
    for f, text in stubs.items():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        print(f"wrote {f} (a {'layer' if f.suffix == '.svg' else 'wireframe'} stub)")
    print(f"wrote {a.out} ({a.type}): replace every <<…>>; `build.py {a.out} --check` lists the ones left")
    print(f"fill with: python3 {HERE / 'build.py'} get {a.out} (the outline: every patch key), then build.py patch "
          f"<key> --set field=… per placeholder, or rewrite the whole file once")
    print(f"then: python3 {HERE / 'build.py'} {a.out} && python3 {HERE / 'serve.py'} open {a.out}")
    return 0


def stub_slide(aid: str, kind: str, n: int | None) -> str:
    """A wireframe starter slide (`title`, `content` or `closing`) in the kit's slide classes; n: its page number."""
    num = f' data-n="{n}"' if n else ""
    foot = f'  <footer class="slide-foot"{num} data-bd="foot">Deck title</footer>\n'
    if kind == "title":
        return (f'<section class="slide center" data-bd="{aid}">\n'
                '  <p class="slide-kicker" data-bd="kicker">Team · date</p>\n'
                '  <h1 class="slide-title" data-bd="headline">Deck title</h1>\n'
                '  <div class="wf-text" style="--lines:1" data-bd="presenter"></div>\n'
                '</section>\n')
    if kind == "closing":
        return (f'<section class="slide center" data-bd="{aid}">\n'
                '  <h2 class="slide-title" data-bd="ask">The ask</h2>\n'
                '  <div class="wf-text" style="--lines:2" data-bd="next"></div>\n'
                + foot + '</section>\n')
    return (f'<section class="slide" data-bd="{aid}">\n'
            '  <p class="slide-kicker" data-bd="kicker">Section</p>\n'
            '  <h2 class="slide-title" data-bd="headline">One point per slide</h2>\n'
            '  <div class="slide-cols grow" data-bd="body">\n'
            '    <div class="wf-text" style="--lines:5" data-bd="points"></div>\n'
            '    <div class="wf-img" data-bd="visual"></div>\n'
            '  </div>\n'
            + foot + '</section>\n')


def stub_screen(a: dict) -> str:
    """A wireframe starter for an artboard, in plain-kit classes (references/kits.md): the agent's rev A."""
    aid, dev = a["id"], a.get("device")
    if dev == "shot":   # a store shot: caption, frame and the UI slot (references/kits.md `## Store shots`)
        return (f'<main class="shot" data-bd="{aid}">\n'
                f'  <h1 class="shot-cap" data-bd="cap" data-l10n="{aid}.title">Benefit in a few words</h1>\n'
                '  <div class="shot-frame" data-bd="frame">\n'
                '    <div class="shot-ui" data-bd="ui">\n'
                '      <main class="screen safe stack gap-4" data-bd="screen">\n'
                '        <div class="wf-line" data-bd="title"></div>\n'
                '        <div class="wf-img" data-bd="hero"></div>\n'
                '        <div class="wf-text" data-bd="body"></div>\n'
                '      </main>\n'
                '    </div>\n'
                '  </div>\n'
                '</main>\n')
    if dev == "asset":
        return (f'<main class="asset" data-bd="{aid}">\n'
                '  <div class="stack gap-2 p-6" data-bd="copy">\n'
                f'    <h1 class="asset-title" data-l10n="{aid}.title" data-bd="title">App name</h1>\n'
                '  </div>\n'
                '</main>\n')
    if dev == "slide":
        return stub_slide(aid, "content", None)
    if dev == "page":   # a web page: sections down the page, one column below 768 px
        return ('<style>\n  .pg { max-width: 1120px; margin: 0 auto; }\n'
                '  @media (max-width: 767px) { .pg .cols-3 { grid-template-columns: minmax(0, 1fr); } }\n</style>\n'
                f'<main class="screen stack" data-bd="{aid}">\n'
                '  <header class="row between p-4" data-bd="nav"><div class="wf-box" data-label="Logo"></div>'
                '<div class="wf-line"></div></header>\n'
                '  <section class="pg stack gap-4 p-6 center" data-bd="hero">\n'
                '    <h1 class="display" data-bd="headline">Headline</h1>\n'
                '    <div class="wf-text" style="--lines:2" data-bd="subline"></div>\n'
                '    <button class="btn primary" data-bd="cta">Primary action</button>\n'
                '  </section>\n'
                '  <section class="pg grid cols-3 gap-4 p-6" data-bd="features">\n'
                '    <div class="wf-box" data-label="Feature"></div>\n'
                '    <div class="wf-box" data-label="Feature"></div>\n'
                '    <div class="wf-box" data-label="Feature"></div>\n'
                '  </section>\n'
                '  <footer class="pg p-6" data-bd="footer"><div class="wf-line"></div></footer>\n'
                '</main>\n')
    if dev in ("watch-round", "watch-square"):
        return (f'<main class="screen {"round " if dev == "watch-round" else ""}safe stack gap-2 center" data-bd="{aid}">\n'
                '  <div class="wf-circle" data-bd="glance"></div>\n'
                '  <div class="wf-line" data-bd="title"></div>\n'
                '  <div class="wf-box" data-label="Action" data-bd="action"></div>\n'
                '</main>\n')
    if dev in ("desktop", "browser"):
        return (f'<main class="screen safe row gap-4" data-bd="{aid}">\n'
                '  <nav class="sidebar" data-bd="nav">\n'
                '    <div class="wf-line"></div>\n    <div class="wf-line"></div>\n    <div class="wf-line"></div>\n'
                '  </nav>\n'
                '  <section class="stack gap-4 grow" data-bd="content">\n'
                '    <div class="wf-line" data-bd="title"></div>\n'
                '    <div class="grid cols-3 gap-4" data-bd="cards">\n'
                '      <div class="wf-box" data-label="Card"></div>\n'
                '      <div class="wf-box" data-label="Card"></div>\n'
                '      <div class="wf-box" data-label="Card"></div>\n'
                '    </div>\n'
                '    <div class="wf-img" data-bd="main"></div>\n'
                '  </section>\n'
                '</main>\n')
    return (f'<main class="screen safe stack gap-4" data-bd="{aid}">\n'
            '  <div class="wf-line" data-bd="title"></div>\n'
            '  <div class="wf-img" data-bd="hero"></div>\n'
            '  <div class="wf-text" data-bd="body"></div>\n'
            '  <div class="wf-box" data-label="Primary action" data-bd="action"></div>\n'
            '</main>\n')


STUB_ICON_LAYER = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108">\n'
                   '  <circle cx="54" cy="54" r="24" fill="{fill}"/>\n</svg>\n')   # inside the 66 dp safe circle


def scaffold_site(doc: dict, out: Path, url: str | None) -> dict[Path, str]:
    """Fill a website skeleton for `build.py new website`: the home page live from url, else a stub screen file
    (fidelity wireframe, sections on its data-bd names). board.root is the repo the doc sits in, when there is one.
    Returns {file: stub text} to write beside the doc."""
    board = board_of(doc)
    home = board["artboards"][0]
    repo = next((p for p in [out.resolve().parent, *out.resolve().parent.parents] if (p / ".git").exists()), None)
    if repo is not None:
        board["root"] = os.path.relpath(repo, out.resolve().parent)
    if url:
        home["url"] = url
        doc["state"] = [{"label": "live from the dev server", "kind": "ok"}]
        return {}
    doc["state"] = [{"label": "wireframes: hi-fi after your picks", "kind": "warn"}]
    home["fidelity"] = "wireframe"
    for s in home.get("sections") or []:
        s["sel"] = f'[data-bd="{s["id"]}"]'
    hero = next((s for s in home.get("sections") or [] if s["id"] == "hero"), None)
    for edits in ((hero or {}).get("variants") or {}).values():
        for e in edits:
            e["sel"] = '[data-bd="headline"]'
    return {out.parent / screen_rel(out, home): stub_screen(home)}


def scaffold_listing(doc: dict, out: Path) -> dict[Path, str]:
    """The stub files for `build.py new storelisting`: each shot's wireframe layout (caption, frame, UI slot) and the
    icon's fg and mono layers. Returns {file: stub text} to write beside the doc."""
    stubs = {}
    for a in board_of(doc)["artboards"]:
        if is_icons(a):
            folder = icon_dir(out, a)
            stubs[folder / "fg.svg"] = STUB_ICON_LAYER.format(fill="#ffffff")
            stubs[folder / "mono.svg"] = STUB_ICON_LAYER.format(fill="#000000")
        else:
            stubs[out.parent / screen_rel(out, a)] = stub_screen(a)
    return stubs


def scaffold_post_review(doc: dict) -> None:
    """`new review --of post`: someone else's PR (or a review of your own PR you were asked for), so every finding is
    posted as a comment or not: the skeleton's options, counts and verdict words say so."""
    doc["state"] = [{"label": "<<N review comments>>", "kind": "warn"}, {"label": "<<N to post>>", "kind": "warn"},
                    {"label": "<<N not to post>>", "kind": "todo"}]
    doc["tldr"] = "<<How many to post, and which findings are real bugs the PR introduces.>>"
    for b in all_blocks(doc):
        for it in b.get("items") or [] if b.get("type") == "checklist" else []:
            if not it.get("choices"):
                continue
            it["sub"], it["recommend"] = "Recommend Post: <<one-line reason>>.", "post"
            it["choices"] = [{"id": "post", "label": "Post", "md": "Posted on its line as written under **Comment I'd post**, or as your comment here."},
                             {"id": "skip", "label": "Don't post", "md": "Not posted: <<what is lost if the author never hears it>>."}]
            it["detail"] = ("**Evidence:** <<what you read or ran, with path:line>>\n\n**My reasoning:** <<why it matters, or why not>>\n\n"
                            "**Comment I'd post:** <<the comment as the author will read it>>")


def scaffold_deck(doc: dict, out: Path) -> dict[Path, str]:
    """The stub slide files for `build.py new presentation`, one per slide of the skeleton's board in deck order: a
    title slide first, a closing one last, content slides between. Returns {file: stub text} to write beside the doc."""
    arts, stubs = board_of(doc)["artboards"], {}
    for n, a in enumerate(arts, 1):
        kind = "title" if n == 1 else "closing" if n == len(arts) else "content"
        stubs[out.parent / screen_rel(out, a)] = stub_slide(a["id"], kind, n)
    return stubs


def scaffold_design(doc: dict, out: Path, targets: list[str], framework: str, icons: bool = False) -> dict[Path, str]:
    """Fill a design skeleton for `build.py new design`: one wireframe artboard per target, the framework pick, and
    with icons an `app-icon` artboard with stub layers. A mobile target makes its screen the entry of a flow layout.
    Returns {file: stub text} to write beside the doc."""
    board = board_of(doc)
    board["targets"] = targets
    if "mobile" in targets:
        board["entry"], board["layout"] = ["mobile"], "flow"
    board["artboards"], stubs = [], {}
    for t in targets:
        a = {"id": t, "title": f"<<{t.capitalize()} screen: what it shows>>", "device": TARGET_DEVICES[t],
             "fidelity": "wireframe"}
        board["artboards"].append(a)
        stubs[out.parent / screen_rel(out, a)] = stub_screen(a)
    if icons:
        a = {"id": "app-icon", "title": "App icon", "device": "icons", "fidelity": "wireframe",
             "icon": {"name": "<<App name>>", "bg": "#2563eb"}}
        board["artboards"].append(a)
        folder = icon_dir(out, a)
        stubs[folder / "fg.svg"] = STUB_ICON_LAYER.format(fill="#ffffff")
        stubs[folder / "mono.svg"] = STUB_ICON_LAYER.format(fill="#000000")
    if framework != "auto":
        item = _item(doc, "brief", "framework").obj
        if framework not in BUILTIN_FRAMEWORKS:
            try:   # the label `serve.py add-framework` wrote (e.g. "Tailwind + daisyUI"), else the name
                label = str(json.loads((frameworks_dir() / framework / "manifest.json").read_text(encoding="utf-8"))
                            .get("label") or framework)[:MAX_CHOICE_LABEL]
            except (OSError, ValueError, AttributeError):
                label = framework
            board["frameworks"] = [{"id": framework, "label": label, "store": framework}]
            item["choices"].insert(0, {"id": framework, "label": label, "md": f"The {label} files `serve.py add-framework` "
                                       "installed: the screens use the project's own components and styles."})
        elif not any(c["id"] == framework for c in item["choices"]):
            item["choices"].insert(0, {"id": framework, "label": BUILTIN_FRAMEWORKS[framework], "md": FRAMEWORK_MD[framework]})
        board["framework"] = framework
        item["recommend"] = framework
        label = next(c["label"] for c in item["choices"] if c["id"] == framework)
        item["sub"] = f"Recommend {label}: <<why it fits these screens>>."
    return stubs


class PatchError(Exception):
    pass


class Target:
    """What a patch key names: obj, the place it sits (parent[key]), and its kind. selector: the CSS selector of
    an el: key's element in its screen file."""
    def __init__(self, obj, parent, key, kind: str, selector: str = "") -> None:
        self.obj, self.parent, self.key, self.kind, self.selector = obj, parent, key, kind, selector


def _find(items, pred, what: str) -> tuple[dict, int]:
    for i, x in enumerate(items or []):
        if isinstance(x, dict) and pred(x):
            return x, i
    raise PatchError(f"no {what}")


def _index(items, i: str, what: str) -> int:
    if not i.isdigit() or int(i) >= len(items or []):
        raise PatchError(f"no {what} {i} (there are {len(items or [])})")
    return int(i)


def _item(doc: dict, cid: str, iid: str) -> Target:
    cl, _ = _find(list(all_blocks(doc)), lambda b: b.get("type") == "checklist" and b.get("id") == cid, f"checklist '{cid}'")
    it, i = _find(cl.get("items"), lambda x: x.get("id") == iid, f"item '{iid}' in checklist '{cid}'")
    return Target(it, cl["items"], i, "item")


def _block(doc: dict, parts: list[str], rest: int | None) -> tuple[Target, list[str]]:
    """The block a block path names: <section>/<index> or <checklist>/<item>/<index>, followed by
    `rest` more parts (None: one or more, as a file path has). Returns it and the parts after it."""
    def fits(n: int) -> bool:
        return len(parts) - n == rest if rest is not None else len(parts) - n >= 1
    secs = {s.get("id"): s for s in doc.get("sections") or [] if isinstance(s, dict)}
    if fits(2) and parts[0] in secs and parts[1].isdigit():
        blocks = secs[parts[0]].setdefault("blocks", [])
        i = _index(blocks, parts[1], f"block in section '{parts[0]}':")
        return Target(blocks[i], blocks, i, "block"), parts[2:]
    if fits(3) and parts[2].isdigit():
        it = _item(doc, parts[0], parts[1]).obj
        blocks = it.setdefault("blocks", [])
        i = _index(blocks, parts[2], f"block in item '{parts[0]}/{parts[1]}':")
        return Target(blocks[i], blocks, i, "block"), parts[3:]
    raise PatchError(f"'{'/'.join(parts)}' doesn't start with a block path: <section>/<index> or <checklist>/<item>/<index>")


def _line(doc: dict, key: str, path: str) -> Target:
    """line:<diff>/<path>:<n> (o<n>: old side) names a code line, which comes from git or the embedded
    hunks; the JSON object behind it is the diff's comment on <path> whose lines cover n."""
    did, _, rest = path.partition("/")
    fpath, _, num = rest.rpartition(":")
    side = "old" if num.startswith("o") else "new"
    n = num[1:] if side == "old" else num
    if not did or not fpath or not n.isdigit():
        raise PatchError(f"bad key '{key}': line:<diff>/<path>:<n>, or :o<n> for an old-side line")
    d, _ = _find(list(all_blocks(doc)), lambda b: b.get("type") == "diff" and b.get("id") == did, f"diff '{did}'")
    cs = d.get("comments") or []
    parse = _diffref().parse_comment
    whole = None
    for i, raw in enumerate(cs):
        c = parse(raw) if isinstance(raw, dict) else {}
        if c.get("file") != fpath or c.get("side", "new") != side:
            continue
        line = c.get("line")
        if line is None:
            whole = i if whole is None else whole   # a comment on the whole file, if no range covers n
        elif isinstance(line, int) and isinstance(c.get("end", line), int) and line <= int(n) <= c.get("end", line):
            return Target(cs[i], cs, i, "comment")
    if whole is not None:
        return Target(cs[whole], cs, whole, "comment")
    at = f'"at": "{fpath}:{n}"' if side == "new" else f'"file": "{fpath}", "line": {n}, "side": "old"'
    raise PatchError(f"{key} names code from git, and no comment in diff '{did}' covers {fpath}:{num}: change the code, "
                     f"patch the finding it belongs to (item:<checklist>/<item>), or add a comment with "
                     f"block:<blockPath> --append '{{{at}, \"item\": \"<checklist>/<item>\"}}'")


def resolve_key(doc: dict, key: str) -> Target:
    """The object an annotator key names (see the patch keys in this module's docstring). The key may
    keep the backticks reply Markdown wraps it in."""
    key = key.strip().strip("`").strip()
    kind, _, path = key.partition(":")
    parts = path.split("/") if path else []
    if kind in ("doc", "header", "tldr", "status") and not path:
        return Target(doc, None, None, "doc")
    if kind == "meta" and not path:
        return Target(doc.setdefault("meta", {}), doc, "meta", "meta")
    if kind in ("section", "heading", "lead") and len(parts) == 1:
        secs = doc.get("sections") or []
        s, i = _find(secs, lambda x: x.get("id") == path, f"section '{path}'")
        return Target(s, secs, i, "section")
    if kind in ("block", "media") and parts:
        return _block(doc, parts, 0)[0]
    if kind == "para" and parts:
        return _block(doc, parts, 1)[0]
    if kind == "compare" and parts:
        b, (side,) = _block(doc, parts, 1)
        if side not in ("before", "after") or not isinstance(b.obj.get(side), dict):
            raise PatchError(f"no compare side '{side}' (before or after)")
        return Target(b.obj[side], b.obj, side, "side")
    if kind == "item" and len(parts) == 2:
        return _item(doc, *parts)
    if kind in ("row", "card", "step") and parts:
        b, (last,) = _block(doc, parts, 1)
        if kind == "row":
            rows = b.obj.get("rows")
            i = _index(rows, last, "row")
            return Target(rows[i], rows, i, "row")
        items = b.obj.get("items")
        if kind == "card":
            i = _index(items, last, "card")
            return Target(items[i], items, i, "card")
        it, i = _find(items, lambda x: x.get("id") == last, f"step '{last}' in that block")
        return Target(it, items, i, "step")
    if kind == "file" and parts:
        b, rest = _block(doc, parts, None)
        fpath = "/".join(rest)
        items = b.obj.get("items")
        it, i = _find(items, lambda x: x.get("path") == fpath, f"file row '{fpath}' in that block")
        return Target(it, items, i, "file")
    if kind == "node" and len(parts) >= 2:
        cv, _ = _find(list(all_blocks(doc)), lambda b: b.get("type") == "canvas" and b.get("id") == parts[0], f"canvas '{parts[0]}'")
        nodes, t = cv.get("nodes"), None
        for nid in parts[1:]:
            n, i = _find(nodes, lambda x: x.get("id") == nid, f"node '{'/'.join(parts[1:])}' in canvas '{parts[0]}'")
            t = Target(n, nodes, i, "node")
            nodes = (n.get("children") or {}).get("nodes")
        return t
    if kind == "comment" and len(parts) == 2:
        d, _ = _find(list(all_blocks(doc)), lambda b: b.get("type") == "diff" and b.get("id") == parts[0], f"diff '{parts[0]}'")
        cs = d.get("comments")
        i = _index(cs, parts[1], f"comment in diff '{parts[0]}':")
        return Target(cs[i], cs, i, "comment")
    if kind == "ann" and len(parts) == 1:   # a reader's pin or general comment: its thread, doc.threads[<id>]
        if not RESOLVES_ID.fullmatch(path):
            raise PatchError(f"bad key '{key}': ann:<comment id>, as the reply Markdown shows it (e.g. ann:c1x2y3)")
        return Target(None, None, path, "ann")
    if kind == "line":
        return _line(doc, key, path)
    if kind in ("artboard", "el") and parts:
        aid, _, sel = path.partition("/")
        if kind == "el" and not sel:
            raise PatchError(f"bad key '{key}': el:<artboard>/<data-bd names joined by '/', or a CSS path>")
        arts = _board_artboards(doc)
        a, i = _find(arts, lambda x: x.get("id") == aid, f"artboard '{aid}'")
        if kind == "artboard":
            return Target(a, arts, i, "artboard")
        names = sel.split("/") if EL_NAMES.match(sel) else None
        return Target(a, arts, i, "element", " ".join(f'[data-bd="{n}"]' for n in names) if names else sel)
    if kind == "board" and len(parts) == 1:   # a Region or drawing beside the screens, on the board's world
        b = board_of(doc)
        if not b or b.get("id") != path:
            raise PatchError(f"no board '{path}'" + (f": the board is '{b.get('id')}'" if b else ""))
        return Target(b, None, None, "board")
    if kind == "link" and parts and parts[0]:
        aid, _, sel = path.partition("/")
        arts = _board_artboards(doc)
        a, i = _find(arts, lambda x: x.get("id") == aid, f"artboard '{aid}'")
        if is_icons(a):
            raise PatchError(f"'{aid}' is an icons artboard: it has no links")
        if is_live(a):
            raise PatchError(f"'{aid}' is a live page: its links are the site's own")
        return Target(a, arts, i, "link", sel)
    if kind == "field" and len(parts) == 3:
        return _field(doc, *parts)
    if kind == "section" and len(parts) == 2:   # a storelisting's device section: section:<platform>/<row>
        lb = listing.listing_of(doc)
        if lb is None:
            raise PatchError(f"bad key '{key}': section:<id> names a section; section:<platform>/<row> is a storelisting's")
        rules = listing.load_rules()
        if parts[0] not in (lb.get("platforms") or []) or parts[1] not in [*(r["id"] for r in rules["rows"]), "shared", "text"]:
            raise PatchError(f"no section '{path}': <platform>/<row>, platforms {', '.join(lb.get('platforms') or [])}, "
                             f"rows {', '.join(r['id'] for r in rules['rows'])}, shared or text")
        return Target(lb, None, None, "lsection", path)
    if kind == "variant" and len(parts) == 1:
        lb = listing.listing_of(doc)
        vs = (lb or {}).get("variants")
        if not isinstance(vs, list):
            raise PatchError("no listing.variants in this doc: variant: keys are a storelisting's")
        v, i = _find(vs, lambda x: x.get("id") == path, f"variant '{path}'")
        return Target(v, vs, i, "variant")
    if kind == "brand" and len(parts) == 1:
        lb = listing.listing_of(doc)
        if lb is None or (lb.get("id") or "main") != path:
            raise PatchError(f"no listing '{path}'" + (f" (this doc's listing is '{lb.get('id') or 'main'}')" if lb else ": brand: keys are a storelisting's"))
        if not isinstance(lb.get("brand"), dict):
            lb["brand"] = {}
        return Target(lb["brand"], lb, "brand", "brand")
    if kind == "layout" and len(parts) == 1:
        b = board_of(doc)
        if not b or b.get("id") != path:
            raise PatchError(f"no board '{path}'" + (f" (this doc's board is '{b.get('id')}')" if b else ""))
        return Target(b, None, None, "layout")
    if kind == "frame":
        m = FRAME_KEY.match(path)
        if not m:
            raise PatchError(f"bad key '{key}': frame:<device or WxH>@<x>,<y>, e.g. frame:phone@1200,0")
        dev, x, y = m.group(1), int(m.group(2)), int(m.group(3))
        size = re.fullmatch(r"(\d+)x(\d+)", dev)
        if not size and dev not in DEVICES:
            raise PatchError(f"bad key '{key}': '{dev}' is no device ({', '.join(sorted(DEVICES))}) and no <w>x<h>")
        arts = _board_artboards(doc)
        taken = {o.get("id") for o in arts if isinstance(o, dict)}
        aid = next(f"frame-{n}" for n in range(1, len(arts) + 2) if f"frame-{n}" not in taken)
        a = {"id": aid, "title": "Requested frame",
             **({"device": "page"} if doc_type(doc.get("meta") or {}) == "website"   # a website holds pages only
                else {"w": int(size.group(1)), "h": int(size.group(2))} if size else {"device": dev}),
             "fidelity": "wireframe", "x": x, "y": y}
        arts.append(a)
        return Target(a, arts, len(arts) - 1, "frame")
    raise PatchError(f"unknown key '{key}': see `build.py --help` for the key forms")


def _field(doc: dict, loc: str, group: str, field: str) -> Target:
    """field:<locale>/<platform>/<field> (a store text) or field:<locale>/strings/<key> (a caption string) on a
    storelisting: the field in listing.text[<locale>][<platform>] or listing.strings[<locale>]. Its parent is that
    object (made when missing), so --set <field>=… writes it and --delete drops it."""
    lb = listing.listing_of(doc)
    if lb is None:
        raise PatchError("no listing block in this doc: field: keys are a storelisting's")
    if loc not in (lb.get("locales") or []):
        raise PatchError(f"no locale '{loc}' in listing.locales ({', '.join(lb.get('locales') or [])})")
    if group == "strings":
        if not listing.STRING_KEY.match(field):
            raise PatchError(f"bad caption key '{field}': letters, digits, - and _ joined by dots")
        holder = lb.setdefault("strings", {}).setdefault(loc, {})
    else:
        if group not in (lb.get("platforms") or []):
            raise PatchError(f"no platform '{group}' in listing.platforms ({', '.join(lb.get('platforms') or [])}); "
                             "or strings for a caption")
        if field not in listing.text_rules(listing.load_rules(), group):
            raise PatchError(f"no {group} text field '{field}': {', '.join(listing.text_rules(listing.load_rules(), group))}")
        holder = lb.setdefault("text", {}).setdefault(loc, {}).setdefault(group, {})
    return Target(holder, holder, field, "field")


EL_NAMES = re.compile(r"^[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*$")   # an el: path of data-bd names, else a CSS path
FRAME_KEY = re.compile(r"^([a-z0-9-]+|\d+x\d+)@(-?\d+),(-?\d+)$")


def _board_artboards(doc: dict) -> list:
    b = board_of(doc)
    if not b or not isinstance(b.get("artboards"), list):
        raise PatchError("no board block with artboards in this doc")
    return b["artboards"]


def source_lines(doc: dict, a: dict, sel: str, doc_path: Path) -> list[str]:
    """A website page's source hints for `patch` to print: the page's, then the section sel falls in (its key path
    starts with the section's selector, or names its data-bd; on a page with a screen file, the innermost section whose
    `[data-bd="…"]` or `#id` selector names an ancestor of the element), else every section's. [] on other docs."""
    if doc_type(doc.get("meta") or {}) != "website":
        return []
    root = site_root(board_of(doc), doc_path)
    out = [f"in {root}"] if root else []
    if sources_of(a):
        out.append(f"source: {', '.join(sources_of(a))}")
    secs = [s for s in a.get("sections") or [] if isinstance(s, dict) and isinstance(s.get("sel"), str)]
    names = sel.split("/") if EL_NAMES.match(sel) else []
    hit = [s for s in secs if sel and (sel == s["sel"] or sel.startswith((s["sel"] + ">", s["sel"] + " "))
                                       or any(s["sel"] == f'[data-bd="{n}"]' for n in names))]
    if sel and not hit and not is_live(a):
        tree = _ScreenTree(_read_text(Path(doc_path).parent / screen_rel(doc_path, a)) or "")
        i = tree.find(sel)
        while i is not None and not hit:
            at = tree.els[i]["attrs"]
            hit = [s for s in secs if (at.get("data-bd") and s["sel"] == f'[data-bd="{at["data-bd"]}"]')
                   or (at.get("id") and s["sel"] == f'#{at["id"]}')]
            i = tree.els[i]["parent"]
    for s in hit[-1:] or secs:
        if sources_of(s):
            out.append(f"section {s.get('id')} ({s['sel']}): {', '.join(sources_of(s))}")
    return out if len(out) > bool(root) else []


VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
CSS_STEP = re.compile(r"^([a-z][a-z0-9-]*):nth-of-type\((\d+)\)$")


class _ScreenTree(HTMLParser):
    """A screen fragment's elements with their source offsets, for rewriting one element in place. Each element:
    {tag, attrs, start, tag_end (offset after its start tag), close, close_end (its end tag's span; None without
    one), parent (index or None), text (its descendants' text), void (a void or self-closed tag)}."""
    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.src = text
        self.lines = [0] + [m.end() for m in re.finditer("\n", text)]
        self.els: list[dict] = []
        self._open: list[int] = []
        self.feed(text)
        self.close()

    def _off(self) -> int:
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def handle_starttag(self, tag: str, attrs, void: bool = False) -> None:
        start = self._off()
        raw = self.get_starttag_text() or ""
        void = void or tag in VOID_TAGS
        self.els.append({"tag": tag, "attrs": dict(attrs), "start": start, "tag_end": start + len(raw), "close": None,
                         "close_end": None, "parent": self._open[-1] if self._open else None, "text": "", "void": void})
        if not void:
            self._open.append(len(self.els) - 1)

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs, void=True)

    def handle_endtag(self, tag: str) -> None:
        for k in range(len(self._open) - 1, -1, -1):
            if self.els[self._open[k]]["tag"] == tag:
                el = self.els[self._open[k]]
                el["close"] = self._off()
                el["close_end"] = self.src.find(">", el["close"]) + 1
                del self._open[k:]
                return

    def handle_data(self, data: str) -> None:
        for k in self._open:
            self.els[k]["text"] += data

    def children(self, parent: int | None) -> list[int]:
        return [i for i, e in enumerate(self.els) if e["parent"] == parent]

    def named(self, name: str) -> list[int]:
        return [i for i, e in enumerate(self.els) if e["attrs"].get("data-bd") == name]

    def find(self, sel: str) -> int | None:
        """The one element sel names: data-bd names joined by '/' (each inside the one before), or the inspector's
        CSS path from body or a named element ('[data-bd="x"]>li:nth-of-type(2)'). None when it names none or several."""
        if EL_NAMES.match(sel):
            names = sel.split("/")
            hits = []
            for i in self.named(names[-1]):
                want, p = names[:-1], self.els[i]["parent"]
                while want and p is not None:
                    if self.els[p]["attrs"].get("data-bd") == want[-1]:
                        want.pop()
                    p = self.els[p]["parent"]
                if not want:
                    hits.append(i)
            return hits[0] if len(hits) == 1 else None
        anchor, *steps = sel.split(">")
        m = re.fullmatch(r'\[data-bd="([A-Za-z0-9_-]+)"\]', anchor)
        if anchor == "body":
            cur = None
        elif m and len(self.named(m.group(1))) == 1:
            cur = self.named(m.group(1))[0]
        else:
            return None
        for step in steps:
            s = CSS_STEP.match(step)
            same = [i for i in self.children(cur) if s and self.els[i]["tag"] == s.group(1)]
            if not s or int(s.group(2)) > len(same) or int(s.group(2)) < 1:
                return None
            cur = same[int(s.group(2)) - 1]
        return cur


ATTR_SPAN = re.compile(r"""(\s+)([^\s"'>/=]+)(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?""")


def _set_attr(tag_text: str, name: str, value: str | None) -> str:
    """A start tag's text with one attribute set (value None: removed); the rest stays byte for byte."""
    head = re.match(r"<[^\s/>]+", tag_text).end()
    pos, spans = head, []
    while True:
        m = ATTR_SPAN.match(tag_text, pos)
        if not m:
            break
        spans.append((m.group(2).lower(), m.start(), m.end()))
        pos = m.end()
    new = "" if value is None else f' {name}="{escape_html(value, quote=True)}"'
    hit = next((s for s in spans if s[0] == name), None)
    if hit:
        return tag_text[:hit[1]] + new + tag_text[hit[2]:]
    end = len(tag_text) - (2 if tag_text.endswith("/>") else 1)
    body = tag_text[:end]
    return body.rstrip() + new + body[len(body.rstrip()):] + tag_text[end:]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:32].strip("-")


def _free_name(tree: _ScreenTree, base: str) -> str:
    name, n = base, 2
    while tree.named(name):
        name, n = f"{base}-{n}", n + 1
    return name


def nav_value(kind: str, to: str | None) -> str:
    return "back" if kind == "back" else to if kind == "push" else f"{kind}:{to}"


def link_patch(text: str, sel: str, sets: list[str], delete: bool, art_ids: set[str]) -> tuple[str, str]:
    """A screen's text with one link changed in place: the element sel names gets data-nav and data-nav-label as
    --set to=, kind=, label= say (label null or empty: removed), or loses both (delete; a hidden, empty gesture
    element goes whole). An element without data-bd is named first, from the label, else its text. A name no element
    has, or no name, adds a hidden gesture element inside the screen's root (named from the label). Returns (text,
    the element's data-bd name)."""
    fields: dict[str, str | None] = {}
    for s in sets:
        k, eq, v = s.partition("=")
        if not eq or k not in ("to", "kind", "label"):
            raise PatchError(f"--set '{s}': a link takes to=<artboard>, kind=<{'|'.join(NAV_KINDS)}> and label=<text>")
        p = _value(v.strip())   # a JSON string ('label="Tap Start"') reads as its text; any other value as written
        fields[k] = None if p in (None, "") else p.strip() if isinstance(p, str) else v.strip()
    tree = _ScreenTree(text)
    i = tree.find(sel) if sel else None
    if i is None and sel and not BD_NAME.match(sel):
        raise PatchError(f"no element '{sel}' in the screen (a data-bd name, names joined by '/', or a CSS path)")
    if i is None and sel and tree.named(sel.split("/")[-1]):
        raise PatchError(f"'{sel}' names no single element: use the inspector's CSS path")
    el = tree.els[i] if i is not None else None
    cur = parse_nav(el["attrs"].get("data-nav") or "") if el and "data-nav" in el["attrs"] else None
    cur = cur if isinstance(cur, tuple) else None
    if delete:
        if not el or "data-nav" not in el["attrs"]:
            raise PatchError(f"no link on '{sel}' to delete")
        if "hidden" in el["attrs"] and el["close"] is not None and not el["text"].strip() and \
                tree.children(i) == []:
            start, end = el["start"], el["close_end"]
            ls = text.rfind("\n", 0, start) + 1
            if not text[ls:start].strip() and text[end:].startswith("\n"):
                start, end = ls, end + 1
            return text[:start] + text[end:], el["attrs"].get("data-bd") or ""
        tag = _set_attr(_set_attr(text[el["start"]:el["tag_end"]], "data-nav", None), "data-nav-label", None)
        return text[:el["start"]] + tag + text[el["tag_end"]:], el["attrs"].get("data-bd") or ""
    if not fields:
        raise PatchError("give --set to=, kind= or label=, or --delete")
    kind = fields.get("kind") or (cur[0] if cur and not (cur[0] == "back" and fields.get("to")) else "push")
    if kind not in NAV_KINDS:
        raise PatchError(f"kind '{kind}' not in {', '.join(NAV_KINDS)}")
    to = None if kind == "back" else fields.get("to") or (cur[1] if cur else None)
    if kind != "back" and not to:
        raise PatchError("a new link needs its target: --set to=<artboard>")
    if to is not None and to not in art_ids:
        raise PatchError(f"no artboard '{to}' on this board")
    label = fields["label"] if "label" in fields else (el["attrs"].get("data-nav-label") if el else None)
    if el is None:   # a gesture link: a hidden named element inside the root
        name = _free_name(tree, sel or _slug(label or "") or "gesture")
        node = f'<i hidden data-bd="{name}" data-nav="{nav_value(kind, to)}"' + \
               (f' data-nav-label="{escape_html(label, quote=True)}"' if label else "") + "></i>"
        root = next((e for e in tree.els if e["parent"] is None and e["close"] is not None
                     and e["tag"] not in ("style", "script", "template")), None)
        if root is None:
            return text + ("" if text.endswith("\n") or not text else "\n") + node + "\n", name
        ls = text.rfind("\n", 0, root["close"]) + 1
        indent = re.match(r"[ \t]*", text[ls:]).group(0)
        if text[ls:root["close"]].strip():   # the end tag shares its line: put the element just before it
            return text[:root["close"]] + node + text[root["close"]:], name
        kids = tree.children(tree.els.index(root))
        inner = indent + "  "
        if kids:
            ks = text.rfind("\n", 0, tree.els[kids[0]]["start"]) + 1
            inner = re.match(r"[ \t]*", text[ks:]).group(0) or inner
        return text[:ls] + inner + node + "\n" + text[ls:], name
    tag = text[el["start"]:el["tag_end"]]
    name = el["attrs"].get("data-bd")
    if not name:
        name = _free_name(tree, _slug(label or "") or _slug(el["text"]) or el["tag"])
        tag = _set_attr(tag, "data-bd", name)
    tag = _set_attr(tag, "data-nav", nav_value(kind, to))
    if label != el["attrs"].get("data-nav-label"):
        tag = _set_attr(tag, "data-nav-label", label)
    return text[:el["start"]] + tag + text[el["tag_end"]:], name


def element_patch(text: str, sel: str, sets: list[str], delete: bool) -> str:
    """A screen's text with one element rewritten in place, every other byte kept: --set text=<JSON string> replaces
    its one text run (the text between its tags beside children without text, such as icons; the run's surrounding
    whitespace stays), HTML-escaped; delete removes it from its start tag to its end tag, with its line when it is
    alone on it. A selector that finds no element or several, an element with no text run or several, or with text in
    a child element, is an error."""
    tree = _ScreenTree(text)
    i = tree.find(sel)
    if i is None:
        raise PatchError(f"no single element '{sel}' in the screen (a data-bd name, names joined by '/', or the "
                         "inspector's CSS path)")
    value = None
    for s in [] if delete else sets:
        k, eq, v = s.partition("=")
        if not eq or k != "text":
            raise PatchError(f"--set '{s}': an el: key takes --set text=<JSON string>, or --delete")
        p = _value(v)   # a JSON string ('text="Start run"') reads as its text; any other value as written
        value = (p if isinstance(p, str) else v).strip()
    if not delete and not value:
        raise PatchError("the text is empty: --delete removes the element")
    a, b, new = _element_edit(tree, i, sel, None if delete else value)
    return text[:a] + new + text[b:]


def _element_edit(tree: _ScreenTree, i: int, sel: str, value: str | None) -> tuple[int, int, str]:
    """The edit element_patch makes to element i of tree, as (start, end, replacement) offsets in tree.src: value None
    deletes it (its line too when it is alone on it), else value (plain text, HTML-escaped here) replaces its one text
    run. PatchError: the element can't take that edit."""
    text, el = tree.src, tree.els[i]
    if value is None:
        if el["close"] is None and not el["void"]:
            raise PatchError(f"'{sel}' has no end tag: close it, then delete it")
        start, end = el["start"], el["close_end"] if el["close"] is not None else el["tag_end"]
        ls, le = text.rfind("\n", 0, start) + 1, text.find("\n", end)
        le = len(text) if le < 0 else le
        if not text[ls:start].strip() and not text[end:le].strip():
            start, end = ls, min(le + 1, len(text))
        return start, end, ""
    if el["close"] is None:
        raise PatchError(f"'{sel}' ({el['tag']}) holds no text: comment on it instead")
    kids = tree.children(i)
    if any(tree.els[k]["text"].strip() for k in kids):
        raise PatchError(f"'{sel}' has text in a child element: set that element's text (its own el: key)")
    gaps, pos = [], el["tag_end"]
    for k in kids:
        c = tree.els[k]
        gaps.append((pos, c["start"]))
        pos = c["close_end"] if c["close"] is not None else c["tag_end"]
    gaps.append((pos, el["close"]))
    runs = [(a, b) for a, b in gaps if text[a:b].strip()]
    if len(runs) > 1 or any("<" in text[a:b] for a, b in runs):
        raise PatchError(f"'{sel}' has {len(runs)} text runs: set the text of one element inside it")
    new = escape_html(value, quote=False)
    if not runs:
        if kids:
            raise PatchError(f"'{sel}' has no text run beside its children: edit the screen file")
        return el["tag_end"], el["close"], new
    a, b = runs[0]
    seg = text[a:b]
    return a + len(seg) - len(seg.lstrip()), a + len(seg.rstrip()), new


def _plain(s: str) -> str:
    """Text as the inspector compares it (inspector.js norm): control characters as spaces, whitespace collapsed."""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", s)).strip()


def apply_element_drafts(text: str, drafts: list[dict]) -> str:
    """A screen's text with a reader's element drafts in it, as its frame shows them (inspector.js applyDrafts): each
    {sel, tag, base, text} or {sel, tag, base, del: true} applies only where sel finds one element that still has that
    tag and base text; text is plain text, HTML-escaped. Every selector is looked up in the text as it is, and each edit
    replaces its own span, so a deletion doesn't shift another draft's CSS path; an edit inside a deleted element goes
    with it. A draft that doesn't apply is left out."""
    tree = _ScreenTree(text)
    edits = []
    for d in drafts:
        i = tree.find(d["sel"])
        if i is None or tree.els[i]["tag"] != d["tag"] or _plain(tree.els[i]["text"])[:1000] != d["base"]:
            continue
        try:
            edits.append(_element_edit(tree, i, d["sel"], None if d.get("del") else d["text"]))
        except PatchError:
            continue
    kept: list[tuple[int, int, str]] = []
    for e in sorted(edits, key=lambda e: (e[0], -e[1])):
        if not kept or e[0] >= kept[-1][1]:   # inside an earlier span (a deleted ancestor): already gone
            kept.append(e)
    for a, b, new in reversed(kept):
        text = text[:a] + new + text[b:]
    return text


def set_positions(board: dict, fields) -> list[str]:
    """Set x, y on the artboards {artboard id: [x, y] (null: unset, the board places it)} names; the ids changed."""
    if not isinstance(fields, dict) or not fields:
        raise PatchError("layout: --json takes {\"<artboard>\": [x, y], …}")
    arts = {a.get("id"): a for a in board.get("artboards") or [] if isinstance(a, dict)}
    for aid, v in fields.items():
        if aid not in arts:
            raise PatchError(f"no artboard '{aid}' on board '{board.get('id')}'")
        ok = isinstance(v, list) and len(v) == 2 and all(isinstance(n, (int, float)) and not isinstance(n, bool)
                                                         and math.isfinite(n) and abs(n) <= 100000 for n in v)
        if v is not None and not ok:
            raise PatchError(f"'{aid}': {_shown(v)} is no [x, y] of numbers within ±100000 (null unsets)")
    for aid, v in fields.items():
        if v is None:
            arts[aid].pop("x", None)
            arts[aid].pop("y", None)
        else:
            arts[aid]["x"], arts[aid]["y"] = (int(n) if float(n).is_integer() else n for n in v)
    return list(fields)


# the list --append adds to, per target kind (blocks: per block type)
APPEND_FIELD = {"doc": "sections", "section": "blocks", "item": "blocks"}
APPEND_BLOCK_FIELD = {"table": "rows", "canvas": "nodes", "diff": "comments", "checklist": "items", "steps": "items",
                      "files": "items", "cards": "items", "terms": "items", "board": "artboards"}


def _value(s: str):
    """A command-line value: JSON when it parses, else the string itself."""
    try:
        return json.loads(s)
    except ValueError:
        return s


def _merge(obj: dict, fields: dict) -> None:
    for k, v in fields.items():
        if v is None:
            obj.pop(k, None)
        else:
            obj[k] = v


def _step(cur, seg: str, path: str):
    """One segment of a --set path into cur: a dict's key, or a list's element whose id is seg, else index seg."""
    if isinstance(cur, dict):
        if seg not in cur:
            raise PatchError(f"--set {path}: no '{seg}' (there: {', '.join(cur) or 'nothing'})")
        return cur[seg]
    if isinstance(cur, list):
        for x in cur:
            if isinstance(x, dict) and x.get("id") == seg:
                return x
        if seg.isdigit() and int(seg) < len(cur):
            return cur[int(seg)]
        ids = [str(x["id"]) for x in cur if isinstance(x, dict) and "id" in x]
        raise PatchError(f"--set {path}: no '{seg}' in that list (" + (f"ids: {', '.join(ids)}" if ids else
                                                                       f"indexes 0-{len(cur) - 1}" if cur else "empty") + ")")
    raise PatchError(f"--set {path}: '{seg}' goes into a {_json_type(cur)}, which has no fields")


def set_path(obj, path: str, value) -> None:
    """--set a/b/c=value: walk a and b (dict keys; list element by id, else index), then set field c (null deletes;
    in a list c names an element: replaced, or removed by null)."""
    *walk, last = path.split("/")
    cur = obj
    for seg in walk:
        cur = _step(cur, seg, path)
    if isinstance(cur, list):
        el = _step(cur, last, path)
        i = next(i for i, x in enumerate(cur) if x is el)
        if value is None:
            del cur[i]
        else:
            cur[i] = value
    elif isinstance(cur, dict):
        _merge(cur, {last: value})
    else:
        raise PatchError(f"--set {path}: '{walk[-1] if walk else path}' is a {_json_type(cur)}, which has no fields")


def apply_patch(t: Target, sets: list[str], merge: str | None, append: str | None, delete: bool,
                at: int | None = None, move: int | None = None) -> None:
    if move is not None:
        if not isinstance(t.parent, list):
            raise PatchError(f"--move: a {t.kind} doesn't sit in a list")
        if not 0 <= move < len(t.parent):
            raise PatchError(f"--move {move}: the list has positions 0-{len(t.parent) - 1}")
        t.parent.insert(move, t.parent.pop(t.key))
        return
    if delete:
        if t.kind in ("doc", "meta"):
            raise PatchError(f"can't delete the {t.kind}")
        if isinstance(t.parent, dict) and t.key not in t.parent:
            raise PatchError(f"nothing to delete: no '{t.key}' there")
        del t.parent[t.key]
        return
    for s in sets:
        field, eq, v = s.partition("=")
        if not eq or not field:
            raise PatchError(f"--set '{s}': write field=value")
        if "/" in field:
            set_path(t.obj, field, _value(v))
        elif isinstance(t.obj, list):   # a table row: field is the cell index
            t.obj[_index(t.obj, field, "cell")] = _value(v)
        else:
            _merge(t.obj, {field: _value(v)})
    if merge is not None:
        v = _value(merge)
        if isinstance(t.obj, list) and isinstance(v, list):
            t.obj[:] = v
        elif isinstance(t.obj, dict) and isinstance(v, dict):
            _merge(t.obj, v)
        else:
            raise PatchError("--json takes an object to merge (a list replaces a table row)")
    if append is not None:
        if isinstance(t.obj, list):
            into = t.obj
        elif t.kind == "node":
            into = t.obj.setdefault("children", {}).setdefault("nodes", [])
        else:
            field = APPEND_BLOCK_FIELD.get(t.obj.get("type")) if t.kind == "block" else APPEND_FIELD.get(t.kind)
            if not field:
                raise PatchError(f"--append: a {t.obj.get('type') or t.kind} has no list to append to")
            into = t.obj.setdefault(field, [])
        if at is not None and not 0 <= at <= len(into):
            raise PatchError(f"--at {at}: the list has positions 0-{len(into)}")
        into.insert(len(into) if at is None else at, _value(append))


def code_check_lines(pins: dict) -> list[str]:
    """`--check-code`'s report: one line per pinned evidence entry (its state and why), then the stale ones' summary
    with the commands that re-record them (codepin.stale_md)."""
    out, stale = [], codepin.stale_owners(pins)
    for o in pins["owners"].values():
        for r in o["ev"]:
            if r:
                more = f": {', '.join(r['files'])}" if r["state"] == "stale" and r.get("files") else ""
                out.append(f"{'WARN  ' if r['state'] == 'stale' else 'code  '}{o['key']} '{r['label']}' {r['state']}: {r['reason']}{more}")
    n = len(stale)
    out.append(f"{n} check{' has' if n == 1 else 's have'} stale evidence" if n else
               "no stale evidence" if out else "no pinned evidence")
    if n:
        out.append(codepin.stale_md(pins).rstrip())
    return out


def pin_evidence(before: dict, doc: dict, target: dict | None, doc_path: Path, *, repo: Path | None = None,
                 paths: list[str] | None = None) -> list[dict]:
    """Stamp with the code revision now (codepin.stamp) each evidence entry this patch adds or changes that has no
    `pin`, and with target (a step or item, --pin) every entry of its own. paths narrows what they cover; without it,
    a re-pinned entry keeps its own. Returns the pins written."""
    seen = {json.dumps(e, sort_keys=True) for _, _, _, ev in codepin._evidence_owners(before) for e in ev or []}
    todo = [e for _, _, _, ev in codepin._evidence_owners(doc) if isinstance(ev, list) for e in ev
            if isinstance(e, dict) and "pin" not in e and json.dumps(e, sort_keys=True) not in seen]
    if target is not None:
        todo += [e for e in target.get("evidence") or [] if isinstance(e, dict) and all(e is not x for x in todo)]
    at, stamps, out = codepin.now_iso(), {}, []
    for e in todo:
        old = e.get("pin") if isinstance(e.get("pin"), dict) else {}
        cover = paths or (old.get("paths") if isinstance(old.get("paths"), list) else None)
        k = json.dumps(cover)
        if k not in stamps:
            stamps[k] = codepin.stamp(doc_path, repo=repo, paths=cover, at=at)
        e["pin"] = dict(stamps[k])
        out.append(e["pin"])
    return out


def next_rev(rev: str) -> str:
    """A -> B, Z -> AA, 3 -> 4, v1 -> v2, 09 -> 10; no rev yet -> A."""
    if not rev:
        return "A"
    m = re.fullmatch(r"(.*?)(\d+)", rev)
    if m:
        return m.group(1) + str(int(m.group(2)) + 1).zfill(len(m.group(2)))
    if re.fullmatch(r"[A-Za-z]+", rev):
        chars = list(rev.upper())
        i = len(chars) - 1
        while i >= 0 and chars[i] == "Z":
            chars[i] = "A"
            i -= 1
        if i < 0:
            chars.insert(0, "A")
        else:
            chars[i] = chr(ord(chars[i]) + 1)
        out = "".join(chars)
        return out if rev[-1].isupper() else out.lower()
    raise PatchError(f"can't bump rev '{rev}': set meta.rev yourself and pass --no-bump")


def cmd_patch(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="build.py patch", description="Change one object by its annotator key, bump meta.rev, "
                                 "validate, write and record the revision. Key forms: see `build.py --help`.")
    ap.add_argument("doc", type=Path)
    ap.add_argument("key", help="e.g. item:t412/tier-boundary, step:steps/0/s3, row:risks/0/2, meta, tldr, artboard:login")
    ap.add_argument("--set", action="append", default=[], metavar="FIELD=VALUE", help="set one field (JSON value, else a "
                    "string; null deletes); a/b/c=VALUE sets a nested field: dict keys, list elements by id, else index")
    ap.add_argument("--json", metavar="OBJ", help="merge these fields (null deletes one)")
    ap.add_argument("--append", metavar="VALUE", help="append to the target's list (items, rows, nodes, blocks, comments, artboards)")
    ap.add_argument("--at", type=int, metavar="N", help="with --append: insert at position N (0 = first) instead")
    ap.add_argument("--move", type=int, metavar="N", help="move the target to position N of the list it sits in")
    ap.add_argument("--delete", action="store_true", help="remove the target")
    ap.add_argument("--html", metavar="FILE", help="artboard: and el: keys: replace the screen file with FILE's text (- reads stdin)")
    ap.add_argument("--change", action="append", default=[], metavar="LINE", help="a line for `changes` (repeat for more)")
    ap.add_argument("--resolves", action="append", default=[], metavar="ID",
                    help="a reader comment this revision addresses, by the id the reply shows (repeat for more)")
    ap.add_argument("--no-bump", action="store_true", help="keep meta.rev: update the current revision in place")
    ap.add_argument("--pin", action="store_true", help="step: and item: keys: re-record every evidence entry's code "
                    "revision (after re-running its check); evidence a patch adds is pinned without it")
    ap.add_argument("--repo", type=Path, metavar="DIR", help="pin evidence to DIR's git repo (default: the doc's, else "
                    "the current folder's)")
    ap.add_argument("--paths", nargs="+", metavar="PATH", help="what the evidence covers: paths or globs from the repo "
                    "root (default: the whole repo; --pin keeps each entry's own)")
    ap.add_argument("--reply", metavar="MD", help="item:<checklist>/<item> and ann:<comment id> keys: answer the reader's "
                    "comment in its conversation: append {rev: the new meta.rev, md} to the item's `replies` (ann: to "
                    "the doc's `threads[<id>]`); one per call, block Markdown")
    ap.add_argument("--on", metavar="ID", help="with --reply on a question (an item with choices): the answer the reply is "
                    "about, an option id (or custom, the reader's Other); stored as the reply's `about`, the page marks "
                    "the reply On <that answer>. Without it, the reply is about the whole question")
    a = ap.parse_args(argv)
    ops = bool(a.set or a.json is not None or a.append is not None or a.delete or a.html is not None or a.pin
               or a.reply is not None or a.move is not None)
    if a.delete and (a.set or a.json is not None or a.append is not None or a.html is not None or a.pin or a.reply is not None):
        ap.error("--delete goes alone")
    if a.at is not None and a.append is None:
        ap.error("--at goes with --append")
    if a.move is not None and (a.delete or a.set or a.json is not None or a.append is not None or a.html is not None
                               or a.pin or a.reply is not None):
        ap.error("--move goes alone")
    if a.on is not None and a.reply is None:
        ap.error("--on goes with --reply")
    try:
        raw = a.doc.read_text(encoding="utf-8")
        doc = json.loads(raw)
    except (OSError, json.JSONDecodeError) as e:
        print(f"cannot read {a.doc}: {e}", file=sys.stderr)
        return 2
    before = copy.deepcopy(doc)
    before_screens = read_screens(before, a.doc)   # the screen text this patch may replace, read before it does
    a.key = a.key.strip().strip("`").strip()
    try:
        t = resolve_key(doc, a.key)
    except PatchError as e:
        print(f"patch: {e}", file=sys.stderr)
        return 2
    if a.reply is not None and t.kind not in ("item", "ann"):
        ap.error("--reply takes an item:<checklist>/<item> or ann:<comment id> key")
    if t.kind == "ann" and (a.reply is None or a.set or a.json is not None or a.append is not None or a.html is not None
                            or a.pin or a.repo or a.paths or a.on is not None):
        ap.error('an ann: key takes --reply "<answer>" (with --change, --resolves, --no-bump): the reply to that comment')
    on_screen = t.kind in ("artboard", "element", "link")
    if a.html is not None and t.kind not in ("artboard", "element"):
        ap.error("--html takes an artboard: or el: key")
    if t.kind == "link" and (a.json is not None or a.append is not None):
        ap.error("a link: key takes --set to=<artboard> / kind=<kind> / label=<text>, or --delete")
    if t.kind == "layout" and (a.set or a.append is not None or a.delete or a.json is None):
        ap.error("a layout: key takes --json '{\"<artboard>\": [x, y], …}'")
    if a.move is not None and t.kind in ("link", "element", "ann", "layout", "lsection", "field", "frame"):
        ap.error("--move takes a key whose object sits in a list (section:, block:, item:, row:, step:, artboard:, …)")
    if a.html is not None and is_icons(t.obj):
        ap.error("an icons artboard has no screen file: edit its layers in place, then patch it with --change")
    if a.html is not None and is_live(t.obj):
        ap.error("a live page has no screen file: edit the site's source (patch prints it), then patch it with --change")
    # an el: key changes the element in its screen file, never the artboard: only its text, or the element itself
    if t.kind == "element" and (a.json is not None or a.append is not None or any(s.partition("=")[0] != "text" for s in a.set)):
        ap.error("an el: key takes --set 'text=\"<text>\"' or --delete (--html replaces the whole screen file)")
    if t.kind == "element" and (a.set or a.delete) and (is_icons(t.obj) or is_live(t.obj) or listing.is_image_shot(t.obj)):
        for line in source_lines(doc, t.obj, a.key.partition(":")[2].partition("/")[2], a.doc):
            print(line, file=sys.stderr)
        ap.error("an icons artboard has no screen file: edit its layers in place, then patch it with --change" if is_icons(t.obj)
                 else "a live page has no screen file: edit the site's source, then patch it with --change" if is_live(t.obj)
                 else "an uploaded shot is a PNG: it has no element to change")
    if not ops and t.kind == "field":
        _, _, path = a.key.partition(":")
        loc, group, field = path.split("/", 2)
        v = t.obj.get(field)
        if group == "strings":
            print(f"{loc} caption {field}: {json.dumps(v, ensure_ascii=False) if v is not None else 'none (the shots show the default locale)'}")
        else:
            r = listing.text_rules(listing.load_rules(), group)[field]
            n = listing.text_count(v, r["unit"]) if isinstance(v, str) else 0
            print(f"{loc} {group} {r['label']}: {json.dumps(v, ensure_ascii=False) if v is not None else 'none'} "
                  f"({n} / {r['limit']} {r['unit']})")
        print(f"change it: build.py patch {a.doc} {shlex.quote(a.key)} --set {shlex.quote(field + '=<text>')}, or --delete")
        return 0
    if t.kind == "lsection":
        if ops:
            ap.error("a section: key prints the section: change its shots by their artboard: keys, its sets' order and "
                     "the sections shown by the listing's block: key")
        for line in listing.section_lines(doc, a.doc, t.selector):
            print(line)
        return 0
    if t.kind == "board" and not (a.set or a.json is not None or a.append is not None or a.delete or a.move is not None or a.html is not None):
        # a Region or drawing on the board itself, beside (or across) its screens: the reply's `Where:` line (changes.json:
        # the annotation's `where`) gives its box in board px and its part on each screen or page under it
        print(f"the board '{t.obj.get('id')}' itself ({len(t.obj.get('artboards') or [])} screens): a mark beside or across "
              "its screens; the reply's Where: line has its box in board px and its part on each screen or page under it")
        print(f"change those by their artboard: or el: keys (each patch takes --change), or the layout with layout:{t.obj.get('id')}")
        return 0
    if not ops and t.kind != "frame" and not (on_screen and a.change):
        if not on_screen:
            ap.error("give --set, --json, --append, --move or --delete")
        # where to make the change: the screen file (an icon: its layers; a live page: its URL), the element in it, and
        # on a website the source hints
        if is_icons(t.obj):
            layers = icon_layers(doc, a.doc).get(t.obj["id"], {})
            tile = a.key.partition("/")[2].split("/")[-1] if t.kind == "element" else ""
            used = icon_tile_layers(tile, layers, t.obj)
            print(f"{icon_dir(a.doc, t.obj)}/  layers: {', '.join(used)}" + (f"  (what tile {tile} is built from)"
                                                                            if tile in ICON_TILES else ""))
        else:
            sel = " ".join(f'[data-bd="{n}"]' for n in t.selector.split("/")) if t.kind == "link" and \
                EL_NAMES.match(t.selector or "") else t.selector
            image = listing.is_image_shot(t.obj)   # a storelisting's uploaded shot: a PNG, no element to edit
            where = f"live page {t.obj['url']}" if is_live(t.obj) else f"{a.doc.parent / t.obj['src']}" \
                if image else f"{a.doc.parent / screen_rel(a.doc, t.obj)}"
            print(where + (f"  {sel}" if sel and not image else ""))
        for line in source_lines(doc, t.obj, a.key.partition(":")[2].partition("/")[2] if t.kind == "element" else "", a.doc):
            print(line)
        for line in listing.reshoot_lines(doc, t.obj, a.doc, str(a.doc)) if listing.listing_of(doc) else []:
            print(line)
        if listing.is_image_shot(t.obj):
            return 0
        if is_live(t.obj):
            print(f"edit the source, then: build.py patch {a.doc} {shlex.quote(a.key)} --change '<what changed>'")
            return 0
        if t.kind == "link":
            tree = _ScreenTree(_read_text(a.doc.parent / screen_rel(a.doc, t.obj)) or "")
            i = tree.find(t.selector) if t.selector else None
            at = tree.els[i]["attrs"] if i is not None else None
            print(" ".join(f'{k}="{at[k]}"' for k in ("data-nav", "data-nav-label") if k in at)
                  if at and "data-nav" in at else "no link there yet" if at is not None
                  else "no such element: --set adds a hidden gesture link")
            print(f"change it: build.py patch {a.doc} {shlex.quote(a.key)} --set to=<artboard> --set kind=<kind> "
                  "--set label=<text>, or --delete")
            return 0
        how = "; or set its text with --set 'text=\"<text>\"', or remove it with --delete" if t.kind == "element" else ""
        print(f"edit it in place, then: build.py patch {a.doc} {shlex.quote(a.key)} --change '<what changed>'{how}")
        return 0
    html = None
    if a.html is not None:
        try:
            html = sys.stdin.read() if a.html == "-" else Path(a.html).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            print(f"cannot read {a.html}: {e}", file=sys.stderr)
            return 2
    screen_text = None   # a link: or el: key's new screen text
    pinned: list[dict] = []   # the evidence pins this patch writes
    if (a.pin or a.repo or a.paths) and t.kind in ("link", "element", "layout"):
        ap.error("--pin, --repo and --paths go with a key that records evidence (step:, item:, or one holding them)")
    try:
        if t.kind in ("link", "element") and (a.set or a.delete):
            old_text = _read_text(a.doc.parent / screen_rel(a.doc, t.obj))
            if old_text is None:
                raise PatchError(f"cannot read {a.doc.parent / screen_rel(a.doc, t.obj)}")
            if t.kind == "element":
                screen_text = element_patch(old_text, a.key.partition(":")[2].partition("/")[2], a.set, a.delete)
            else:
                screen_text, name = link_patch(old_text, t.selector, a.set, a.delete,
                                               {x.get("id") for x in _board_artboards(doc) if isinstance(x, dict)})
                t.selector = f'[data-bd="{name}"]' if name else t.selector
        elif t.kind == "layout":
            set_positions(t.obj, _value(a.json))
        elif t.kind not in ("link", "element", "ann"):
            apply_patch(t, a.set, a.json, a.append, a.delete, a.at, a.move)
            if a.pin and t.kind not in ("step", "item"):
                raise PatchError("--pin re-pins a step's or item's evidence: use a step: or item: key")
            pinned = pin_evidence(before, doc, t.obj if a.pin else None, a.doc, repo=a.repo, paths=a.paths)
            if (a.repo or a.paths or a.pin) and not pinned:
                raise PatchError("nothing to pin: this patch records no evidence" + ("" if a.pin else " (re-pin a step's or item's with --pin)"))
            if t.kind == "field":   # a reader's text replaces the string as human-written: no MT mark
                loc, group, field = a.key.partition(":")[2].split("/", 2)
                listing.mark_human(listing.listing_of(doc), loc, f"{group}.{field}")
        meta = doc.setdefault("meta", {})
        rev0 = str(meta.get("rev") or "")
        rev1 = rev0 if a.no_bump else next_rev(rev0)
        if a.reply is not None:   # stamped with the rev this patch writes, so the page places it among the reader's messages
            if not rev1:
                raise PatchError("the doc has no meta.rev: a reply records the rev it was written in (drop --no-bump)")
            if t.kind == "ann":
                if not isinstance(doc.setdefault("threads", {}), dict):
                    raise PatchError("doc.threads is not an object: {<comment id>: [{rev, md}]}")
                into = doc["threads"].setdefault(t.key, [])
            else:
                into = t.obj.setdefault("replies", [])
            if not isinstance(into, list):
                raise PatchError(f"{a.key}: its replies are not a list of {{rev, md}}")
            on = {}
            if a.on is not None:   # the answer the reply is about: an option of this question's, or custom (Other)
                choices = t.obj.get("choices") if isinstance(t.obj, dict) else None
                ids = [c["id"] for c in choices if isinstance(c, dict) and isinstance(c.get("id"), str)] if isinstance(choices, list) else []
                if not ids:
                    raise PatchError(f"--on names an answer: {a.key} is not a question (it has no choices)")
                if a.on not in ids + ["custom"]:
                    raise PatchError(f"--on {a.on}: not an answer of {a.key}; one of {', '.join(ids)}, or custom (the reader's Other)")
                on = {"about": a.on}
            into.append({"rev": rev1, "md": a.reply, **on})
    except PatchError as e:
        print(f"patch: {e}", file=sys.stderr)
        return 2
    resolves = [x.strip().strip("()`").strip() for x in a.resolves]
    if a.no_bump:
        if a.change:
            doc["changes"] = list(doc.get("changes") or []) + a.change
        if resolves:
            doc["resolves"] = list(dict.fromkeys(list(doc.get("resolves") or []) + resolves))
    else:
        meta.update(rev=rev1, date=dt.date.today().isoformat())
        doc["changes"] = a.change or [f"Re-recorded the evidence of `{a.key}`." if a.pin and not (a.set or a.json or a.append)
                                      else f"Replied on `{a.key}`." if a.reply is not None and not (a.set or a.json or a.append)
                                      else f"Updated `{a.key}`."]
        if resolves:
            doc["resolves"] = list(dict.fromkeys(resolves))
        else:
            doc.pop("resolves", None)
    # screen files change before validate, which lints them; undone when the patch fails
    written: list[tuple[Path, str | None]] = []
    screen = None
    if t.kind in ("artboard", "element", "frame", "link") and not (a.delete and t.kind == "artboard") and not is_icons(t.obj) \
            and not is_live(t.obj):
        screen = a.doc.parent / screen_rel(a.doc, t.obj)
    if screen and (html is not None or screen_text is not None or (t.kind == "frame" and not screen.exists())):
        written.append((screen, _read_text(screen) if screen.exists() else None))
        screen.parent.mkdir(parents=True, exist_ok=True)
        screen.write_text(html if html is not None else screen_text if screen_text is not None else stub_screen(t.obj),
                          encoding="utf-8")

    def undo() -> None:
        for f, old in written:
            if old is None:
                f.unlink(missing_ok=True)
            else:
                f.write_text(old, encoding="utf-8")
    rep = validate(doc, a.doc)
    # a storelisting's store-rule errors block a patch only when it brings them: one fix at a time stays possible
    had = set(validate(before, a.doc, write_cache=False).store) if rep.store else set()
    bad = [e for e in rep.errors if e not in rep.store or e not in had]
    if bad:
        undo()
        for line in bad:
            print(line, file=sys.stderr)
        print(f"patch: {len(bad)} error(s); {a.doc} not written", file=sys.stderr)
        return 1
    try:
        if rev0 and not a.no_bump:   # the version this patch replaces stays its own revision
            sync_history(a.doc, before, keep_screens=True, texts=before_screens)
    except HistoryError as e:
        undo()
        print(e, file=sys.stderr)
        return 1
    write_doc(a.doc, doc)
    try:
        history, _ = sync_history(a.doc, doc)
    except HistoryError as e:
        print(e, file=sys.stderr)
        return 1
    for line in prune_diff_cache(doc, history, a.doc):
        print(line, file=sys.stderr)
    # only the warnings this patch introduced
    old = set(validate(before, a.doc, write_cache=False).warnings)
    for line in rep.warnings + rep.store:
        if line not in old:
            print(line, file=sys.stderr)
    if rep.store:
        print(f"{len(rep.store)} store-rule error(s) remain: build.py {shlex.quote(str(a.doc))} --check lists them", file=sys.stderr)
    # a live page shows the site as it is now: the revision this patch replaces keeps how it looked only in a snapshot
    if rev0 and rev0 != rev1:
        shot = snapshot_index(a.doc).get(rev0, {})
        missing = [p for p in live_pages(before) if p not in shot]
        if missing:
            print(f"WARN  rev {rev0} has no snapshot of live page{'s' if len(missing) > 1 else ''} {', '.join(missing)}: "
                  f"the doc shows a placeholder for it from now on. Before editing the site for the next change, record "
                  f"the current rev: serve.py snapshot {shlex.quote(str(a.doc))} (sending feedback from the page records "
                  f"the pages it shows)", file=sys.stderr)
    done = ("deleted" if a.delete else "moved" if a.move is not None else "added" if t.kind == "frame"
            else "replied" if a.reply is not None and not (a.set or a.json is not None or a.append is not None) else "updated")
    print(f"rev {rev0 or '-'} → {rev1}; {a.key} {done}")
    if pinned:
        p, n = pinned[0], len(pinned)
        what = f"{n} evidence entr{'y' if n == 1 else 'ies'}"
        where = "the doc's repo" if p.get("repo", "").startswith(".") else f"repo {p.get('repo')}"
        print(f"pinned {what} to {where} at {p['commit'][:7]}" + (" + uncommitted changes" if p.get("dirty") else "")
              if p.get("commit") else f"{what} unpinned: {p.get('reason')}")
    if screen:
        print(f"screen: {screen}" + (f"  {t.selector}" if t.selector else "")
              + ("  (a stub: write the requested screen there)" if t.kind == "frame" and written else ""))
    elif a.delete and t.kind == "artboard" and not is_live(t.obj):
        left = f"{icon_dir(a.doc, t.obj)}/" if is_icons(t.obj) else a.doc.parent / screen_rel(a.doc, t.obj)
        print(f"left {left}: delete it if nothing uses it (the history keeps its text)")
    if rev0 and rev0 != rev1:
        try:   # the link the reader needs, when the doc is under a registered folder
            import serve
            url = serve.url_for(Path(a.doc))
            if url:
                print(f"send the reader: {serve.base()}{url}?diff={rev0}")
        except Exception:
            pass
    # a shared doc: one line on its link (shares.json and gist-budget.json only, no gh call): it stays at its rev until
    # the user updates the share
    import share
    line = share.patch_line(Path(a.doc))
    if line:
        print(line)
    return 0


def _card_notes(notes) -> str:
    """A card row's notes: text, or a list of text and value collections (a set sorted, others in order) joined a|b|c;
    a callable is called first."""
    if isinstance(notes, str):
        return notes
    out = []
    for p in notes if isinstance(notes, list) else [notes]:
        p = p() if callable(p) else p
        out.append(p if isinstance(p, str) else "|".join(sorted(p) if isinstance(p, (set, frozenset)) else p))
    return "".join(out)


def schema_index() -> str:
    """`build.py schema` with no name: the block types with their purpose, then the parts and the doc types."""
    w = max(map(len, BLOCK_TYPES))
    blocks = [f"  {t:<{w}}  {card[0]}" for t, card in SCHEMA_CARDS.items() if t in BLOCK_TYPES]
    parts = [t for t in SCHEMA_CARDS if t not in BLOCK_TYPES]
    return "\n".join(["block types (build.py schema <type>: its fields and an example):", *blocks,
                      f"parts: {' '.join(parts)}",
                      f"doc types (build.py schema <type>: its required blocks and sections): {' '.join(sorted(DOC_TYPES))}"])


def schema_card(name: str) -> str | None:
    """`build.py schema NAME`: a block type's or part's card from SCHEMA_CARDS (purpose, a row per field, a minified
    example), or a doc type's contract and skeleton sections; None for a name that is neither."""
    if name in DOC_TYPES:
        return _type_card(name)
    if name not in SCHEMA_CARDS:
        return None
    purpose, fields, example = SCHEMA_CARDS[name]
    rows = ["  ".join(filter(None, (f, t, req, _card_notes(n)))) for f, t, req, n in fields]   # unpadded: fewer tokens
    return "\n".join([f"{name}: {purpose}", *rows, "e.g. " + json.dumps(example, ensure_ascii=False, separators=(",", ":"))])


def _type_card(t: str) -> str:
    """A doc type's card: what check_contract asks of it (probed on a doc without blocks, and on one whose board has no
    artboards), its other rules, and the sections `build.py new` writes from its skeleton."""
    needs = check_contract({"meta": {"type": t}, "sections": []})
    if t in BOARD_TYPES:
        blocks = [{"type": "board", "artboards": []}] + ([{"type": "listing"}] if t == "storelisting" else [])
        needs += check_contract({"meta": {"type": t}, "sections": [{"blocks": blocks}]})
    needs = [re.sub(r" \(it has \d+\)$", "", n) for n in needs]
    rule = {"review": f"every finding (an item with choices) has state {'|'.join(FINDING_SIZES)}; meta.review "
                      f"{'|'.join(REVIEW_OF)} (new review --of) names the send key",
            "presentation": 'every artboard has device "slide"', "website": 'every artboard has device "page"',
            "storelisting": f"every artboard has device {'|'.join(listing.SHOT_DEVICES)}"}.get(t)
    skel = json.loads((SKELETONS / f"{t}.json").read_text(encoding="utf-8"))
    rows = [f"  {s.get('id')} · {s.get('title')} · "
            + ", ".join(" ".join(filter(None, (b.get("type"), b.get("id")))) for b in s.get("blocks") or [])
            for s in skel.get("sections") or []]
    shapes = sorted(p.stem[len(t) + 1:] for p in SKELETONS.glob(f"{t}-*.json"))
    return "\n".join([f"{t}: " + ("; ".join(needs + ([rule] if rule else [])) or "no required blocks"),
                      f"doc: {', '.join(DOC_REQUIRED)} required; meta.type \"{t}\"",
                      f"build.py new {t} <out> writes (section id · title · blocks):", *rows,
                      *([f"other shapes: --shape {' | '.join(shapes)}"] if shapes else []),
                      f"layout: types/{t}.md; fields: build.py schema <block>"])


def cmd_schema(argv: list[str]) -> int:
    """`build.py schema [NAME]`: print a block type's, a part's or a doc type's card, or with no NAME the list of them."""
    ap = argparse.ArgumentParser(prog="build.py schema", description=cmd_schema.__doc__)
    ap.add_argument("name", nargs="?", help="a block type (checklist), a part (item, node) or a doc type (plan)")
    a = ap.parse_args(argv)
    if not a.name:
        print(schema_index())
        return 0
    card = schema_card(a.name)
    if card is None:
        print(f"no card '{a.name}': one of {', '.join(list(SCHEMA_CARDS) + sorted(DOC_TYPES))}", file=sys.stderr)
        return 2
    print(card)
    return 0



def cmd_from_md(argv: list[str]) -> int:
    """`build.py from-md`: a Markdown plan as a plan doc, built like any doc. An existing out keeps its id and takes
    the next rev (a number one higher, else rev+'.1'), with --change lines (default: re-imported) as its changes."""
    ap = argparse.ArgumentParser(prog="build.py from-md", description="Import a Markdown plan as a bluedoc plan and build it.")
    ap.add_argument("plan", type=Path, help="the Markdown plan")
    ap.add_argument("out", type=Path, help="the <name>.bluedoc.json to write; its name becomes the doc id")
    ap.add_argument("--org", default="", help="meta.org (default: the project folder's name)")
    ap.add_argument("--project", type=Path, help="the folder whose files the plan names (default: the current one)")
    ap.add_argument("--change", action="append", default=[], help="a line for `changes` when out exists (repeatable)")
    a = ap.parse_args(argv)
    import mdplan
    try:
        text = a.plan.read_text(encoding="utf-8")
    except OSError as e:
        print(f"cannot read {a.plan}: {e}", file=sys.stderr)
        return 2
    project = (a.project or Path.cwd()).resolve()
    doc = mdplan.from_markdown(text, stem=doc_stem(a.out), project_dir=project, org=a.org or project.name,
                               plan_file=str(a.plan))
    if a.out.is_file():
        try:
            old = json.loads(a.out.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            print(f"cannot read {a.out}: {e}", file=sys.stderr)
            return 2
        rev = str((old.get("meta") or {}).get("rev") or "0")
        doc["id"] = old.get("id") or doc["id"]
        doc["meta"]["rev"] = str(int(rev) + 1) if rev.isdigit() else rev + ".1"
        doc["changes"] = a.change or ["Re-imported from the Markdown plan."]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    write_doc(a.out, doc)
    print(f"wrote {a.out} (plan, rev {doc['meta']['rev']})", file=sys.stderr)
    return main([str(a.out)])


def cmd_export(argv: list[str]) -> int:
    """`build.py export`: write DOC's shareable file next to it, chosen by its type: a presentation's deck (--deck,
    html or pdf), a storelisting's listing (--listing, zip, folders, pdf or html), any other doc's standalone page
    (-o, html). FORMAT defaults to the first of those; the file is <stem>.<html|pdf|zip>."""
    ap = argparse.ArgumentParser(prog="build.py export", description=cmd_export.__doc__)
    ap.add_argument("doc", type=Path)
    ap.add_argument("format", nargs="?", help="html, pdf, zip or folders, as the doc's type allows")
    a = ap.parse_args(argv)
    try:
        doc = json.loads(a.doc.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"cannot read {a.doc}: {e}", file=sys.stderr)
        return 2
    kind = doc_type(doc.get("meta") if isinstance(doc, dict) and isinstance(doc.get("meta"), dict) else {})
    flag, formats = {"presentation": ("--deck", ("html", "pdf")),
                     "storelisting": ("--listing", ("zip", "folders", "pdf", "html"))}.get(kind, ("-o", ("html",)))
    fmt = a.format or formats[0]
    if fmt not in formats:
        ap.error(f"a {kind} doc exports as {', '.join(formats)}, not {fmt}")
    out = a.doc.with_name(f"{doc_stem(a.doc)}.{'zip' if fmt == 'folders' else fmt}")
    code = main([str(a.doc), flag, str(out)] + (["--format", fmt] if flag != "-o" else []))
    if code == 0:
        print(out)
    return code


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["new"]:
        return cmd_new(argv[1:])
    if argv[:1] == ["patch"]:
        return cmd_patch(argv[1:])
    if argv[:1] == ["get"]:
        return cmd_get(argv[1:])
    if argv[:1] == ["migrate"]:
        return cmd_migrate(argv[1:])
    if argv[:1] == ["schema"]:
        return cmd_schema(argv[1:])
    if argv[:1] == ["from-md"]:
        return cmd_from_md(argv[1:])
    if argv[:1] == ["export"]:
        return cmd_export(argv[1:])
    if argv[:1] == ["l10n"]:
        return cmd_l10n(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("doc", type=Path)
    ap.add_argument("-o", "--out", type=Path, help="also write a standalone HTML file (for sharing; serve.py renders the JSON directly)")
    ap.add_argument("--deck", type=Path, metavar="OUT", help="presentation only: also write the deck as one HTML file that "
                    "plays its slides offline (Export to… HTML) or, as OUT.pdf, a PDF of one 16:9 page per slide (Export "
                    "to… PDF; needs Chrome or Chromium, BLUEDOC_CHROME)")
    ap.add_argument("--listing", type=Path, metavar="OUT", help="storelisting only: also write the listing as OUT.zip, the "
                    "fastlane layout of every shot and asset at its store size with manifest.json (--format folders: "
                    "the same files in plain folders by store, locale and device, with README.txt), OUT.pdf, the "
                    "listing for review, or OUT.html, one file with both platform pages (zip and pdf need Chrome, "
                    "BLUEDOC_CHROME)")
    ap.add_argument("--format", choices=("html", "pdf", "zip", "folders"),
                    help="--deck's or --listing's format (default: OUT's extension); folders: --listing's plain ZIP")
    ap.add_argument("--platform", help="--listing's ZIP: one platform only (play, appstore)")
    ap.add_argument("--locale", help="--listing's ZIP: one locale only")
    ap.add_argument("--check", action="store_true", help="validate and lint only; write nothing (history, diff cache)")
    ap.add_argument("--strict", action="store_true", help="fail on lint warnings")
    ap.add_argument("--template", type=Path, default=TEMPLATE)
    ap.add_argument("--no-history", action="store_true", help="don't read or write <doc>.history.json")
    ap.add_argument("--show-rev", metavar="REV", help="print that revision from the history as JSON and exit")
    ap.add_argument("--check-code", action="store_true", help="compare each pinned evidence entry with its repo now "
                    "(current, moved, stale, unknown), list the stale ones, and show it in -o's page")
    ap.add_argument("--repo", type=Path, metavar="DIR", help="--check-code: compare every pin with DIR's repo")
    a = ap.parse_args(argv)
    hpath = history_path(a.doc)
    if a.show_rev is not None:
        try:
            h = load_history(hpath)
        except (OSError, ValueError, json.JSONDecodeError) as e:
            print(f"cannot read {hpath}: {e}", file=sys.stderr)
            return 2
        entry = next((e for e in h["revs"] if e["rev"] == a.show_rev), None)
        if not entry:
            print(f"no rev {a.show_rev} in {hpath}; have: {', '.join(e['rev'] for e in h['revs']) or 'none'}", file=sys.stderr)
            return 2
        print(json.dumps(restore(h, entry), ensure_ascii=False, indent=2))
        return 0
    try:
        doc = json.loads(a.doc.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"cannot read {a.doc}: {e}", file=sys.stderr)
        return 2
    if not a.check:
        migrate_layout(a.doc)   # an older pretty-printed doc becomes minified; content and history unchanged
    kind = doc_type(doc.get("meta") if isinstance(doc, dict) and isinstance(doc.get("meta"), dict) else {})
    if a.format and not (a.deck or a.listing):
        ap.error("--format goes with --deck or --listing")
    if (a.platform or a.locale) and not a.listing:
        ap.error("--platform and --locale go with --listing")
    if a.deck and kind != "presentation":
        print(f"--deck: only a presentation exports as a deck, not a doc of type {kind} ({a.doc})", file=sys.stderr)
        return 2
    if a.listing and kind != "storelisting":
        print(f"--listing: only a storelisting exports as a listing, not a doc of type {kind} ({a.doc})", file=sys.stderr)
        return 2
    suffix = (a.deck or a.listing or Path()).suffix.lower()
    fmt = a.format or ("pdf" if suffix == ".pdf" else "html" if suffix in (".html", ".htm") or a.deck else "zip")
    if a.deck and fmt in ("zip", "folders"):
        ap.error("--deck writes html or pdf")
    zips = fmt in ("zip", "folders")
    if a.listing and not zips and (a.platform or a.locale):
        ap.error("--platform and --locale narrow the ZIP only")
    chrome = _serve().find_chrome() if (fmt == "pdf" or zips) and (a.deck or a.listing) else None
    if (a.deck or a.listing) and (fmt == "pdf" or zips) and not chrome:
        print(f"--{'deck' if a.deck else 'listing'}: {_serve().DECK_PDF_NEEDS if a.deck else _serve().LISTING_NEEDS}", file=sys.stderr)
        return 1
    rep = validate(doc, a.doc, write_cache=not a.check)
    for line in rep.errors + rep.warnings:
        print(line, file=sys.stderr)
    print(f"{len(rep.errors)} error(s), {len(rep.warnings)} warning(s)", file=sys.stderr)
    # a storelisting's store-rule errors fail the build (exit 1) but leave it recordable and exportable for review
    if rep.blocking or (a.strict and rep.warnings) or (rep.errors and a.check):
        return 1
    if a.repo and not a.check_code:
        ap.error("--repo goes with --check-code")
    pins = None
    if a.check_code:
        pins = codepin.evaluate(doc, a.doc, repo=a.repo) or {"file": a.doc.name, "owners": {}}
        for line in code_check_lines(pins):
            print(line, file=sys.stderr)
    if a.check:
        return 0
    history = None
    if not a.no_history:
        try:
            history, log = sync_history(a.doc, doc)
        except HistoryError as e:
            print(e, file=sys.stderr)
            return 1
        print(log, file=sys.stderr)
        for line in prune_diff_cache(doc, history, a.doc):
            print(line, file=sys.stderr)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        page = standalone(doc, a.doc, history, a.template.read_text(encoding="utf-8"), pins=pins)
        a.out.write_text(page, encoding="utf-8")
        size = a.out.stat().st_size
        print(f"wrote {a.out} ({size // 1024} KB)", file=sys.stderr)
        if size > MAX_STANDALONE_BYTES:
            print(f"WARN  {a.out}: {size / 1048576:.1f} MB (> {MAX_STANDALONE_BYTES // 1048576} MB): each screen carries its "
                  "kit inline; share the JSON and serve.py instead, or use fewer or plain-kit screens", file=sys.stderr)
    if a.deck:
        serve = _serve()
        try:
            deck = serve.deck_html(doc, a.doc)
        except serve.DeckError as e:
            print(f"--deck: {e}", file=sys.stderr)
            return 1
        if fmt == "pdf":
            try:
                deck = serve.deck_pdf(deck, chrome)
            except (OSError, RuntimeError) as e:
                print(f"--deck: Chrome couldn't print the deck: {e}", file=sys.stderr)
                return 1
        a.deck.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(deck, bytes):
            a.deck.write_bytes(deck)
        else:
            a.deck.write_text(deck, encoding="utf-8")
        print(f"wrote {a.deck} ({a.deck.stat().st_size // 1024} KB, {len(serve.deck_slides(doc))} slides)", file=sys.stderr)
    if a.listing:
        serve = _serve()
        a.listing.parent.mkdir(parents=True, exist_ok=True)
        try:
            if zips:
                tmp = a.listing.with_name(a.listing.name + ".part")
                try:
                    m = serve.listing_zip(doc, a.doc, tmp, chrome, platform=a.platform, locale=a.locale,
                                          layout="folders" if fmt == "folders" else "fastlane")
                    os.replace(tmp, a.listing)
                finally:
                    tmp.unlink(missing_ok=True)
                pngs = [f for f in m["files"] if f["path"].endswith(".png")]
                what = f"{len(pngs)} PNGs, {len(m['files']) - len(pngs)} text files, {'README.txt, ' if fmt == 'folders' else ''}manifest.json"
            else:
                html = serve.listing_html(doc, a.doc)
                if fmt == "pdf":
                    a.listing.write_bytes(serve.listing_pdf(html, chrome))
                else:
                    a.listing.write_text(html, encoding="utf-8")
                what = fmt.upper()
        except serve.ListingError as e:
            print(f"--listing: {e}", file=sys.stderr)
            return 1
        except (OSError, RuntimeError) as e:
            print(f"--listing: Chrome couldn't render the listing: {e}", file=sys.stderr)
            return 1
        for w in serve.listing_warnings(doc, fmt):
            print(f"WARN  --listing: {w}", file=sys.stderr)
        print(f"wrote {a.listing} ({a.listing.stat().st_size // 1024} KB: {what})", file=sys.stderr)
    if not a.out and not a.deck and not a.listing:
        print(f"view: python3 {HERE / 'serve.py'} open {a.doc}", file=sys.stderr)
    return 1 if rep.errors else 0


def cmd_l10n(argv: list[str]) -> int:
    """`build.py l10n`: a storelisting's translations (listing.l10n_*). --export prints, as JSON, the strings a
    locale lacks or whose default-locale text changed since its translation, each with its limit and the shots that
    show it. --import merges a JSON file of {MT key: text}, refusing it whole when a string is over its limit (with
    its count); --mt marks them machine-translated. --accept clears the MT marks of the keys the reader accepted. An
    import or accept bumps the rev and records it, as `patch` does."""
    ap = argparse.ArgumentParser(prog="build.py l10n", description=cmd_l10n.__doc__)
    ap.add_argument("doc", type=Path)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--export", metavar="LOCALE", help="print the strings LOCALE lacks or whose source changed, as JSON")
    g.add_argument("--import", dest="imp", nargs=2, metavar=("LOCALE", "FILE"), help="merge FILE's {key: text} into LOCALE")
    g.add_argument("--accept", nargs="+", metavar="LOCALE KEY", help="clear the MT marks of these keys in LOCALE")
    ap.add_argument("--mt", action="store_true", help="--import: the strings are machine-translated (MT badges until accepted)")
    ap.add_argument("--change", action="append", default=[], metavar="LINE", help="a line for `changes` (repeat for more)")
    ap.add_argument("--resolves", action="append", default=[], metavar="ID", help="a reader comment or draft this addresses")
    ap.add_argument("--no-bump", action="store_true", help="keep meta.rev: update the current revision in place")
    a = ap.parse_args(argv)
    if a.mt and not a.imp:
        ap.error("--mt goes with --import")
    try:
        raw = a.doc.read_text(encoding="utf-8")
        doc = json.loads(raw)
    except (OSError, json.JSONDecodeError) as e:
        print(f"cannot read {a.doc}: {e}", file=sys.stderr)
        return 2
    lb = listing.listing_of(doc)
    if lb is None:
        print("l10n: no listing block: l10n is a storelisting's", file=sys.stderr)
        return 2
    rules = listing.load_rules()
    if a.export:
        try:
            out = listing.l10n_export(doc, a.doc, a.export, rules)
        except ValueError as e:
            print(f"l10n: {e}", file=sys.stderr)
            return 2
        print(json.dumps({"doc": str(a.doc), **out}, ensure_ascii=False, indent=1))
        print(f"{len(out['strings'])} string(s) to translate into {a.export}; then: build.py l10n {shlex.quote(str(a.doc))} "
              f"--import {a.export} <file.json> --mt", file=sys.stderr)
        return 0
    before = copy.deepcopy(doc)
    before_screens = read_screens(before, a.doc)
    if a.imp:
        loc, path = a.imp
        try:
            entries = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            print(f"cannot read {path}: {e}", file=sys.stderr)
            return 2
        problems = listing.l10n_import(listing.listing_of(doc), loc, entries, rules, mt=a.mt)
        change = f"Imported {len(entries) if isinstance(entries, dict) else 0} {loc} strings" + (" (machine-translated)" if a.mt else "")
    else:
        loc, keys = a.accept[0], a.accept[1:]
        problems = listing.l10n_accept(listing.listing_of(doc), loc, keys)
        change = f"Accepted {len(keys)} machine-translated {loc} string{'' if len(keys) == 1 else 's'}"
    if problems:
        for p in problems:
            print(f"l10n: {p}", file=sys.stderr)
        print(f"l10n: {len(problems)} problem(s); {a.doc} not written", file=sys.stderr)
        return 1
    meta = doc.setdefault("meta", {})
    rev0 = str(meta.get("rev") or "")
    rev1 = rev0 if a.no_bump else next_rev(rev0)
    resolves = [x.strip().strip("()`").strip() for x in a.resolves]
    if a.no_bump:
        doc["changes"] = list(doc.get("changes") or []) + (a.change or [change])
        if resolves:
            doc["resolves"] = list(dict.fromkeys(list(doc.get("resolves") or []) + resolves))
    else:
        meta.update(rev=rev1, date=dt.date.today().isoformat())
        doc["changes"] = a.change or [change]
        if resolves:
            doc["resolves"] = list(dict.fromkeys(resolves))
        else:
            doc.pop("resolves", None)
    rep = validate(doc, a.doc)
    had = set(validate(before, a.doc, write_cache=False).store) if rep.store else set()
    bad = [e for e in rep.errors if e not in rep.store or e not in had]
    if bad:
        for line in bad:
            print(line, file=sys.stderr)
        print(f"l10n: {len(bad)} error(s); {a.doc} not written", file=sys.stderr)
        return 1
    try:
        if rev0 and not a.no_bump:
            sync_history(a.doc, before, keep_screens=True, texts=before_screens)
        write_doc(a.doc, doc)
        sync_history(a.doc, doc)
    except HistoryError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"rev {rev0 or '-'} → {rev1}; {change.lower()[0] + change[1:]}")
    if rep.store:
        print(f"{len(rep.store)} store-rule error(s) remain: build.py {shlex.quote(str(a.doc))} --check lists them", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
