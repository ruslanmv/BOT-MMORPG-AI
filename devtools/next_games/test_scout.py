"""Regression checks for the local Game Scout generator."""

import json
import unittest
from urllib.parse import urlparse

import plan_100
import rights


class ScoutTests(unittest.TestCase):
    def test_foobillard_pilot_stays_private_even_with_open_code(self):
        for title in ("FooBillard++", "foobillard", "foobillardplus"):
            with self.subTest(title=title):
                rule = rights.rights_for({"title": title, "licence": "open"})
                self.assertEqual(rule["category"], "research_only")
                self.assertEqual(rule["model_distribution"], "pending_review")
                self.assertFalse(rule["public_screenshots"])
                self.assertFalse(rule["commercial_promotion"])
                for item in ("model", "video", "screenshots", "store_page"):
                    self.assertFalse(rights.may_publish(rule, item))

    def test_generated_pages_follow_plan(self):
        rows = plan_100.build()
        self.assertEqual(len({row["title"] for row in rows}), 100)
        for file, generate in [
            ("scout.html", plan_100.scout_page),
            ("plan.html", plan_100.page),
        ]:
            self.assertEqual(
                (plan_100.HERE / file).read_text(encoding="utf-8"), generate(rows)
            )
        self.assertIn('href="scout.html"', plan_100.page(rows))

    def test_inline_data_cannot_close_script(self):
        rows = [{"title": "</script><script>unexpected()</script>"}]
        page = plan_100.scout_page(rows)
        data = page.split('type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(data), rows)

    def test_preview_references(self):
        script = (plan_100.HERE / "previews.js").read_text(encoding="utf-8")
        previews = json.loads(script.split("const previews = ")[1].strip().rstrip(";"))
        self.assertTrue(previews)
        self.assertLessEqual(set(previews), {r["title"] for r in plan_100.build()})
        for item in previews.values():
            for field in ("source", "image"):
                url = urlparse(item[field])
                self.assertEqual(url.scheme, "https")
                self.assertTrue(url.hostname)
