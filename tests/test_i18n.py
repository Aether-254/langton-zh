"""Tests for the langton-zh i18n core and multi-locale site build."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build  # noqa: E402
import i18n  # noqa: E402


class I18nCoreTests(unittest.TestCase):
    def test_check_locales_strict(self):
        errors, warnings = i18n.check_locales()
        self.assertEqual(errors, [], f"Locale errors: {errors}")
        self.assertEqual(warnings, [], f"Locale warnings: {warnings}")

    def test_lookup_interpolation_and_plural(self):
        en = i18n.Translator("en")
        zh = i18n.Translator("zh-CN")

        self.assertEqual(en.t("nav.every"), "Every number")
        self.assertEqual(zh.t("nav.every"), "任意数量")

        self.assertEqual(en.t("first.free_heading", count=1, free="one"), "This one place is free")
        pl = i18n.Translator("pl")
        self.assertEqual(pl.t("first.free_heading", count=4, free=4), "Te 4 miejsca są wolne")
        for n in (5, 12):
            self.assertEqual(pl.t("first.free_heading", count=n, free=n), f"Tych {n} miejsc jest wolnych")
        self.assertEqual(en.t("first.free_heading", count=6, free="six"), "These six places are free")
        self.assertEqual(zh.t("first.free_heading", count=6, free="6"), "这 6 个位置目前空缺")

        self.assertEqual(en.heading(0), "north")
        self.assertEqual(zh.heading(0), "北")

    def test_locale_redirect_is_balanced(self):
        """One brace too many once kept browsers from running this script at all."""
        for subpath in ("", "ask/"):
            script = build.locale_redirect(i18n.Translator("zh-CN"), ["zh-CN", "en", "ja", "pl"], "zh-CN", subpath=subpath)
            for a, b in ("{}", "()", "[]"):
                self.assertEqual(script.count(a), script.count(b), subpath)
        ask_script = build.locale_redirect(i18n.Translator("zh-CN"), ["zh-CN", "en", "ja", "pl"], "zh-CN", subpath="ask/")
        self.assertIn('"../"', ask_script)
        self.assertIn('"ask/"', ask_script)
        self.assertEqual(build.locale_redirect(i18n.Translator("en"), ["zh-CN", "en"], "zh-CN", subpath="ask/"), "")

    def test_date_and_since_formatting(self):
        en = i18n.Translator("en")
        zh = i18n.Translator("zh-CN")

        self.assertEqual(en.day("2026-12-16T23:47:31Z"), "16 December 2026")
        self.assertEqual(en.day("2026-12-16T23:47:31Z", year=False), "16 December")
        self.assertEqual(zh.day("2026-12-16T23:47:31Z"), "2026年12月16日")
        self.assertEqual(zh.day("2026-12-16T23:47:31Z", year=False), "12月16日")

        self.assertEqual(en.since("2026-12-16"), "16 Dec 2026")
        self.assertEqual(zh.since("2026-12-16"), "2026年12月16日")
        self.assertEqual(zh.since("2026-12"), "2026年12月")
        self.assertEqual(zh.since("1992"), "1992年")

    def test_data_overlay_preserves_untranslated_fallback(self):
        zh = i18n.Translator("zh-CN")
        boards = build.load(private=False, tr=zh)
        b12 = next(b for b in boards if b["id"] == "12")
        b14 = next(b for b in boards if b["id"] == "14")
        self.assertIn("14 格构型", b12["story"])
        self.assertTrue(b14["story"])  # falls back cleanly to English source

    def test_client_bundle(self):
        zh = i18n.Translator("zh-CN")
        bundle = zh.client_bundle(asset_prefix="../")
        self.assertEqual(bundle["locale"], "zh-CN")
        self.assertEqual(bundle["assetPrefix"], "../")
        self.assertEqual(bundle["headings"], ["北", "东", "南", "西"])
        self.assertIn("play", bundle["messages"])
        self.assertIn("pause", bundle["messages"])

    def test_multilocale_build_and_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "public"
            boards = build.write(out, private=False)
            self.assertGreater(len(boards), 0)
            build.guard(out)

            zh_html = (out / "index.html").read_text(encoding="utf-8")
            en_html = (out / "en/index.html").read_text(encoding="utf-8")
            ja_html = (out / "ja/index.html").read_text(encoding="utf-8")
            pl_html = (out / "pl/index.html").read_text(encoding="utf-8")

            self.assertIn('<html lang="zh-CN" dir="ltr">', zh_html)
            self.assertIn('<html lang="en" dir="ltr">', en_html)
            self.assertIn('<html lang="ja" dir="ltr">', ja_html)
            self.assertIn('<html lang="pl" dir="ltr">', pl_html)
            for doc in (zh_html, en_html, ja_html, pl_html):
                self.assertNotIn("{{", doc)
                self.assertIn("data-locale-switch", doc)
            # Browser language auto-redirect only on root page
            self.assertIn("navigator.languages", zh_html)
            self.assertNotIn("navigator.languages", en_html)
            self.assertNotIn("navigator.languages", ja_html)
            self.assertNotIn("navigator.languages", pl_html)
            self.assertIn('href="site.css?v=', zh_html)
            self.assertIn('href="../site.css?v=', en_html)
            self.assertIn('src="../js/page.js?v=', en_html)

            # Inline i18n JSON parses cleanly
            m = re.search(r'<script type="application/json" id="i18n">(.*?)</script>', zh_html, re.S)
            self.assertIsNotNone(m)
            parsed = json.loads(m.group(1))
            self.assertEqual(parsed["locale"], "zh-CN")
            self.assertEqual(parsed["assetPrefix"], "")

            m_en = re.search(r'<script type="application/json" id="i18n">(.*?)</script>', en_html, re.S)
            self.assertIsNotNone(m_en)
            parsed_en = json.loads(m_en.group(1))
            self.assertEqual(parsed_en["locale"], "en")
            self.assertEqual(parsed_en["assetPrefix"], "../")

            # Locale-specific data/firsts generated
            zh_first = json.loads((out / "data/firsts/13.json").read_text(encoding="utf-8"))
            self.assertEqual(zh_first["heading_name"], "北")
            self.assertIn("格", zh_first["title"])
            en_first = json.loads((out / "en/data/firsts/13.json").read_text(encoding="utf-8"))
            self.assertEqual(en_first["heading_name"], "north")

            # Localized /ask/ pages generated for every locale
            for rel, lang_attr, css_ref in (
                ("ask/index.html", 'lang="zh-CN"', 'href="../site.css?v='),
                ("en/ask/index.html", 'lang="en"', 'href="../../site.css?v='),
                ("ja/ask/index.html", 'lang="ja"', 'href="../../site.css?v='),
                ("pl/ask/index.html", 'lang="pl"', 'href="../../site.css?v='),
            ):
                ask_html = (out / rel).read_text(encoding="utf-8")
                self.assertIn(lang_attr, ask_html)
                self.assertIn(css_ref, ask_html)
                self.assertNotIn("{{", ask_html)
                self.assertIn("data-locale-switch", ask_html)
                self.assertIn('id="ask-i18n"', ask_html)
                if rel == "ask/index.html":
                    self.assertIn("navigator.languages", ask_html)
                    self.assertIn('"../"', ask_html)
                    self.assertIn('"ask/"', ask_html)
                else:
                    self.assertNotIn("navigator.languages", ask_html)

            # Localized /spirals/ pages generated for every locale
            for rel, lang_attr, css_ref in (
                ("spirals/index.html", 'lang="zh-CN"', 'href="../site.css?v='),
                ("en/spirals/index.html", 'lang="en"', 'href="../../site.css?v='),
                ("ja/spirals/index.html", 'lang="ja"', 'href="../../site.css?v='),
                ("pl/spirals/index.html", 'lang="pl"', 'href="../../site.css?v='),
            ):
                sp_html = (out / rel).read_text(encoding="utf-8")
                self.assertIn(lang_attr, sp_html)
                self.assertIn(css_ref, sp_html)
                self.assertNotIn("{{", sp_html)
                self.assertIn("data-locale-switch", sp_html)
                self.assertIn('id="spirals-i18n"', sp_html)
                if rel == "spirals/index.html":
                    self.assertIn("navigator.languages", sp_html)
                    self.assertIn('"spirals/"', sp_html)
                else:
                    self.assertNotIn("navigator.languages", sp_html)
            self.assertTrue((out / "spirals/four.png").is_file())
            self.assertTrue((out / "spirals/four-crossing.png").is_file())
            self.assertTrue((out / "spirals/five.png").is_file())
            self.assertTrue((out / "spirals/five.cpp").is_file())


if __name__ == "__main__":
    unittest.main()
