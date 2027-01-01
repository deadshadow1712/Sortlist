"""Check the generated Home Assistant app without touching the working tree."""

import tempfile
import unittest
from pathlib import Path

from scripts.prepare_test import prepare


class TestChannel(unittest.TestCase):
    def test_test_app_uses_its_own_brand_and_version(self):
        original = Path("sortlist")
        config = original.joinpath("config.yaml").read_text("utf-8")
        with tempfile.TemporaryDirectory() as target:
            out = Path(target)
            prepare(out, 42)
            self.assertEqual({p.name for p in out.iterdir()}, {"repository.yaml", "sortlist"})
            app = out / "sortlist"
            generated = (app / "config.yaml").read_text("utf-8")
            self.assertIn('-test.42"', generated)
            self.assertIn("name: Sortlist Test", generated)
            self.assertIn("panel_title: Sortlist Test", generated)
            self.assertIn("slug: sortlist\n", generated)
            html = (app / "www/index.html").read_text("utf-8")
            self.assertIn("Sortlist Test", html)
            self.assertIn('class="test-banner"', html)
            self.assertNotIn('style=', html)
            version = next(line for line in generated.splitlines() if line.startswith("version: ")).split('"')[1]
            for asset in ("app.js", "style.css"):
                self.assertIn(f'"./{asset}?v={version}"', html)
                self.assertNotIn(f'"./{asset}"', html)
            self.assertFalse((original / "www/test-channel").exists())
            self.assertTrue((app / "www/test-channel").is_file())
            for name in ("mirror.js", "csv.js", "backups.js", "statistics.js", "views.js", "overview.js", "speech.js", "formats.js", "labels.js", "label-print.js", "search.js", "api.js", "organization.js", "box-links.js", "trash.js"):
                self.assertIn(f'"./{name}?v={version}"', html)
                self.assertEqual((app / "www" / name).read_bytes(), (original / "www" / name).read_bytes())
            for name in ("icon.png", "logo.png"):
                self.assertTrue((app / name).read_bytes().startswith(b"\x89PNG"))
            for name in ("server.py", "database.py", "categories.py", "markers.py", "reports.py", "backups.py", "trash.py", "schema.sql", "Dockerfile", "www/app.js"):
                self.assertEqual((app / name).read_bytes(), (original / name).read_bytes())
            self.assertEqual((original / "config.yaml").read_text("utf-8"), config)
            with self.assertRaises(ValueError):
                prepare(out, 43)

    def test_invalid_build_number(self):
        with tempfile.TemporaryDirectory() as target:
            with self.assertRaises(ValueError):
                prepare(Path(target), 0)
