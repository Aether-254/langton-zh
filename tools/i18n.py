"""Zero-dependency i18n core for langton-zh.

Provides:
  - Locale registry loading from i18n/locales.json
  - Translator: nested key lookup, fallback chain, {placeholder} interpolation,
    plural forms ({one, other}), locale-aware number/date/heading/place formatting
  - Non-destructive data overlay for upstream data/*.json files
  - Client bundle export for browser JS (site/js/i18n.js)
  - CLI utilities:
      python3 tools/i18n.py check [--strict]
      python3 tools/i18n.py stats
      python3 tools/i18n.py extract-data --locale <locale> [--write]
"""

from __future__ import annotations

import argparse
import copy
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
I18N_DIR = ROOT / "i18n"
DATA_DIR = ROOT / "data"

PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")
EN_WORDS = (
    "Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen "
    "Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen Twenty"
).split()
EN_MONTHS = (
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
EN_MONTHS_SHORT = (
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)
PL_MONTHS = (
    "", "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
    "lipca", "sierpnia", "września", "października", "listopada", "grudnia",
)
PL_MONTHS_SHORT = (
    "", "sty", "lut", "mar", "kwi", "maj", "cze",
    "lip", "sie", "wrz", "paź", "lis", "gru",
)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_registry(i18n_dir: Path = I18N_DIR) -> dict[str, Any]:
    return load_json(i18n_dir / "locales.json")


def available_locales(i18n_dir: Path = I18N_DIR) -> list[str]:
    return list(load_registry(i18n_dir)["locales"].keys())


def _lookup(tree: dict[str, Any], key: str) -> Any:
    node: Any = tree
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _flatten_ui(tree: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Flatten nested dict into dot-keys, treating {one, other} plural maps as leaf values."""
    out: dict[str, Any] = {}
    for k, v in tree.items():
        path = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict) and not (set(v.keys()) <= {"zero", "one", "two", "few", "many", "other"} and "other" in v):
            out.update(_flatten_ui(v, path))
        else:
            out[path] = v
    return out


def _placeholders(value: Any) -> set[str]:
    if isinstance(value, str):
        return set(PLACEHOLDER_RE.findall(value))
    if isinstance(value, dict):
        found: set[str] = set()
        for v in value.values():
            found |= _placeholders(v)
        return found
    return set()


class Translator:
    """Locale-aware translator with automatic fallback and data overlay support."""

    def __init__(self, locale: str | None = None, i18n_dir: Path = I18N_DIR):
        self.i18n_dir = i18n_dir
        self.registry = load_registry(i18n_dir)
        self.default_locale: str = self.registry["default"]
        self.fallback_locale: str = self.registry.get("fallback", self.default_locale)
        self.locale: str = locale or self.default_locale
        if self.locale not in self.registry["locales"]:
            raise ValueError(f"Unknown locale {self.locale!r}; available: {', '.join(self.registry['locales'])}")
        self.meta: dict[str, Any] = self.registry["locales"][self.locale]
        self.fallback_ui: dict[str, Any] = load_json(i18n_dir / self.fallback_locale / "ui.json")
        self.ui: dict[str, Any] = (
            self.fallback_ui
            if self.locale == self.fallback_locale
            else load_json(i18n_dir / self.locale / "ui.json")
        )
        data_path = i18n_dir / self.locale / "data.json"
        self.data_overlay: dict[str, Any] = load_json(data_path) if data_path.exists() else {}

    @property
    def html_lang(self) -> str:
        return self.meta["htmlLang"]

    @property
    def intl_locale(self) -> str:
        return self.meta["intlLocale"]

    @property
    def direction(self) -> str:
        return self.meta.get("dir", "ltr")

    @property
    def is_zh(self) -> bool:
        return self.locale.lower().startswith("zh")

    @property
    def is_ja(self) -> bool:
        return self.locale.lower().startswith("ja")

    @property
    def is_pl(self) -> bool:
        return self.locale.lower().startswith("pl")

    @property
    def is_cjk(self) -> bool:
        return self.is_zh or self.is_ja

    def has(self, key: str) -> bool:
        return _lookup(self.ui, key) is not None

    def raw(self, key: str) -> Any:
        val = _lookup(self.ui, key)
        if val is None:
            val = _lookup(self.fallback_ui, key)
        if val is None:
            raise KeyError(f"Missing i18n key: {key!r}")
        return val

    def t(self, key: str, /, **params: Any) -> str:
        val = self.raw(key)
        if isinstance(val, dict):
            n = params.get("count", params.get("n"))
            if n == 1 and "one" in val:
                val = val["one"]
            elif n == 0 and "zero" in val:
                val = val["zero"]
            elif "few" in val and isinstance(n, int) and n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
                val = val["few"]  # Polish: 2 to 4, 22 to 24, but not 12 to 14
            else:
                val = val["other"]
        if not isinstance(val, str):
            raise TypeError(f"i18n key {key!r} resolved to {type(val).__name__}, expected str")
        if not params:
            return val
        return PLACEHOLDER_RE.sub(lambda m: str(params[m.group(1)]) if m.group(1) in params else m.group(0), val)

    def te(self, key: str, /, **params: Any) -> str:
        """Translate and HTML-escape."""
        return html.escape(self.t(key, **params), quote=True)

    # --- locale-aware formatting ------------------------------------------------

    def num(self, n: int | float) -> str:
        return f"{n:,}"

    def words(self, n: int, lower: bool = False) -> str:
        if not self.locale.lower().startswith("en"):
            return str(n)
        w = EN_WORDS[n] if 0 <= n < len(EN_WORDS) else str(n)
        return w.lower() if lower else w

    def heading(self, h: int) -> str:
        return self.t(f"common.headings.{h}")

    def place(self, url: str) -> str:
        host = url.split("/")[2]
        key = f"common.places.{host}"
        return self.t(key) if _lookup(self.fallback_ui, key) is not None else host

    def join_and(self, items: list[str]) -> str:
        return self.t("common.and").join(items)

    def join_list(self, items: list[str]) -> str:
        return self.t("common.list_sep").join(items)

    @staticmethod
    def parse_iso(iso: str) -> datetime:
        return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")

    def day(self, iso: str, year: bool = True, short: bool = False) -> str:
        d = self.parse_iso(iso)
        if self.is_cjk:
            return f"{d.year}年{d.month}月{d.day}日" if year else f"{d.month}月{d.day}日"
        if self.is_pl:
            month = PL_MONTHS_SHORT[d.month] if short else PL_MONTHS[d.month]
            return f"{d.day} {month}" + (f" {d.year}" if year else "")
        month = EN_MONTHS_SHORT[d.month] if short else EN_MONTHS[d.month]
        return f"{d.day} {month}" + (f" {d.year}" if year else "")

    def since(self, text: str) -> str:
        """Format '1992', '2026-12' or '2026-12-16'."""
        parts = text.split("-")
        if len(parts) == 1:
            return f"{parts[0]}年" if self.is_cjk else text
        y, m = int(parts[0]), int(parts[1])
        if self.is_cjk:
            if len(parts) == 3:
                return f"{y}年{m}月{int(parts[2])}日"
            return f"{y}年{m}月"
        months = PL_MONTHS_SHORT if self.is_pl else EN_MONTHS_SHORT
        if len(parts) == 3:
            return f"{int(parts[2])} {months[m]} {y}"
        return f"{months[m]} {y}"

    # --- data overlays ----------------------------------------------------------

    def overlay_boards(self, boards: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ov = self.data_overlay.get("boards", {})
        if not ov:
            return boards
        out = []
        for b in boards:
            patch = ov.get(str(b["id"]))
            if not patch:
                out.append(b)
                continue
            item = copy.deepcopy(b)
            for field in ("story", "licence", "more", "where", "tools", "tools_note"):
                if patch.get(field):
                    item[field] = patch[field]
            if isinstance(patch.get("proofs"), list):
                for idx, label in enumerate(patch["proofs"]):
                    if label and idx < len(item["proofs"]):
                        item["proofs"][idx]["label"] = label
            if isinstance(patch.get("links"), list):
                for idx, label in enumerate(patch["links"]):
                    if label and idx < len(item["links"]):
                        item["links"][idx]["label"] = label
            out.append(item)
        return out

    def overlay_people(self, people: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        ov = self.data_overlay.get("people", {})
        if not ov:
            return people
        out: dict[str, dict[str, Any]] = {}
        for pid, p in people.items():
            patch = ov.get(pid)
            if not patch:
                out[pid] = p
                continue
            item = copy.deepcopy(p)
            for field in ("about", "did"):
                if patch.get(field):
                    item[field] = patch[field]
            if isinstance(patch.get("links"), list):
                for idx, label in enumerate(patch["links"]):
                    if label and idx < len(item["links"]):
                        item["links"][idx][0] = label
            out[pid] = item
        return out

    def overlay_results(self, data: dict[str, Any]) -> dict[str, Any]:
        ov = self.data_overlay.get("results", {})
        if not ov:
            return data
        out = copy.deepcopy(data)
        topics_ov = ov.get("topics", {})
        items_ov = ov.get("items", {})
        for idx, topic in enumerate(out["topics"]):
            tpatch = topics_ov.get(str(idx), {})
            if tpatch.get("title"):
                topic["title"] = tpatch["title"]
            if tpatch.get("about"):
                topic["about"] = tpatch["about"]
            for r in topic["results"]:
                rpatch = items_ov.get(str(r["id"]))
                if not rpatch:
                    continue
                for field in ("says", "note", "also"):
                    if rpatch.get(field):
                        r[field] = rpatch[field]
                if isinstance(rpatch.get("links"), list):
                    for lidx, label in enumerate(rpatch["links"]):
                        if label and lidx < len(r["links"]):
                            r["links"][lidx][0] = label
        return out

    def overlay_open(self, data: dict[str, Any]) -> dict[str, Any]:
        ov = self.data_overlay.get("open", {})
        if not ov:
            return data
        out = copy.deepcopy(data)
        items_ov = ov.get("items", {})
        for q in out["open"]:
            qpatch = items_ov.get(str(q["id"]))
            if not qpatch:
                continue
            for field in ("question", "known", "settle"):
                if qpatch.get(field):
                    q[field] = qpatch[field]
            if isinstance(qpatch.get("links"), list):
                for lidx, label in enumerate(qpatch["links"]):
                    if label and lidx < len(q["links"]):
                        q["links"][lidx][0] = label
            if isinstance(qpatch.get("tried"), list) and "tried" in q:
                for tidx, text in enumerate(qpatch["tried"]):
                    if text and tidx < len(q["tried"]):
                        q["tried"][tidx] = text
        settled_ov = ov.get("settled", {})
        for idx, s in enumerate(out.get("settled", [])):
            spatch = settled_ov.get(str(idx))
            if not spatch:
                continue
            for field in ("question", "answer", "text"):
                if spatch.get(field):
                    s[field] = spatch[field]
            if spatch.get("link_label"):
                s["link"][0] = spatch["link_label"]
        return out

    def overlay_race(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ov = self.data_overlay.get("race", {})
        if not ov:
            return rows
        out = []
        for r in rows:
            key = f"{r['time']}|{r['count']}"
            patch = ov.get(key)
            if not patch:
                out.append(r)
                continue
            item = copy.deepcopy(r)
            if patch.get("note"):
                item["note"] = patch["note"]
            out.append(item)
        return out

    def overlay_links(self, groups: list[dict[str, Any]], name: str = "links") -> list[dict[str, Any]]:
        ov = self.data_overlay.get(name, {})
        if not ov:
            return groups
        out = copy.deepcopy(groups)
        for idx, g in enumerate(out):
            gpatch = ov.get(str(idx))
            if not gpatch:
                continue
            if gpatch.get("title"):
                g["title"] = gpatch["title"]
            if isinstance(gpatch.get("links"), list):
                for lidx, pair in enumerate(gpatch["links"]):
                    if isinstance(pair, list) and lidx < len(g["links"]):
                        if len(pair) > 0 and pair[0]:
                            g["links"][lidx][0] = pair[0]
                        if len(pair) > 1 and pair[1]:
                            g["links"][lidx][2] = pair[1]
        return out

    def overlay_front(self, data: dict[str, Any]) -> dict[str, Any]:
        ov = self.data_overlay.get("front", {})
        if not ov:
            return data
        out = copy.deepcopy(data)
        for section in ("new", "main"):
            sec_ov = ov.get(section, {})
            if not isinstance(sec_ov, dict):
                continue
            for idx, item in enumerate(out.get(section, [])):
                patch = sec_ov.get(str(idx))
                if not patch:
                    continue
                for field in ("says", "also"):
                    if patch.get(field):
                        item[field] = patch[field]
        tools_ov = ov.get("tools", {})
        if isinstance(tools_ov, dict):
            for idx, item in enumerate(out.get("tools", [])):
                patch = tools_ov.get(str(idx))
                if patch and patch.get("says"):
                    item["says"] = patch["says"]
        return out

    # --- client bundle for browser JS ------------------------------------------

    def client_bundle(self, asset_prefix: str = "") -> dict[str, Any]:
        """Minimal JSON payload embedded into HTML for site/js/i18n.js."""
        js_msgs: dict[str, Any] = {}
        fallback_js = self.fallback_ui.get("js", {})
        local_js = self.ui.get("js", {})
        for k, v in fallback_js.items():
            js_msgs[k] = local_js.get(k, v)
        facts = {
            "box": self.t("details.fact_box"),
            "ant": self.t("details.fact_ant"),
            "ant_val": self.t("details.fact_ant_val"),
            "settles": self.t("details.fact_settles"),
            "gain": self.t("details.fact_gain"),
            "lap_growth": self.t("details.fact_lap_growth"),
        }
        return {
            "locale": self.locale,
            "intlLocale": self.intl_locale,
            "dir": self.direction,
            "assetPrefix": asset_prefix,
            "headings": [self.heading(i) for i in range(4)],
            "facts": facts,
            "messages": js_msgs,
        }


# --- validation, stats & extraction CLI ----------------------------------------

def check_locales(i18n_dir: Path = I18N_DIR, data_dir: Path = DATA_DIR) -> tuple[list[str], list[str]]:
    """Validate all locale files against fallback locale and upstream data IDs.

    Returns (errors, warnings).
    """
    errors: list[str] = []
    warnings: list[str] = []
    reg = load_registry(i18n_dir)
    fallback = reg.get("fallback", reg["default"])
    base_ui = _flatten_ui(load_json(i18n_dir / fallback / "ui.json"))

    board_ids = {str(b["id"]) for b in load_json(data_dir / "boards.json")["boards"]}
    people_ids = {p["id"] for p in load_json(data_dir / "people.json")["people"]}
    result_ids = {str(r["id"]) for t in load_json(data_dir / "results.json")["topics"] for r in t["results"]}
    open_ids = {str(q["id"]) for q in load_json(data_dir / "open.json")["open"]}

    for code in reg["locales"]:
        ui_path = i18n_dir / code / "ui.json"
        if not ui_path.exists():
            errors.append(f"[{code}] missing {ui_path}")
            continue
        cur_ui = _flatten_ui(load_json(ui_path))
        for k, base_val in base_ui.items():
            if k not in cur_ui:
                warnings.append(f"[{code}] missing UI key: {k}")
                continue
            cur_val = cur_ui[k]
            if isinstance(base_val, dict) != isinstance(cur_val, dict):
                errors.append(f"[{code}] type mismatch for {k}: expected {type(base_val).__name__}")
                continue
            bp, cp = _placeholders(base_val), _placeholders(cur_val)
            if bp != cp:
                errors.append(f"[{code}] placeholder mismatch for {k}: expected {sorted(bp)}, got {sorted(cp)}")
        for k in cur_ui:
            if k not in base_ui:
                warnings.append(f"[{code}] extra UI key not in {fallback}: {k}")

        data_path = i18n_dir / code / "data.json"
        if data_path.exists():
            ov = load_json(data_path)
            for bid in ov.get("boards", {}):
                if bid not in board_ids:
                    warnings.append(f"[{code}] data.json references unknown board id: {bid}")
            for pid in ov.get("people", {}):
                if pid not in people_ids:
                    warnings.append(f"[{code}] data.json references unknown person id: {pid}")
            for rid in ov.get("results", {}).get("items", {}):
                if rid not in result_ids:
                    warnings.append(f"[{code}] data.json references unknown result id: {rid}")
            for qid in ov.get("open", {}).get("items", {}):
                if qid not in open_ids:
                    warnings.append(f"[{code}] data.json references unknown open question id: {qid}")
    return errors, warnings


def locale_stats(i18n_dir: Path = I18N_DIR, data_dir: Path = DATA_DIR) -> dict[str, dict[str, tuple[int, int]]]:
    reg = load_registry(i18n_dir)
    fallback = reg.get("fallback", reg["default"])
    base_ui = _flatten_ui(load_json(i18n_dir / fallback / "ui.json"))
    n_boards = len([b for b in load_json(data_dir / "boards.json")["boards"] if b["visibility"] == "public"])
    n_people = len(load_json(data_dir / "people.json")["people"])
    n_results = sum(len(t["results"]) for t in load_json(data_dir / "results.json")["topics"])
    n_open = len(load_json(data_dir / "open.json")["open"])

    out: dict[str, dict[str, tuple[int, int]]] = {}
    for code in reg["locales"]:
        cur_ui = _flatten_ui(load_json(i18n_dir / code / "ui.json"))
        ui_done = sum(1 for k in base_ui if k in cur_ui)
        if code == fallback:
            out[code] = {
                "ui": (len(base_ui), len(base_ui)),
                "boards": (n_boards, n_boards),
                "people": (n_people, n_people),
                "results": (n_results, n_results),
                "open": (n_open, n_open),
            }
            continue
        data_path = i18n_dir / code / "data.json"
        ov = load_json(data_path) if data_path.exists() else {}
        out[code] = {
            "ui": (ui_done, len(base_ui)),
            "boards": (sum(1 for v in ov.get("boards", {}).values() if v.get("story")), n_boards),
            "people": (sum(1 for v in ov.get("people", {}).values() if v.get("did")), n_people),
            "results": (sum(1 for v in ov.get("results", {}).get("items", {}).values() if v.get("says")), n_results),
            "open": (sum(1 for v in ov.get("open", {}).get("items", {}).values() if v.get("question")), n_open),
        }
    return out


def extract_data_skeleton(locale: str, i18n_dir: Path = I18N_DIR, data_dir: Path = DATA_DIR) -> dict[str, Any]:
    """Generate a merged data.json skeleton preserving existing translations and adding empty slots for new items."""
    data_path = i18n_dir / locale / "data.json"
    cur = load_json(data_path) if data_path.exists() else {}

    out: dict[str, Any] = {
        "boards": {},
        "results": {"topics": {}, "items": {}},
        "open": {"items": {}, "settled": {}},
        "people": {},
        "race": {},
        "links": {},
    }

    for b in load_json(data_dir / "boards.json")["boards"]:
        if b["visibility"] != "public":
            continue
        bid = str(b["id"])
        prev = cur.get("boards", {}).get(bid, {})
        out["boards"][bid] = {
            "story": prev.get("story", ""),
            "licence": prev.get("licence", ""),
        }

    res = load_json(data_dir / "results.json")
    for idx, t in enumerate(res["topics"]):
        prev_t = cur.get("results", {}).get("topics", {}).get(str(idx), {})
        entry: dict[str, str] = {"title": prev_t.get("title", "")}
        if "about" in t:
            entry["about"] = prev_t.get("about", "")
        out["results"]["topics"][str(idx)] = entry
        for r in t["results"]:
            rid = str(r["id"])
            prev_r = cur.get("results", {}).get("items", {}).get(rid, {})
            re_item: dict[str, str] = {"says": prev_r.get("says", "")}
            if "note" in r:
                re_item["note"] = prev_r.get("note", "")
            if "also" in r:
                re_item["also"] = prev_r.get("also", "")
            out["results"]["items"][rid] = re_item

    op = load_json(data_dir / "open.json")
    for q in op["open"]:
        qid = str(q["id"])
        prev_q = cur.get("open", {}).get("items", {}).get(qid, {})
        out["open"]["items"][qid] = {
            "question": prev_q.get("question", ""),
            "known": prev_q.get("known", ""),
            "settle": prev_q.get("settle", ""),
        }
    for idx, _s in enumerate(op.get("settled", [])):
        prev_s = cur.get("open", {}).get("settled", {}).get(str(idx), {})
        out["open"]["settled"][str(idx)] = {
            "question": prev_s.get("question", ""),
            "answer": prev_s.get("answer", ""),
            "text": prev_s.get("text", ""),
        }

    for p in load_json(data_dir / "people.json")["people"]:
        pid = p["id"]
        prev_p = cur.get("people", {}).get(pid, {})
        p_entry: dict[str, str] = {"did": prev_p.get("did", "")}
        if p.get("about"):
            p_entry["about"] = prev_p.get("about", "")
        out["people"][pid] = p_entry

    for r in load_json(data_dir / "race.json")["race"]:
        if r.get("note"):
            rkey = f"{r['time']}|{r['count']}"
            prev_r = cur.get("race", {}).get(rkey, {})
            out["race"][rkey] = {"note": prev_r.get("note", "")}

    for idx, g in enumerate(load_json(data_dir / "links.json")["groups"]):
        prev_g = cur.get("links", {}).get(str(idx), {})
        out["links"][str(idx)] = {"title": prev_g.get("title", "")}

    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="langton-zh i18n utility")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="Validate locale files and placeholders")
    p_check.add_argument("--strict", action="store_true", help="Treat warnings as errors")

    sub.add_parser("stats", help="Print translation coverage statistics")

    p_ext = sub.add_parser("extract-data", help="Extract data.json translation skeleton")
    p_ext.add_argument("--locale", required=True, help="Target locale code, e.g. zh-CN")
    p_ext.add_argument("--write", action="store_true", help="Write directly to i18n/<locale>/data.json")

    args = parser.parse_args(argv)

    if args.cmd == "check":
        errors, warnings = check_locales()
        for w in warnings:
            print(f"WARN  {w}")
        for err in errors:
            print(f"ERROR {err}")
        if errors or (args.strict and warnings):
            return 1
        print("OK: all locale checks passed.")
        return 0

    if args.cmd == "stats":
        stats = locale_stats()
        for code, sections in stats.items():
            parts = [f"{k}={done}/{total} ({100 * done // total if total else 100}%)" for k, (done, total) in sections.items()]
            print(f"{code:8s}  " + "  ".join(parts))
        return 0

    if args.cmd == "extract-data":
        skeleton = extract_data_skeleton(args.locale)
        payload = json.dumps(skeleton, ensure_ascii=False, indent=2) + "\n"
        if args.write:
            out_path = I18N_DIR / args.locale / "data.json"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(payload, encoding="utf-8")
            print(f"Wrote {out_path}")
        else:
            print(payload, end="")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
