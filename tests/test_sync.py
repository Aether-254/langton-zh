"""The translations must follow their English texts when upstream adds, moves or changes entries."""

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import sync_upstream as sync  # noqa: E402

DATA = {f: json.loads((ROOT / f"data/{f}.json").read_text(encoding="utf-8")) for f in sync.FILES}
OVERLAYS = {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "i18n").glob("*/data.json")}


def texts(overlay, data):
    return {path: sync.lookup(overlay, path) for path, _ in sync.slots(data)}


class SyncTests(unittest.TestCase):
    def test_same_data_keep_every_translation(self):
        for code, ov in OVERLAYS.items():
            self.assertEqual(texts(sync.realign(ov, DATA, DATA), DATA), texts(ov, DATA), code)

    def test_new_link_does_not_shift_the_others(self):
        new = copy.deepcopy(DATA)
        new["links"]["groups"][1]["links"].insert(1, ["a/new-project", "https://example.org", "Something new"])
        new["boards"]["boards"][0]["links"].insert(0, {"label": "A new label", "url": "https://example.org"})
        first = str(DATA["boards"]["boards"][0]["id"])
        for code, ov in OVERLAYS.items():
            out = sync.realign(ov, DATA, new)
            was, now = ov["links"]["1"]["links"], out["links"]["1"]["links"]
            self.assertEqual(now[0], was[0], code)
            self.assertEqual(now[1], [None, None], code)
            self.assertEqual(now[2:], was[1:], code)
            self.assertEqual(out["boards"][first]["links"], [None, *ov["boards"][first]["links"]], code)
        self.assertEqual({t for _, t in sync.untranslated(DATA, new)}, {"a/new-project", "Something new", "A new label"})

    def test_changed_text_falls_back_to_english(self):
        new = copy.deepcopy(DATA)
        q = new["open"]["open"][0]
        q["known"] += " And more."
        for code, ov in OVERLAYS.items():
            entry = sync.realign(ov, DATA, new)["open"]["items"][q["id"]]
            self.assertNotIn("known", entry, code)
            self.assertEqual(entry["question"], ov["open"]["items"][q["id"]]["question"], code)

    def test_needs_hand_filters_docs_and_metadata(self):
        for ignored in (
            "data/results.json",
            "media/12-0.png",
            "README.md",
            "few-squares/lean/README.md",
            "lean/CONTRIBUTING.md",
            "LICENSE",
            "CITATION.cff",
            ".gitignore",
            ".github/workflows/site.yml",
        ):
            self.assertFalse(sync.needs_hand(ignored), ignored)
        for manual in (
            "site/page.html",
            "site/ask/ask.js",
            "tools/build.py",
            "lean/reader/reader.js",
        ):
            self.assertTrue(sync.needs_hand(manual), manual)


if __name__ == "__main__":
    unittest.main()
