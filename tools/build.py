"""Build the dashboard from data/, site/ and i18n/.

    python3 tools/build.py                            public multi-locale site into build/public
    python3 tools/build.py --default-locale zh-CN     put zh-CN at site root, other locales in subpaths
    python3 tools/build.py --locale zh-CN             single-locale build into build/public
    python3 tools/build.py --private                  everything, with unpublished starts, into build/private

Only boards marked "visibility": "public" can reach the public build; the
script refuses to write it if anything else would end up there.
"""

import csv
import hashlib
import html
import io
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from ant import STEP, walk
from i18n import Translator, available_locales, load_registry

ROOT = Path(__file__).resolve().parents[1]
DATA, SITE = ROOT / "data", ROOT / "site"
REPO = "https://github.com/Aether-254/langton-zh"
SITE_URL = "https://langton.abnt.it/"
THREAD = "https://github.com/nasqret/langton/issues/1"  # where everybody can talk
FACING = ["north", "east", "south", "west"]
WORDS = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen "
         "Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen Twenty").split()
DOUBLE_LAPS = 12
T_TAG_RE = re.compile(r"\{\{(tr?):([a-zA-Z0-9_.-]+)\}\}")

_DEFAULT_TR = None


def _tr(tr=None):
    global _DEFAULT_TR
    if tr is not None:
        return tr
    if _DEFAULT_TR is None:
        _DEFAULT_TR = Translator("en")
    return _DEFAULT_TR


def e(text):
    return html.escape(str(text), quote=True)


def num(n, tr=None):
    return _tr(tr).num(n)


def minus(text):
    return str(text).replace("-", "−")


def words(n, tr=None):
    return _tr(tr).words(n)


def when(iso):
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")


def day(iso, year=True, tr=None):
    return _tr(tr).day(iso, year=year)


def link(url, label):
    return f'<a href="{e(url)}">{e(label)}</a>'


def load(private=False, tr=None, asset_prefix=""):
    tr = _tr(tr)
    boards = json.loads((DATA / "boards.json").read_text(encoding="utf-8"))["boards"]
    boards = [b for b in boards if private or b["visibility"] == "public"]
    boards.sort(key=lambda b: (b["count"], b["published"] or "9"))
    boards = tr.overlay_boards(boards)
    for b in boards:
        cert = json.loads((DATA / "certificates" / f"{b['id']}.json").read_text(encoding="utf-8"))
        b["facts"], b["without"] = cert["facts"], cert["without"]
        f = b["facts"]
        b["end"] = f["from"] + DOUBLE_LAPS * f["lap"] + 512 * DOUBLE_LAPS * (DOUBLE_LAPS - 1) // 2
        steps = [
            (0, tr.t("chapters.start")),
            (f["settles"], tr.t("chapters.settles", step=tr.num(f["settles"]))),
            (f["from"], tr.t("chapters.check_begins", step=tr.num(f["from"]))),
            (b["end"], tr.t("chapters.twelve_laps", step=tr.num(b["end"]))),
        ]
        if f["settles"] == 0:
            steps[1] = (200, tr.t("chapters.from_start"))
        b["chapters"] = [
            {"step": s, "label": t, "image": f"{asset_prefix}img/{b['id']}-{i}.png"}
            for i, (s, t) in enumerate(steps)
        ]
    return boards


def seed_svg(b, attrs='aria-hidden="true"', fill="currentColor"):
    """The black squares of a start and the ant, fitted into a square."""
    xs = [x for x, _ in b["black"]] + [b["ant"][0]]
    ys = [y for _, y in b["black"]] + [b["ant"][1]]
    side = max(max(xs) - min(xs), max(ys) - min(ys)) + 1
    ox = min(xs) - (side - (max(xs) - min(xs) + 1)) / 2
    oy = max(ys) + (side - (max(ys) - min(ys) + 1)) / 2
    path = "".join(f"M{x - ox:g} {oy - y:g}h1v1h-1z" for x, y in b["black"])
    ax, ay = b["ant"][0] - ox + 0.5, oy - b["ant"][1] + 0.5
    ant = (f'<path d="M0-.42.36.36 0 .18-.36.36z" fill="#c1121c" '
           f'transform="translate({ax:g} {ay:g}) rotate({90 * b["heading"]})"/>') if side < 30 else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side:g} {side:g}" {attrs}>'
            f'<path fill="{fill}" d="{path}"/>{ant}</svg>')


# --- a start for every number -----------------------------------------------------

BASE = "12"                                 # the start whose walk backwards passes through every number
BACK, HIGHEST = 1500, 210                   # what the picture shows: steps back, black squares
PLOT = (46, 14, 578, 372)                   # left, top, width, height


def backwards(board, steps):
    """The number of black squares 0, 1, 2, ... steps before a start.

    An ant that starts one square behind and faces the other way undoes the walk step by step,
    so its boards are the earlier boards.
    """
    (x, y), h = board["ant"], board["heading"]
    turns = walk(board["black"], (x - STEP[h][0], y - STEP[h][1]), (h + 2) % 4, steps)[0]
    counts = [len(board["black"])]
    for left in turns:
        counts.append(counts[-1] + (-1 if left else 1))
    return counts


def climb(boards, tr=None):
    """The number of black squares on the way back, as a line. A script adds the slider and the board."""
    tr = _tr(tr)
    counts = backwards(next(b for b in boards if b["id"] == BASE), BACK)
    left, top, wide, high = PLOT

    def spot(t, n):
        return f"{left + wide * t / BACK:.1f} {top + high * (1 - n / HIGHEST):.1f}"

    lines = "".join(f'<path class="grid" d="M{spot(0, n)}L{spot(BACK, n)}"/><text x="{left - 8}" y="{spot(0, n).split()[1]}" dy="5" text-anchor="end">{n}</text>'
                    for n in (0, 50, 100, 150, 200))
    ticks = "".join(
        f'<text x="{spot(t, 0).split()[0]}" y="{top + high + 24}" text-anchor="{"end" if t == BACK else "middle"}"'
        f'{" class=\"mid\"" if t == 1000 else ""}>'
        f'{e(tr.t("every.climb_steps_back", n=tr.num(t))) if t == BACK else tr.num(t)}</text>'
        for t in (0, 500, 1000, 1500)
    )
    x, y = spot(1425, 77).split()
    aria = tr.t("every.climb_aria", start=counts[0], back=tr.num(BACK), end=counts[-1])
    return (f'<svg id="climb" viewBox="0 0 640 432" role="img" data-plot="{left} {top} {wide} {high} {BACK} {HIGHEST}" '
            f'aria-label="{e(aria)}">'
            f'{lines}{ticks}<path class="line" d="M{"L".join(spot(t, n) for t, n in enumerate(counts))}"/>'
            f'<text class="said" x="{x}" y="{y}" text-anchor="end">{tr.te("every.climb_rate")}</text><g id="climbed" hidden><path d="M0 0V999"/><circle r="6"/></g></svg>')


# --- pieces of the page ----------------------------------------------------------

SIGN = 5               # so many of the smallest starts stand on the sign


def sign(boards, long=False, tr=None):
    """The start that settled the question, then the smallest starts."""
    tr = _tr(tr)

    def row(b, plate, chosen):
        date = tr.day(b["published"], year=False) if b["published"] else tr.t("common.not_published")
        date += f", {e(b['more'])}" if b.get("more") else ""
        plate = f'<span class="plate">{e(plate)}</span>' if plate else ""
        return (f'<a href="#{e(b["id"])}" data-board="{e(b["id"])}"{" aria-current=\"true\"" if chosen else ""}>'
                f'{seed_svg(b)}<span class="who">{e(b["credit"])}{plate}<small>{date}</small></span>'
                f'<span class="num">{b["count"]}</span></a>')

    first = [row(b, tr.t("sign.plate_first"), False) for b in boards if b.get("first")]
    best = boards[0]
    rest = [row(b, tr.t("sign.plate_record") if (b["count"], b["published"]) == (best["count"], best["published"]) else "", b is best)
            for b in boards if not b.get("first") and not b.get("beside")]
    more = f'<a class="on" href="#first">{tr.te("sign.all_starts")}</a>'
    return "\n    ".join(
        [f"<h2>{tr.te('sign.first_heading')}</h2>"] + first + [f"<h2>{tr.te('sign.smallest_heading')}</h2>"] + (rest if long else rest[:SIGN] + [more])
    )


def coordinates(b):
    return minus(", ".join(f"({x}, {y})" for x, y in b["black"]))


