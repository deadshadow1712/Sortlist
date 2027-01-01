"""Downloads from an isolated inventory through the normal Supervisor routes."""

import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader

from sortlist import database as db
from sortlist.server import create_app
from test_api import SUPERVISOR


class InventoryReports(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "inventory.sqlite3"
        self.client = self.enterContext(TestClient(create_app(self.path), client=SUPERVISOR))

    def export(self, extension, prefix=""):
        response = self.client.get(f"{prefix}/api/export.{extension}")
        self.assertEqual(response.status_code, 200)
        mime = "pdf" if extension == "pdf" else "vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        self.assertEqual(response.headers["content-type"], "application/" + mime)
        self.assertIn("attachment", response.headers["content-disposition"])
        self.assertIn("no-store", response.headers["cache-control"])
        return BytesIO(response.content)

    def test_xlsx_values_summaries_and_literal_user_input(self):
        name = '=HYPERLINK("https://example.invalid","Klick")'
        for data in ({"name": name, "n": None, "category": "#REF!", "note": "Öl\x02 & ¼"},
                     {"name": "Kabel", "n": 0, "connector_a": "USB", "length_cm": 50},
                     {"name": "Stecker", "n": 4, "missing": True}):
            self.client.post("/api/items", json={"box": "K01", **data}).raise_for_status()
        self.client.post("/api/places", json={"name": "Büro"}).raise_for_status()
        original = self.client.get("/api/inventory").json()
        book = load_workbook(self.export("xlsx"))
        items, boxes, places = book.worksheets
        self.assertEqual(book.sheetnames, ["Gegenstände", "Kisten", "Lagerorte"])
        self.assertIn("Hauptbestand", items["A1"].value)
        self.assertEqual((items.auto_filter.ref, items.freeze_panes), ("A2:L5", "B3"))
        self.assertEqual((items["A3"].value, items["C3"].value, items["G3"].value), (name, "#REF!", "Öl  & ¼"))
        self.assertEqual((items["A3"].data_type, items["C3"].data_type), ("s", "s"))
        self.assertEqual([items[f"B{row}"].value for row in (3, 4, 5)], [None, 0, 4])
        self.assertEqual((items["E4"].value, items["J4"].value, items["L4"].value), ("K01", "USB", 50))
        self.assertEqual(items["H5"].value, "Ja")
        self.assertEqual(boxes.max_row, 12)  # includes the nine empty boxes
        self.assertEqual([cell.value for cell in boxes[3]][5:], [3, 4, 1, 1])
        self.assertEqual((places["A3"].value, places["C3"].value), ("Büro", 0))
        self.assertEqual(original, self.client.get("/api/inventory").json())

    def test_pdf_repeats_group_on_each_page_and_never_renders_note_markup(self):
        with db.transaction(self.path, write=True) as conn:
            conn.execute("DELETE FROM boxes WHERE id != 1")
            conn.execute("UPDATE boxes SET code='K21', name='Zubehör'")
            conn.executemany("INSERT INTO items(name, box_id, quantity, note, category) VALUES (?,1,NULL,?,?)",
                             [(f"Lüfter {i:03d}", '<img src="local"> & <b>Bild</b>', "Gehäuse") for i in range(60)]
                             + [("W" * 100, "M" * 195 + "ENDE!", "X" * 45)])
        pages = PdfReader(self.export("pdf")).pages
        self.assertGreater(len(pages), 1)
        texts = []
        for number, page in enumerate(pages, 1):
            self.assertAlmostEqual(float(page.mediabox.width), 595.28, places=1)
            text = page.extract_text()
            for word in ("Keller / K21 / Zubehör", "Bezeichnung", "Stück  —", f"Seite {number}"):
                self.assertIn(word, text)
            texts.append(text)
        all_text = "".join(texts)
        self.assertEqual(all_text.count("Lüfter"), 60)
        self.assertIn('<img src="local"> & <b>Bild</b>', all_text)
        self.assertIn("ENDE!", "".join(texts[-1].split()))

    def test_blank_inventory_and_separate_test_export(self):
        self.assertEqual(load_workbook(self.export("xlsx")).worksheets[0].max_row, 2)
        self.assertIn("Keller / K10 / Leer", PdfReader(self.export("pdf")).pages[0].extract_text())
        self.assertEqual(self.client.get("/api/export.exe").status_code, 422)
        with TestClient(create_app(self.path.with_name("test.sqlite"), test_mode=True), client=SUPERVISOR) as client:
            client.post("/mirror/api/source", json=self.client.get("/api/inventory").json()).raise_for_status()
            client.post("/mirror/api/items", json={"name": "Nur im Test", "box": "K01"}).raise_for_status()
            page = PdfReader(BytesIO(client.get("/mirror/api/export.pdf").content)).pages[0].extract_text()
            self.assertIn("Testbestand", page)
            self.assertIn("Nur im Test", page)
            self.assertNotIn("Nur im Test", PdfReader(BytesIO(client.get("/api/export.pdf").content))
                             .pages[0].extract_text())
