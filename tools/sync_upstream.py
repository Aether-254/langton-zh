#!/usr/bin/env python3
"""Take over new data from the original page (nasqret/langton) and keep the translations in step.

    python3 -B tools/sync_upstream.py            fetch, copy data/ and media/, realign i18n/*/data.json, commit
    python3 -B tools/sync_upstream.py --dry-run  only say what would change

Only data/ and media/ are taken over, never code: upstream programs do not run here. If upstream also changed its page or its
programs, that part has to be merged by hand, and this script says so.

A translation is kept while its English text is the same, wherever the entry has moved. A text that is new or was changed is
shown in English until somebody translates it. These texts are listed in the commit message.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = "https://github.com/nasqret/langton.git"
REF = "refs/remotes/upstream/main"
UPSTREAM_REV = ROOT / "i18n/upstream-rev"
FILES = ("boards", "people", "results", "open", "race", "links", "mentions", "front")
BOARD_FIELDS = ("story", "licence", "more", "where", "tools", "tools_note")
NAMES = ("where", "tools", "tools_note")            # mostly names, not worth a report
IGNORED_META = {"README.md", "CONTRIBUTING.md", "LICENSE", "CITATION.cff", ".gitignore"}

Slot = tuple[tuple[str, ...], str]                  # path in i18n/<locale>/data.json, English text


def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def load(ref: str) -> dict[str, Any]:
    return {f: json.loads(git("show", f"{ref}:data/{f}.json")) for f in FILES}


def slots(d: dict[str, Any]) -> Iterator[Slot]:
    """Every text that a translation can replace. Numbers in a path are places in a list or group."""
    def fields(path, item, names):
        for n in names:
            if item.get(n):
                yield (*path, n), item[n]

    def labels(path, links):
        for i, l in enumerate(links):
            yield (*path, "links", f"#{i}"), l["label"] if isinstance(l, dict) else l[0]

    for b in d["boards"]["boards"]:
        path = ("boards", str(b["id"]))
        yield from fields(path, b, BOARD_FIELDS)
        for i, p in enumerate(b["proofs"]):
            yield (*path, "proofs", f"#{i}"), p["label"]
        yield from labels(path, b["links"])
    for i, t in enumerate(d["results"]["topics"]):
        yield from fields(("results", "topics", str(i)), t, ("title", "about"))
        for r in t["results"]:
            path = ("results", "items", str(r["id"]))
            yield from fields(path, r, ("says", "note", "also"))
            yield from labels(path, r.get("links", []))
    for q in d["open"]["open"]:
        path = ("open", "items", str(q["id"]))
        yield from fields(path, q, ("question", "known", "settle"))
        for ti, t in enumerate(q.get("tried", [])):
            yield (*path, "tried", f"#{ti}"), t
        yield from labels(path, q.get("links", []))
    for i, s in enumerate(d["open"].get("settled", [])):
        path = ("open", "settled", str(i))
        yield from fields(path, s, ("question", "answer", "text"))
        yield (*path, "link_label"), s["link"][0]
    for p in d["people"]["people"]:
        yield from fields(("people", p["id"]), p, ("about", "did"))
        yield from labels(("people", p["id"]), p.get("links", []))
    for r in d["race"]["race"]:
        yield from fields(("race", f"{r['time']}|{r['count']}"), r, ("note",))
    for name in ("links", "mentions"):
        for i, g in enumerate(d[name]["groups"]):
            yield (name, str(i), "title"), g["title"]
            for j, (title, _, note) in enumerate(g["links"]):
                yield (name, str(i), "links", f"#{j}", "#0"), title
                yield (name, str(i), "links", f"#{j}", "#1"), note
    if "front" in d:
        for sec in ("new", "main"):
            for i, item in enumerate(d["front"].get(sec, [])):
                yield from fields(("front", sec, str(i)), item, ("says", "also"))
        for i, item in enumerate(d["front"].get("tools", [])):
            yield from fields(("front", "tools", str(i)), item, ("says",))


def lookup(tree: Any, path: tuple[str, ...]) -> str | None:
    for step in path:
        if step.startswith("#"):
            i = int(step[1:])
            tree = tree[i] if isinstance(tree, list) and i < len(tree) else None
        else:
            tree = tree.get(step) if isinstance(tree, dict) else None
        if tree is None:
            return None
    return tree or None


def put(tree: Any, path: tuple[str, ...], value: str | None) -> None:
    """Store a text. Lists are filled up with null, so that every label stays beside its own link."""
    for step, after in zip(path, (*path[1:], None)):
        empty: Any = None if after is None else [] if after.startswith("#") else {}
        if step.startswith("#"):
            i = int(step[1:])
            while len(tree) <= i:
                tree.append(None)
            if after is None:
                tree[i] = value
            elif tree[i] is None:
                tree[i] = empty
            tree = tree[i]
        elif after is None:
            if value is not None:
                tree[step] = value
        else:
            tree = tree.setdefault(step, empty)


def realign(overlay: dict[str, Any], old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """The translations of the old data, put in the places of the new data."""
    before = dict(slots(old))
    memory: dict[str, str] = {}
    for path, text in before.items():
        said = lookup(overlay, path)
        if said:
            memory.setdefault(text, said)
    out: dict[str, Any] = {}
    for path, text in slots(new):
        said = lookup(overlay, path) if before.get(path) == text else memory.get(text)
        put(out, path, said)
    return out


def untranslated(old: dict[str, Any], new: dict[str, Any]) -> list[Slot]:
    known = {text for _, text in slots(old)}
    return [(p, t) for p, t in slots(new) if t not in known and p[-1] not in NAMES]


def tell(**values: str) -> None:
    """Hand results to the next steps of the workflow."""
    for k, v in values.items():
        print(f"{k}={v}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.writelines(f"{k}={v}\n" for k, v in values.items())


def summary(text: str) -> None:
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n")


def needs_hand(path: str) -> bool:
    """Whether an upstream change outside data/ and media/ needs a manual merge."""
    if path.startswith(("data/", "media/", ".github/")):
        return False
    name = Path(path).name
    if name in IGNORED_META or path.endswith(".md"):
        return False
    return True


def last_upstream_rev() -> str | None:
    if not UPSTREAM_REV.exists():
        return None
    rev = UPSTREAM_REV.read_text(encoding="utf-8").strip()
    if not rev:
        return None
    r = subprocess.run(["git", "cat-file", "-e", f"{rev}^{{commit}}"], cwd=ROOT, capture_output=True)
    return rev if r.returncode == 0 else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    git("fetch", "--quiet", "--no-tags", UPSTREAM, f"+refs/heads/main:{REF}")
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("There are changes that are not committed.")
    base = last_upstream_rev()
    ahead = git("diff", "--name-only", f"{base}..{REF}" if base else f"HEAD...{REF}").splitlines()
    by_hand = [f for f in ahead if needs_hand(f)]
    # leads.json is only a note book of the web sweep, not worth a commit of its own
    changed = [f for f in git("diff", "--name-only", "HEAD", REF, "--", "data", "media").splitlines() if f != "data/leads.json"]
    if not changed:
        tell(changed="false", by_hand="false")
        summary("The data are up to date." + (f" Still to merge by hand: {', '.join(by_hand)}" if by_hand else ""))
        return 0

    old, new = load("HEAD"), load(REF)
    todo = untranslated(old, new)
    report = [f"Upstream {git('rev-parse', '--short', REF)}: {len(changed)} files of data and media."]
    if todo:
        fmt = lambda p: "/".join(f"[{s[1:]}]" if s.startswith("#") else s for s in p)
        report += ["", "Not translated yet, shown in English:"] + [f"* {fmt(p)}" for p, _ in todo]
    if by_hand:
        report += ["", "Not taken over, to be merged by hand:"] + [f"* {f}" for f in by_hand]
    summary("\n".join(report))
    if args.dry_run:
        return 0

    git("checkout", REF, "--", "data", "media")
    for path in sorted((ROOT / "i18n").glob("*/data.json")):
        raw = path.read_bytes().decode("utf-8")
        text = json.dumps(realign(json.loads(raw), old, new), ensure_ascii=False, indent=2) + "\n"
        path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in raw else text).encode("utf-8"))
    if not by_hand:
        UPSTREAM_REV.write_text(git("rev-parse", REF) + "\n", encoding="utf-8")
    git("add", "data", "media", "i18n")
    git("commit", "--quiet", "-m", "Sync data from upstream\n\n" + "\n".join(report))
    tell(changed="true", by_hand="true" if by_hand else "false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