def detail(b, shown, tr=None, asset_prefix=""):
    tr = _tr(tr)
    f = b["facts"]
    onsets = [w["from"] for w in b["without"] if w["ends"] == "highway"]
    if f["needed"] == b["count"]:
        drop = tr.t("details.drop_all_matter", min=tr.num(min(onsets)), max=tr.num(max(onsets)))
    else:
        drop = tr.t("details.drop_some_spare", count=b["count"], spare=b["count"] - f["needed"])
    cert_link = link(f"{asset_prefix}data/certificates/{b['id']}.json", tr.t("details.cert_link"))
    proofs = [f'<li>{tr.t("details.cert_checked", link=cert_link)}</li>']
    for p in b["proofs"]:
        told = ' class="told"' if p["kind"] == "lean-reported" else ""
        proofs.append(f"<li{told}>{link(p['url'], p['label'])}</li>")
    if b.get("tools_note"):
        made = [b["tools_note"]]
    else:
        made = [tr.t("details.made_with", tools=b["tools"]) if b["tools"] else tr.t("details.tools_unknown")]
    if b["licence"]:
        lic = b["licence"]
        made.append(lic if lic.endswith((".", "。")) else tr.t("details.licence_prefix", licence=lic))
    date = (
        tr.t("details.date_on", date=tr.day(b["published"]), time=f"{when(b['published']):%H:%M}", where=b["where"])
        if b["published"] else tr.t("common.not_published")
    )
    files = [
        link(f"{asset_prefix}data/boards/{b['id']}.json", "JSON"),
        link(f"{asset_prefix}data/boards/{b['id']}.csv", "CSV"),
        link(f"{asset_prefix}img/{b['id']}.svg", tr.t("details.file_picture")),
        link(f"{asset_prefix}media/{b['id']}.mp4", tr.t("details.file_video")),
        link(f"{asset_prefix}media/{b['id']}.gif", "GIF"),
    ]
    ant_pos = minus(f"({b['ant'][0]}, {b['ant'][1]})")
    ant_desc = tr.t("details.fact_ant_val", pos=ant_pos, heading=tr.heading(b["heading"]))
    return f"""<article class="board" id="b{e(b['id'])}"{'' if shown else ' data-more'}>
  <h2>{tr.te('details.board_heading', count=b['count'], credit=b['credit'])}</h2>
  <p>{e(date)}</p>
  <div class="cols">
    <div>
      <h3>{tr.te('details.how_found')}</h3>
      <p>{e(b['story'])}</p>
      <ul class="plain refs">{''.join(f'<li>{link(l["url"], l["label"])}</li>' for l in b['links'])}</ul>
      <p class="small">{e(' '.join(made))}</p>
    </div>
    <div>
      <h3>{tr.te('details.what_ant_does')}</h3>
      <dl class="facts">
        <div><dt>{tr.te('details.fact_box')}</dt><dd>{f['box'][0]} × {f['box'][1]}</dd></div>
        <div><dt>{tr.te('details.fact_ant')}</dt><dd>{e(ant_desc)}</dd></div>
        <div><dt>{tr.te('details.fact_settles')}</dt><dd>{tr.num(f['settles'])}</dd></div>
        <div><dt>{tr.te('details.fact_gain')}</dt><dd>{f['gain']}</dd></div>
        <div><dt>{tr.te('details.fact_lap_growth')}</dt><dd>{f['lap_growth']}</dd></div>
      </dl>
    </div>
    <div>
      <h3>{tr.te('details.how_never_ends')}</h3>
      <ul class="plain proofs">{''.join(proofs)}</ul>
      <button type="button" data-check="{e(b['id'])}">{tr.te('details.check_now')}</button><output></output>
      <p class="small">{e(drop)}</p>
    </div>
    <div>
      <h3>{tr.te('details.black_squares')}</h3>
      <p class="coords" id="c{e(b['id'])}" tabindex="0">{coordinates(b)}</p>
      <div class="row"><button type="button" data-copy="#c{e(b['id'])}">{tr.te('details.copy')}</button>{' '.join(files)}</div>
    </div>
  </div>
</article>"""


# --- one place for each number of squares --------------------------------------------

ROAD = 12              # at most so many numbers are drawn as a road, and at most so many pictures stand in a row
NEAR = 24              # up to here each start has a picture of its own
PLACES = {"github.com": "GitHub", "x.com": "X", "hexagonmath.org": "Hexagon",
          "community.wolfram.com": "Wolfram Community", "nasqret.github.io": "this page"}


def place(url, tr=None):
    return _tr(tr).place(url)


def firsts(boards):
    """The first start for each number. A start with a new number takes its place at once."""
    rows = {r["count"]: r for r in json.loads((DATA / "firsts.json").read_text(encoding="utf-8"))["firsts"]}
    for b in boards:
        if b["published"] and b["count"] not in rows:
            rows[b["count"]] = {"count": b["count"], "kind": "start", "who": None, "credit": b["credit"],
                                "time": b["published"], "url": b["source"], "board": b["id"]}
    return [rows[n] for n in sorted(rows)]


def hundreds(rows):
    """The groups behind the first two dozen: 24 to 99, 100 to 199 and so on."""
    top = rows[-1]["count"]
    return [(max(n, NEAR), min(n + 99, top)) for n in range(0, top + 1, 100)]


def finder(r, people, key="name"):
    return people[r["who"]][key] if r["who"] else r["credit"]


def tell(r, people, tr=None):
    """Where the start with this number comes from, in words, with its links."""
    tr = _tr(tr)
    n, name, kind = r["count"], finder(r, people), r["kind"]
    source = {"url": r["url"], "label": tr.t("first.tell_source", place=tr.place(r["url"]))}
    refs, shown = [source], r.get("squares")
    if kind == "ours":
        refs = [{"url": "#18", "label": tr.t("first.tell_our_18")}] if n not in (13, 17, 20, 21, 23) else []
        text = tr.t("first.tell_ours_ext", n=n) if refs else tr.t("first.tell_ours_search", n=n, tools=r["tools"])
    elif kind == "log":
        text = tr.t("first.tell_log", name=name)
    elif n == 740:
        text = tr.t("first.tell_740", name=name)
    elif kind == "claim":
        text = tr.t("first.tell_claim_382", name=name) if n == 382 else tr.t("first.tell_claim_other", name=name)
    else:
        text = tr.t("first.tell_default", name=name)
    if shown == "naskrecki":
        text += tr.t("first.tell_shown_ours")
    elif shown and shown != "gundersen":
        text += tr.t("first.tell_shown_other", name=people[shown]["name"])
        refs.append({"url": r["squares_url"], "label": tr.t("first.tell_board_shown")})
    if "also" in r:
        o = r["also"]
        text += tr.t("first.tell_also", name=people[o["who"]]["name"], date=tr.day(o["time"]))
        refs.append({"url": o["url"], "label": tr.t("first.tell_also_link", short=people[o["who"]]["short"], place=tr.place(o["url"]))})
    return text, refs


def number(r, people, tr=None, asset_prefix=""):
    """Everything the page shows about one number, as a file of its own."""
    tr = _tr(tr)
    f, n = r["facts"], r["count"]
    text, refs = tell(r, people, tr)
    end = f["from"] + DOUBLE_LAPS * f["lap"] + f["lap_growth"] * DOUBLE_LAPS * (DOUBLE_LAPS - 1) // 2
    steps = [
        (0, tr.t("chapters.start")),
        (f["settles"], tr.t("chapters.settles", step=tr.num(f["settles"]))),
        (f["from"], tr.t("chapters.check_begins", step=tr.num(f["from"]))),
        (end, tr.t("chapters.twelve_laps", step=tr.num(end))),
    ]
    drop = (
        tr.t("details.drop_all_matter", min=tr.num(r["onsets"][0]), max=tr.num(r["onsets"][1]))
        if r["needed"] == n else tr.t("details.drop_some_spare", count=n, spare=n - r["needed"])
    )
    drop += (
        tr.t("details.walk_never_below", count=n)
        if r["fewest"] == n else tr.t("details.walk_meets_fewer", fewest=r["fewest"])
    )
    refs = refs + [{"url": f"{asset_prefix}sizes/#{n}", "label": tr.t("first.tell_sizes_link", n=n)}]
    shown = r.get("squares")
    credit = tr.t("first.credit_ours") if r["kind"] == "ours" else finder(r, people)
    if shown and shown != "gundersen":
        credit = (
            tr.t("first.credit_shown_ours", credit=credit)
            if shown == "naskrecki"
            else tr.t("first.credit_shown_other", credit=credit, name=people[shown]["name"])
        )
    title = (
        tr.t("first.title_ours", n=n) if r["kind"] == "ours"
        else tr.t("first.title_announced", n=n, name=finder(r, people)) if shown
        else tr.t("first.title_by", n=n, name=finder(r, people))
    )
    return {
        "count": n, "credit": credit, "title": title,
        "date": tr.t("details.date_on", date=tr.day(r["time"]), time=f"{when(r['time']):%H:%M}", where=tr.place(r["url"])),
        "published": r["time"], "story": text, "links": refs, "drop": drop,
        "ant": r["ant"], "heading": r["heading"], "heading_name": tr.heading(r["heading"]),
        "black": r["black"], "facts": f, "certificate": r["certificate"], "end": end,
        "chapters": [{"step": s, "label": t} for s, t in steps],
    }


