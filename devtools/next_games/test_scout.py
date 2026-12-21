"""Regression checks for the local Game Scout generator."""

import json
import unittest
from urllib.parse import urlparse

import plan_100


class ScoutTests(unittest.TestCase):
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