def slot(r, people, inner, tr=None):
    """One place in the table: picture, number, finder, day."""
    tr = _tr(tr)
    n, ours = r["count"], r["kind"] == "ours"
    name = tr.t("first.slot_built_here") if ours else finder(r, people, "short")
    kind_key = {"ours": "slot_kind_ours", "log": "slot_kind_log", "claim": "slot_kind_claim"}.get(r["kind"], "slot_kind_published")
    kind = tr.t(f"first.{kind_key}")
    date_str = tr.day(r["time"], year=False)
    time_str = f"{when(r['time']):%H:%M}"
    title = (
        tr.t("first.slot_title_ours", n=n, kind=kind, date=date_str, time=time_str)
        if ours else tr.t("first.slot_title_other", n=n, kind=kind, date=date_str, time=time_str, who=finder(r, people))
    )
    board = f' data-board="{e(r["board"])}"' if "board" in r else ""
    cells = re.sub(r"(?<=[a-z])(?=\d)", "<wbr>", e(name))
    short_date = tr.day(r["time"], year=False, short=True)
    return (f'<li{" class=ours" if ours else ""}><a href="#{e(r.get("board", n))}" data-n="{n}"{board} title="{e(title)}">{inner}'
            f"<b>{n}</b><span>{cells}</span><small>{e(short_date)}</small></a></li>")


def road(rows, boards, people, tr=None):
    """The first numbers: always a highway, unknown, and from the record on a start for each."""
    tr = _tr(tr)
    best = rows[0]["count"]
    proved_map = {
        0: (tr.t("first.empty_grid"), None),
        1: ("ke", "Hao Ke"),
        2: ("imfinn", "imfinn"),
        3: ("qunxing", "Qunxing"),
        4: ("naskrecki", "Naskręcki"),
    }
    cells = []
    for n in range(ROAD):
        if n in proved_map:
            key, name = proved_map[n]
            who = link(people[key]["links"][0][1], name) if name else e(key)
            cells.append(f'<li class="done"><i></i><b>{n}</b><span>{who}</span></li>')
        elif n < best:
            cells.append(f'<li class="open"><i></i><b>{n}</b><span>{tr.te("first.free")}</span></li>')
    free_count = best - 5
    free_word = tr.words(free_count, lower=True)
    proof_link = link(people["boersma"]["links"][0][1], tr.t("first.hint_proof"))
    counts_link = link(people["tomarigi"]["links"][0][1], tr.t("first.hint_counts"))
    return (
        f'<ol class="road" style="--n:{len(cells)}">{"".join(cells)}</ol>\n'
        f'  <div class="under" style="--free:{len(cells) - 5}fr"><div><p>{tr.t("first.always_highway_4")}</p>'
        f'<p>{tr.t("first.from_best_up", best=best)}</p></div>\n'
        f'  <div class="invite"><h3>{tr.te("first.free_heading", count=free_count, free=free_word)}</h3>'
        f'<p>{tr.te("first.free_body_5", max_free=best - 1)}</p>'
        f'<p>{tr.t("first.free_hints_5", proof_link=proof_link, counts_link=counts_link)}</p>'
        f'<p class="row"><a class="go" href="#check">{tr.te("first.cta_check")}</a>'
        f'<a class="go" href="{REPO}/issues/new">{tr.te("first.cta_send")}</a>'
        f'<a class="go" href="{THREAD}">{tr.te("first.cta_talk")}</a></p></div></div>'
    )


def nearest(rows, boards, people, tr=None):
    """The first two dozen numbers, each with a picture of its own."""
    tr = _tr(tr)
    by_id = {b["id"]: b for b in boards}
    near = "".join(slot(r, people, seed_svg(by_id[r["board"]] if "board" in r else r), tr) for r in rows if r["count"] < NEAR)
    here = sum(r["count"] < NEAR for r in rows)
    wide = here if here <= ROAD else (here + 1) // 2
    return f'<ol class="slots near" style="--n:{wide}">{near}</ol>'


def groups(rows, people, tr=None, asset_prefix=""):
    """The other numbers, a hundred at a time, closed until somebody opens them."""
    tr = _tr(tr)
    out = []
    for low, high in hundreds(rows):
        part = [r for r in rows if low <= r["count"] <= high]
        others = {}
        for r in part:
            if r["kind"] != "ours":
                others[r["who"]] = others.get(r["who"], 0) + 1
        said = [tr.t("first.group_by", count=k, who=people[w]["short"]) for w, k in sorted(others.items(), key=lambda z: -z[1])]
        said.append(tr.t("first.group_built_here", count=len(part) - sum(others.values())))
        marks = "".join(f"M{r['count'] - low} 0h1v1h-1z" for r in part if r["kind"] != "ours")
        lines = high // 10 - low // 10 + 1
        cells = "".join(slot(r, people, f'<i style="--x:{r["count"] % 10};--y:{r["count"] // 10 - low // 10}"></i>', tr) for r in part)
        out.append(
            f'<details class="hundred"><summary><b>{tr.te("first.group_range", low=low, high=high)}</b>'
            f'<svg viewBox="0 0 {high - low + 1} 1" preserveAspectRatio="none" aria-hidden="true"><path d="{marks}"/></svg>'
            f'<span>{e(tr.join_list(said))}</span></summary>'
            f'<ol class="slots" style="--s:url({asset_prefix}img/firsts-{low}.png);--l:{lines};--from:{low % 5 + 1 if low % 5 else 1}">{cells}</ol></details>'
        )
    return "\n  ".join(out)


def sizes_folder():
    return next((d for d in (ROOT / "sizes", ROOT / "public/sizes") if d.exists()), None)


def library_folder():
    """The Lean library with its reading page, as soon as it is there."""
    return next((d for d in (ROOT / "lean", ROOT / "publish/lean") if (d / "reader/build.py").exists()), None)


def library(kind, tr=None, asset_prefix=""):
    """What the page says about the Lean library: a door in the head, a line above the results, a tool."""
    tr = _tr(tr)
    if not library_folder():
        return ""
    url = f"{asset_prefix}lean/"
    return {
        "door": f'<a href="{url}">{tr.te("library.door")}</a>',
        "note": f'<p class="row"><a class="go" href="{url}">{tr.te("library.read_proofs")}</a> <a href="https://github.com/nasqret/langton/blob/main/lean/CONTRIBUTING.md">{tr.te("library.contribute")}</a></p>',
        "tool": f'<li>{link(url, tr.t("library.tool_name"))}<span>{tr.te("library.tool_desc")}</span></li>',
    }[kind]


def theorem_link(tr=None, asset_prefix=""):
    """The page with the proof, as soon as it is there."""
    tr = _tr(tr)
    sizes = sizes_folder()
    there = sizes and (sizes / "proof/index.html").exists()
    return (
        (f'<a class="go" href="{asset_prefix}sizes/proof/">{tr.te("every.read_proof")}</a>' if there else "")
        + f'<a class="go" href="{asset_prefix}sizes/">{tr.te("every.see_boards")}</a>'
    )


def firsts_text(rows, tr=None):
    tr = _tr(tr)
    ours = sum(r["kind"] == "ours" for r in rows)
    low, high = rows[0]["count"], rows[-1]["count"]
    return tr.t("first.intro", low=low, high=high, published=len(rows) - ours, ours=ours)


def compare(boards, tr=None):
    tr = _tr(tr)
    rows = []
    for b in boards:
        f = b["facts"]
        kinds = {p["kind"] for p in b["proofs"]}
        checked = (
            [tr.t("compare.checked_program")]
            + ([tr.t("compare.checked_paper")] if "paper" in kinds else [])
            + ([tr.t("compare.checked_lean")] if "lean" in kinds else [])
        )
        if "lean-reported" in kinds:
            checked.append(tr.t("compare.checked_lean_reported"))
        date = f'{tr.day(b["published"], year=False)}, {when(b["published"]):%H:%M}' if b["published"] else tr.t("common.not_published")
        cells = [
            (b["count"], f'<a href="#{e(b["id"])}" data-board="{e(b["id"])}">{b["count"]}</a>'),
            (b["credit"], e(b["credit"])), (b["published"] or "9", e(date)),
            (f["box"][0] * f["box"][1], f"{f['box'][0]} × {f['box'][1]}"), (f["settles"], tr.num(f["settles"])),
            (f["gain"], f["gain"]), (b["count"] - f["needed"], b["count"] - f["needed"] or tr.te("compare.none")),
        ]
        tds = "".join(f'<td data-value="{e(v)}">{t}</td>' for v, t in cells)
        text = tr.join_list(checked)
        if not tr.is_cjk and text:
            text = text[0].upper() + text[1:]
        rows.append(f"      <tr>{tds}<td>{e(text)}</td></tr>")
    return "\n".join(rows)


def published(name, tr=None):
    """Title and thumbnails of all published starts with one number of squares, 10, 11 or 12."""
    tr = _tr(tr)
    data = json.loads((DATA / name).read_text(encoding="utf-8"))
    cells = []
    for i, s in enumerate(data["starts"], 1):
        b = {"black": s["black"], "ant": [0, 0], "heading": 0}
        label = tr.t("twelve.thumb_label", index=i, by=s["by"], settles=tr.num(s["settles"]))
        cells.append(f'<button type="button" data-start="{i - 1}" title="{e(label)}" aria-label="{e(label)}">{seed_svg(b)}</button>')
    return tr.t("twelve.title", total=len(cells), count=data["count"]), "".join(cells)


def race(people, tr=None):
    tr = _tr(tr)
    rows = tr.overlay_race(json.loads((DATA / "race.json").read_text(encoding="utf-8"))["race"])
    last, out = None, []
    best = min(r["count"] for r in rows)
    for r in rows:
        day_key = tr.day(r["time"])
        if day_key != last:
            if last:
                out.append("</ol>")
            last = day_key
            out.append(f"<h3>{e(tr.day(r['time'], year=False))}</h3><ol>")
        full, rest = divmod(r["count"], 5)
        dots = f'<i class="dots" style="--c:{full}"></i>' + (f'<i class="dots" style="--c:1;--r:{rest}"></i>' if rest else "")
        kind = "also" if not r["record"] else "now" if r["count"] == best else ""
        note = f"<span>{e(r['note'])}</span>" if r["note"] else ""
        out.append(f'<li class="{kind}"><time datetime="{r["time"]}">{when(r["time"]):%H:%M}</time>'
                   f'<a href="{e(r["url"])}" title="{e(r["where"])}">{e(people[r["who"]]["short"])}</a><b>{r["count"]}</b>'
                   f'<div class="bar"><div class="stack" aria-hidden="true">{dots}</div>{note}</div></li>')
    first, final = when(rows[0]["time"]), when(max(rows, key=lambda r: (r["record"], r["time"]))["time"])
    days = (final.date() - first.date()).days
    title = tr.t("race.title", start=rows[0]["count"], best=best, days=tr.words(days, lower=True))
    return title, f'<div class="race">{"".join(out)}</ol></div>'


def people_list(people, tr=None):
    tr = _tr(tr)

    def entry(p):
        about = f"<small>{e(p['about'])}</small>" if p["about"] else ""
        return (f"<div id=who-{p['id']}{' class=first' if p['role'] == 'first' else ''}><h4>{e(p['name'])}{about}</h4><p>{e(p['did'])}</p>"
                f'<p class="refs">{"".join(link(u, t) for t, u in p["links"])}</p></div>')

    main = "".join(entry(p) for p in people.values() if p["role"] != "lower")
    low = "".join(entry(p) for p in people.values() if p["role"] == "lower")
    return (f'<div class="roll">{main}</div><h3>{tr.te("people.lower_heading")}</h3>'
            f'<div class="roll">{low}</div>')


CHECKED = {"lean": "Lean", "native": "Lean", "program": "Program", "paper": "On paper"}


def since(text, tr=None):
    """1992, 2026-12 or 2026-12-16 as people write it."""
    return _tr(tr).since(text)


def also(items, tr=None):
    return _tr(tr).join_and(items)


def proved(boards, tr=None):
    """The list of results. A new record joins it by itself."""
    tr = _tr(tr)
    data = tr.overlay_results(json.loads((DATA / "results.json").read_text(encoding="utf-8")))
    best = min((b for b in boards if b["published"]), key=lambda b: (b["count"], b["published"]))
    rows = data["topics"][0]["results"]
    if best["count"] < min(int(r["id"]) for r in rows if r["id"].isdigit()):
        kinds = {p["kind"] for p in best["proofs"]}
        rows.insert(1, {
            "id": str(best["count"]),
            "says": tr.t("proved.auto_record_says", words=tr.words(best["count"])),
            "by": [],
            "also": best["credit"],
            "when": best["published"][:10],
            "how": "lean" if "lean" in kinds else "program",
            "links": [[tr.t("proved.auto_record_source"), best["source"]]],
        })
    return data


def asked(boards, tr=None):
    """The list of open questions, with the number of squares of the record filled in."""
    tr = _tr(tr)
    best = min(b["count"] for b in boards if b["published"])
    data = tr.overlay_open(json.loads((DATA / "open.json").read_text(encoding="utf-8")))
    text = json.dumps(data, ensure_ascii=False)
    return json.loads(text.replace("{best}", str(best)).replace("{below}", str(best - 1)))


def local_url(u, asset_prefix=""):
    if u.startswith("sizes/"):
        return f"{asset_prefix}{u}"
    if u.startswith(("lean/", "few-squares/")):
        top = u.split("/", 1)[0]
        return f"{asset_prefix}{u}" if (ROOT / top).exists() else f"https://nasqret.github.io/langton/{u}"
    return u


SHORT = 120            # a longer note is folded
FROM = "2026-12-16"    # the day of the first start; older results stand together in the archive


def results(boards, people, tr=None, asset_prefix=""):
    """What is proved: a table with a mark for how each proof was checked, and buttons to choose by it."""
    tr = _tr(tr)
    topics = proved(boards, tr)["topics"]
    rows = [r for t in topics for r in t["results"]]
    total = {k: sum(CHECKED[r["how"]] == k for r in rows) for k in ("Lean", "Program", "On paper")}
    filter_keys = {"Lean": "proved.filter_lean", "Program": "proved.filter_program", "On paper": "proved.filter_paper"}
    badge_keys = {"Lean": "proved.badge_lean", "Program": "proved.badge_program", "On paper": "proved.badge_paper"}
    main_count = sum(bool(r.get("top")) for r in rows)
    buttons = (
        f'<button type="button" data-how="top" aria-pressed="true">{tr.te("proved.filter_main", n=main_count)}</button>'
        f'<button type="button" data-how="" aria-pressed="false">{tr.te("proved.filter_all", n=len(rows))}</button>'
        + "".join(
            f'<button type="button" data-how="{k}" aria-pressed="false">{tr.te(filter_keys[k], n=n)}</button>'
            for k, n in total.items()
        )
    )
    body = []
    for t in topics:
        about = f'<small>{e(t["about"])}</small>' if "about" in t else ""
        body.append(f'<tbody><tr><th colspan="4" scope="rowgroup">{e(t["title"])}{about}</th></tr>')
        for r in t["results"]:
            how = CHECKED[r["how"]]
            how_label = tr.te(badge_keys[how])
            by = " ".join([also([f'<a href="#who-{w}">{e(people[w]["short"])}</a>' for w in r["by"]], tr), e(r.get("also", ""))]).strip()
            note, refs = f'<small>{e(r["note"])}</small>' if "note" in r else "", r["links"]
            rest = refs[2:] if len(refs) > 3 else []
            if rest or len(r.get("note", "")) > SHORT:
                rest_html = f'<p class="refs">{"".join(link(local_url(u, asset_prefix), x) for x, u in rest)}</p>' if rest else ""
                note = f'<details class="more"><summary>{tr.te("proved.more")}</summary>{note}{rest_html}</details>'
            extra = f'<small>{tr.te("proved.with_compiled")}</small>' if r["how"] == "native" else ""
            was = "".join(f'<span id="proved-{e(w)}"></span>' for w in r.get("was", []))
            ref_links = "".join(
                link(local_url(u, asset_prefix), x)
                for x, u in refs[:len(refs) - len(rest)]
            )
            body.append(f'<tr id="proved-{e(r["id"])}" data-how="{how}"{" data-top" if r.get("top") else ""}><td>{was}{e(r["says"])}{note}</td><td>{by}<small>{e(tr.since(r["when"]))}</small></td>'
                        f'<td class="how {r["how"]}"><b>{how_label}</b>{extra}</td><td class="refs">{ref_links}</td></tr>')
        body.append("</tbody>")
    return (f'<div class="choose" role="group" aria-label="{tr.te("proved.filter_aria")}">{buttons}</div>\n'
            f'  <table class="results" data-show="top"><thead><tr><th scope="col">{tr.te("proved.col_result")}</th>'
            f'<th scope="col">{tr.te("proved.col_by")}</th><th scope="col">{tr.te("proved.col_check")}</th>'
            f'<th scope="col">{tr.te("proved.col_source")}</th></tr></thead>'
            f'{"".join(body)}</table>')


def names(ids, people, tr=None):
    return also([f'<a href="#who-{w}">{e(people[w]["short"])}</a>' for w in ids], tr)


def tried(q, tr=None):
    tr = _tr(tr)
    return f'<dt>{tr.te("open.tried")}</dt><dd><ul>{"".join(f"<li>{e(t)}</li>" for t in q["tried"])}</ul></dd>' if "tried" in q else ""


def questions(boards, people, tr=None, asset_prefix=""):
    """What is open, and what has been settled."""
    tr = _tr(tr)
    data = asked(boards, tr)
    asks = "".join(
        f'<details class="ask" id="open-{e(q["id"])}"><summary><h3>{e(q["question"])}</h3></summary>'
        f'<dl><dt>{tr.te("open.known")}</dt><dd>{e(q["known"])}</dd>{tried(q, tr)}'
        f'<dt>{tr.te("open.settle")}</dt><dd>{e(q["settle"])}</dd></dl>'
        f'<p class="refs">{"".join(link(local_url(u, asset_prefix), t) for t, u in q["links"])}'
        + (f'<span>{tr.t("open.asked_by", names=names([q["asked"]], people, tr))}</span>' if "asked" in q else "")
        + (f'<span>{tr.t("open.working_on", names=names(q["working"], people, tr))}</span>' if "working" in q else "")
        + (f'<button type="button" data-watch="{e(q["watch"])}">{tr.te("open.watch_start")}</button>' if "watch" in q else "")
        + "</p></details>"
        for q in data["open"]
    )
    done = "".join(
        f'<li><b>{e(q["question"])}</b> {e(q["answer"])} {e(q["text"])} {e(tr.since(q["when"]))}. {link(local_url(q["link"][1], asset_prefix), q["link"][0])}</li>'
        for q in data["settled"]
    )
    yours = (
        f'<article class="invite"><h3>{tr.te("open.invite_heading")}</h3>'
        f'<p>{tr.te("open.invite_body")}</p>'
        f'<p class="row"><a class="go" href="{THREAD}">{tr.te("open.invite_cta")}</a></p></article>'
    )
    return f'<div class="asks">{asks}</div>\n  {yours}\n  <h3>{tr.te("open.settled_heading")}</h3><ul class="plain settled">{done}</ul>'


HOW = {"All starts counted by program": "busy.how_counted", "Theorem for every distance": "busy.how_theorem"}


def busy(people, tr=None):
    """The busy ant: for at most n squares within the distance R the slowest known start, and whether the number is final."""
    tr = _tr(tr)
    data = json.loads((DATA / "busy.json").read_text(encoding="utf-8"))
    final = {(n, r): x for x in data["exact"] for n in x["n"] for r in x["R"]}
    far = [max(max(abs(x), abs(y)) for x, y in s["black"]) for s in data["starts"]]
    head = "".join(f'<th scope="col">{r}</th>' for r in data["columns"])
    body = []
    for n in range(1, data["rows"] + 1):
        row = [f'<th scope="row">{n}</th>']
        for r in data["columns"]:
            i, s = max(((i, s) for i, s in enumerate(data["starts"]) if len(s["black"]) <= n and far[i] <= r), key=lambda z: (z[1]["steps"], -len(z[1]["black"])))
            sure = final.get((n, r))
            said = {"by": people[s["by"]]["name"], "date": tr.since(s["when"])}
            if sure:
                how = tr.t(HOW[sure["how"]]) if sure["how"] in HOW else sure["how"]
                title = tr.t("busy.title_final", how=how, who=people[sure["by"]]["name"], when=tr.since(sure["when"]), **said)
            else:
                title = tr.t("busy.title_open", **said)
            row.append(f'<td{"" if sure else " class=open"}><button type="button" data-slow="{i}" title="{e(title)}">{"" if sure else "≥ "}{num(s["steps"], tr)}</button>'
                       f'<small>{e(people[s["by"]]["short"])}</small></td>')
        body.append(f'<tr>{"".join(row)}</tr>')
    places, now = data["rows"] * len(data["columns"]), {}
    for x in data["counting"]:
        now.setdefault(x["by"], []).append(f"({x['n']}, {x['R']})")
    now = tr.join_list([tr.te("busy.counting_by", places=also(v, tr), who=people[k]["name"]) for k, v in now.items()])
    note = tr.te("busy.note", final=len(final), places=places) + (tr.t("busy.counting", list=now) if now else "")
    return (f'<div class="scroll"><table class="busy"><thead><tr><th scope="col" rowspan="2">{tr.t("busy.col_squares")}</th><th scope="colgroup" colspan="{len(data["columns"])}">{tr.te("busy.col_far")}</th></tr>'
            f'<tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>\n'
            f'  <p class="note">{note}</p>'), data["asked"]


def front(boards, people, tr=None, asset_prefix=""):
    """What stands on the front page: the newest results, the main ones, every open question in one line, and tools for others."""
    tr = _tr(tr)
    data = tr.overlay_front(json.loads((DATA / "front.json").read_text(encoding="utf-8")))
    best = min((b for b in boards if b["published"]), key=lambda b: (b["count"], b["published"]))
    if best["count"] < data["record"]:
        data["new"].insert(0, {
            "when": best["published"][:10],
            "says": tr.t("home.new_record_says", words=tr.words(best["count"])),
            "by": [],
            "also": best["credit"],
            "link": f"#{best['id']}",
        })

    def row(r):
        by = " ".join(x for x in (names(r["by"], people, tr), e(r.get("also", ""))) if x)
        date = f'<time datetime="{r["when"]}">{e(tr.day(r["when"] + "T12:00:00Z", year=False))}</time>' if "when" in r else ""
        return f'<li>{date}<a href="{e(local_url(r["link"], asset_prefix))}">{e(r["says"].replace("{best}", str(best["count"])))}</a><small>{by}</small></li>'

    new, main = ('<ul class="lines">' + "".join(row(r) for r in part) + "</ul>" for part in (data["new"][:7], data["main"]))
    asks = '<ul class="wonder">' + "".join(f'<li><a href="#open-{e(q["id"])}">{e(q["question"])}</a></li>' for q in asked(boards, tr)["open"]) + "</ul>"
    tools = '<ul class="kit">' + library("tool", tr, asset_prefix) + "".join(f'<li>{link(t["url"], t["name"])}<span>{e(t["says"])}</span></li>' for t in data["tools"]) + "</ul>"
    return {"new": new, "main": main, "asked": asks, "tools": tools}


def history(boards, people, tr=None):
    """Everything with a date, newest day first: results, and the starts that others published."""
    tr = _tr(tr)
    days, early = {}, []
    for r in (r for t in proved(boards, tr)["topics"] for r in t["results"]):
        by = " ".join(x for x in (names(r["by"], people, tr), e(r.get("also", ""))) if x)
        line = f'<li><a href="#proved-{e(r["id"])}">{e(r["says"])}</a><small>{by}</small></li>'
        if len(r["when"]) == 10 and r["when"] >= FROM:
            days.setdefault(r["when"], ([], {}))[0].append(line)
        else:
            early.append((r["when"], f'<li><time>{e(tr.since(r["when"]))}</time><a href="#proved-{e(r["id"])}">{e(r["says"])}</a><small>{by}</small></li>'))
    for r in firsts(boards):
        if r["kind"] != "ours":
            who = days.setdefault(f"{when(r['time']):%Y-%m-%d}", ([], {}))[1]
            who.setdefault(finder(r, people), []).append(r["count"])
    out = []
    for d in sorted(days, reverse=True):
        lines, who = days[d]
        n = sum(len(v) for v in who.values())
        parts = []
        if len(lines):
            parts.append(tr.t("archive.count_results", count=len(lines), n=len(lines)))
        if n:
            parts.append(tr.t("archive.count_starts", count=n, n=n))
        said = also(parts, tr)
        starts = "".join(
            f'<li>{tr.t("archive.first_with", numbers=also([f"<a href=\"#{c}\">{c}</a>" for c in sorted(v)], tr))}<small>{e(w)}</small></li>'
            for w, v in who.items()
        )
        out.append(f'<details class="day"><summary><b>{e(tr.day(d + "T12:00:00Z"))}</b><span>{e(said)}</span></summary><ul class="lines">{"".join(lines)}{starts}</ul></details>')
    early_html = "".join(x for _, x in sorted(early, reverse=True))
    early_n = early_html.count("<li>")
    out.append(
        f'<details class="day"><summary><b>{tr.te("archive.before_date", date=tr.day(FROM + "T12:00:00Z"))}</b>'
        f'<span>{tr.te("archive.count_results", count=early_n, n=early_n)}</span></summary><ul class="lines">{early_html}</ul></details>'
    )
    return "\n  ".join(out)


def links(name="links", tr=None):
    tr = _tr(tr)
    groups_data = tr.overlay_links(json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))["groups"], name)
    return '<div class="groups">' + "".join(
        f"<section><h3>{e(g['title'])}</h3><ul class=\"plain\">"
        + "".join(f"<li>{link(u, t)}<span>{e(note)}</span></li>" for t, u, note in g["links"])
        + "</ul></section>" for g in groups_data
    ) + "</div>"


# --- locale switcher & hreflang --------------------------------------------------

def locale_url(code, current_locale, default_locale, subpath=""):
    """Relative URL from current_locale's page to target locale's page."""
    depth = (0 if current_locale == default_locale else 1) + len([p for p in subpath.split("/") if p])
    prefix = "../" * depth
    return f"{prefix}{subpath}" if code == default_locale else f"{prefix}{code}/{subpath}"


def locale_switcher(tr, locales, default_locale, subpath=""):
    if len(locales) <= 1:
        return ""
    reg = tr.registry["locales"]
    opts = []
    for code in locales:
        meta = reg[code]
        href = locale_url(code, tr.locale, default_locale, subpath)
        sel = " selected" if code == tr.locale else ""
        opts.append(f'<option value="{e(href)}" data-locale="{e(code)}"{sel}>{e(meta["nativeName"])}</option>')
    return (
        f'<label class="lang-switch"><span class="skip">{tr.te("common.lang_label")}</span>'
        f'<select data-locale-switch aria-label="{tr.te("common.lang_label")}">{"".join(opts)}</select></label>'
    )


def locale_redirect(tr, locales, default_locale, subpath=""):
    """Inline head script on root locale page to redirect first-time visitors by navigator.languages."""
    if tr.locale != default_locale or len(locales) <= 1:
        return ""
    reg = tr.registry["locales"]
    match_map = {code: reg[code].get("match", [code.lower()]) for code in locales}
    depth = len([p for p in subpath.split("/") if p])
    prefix = "../" * depth
    d_json = json.dumps(default_locale)
    m_json = json.dumps(match_map, separators=(",", ":"))
    p_json = json.dumps(prefix)
    sub_json = json.dumps(subpath)
    return (
        f'<script>(function(){{try{{var d={d_json},m={m_json},p={p_json},u={sub_json},s=localStorage.getItem("langton-locale");'
        'if(s){if(s!==d&&m[s])location.replace(p+s+"/"+u+location.hash);return;}'
        'var ls=navigator.languages&&navigator.languages.length?navigator.languages:[navigator.language||""];'
        'for(var i=0;i<ls.length;i++){var tag=String(ls[i]||"").toLowerCase();'
        'for(var k in m){var ps=m[k];for(var j=0;j<ps.length;j++){'
        'if(tag===ps[j]||tag.indexOf(ps[j]+"-")===0){if(k!==d)location.replace(p+k+"/"+u+location.hash);return;}}}}'
        '}catch(e){}})();</script>'
    )


def hreflang_links(tr, locales, default_locale, subpath=""):
    reg = tr.registry["locales"]
    tags = []
    for code in locales:
        hl = reg[code].get("hreflang", code)
        url = f"{SITE_URL}{subpath}" if code == default_locale else f"{SITE_URL}{code}/{subpath}"
        tags.append(f'<link rel="alternate" hreflang="{e(hl)}" href="{e(url)}">')
    tags.append(f'<link rel="alternate" hreflang="x-default" href="{e(SITE_URL + subpath)}">')
    return "\n".join(tags)


def ask_version():
    ask = SITE / "ask"
    pages = (".html", ".js", ".css", ".json", ".py")
    if not ask.exists():
        return version()
    return hashlib.sha256(
        b"".join(f.read_bytes() for f in sorted(ask.iterdir()) if f.suffix in pages) + version().encode()
    ).hexdigest()[:10]


def ask_page(tr=None, locales=None, default_locale="en", asset_prefix=""):
    tr = _tr(tr)
    locales = locales or [tr.locale]
    is_root = tr.locale == default_locale
    ask_asset_prefix = "../" + asset_prefix
    ask_prefix = "" if is_root else "../../ask/"
    canonical = f"{SITE_URL}ask/" if is_root else f"{SITE_URL}{tr.locale}/ask/"
    tr_params = {"ask_prefix": ask_prefix}
    cell = lambda val, steps: tr.t("ask.table_after", val=val, steps=tr.num(steps))
    fields = {
        "html_lang": tr.html_lang,
        "dir": tr.direction,
        "asset_prefix": ask_asset_prefix,
        "ask_prefix": ask_prefix,
        "canonical_url": canonical,
        "hreflang_links": hreflang_links(tr, locales, default_locale, subpath="ask/"),
        "locale_switcher": locale_switcher(tr, locales, default_locale, subpath="ask/"),
        "locale_redirect": locale_redirect(tr, locales, default_locale, subpath="ask/"),
        "row_0_0": cell("0", 2912),
        "row_0_1": cell("1", 12988),
        "row_0_end": cell("(2, 2)", 66),
        "row_1_0": cell("2", 12244),
        "row_1_1": cell("0", 10852),
        "row_1_end": cell("(−2, 2)", 577),
        "row_2_0": cell("1", 11596),
        "row_2_1": cell("2", 2912),
        "row_2_end": cell("(2, −2)", 5693),
    }
    raw = {"hreflang_links", "locale_switcher", "locale_redirect"}
    text = (SITE / "ask/index.html").read_text(encoding="utf-8")
    text = T_TAG_RE.sub(
        lambda m: tr.t(m.group(2), **tr_params) if m.group(1) == "tr" else tr.te(m.group(2), **tr_params),
        text,
    )
    for key, value in fields.items():
        text = text.replace("{{" + key + "}}", str(value) if key in raw else e(value))
    bundle = {
        "locale": tr.html_lang,
        "messages": {
            "play": tr.t("js.play"),
            "pause": tr.t("js.pause"),
            "step": tr.t("ask.js_step"),
            "no_answer": tr.t("ask.js_no_answer"),
            "way_0": tr.t("ask.js_way_0"),
            "way_1": tr.t("ask.js_way_1"),
            "way_2": tr.t("ask.js_way_2"),
            "verdict_exact": tr.t("ask.js_verdict_exact"),
            "verdict_rem": tr.t("ask.js_verdict_rem"),
        },
    }
    text = text.replace("{{ask_i18n_json}}", json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    assert "{{" not in text, text[text.index("{{"):][:60]
    ver, mark = version(), ask_version()
    text = text.replace(f'"{ask_asset_prefix}site.css"', f'"{ask_asset_prefix}site.css?v={ver}"')
    text = text.replace(f'"{ask_prefix}ask.css"', f'"{ask_prefix}ask.css?v={mark}"')
    text = text.replace(f'"{ask_prefix}ask.js"', f'"{ask_prefix}ask.js?v={mark}"')
    return text


def spirals_version():
    spirals = SITE / "spirals"
    if not spirals.exists():
        return version()
    return hashlib.sha256(
        b"".join(f.read_bytes() for f in sorted(spirals.iterdir()) if f.is_file()) + version().encode()
    ).hexdigest()[:10]


def spirals_page(tr=None, locales=None, default_locale="en", asset_prefix=""):
    tr = _tr(tr)
    locales = locales or [tr.locale]
    is_root = tr.locale == default_locale
    sp_asset_prefix = "../" + asset_prefix
    sp_prefix = "" if is_root else "../../spirals/"
    canonical = f"{SITE_URL}spirals/" if is_root else f"{SITE_URL}{tr.locale}/spirals/"
    tr_params = {"spirals_prefix": sp_prefix}
    fields = {
        "html_lang": tr.html_lang,
        "dir": tr.direction,
        "asset_prefix": sp_asset_prefix,
        "spirals_prefix": sp_prefix,
        "canonical_url": canonical,
        "hreflang_links": hreflang_links(tr, locales, default_locale, subpath="spirals/"),
        "locale_switcher": locale_switcher(tr, locales, default_locale, subpath="spirals/"),
        "locale_redirect": locale_redirect(tr, locales, default_locale, subpath="spirals/"),
        "lap_1": tr.t("spirals.lap_n", n=1),
        "lap_2": tr.t("spirals.lap_n", n=2),
        "lap_3": tr.t("spirals.lap_n", n=3),
    }
    raw = {"hreflang_links", "locale_switcher", "locale_redirect"}
    text = (SITE / "spirals/index.html").read_text(encoding="utf-8")
    text = T_TAG_RE.sub(
        lambda m: tr.t(m.group(2), **tr_params) if m.group(1) == "tr" else tr.te(m.group(2), **tr_params),
        text,
    )
    for key, value in fields.items():
        text = text.replace("{{" + key + "}}", str(value) if key in raw else e(value))
    card_ids = ("g741", "g8318", "w6253", "n6297", "s5929", "c2560", "b1580", "t25568")
    cards = {}
    for cid in card_ids:
        entry = {"title": tr.t(f"spirals.card_{cid}_title")}
        if cid != "g741":
            entry["look"] = tr.t(f"spirals.card_{cid}_look")
        cards[cid] = entry
    bundle = {
        "locale": tr.html_lang,
        "messages": {
            "play": tr.t("js.play"),
            "pause": tr.t("js.pause"),
            "lap_n": tr.t("spirals.lap_n"),
            "lap_one": tr.t("spirals.js_lap_one"),
            "lap_other": tr.t("spirals.js_lap_other"),
            "moved_one": tr.t("spirals.js_moved_one"),
            "moved_other": tr.t("spirals.js_moved_other"),
            "the_start": tr.t("spirals.js_the_start"),
            "step": tr.t("spirals.js_step"),
            "shown_start": tr.t("spirals.js_shown_start"),
            "start_item": tr.t("spirals.js_start_item"),
            "open_aria": tr.t("spirals.js_open_aria"),
        },
        "cards": cards,
    }
    text = text.replace("{{spirals_i18n_json}}", json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    assert "{{" not in text, text[text.index("{{"):][:60]
    ver, mark = version(), spirals_version()
    text = text.replace(f'"{sp_asset_prefix}site.css"', f'"{sp_asset_prefix}site.css?v={ver}"')
    text = text.replace(f'"{sp_prefix}spirals.css"', f'"{sp_prefix}spirals.css?v={mark}"')
    text = text.replace(f'"{sp_prefix}spirals.js"', f'"{sp_prefix}spirals.js?v={mark}"')
    return text


# --- output ------------------------------------------------------------------------

def version():
    """Changes whenever a script or the stylesheet does, so browsers never mix old and new files."""
    files = sorted((SITE / "js").glob("*.js")) + [SITE / "site.css"]
    return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:10]


def page(boards, people, private, tr=None, locales=None, default_locale="en", asset_prefix=""):
    tr = _tr(tr)
    locales = locales or [tr.locale]
    best = boards[0]
    title, rows = race(people, tr)
    rows_n = firsts(boards)
    ten_title, tens = published("ten.json", tr)
    eleven_title, elevens = published("eleven.json", tr)
    twelve_title, twelves = published("twelve.json", tr)
    small = min((b for b in boards if b["published"]), key=lambda b: b["facts"]["read"])
    slow, asked_by = busy(people, tr)
    data = [{"id": b["id"], "credit": b["credit"], "ant": b["ant"], "heading": b["heading"], "black": b["black"],
             "end": b["end"], "chapters": b["chapters"], **({"beside": b["beside"]} if b.get("beside") else {})} for b in boards]
    canonical = SITE_URL if tr.locale == default_locale else f"{SITE_URL}{tr.locale}/"
    tr_params = {"repo": REPO, "thread": THREAD, "fold_count": small["count"], "asset_prefix": asset_prefix, "busy_asked": asked_by,
                 "mentions_read": tr.since(json.loads((DATA / "mentions.json").read_text(encoding="utf-8"))["read"])}

    results_count = sum(len(t["results"]) for t in proved(boards, tr)["topics"])
    fields = {
        "html_lang": tr.html_lang,
        "dir": tr.direction,
        "asset_prefix": asset_prefix,
        "canonical_url": canonical,
        "hreflang_links": hreflang_links(tr, locales, default_locale),
        "locale_switcher": locale_switcher(tr, locales, default_locale),
        "locale_redirect": locale_redirect(tr, locales, default_locale),
        "description": tr.t("meta.description"),
        "private_notice": f'<p class="private">{tr.te("common.private_notice")}</p>' if private else "",
        "best": best["id"],
        "sign": sign(boards, private, tr).replace("\n    ", "\n    "),
        "details": "\n".join(detail(b, i == 0, tr, asset_prefix) for i, b in enumerate(boards)),
        "firsts_text": firsts_text(rows_n, tr),
        "first_range_heading": tr.t("first.range_heading", high=rows_n[-1]["count"]),
        "road": road(rows_n, boards, people, tr),
        "near": nearest(rows_n, boards, people, tr),
        "history": history(boards, people, tr),
        **front(boards, people, tr, asset_prefix),
        "home_all_results": tr.t("home.all_results", n=results_count),
        "groups": groups(rows_n, people, tr, asset_prefix),
        "low": rows_n[0]["count"], "high": rows_n[-1]["count"],
        "compare": compare(boards, tr), "ten_title": ten_title, "ten": tens,
        "eleven_title": eleven_title, "eleven": elevens,
        "twelve_title": twelve_title, "twelve": twelves,
        "race_title": title, "race": rows,
        "people": people_list(people, tr), "links": links(tr=tr), "mentions": links("mentions", tr), "climb": climb(boards, tr),
        "results": results(boards, people, tr, asset_prefix), "open": questions(boards, people, tr, asset_prefix),
        "theorem_link": theorem_link(tr, asset_prefix),
        "library_door": library("door", tr, asset_prefix),
        "library_note": library("note", tr, asset_prefix),
        "busy": slow, "repo": REPO, "thread": THREAD,
        "fold_board": small["id"], "fold_count": small["count"],
        "footer_links": " ".join([
            link(REPO, tr.t("footer.source_data")),
            link(f"{asset_prefix}data/boards.json", tr.t("footer.all_json")),
            link(f"{REPO}/blob/main/tools/fold.py", tr.t("footer.checking_program")),
        ]),
    }
    raw = {
        "sign", "details", "road", "near", "history", "new", "main", "asked", "tools", "groups", "compare",
        "ten", "eleven", "twelve", "race", "people", "links", "mentions", "busy",
        "private_notice", "footer_links", "climb", "results", "open", "theorem_link",
        "library_door", "library_note", "hreflang_links", "locale_switcher", "locale_redirect",
    }
    text = (SITE / "page.html").read_text(encoding="utf-8")
    text = T_TAG_RE.sub(
        lambda m: tr.t(m.group(2), **tr_params) if m.group(1) == "tr" else tr.te(m.group(2), **tr_params),
        text,
    )
    for key, value in fields.items():
        text = text.replace("{{" + key + "}}", str(value) if key in raw else e(value))
    text = text.replace("{{boards_json}}", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    text = text.replace("{{i18n_json}}", json.dumps(tr.client_bundle(asset_prefix), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    assert "{{" not in text, text[text.index("{{"):][:60]
    ver = version()
    text = text.replace(f'"{asset_prefix}site.css"', f'"{asset_prefix}site.css?v={ver}"')
    text = text.replace(f'"{asset_prefix}js/page.js"', f'"{asset_prefix}js/page.js?v={ver}"')
    if private:
        text = text.replace('class="sign"', 'class="sign long"')
    return text


def _write_locale(locale_out, tr, private, locales, default_locale, asset_prefix):
    raw_people = {p["id"]: p for p in json.loads((DATA / "people.json").read_text(encoding="utf-8"))["people"]}
    people = tr.overlay_people(raw_people)
    boards = load(private, tr, asset_prefix)
    locale_out.mkdir(parents=True, exist_ok=True)
    (locale_out / "index.html").write_text(
        page(boards, people, private, tr=tr, locales=locales, default_locale=default_locale, asset_prefix=asset_prefix),
        encoding="utf-8",
    )
    if (SITE / "ask/index.html").exists():
        (locale_out / "ask").mkdir(parents=True, exist_ok=True)
        (locale_out / "ask/index.html").write_text(
            ask_page(tr=tr, locales=locales, default_locale=default_locale, asset_prefix=asset_prefix),
            encoding="utf-8",
        )
    if (SITE / "spirals/index.html").exists():
        (locale_out / "spirals").mkdir(parents=True, exist_ok=True)
        (locale_out / "spirals/index.html").write_text(
            spirals_page(tr=tr, locales=locales, default_locale=default_locale, asset_prefix=asset_prefix),
            encoding="utf-8",
        )
    (locale_out / "data").mkdir(parents=True, exist_ok=True)
    for name, data in (("results.json", proved(boards, tr)), ("open.json", asked(boards, tr))):
        (locale_out / "data" / name).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (locale_out / "data/firsts").mkdir(parents=True, exist_ok=True)
    for r in firsts(boards):
        if "board" not in r:
            (locale_out / f"data/firsts/{r['count']}.json").write_text(
                json.dumps(number(r, people, tr, asset_prefix), ensure_ascii=False, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
    return boards


def write(out, private, locale=None, default_locale=None):
    reg = load_registry()
    default_loc = default_locale or reg["default"]
    locales = [locale] if locale else available_locales()
    if locale:
        default_loc = locale
    keep = {"data/watch.json", "data/leads.json"}
    out.mkdir(parents=True, exist_ok=True)
    (out / ".nojekyll").write_text("", encoding="utf-8")

    # Shared static assets written once at site root
    few = next((d for d in (ROOT / "few-squares", ROOT / "publish/few-squares") if d.exists()), None)
    if few:
        (out / "few-squares").mkdir(exist_ok=True)
        for name in ("four.pdf", "four-short.pdf"):
            if (few / name).exists():
                shutil.copy(few / name, out / "few-squares" / name)
    sizes = sizes_folder()
    if sizes:
        (out / "sizes").mkdir(exist_ok=True)
        shutil.copy(sizes / "index.html", out / "sizes/index.html")
        if (sizes / "proof").exists():
            shutil.copytree(sizes / "proof", out / "sizes/proof", dirs_exist_ok=True)
    if library_folder():
        subprocess.run([sys.executable, "-X", "utf8", "-B", library_folder() / "reader/build.py", "--strict", "--out", out / "lean"], check=True)
    for name in ("site.css", "mark.svg", "CNAME"):
        if (SITE / name).exists():
            shutil.copy(SITE / name, out / name)
    (out / "js").mkdir(exist_ok=True)
    ver = version()
    for f in (SITE / "js").glob("*.js"):
        (out / "js" / f.name).write_text(
            re.sub(r"'(\./[a-z0-9_]+\.js)'", rf"'\1?v={ver}'", f.read_text(encoding="utf-8")),
            encoding="utf-8",
        )
    if (SITE / "ask").exists():
        ask, mark = SITE / "ask", ask_version()
        (out / "ask").mkdir(exist_ok=True)
        for f in ask.iterdir():
            if f.suffix not in (".js", ".css", ".json", ".py"):
                continue
            text = re.sub(r"'(\.\./js/[a-z0-9_]+\.js)'", rf"'\1?v={ver}'", f.read_text(encoding="utf-8"))
            text = text.replace("'boards.json'", f"'boards.json?v={mark}'")
            (out / "ask" / f.name).write_text(text, encoding="utf-8")
    if (SITE / "spirals").exists():
        spirals, mark = SITE / "spirals", spirals_version()
        (out / "spirals").mkdir(exist_ok=True)
        for f in spirals.iterdir():
            if f.suffix in (".js", ".css", ".json", ".py", ".txt"):
                text = f.read_text(encoding="utf-8").replace("'spirals.json'", f"'spirals.json?v={mark}'")
                (out / "spirals" / f.name).write_text(text, encoding="utf-8")
            elif f.suffix in (".png", ".cpp"):
                (out / "spirals" / f.name).write_bytes(f.read_bytes())
    for sub in ("data/boards", "data/certificates", "img", "media"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    base_boards = load(private, Translator("en"))
    fields = ["id", "count", "ant", "heading", "black", "credit", "published", "where", "source", "tools", "story", "proofs", "links", "licence"]
    listing = []
    for b in base_boards:
        entry = {k: b[k] for k in fields} | {"heading_name": FACING[b["heading"]], "facts": b["facts"]}
        listing.append(entry)
        (out / f"data/boards/{b['id']}.json").write_text(json.dumps(entry, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        text = io.StringIO()
        rows = csv.writer(text, lineterminator="\n")
        rows.writerow(["x", "y"])
        rows.writerows(b["black"])
        (out / f"data/boards/{b['id']}.csv").write_text(text.getvalue(), encoding="utf-8")
        shutil.copy(DATA / "certificates" / f"{b['id']}.json", out / f"data/certificates/{b['id']}.json")
        (out / f"img/{b['id']}.svg").write_text(seed_svg(b, 'role="img"', "#17191a") + "\n", encoding="utf-8")
    (out / "data/boards.json").write_text(json.dumps(
        {"about": "Starts from which Langton's ant never builds a highway: the first one and those with fewer than 100 black squares. "
                  "White: turn right. Black: turn left. x grows to the east, y to the north. Headings 0 to 3 are north, east, south, west.",
         "boards": listing}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for name in ("race.json", "people.json", "links.json", "ten.json", "eleven.json", "twelve.json", "firsts.json", "delay.json", "busy.json", "mentions.json", "front.json"):
        shutil.copy(DATA / name, out / "data" / name)
    images = ROOT / "media"
    for b in base_boards:
        for f in [*images.glob(f"{b['id']}-[0-9].png")]:
            shutil.copy(f, out / "img" / f.name)
        for f in [images / f"{b['id']}.mp4", images / f"{b['id']}.gif"]:
            if f.exists():
                shutil.copy(f, out / "media" / f.name)
    for f in images.glob("firsts-*.png"):
        shutil.copy(f, out / "img" / f.name)
    if (images / "card.png").exists():
        shutil.copy(images / "card.png", out / "img/card.png")
    for name in keep:
        if not (out / name).exists() and (DATA / Path(name).name).exists():
            shutil.copy(DATA / Path(name).name, out / name)

    # Render each locale (default at root, others in <locale>/)
    for code in locales:
        tr = Translator(code)
        is_root = code == default_loc
        locale_out = out if is_root else out / code
        asset_prefix = "" if is_root else "../"
        _write_locale(locale_out, tr, private, locales, default_loc, asset_prefix)

    return base_boards


def guard(out):
    """Refuse a public build that mentions any unpublished start."""
    secret = [b for b in json.loads((DATA / "boards.json").read_text(encoding="utf-8"))["boards"] if b["visibility"] not in ("public", "table")]
    bad = []
    for path in out.rglob("*"):
        if path.is_file() and ".git/" not in str(path.relative_to(out)).replace("\\", "/") + "/":
            if path.parent.name != "firsts" and any(path.name.split(".")[0].split("-")[0] == b["id"] for b in secret):
                bad.append(f"{path}: file for an unpublished start")
            if path.suffix in {".html", ".json", ".csv", ".js", ".md", ".svg", ".py", ".yml", ".lean", ".txt"}:
                text = path.read_text(encoding="utf-8")
                squeezed = "".join(text.split())
                for b in secret:
                    first = ",".join(f"[{x},{y}]" for x, y in b["black"][:6])
                    other = ",".join(f"({x},{y})" for x, y in b["black"][:6])
                    if first in squeezed or other in squeezed or other in squeezed.replace("−", "-"):
                        bad.append(f"{path}: coordinates of the unpublished {b['id']}")
    if bad:
        sys.exit("Public build refused:\n" + "\n".join(bad))


if __name__ == "__main__":
    private = "--private" in sys.argv
    locale_arg = sys.argv[sys.argv.index("--locale") + 1] if "--locale" in sys.argv else None
    default_arg = sys.argv[sys.argv.index("--default-locale") + 1] if "--default-locale" in sys.argv else None
    target = ROOT / "build" / ("private" if private else "public")
    if "--out" in sys.argv:
        target = Path(sys.argv[sys.argv.index("--out") + 1]).resolve()
    made = write(target, private, locale=locale_arg, default_locale=default_arg)
    if not private:
        guard(target)
    print(f"{len(made)} starts written to {target}")
