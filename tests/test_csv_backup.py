"""CSV v1 is a persistent user-facing format. Keep this fixture across upgrades."""

import csv
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from sortlist import csv_backup as backup, database as db


# Fixed external text, deliberately independent of the current writer and app version.
HEADER = ("Version;Lagerort;Kistennummer;Kistenname;Name;Menge;Notiz;Kategorie;Favorit;"
          "Vermisst;AnschlussA;AnschlussB;LaengeCm;Kuerzel\r\n")
CABLE = '1;Dominik Keller;DK01;Computer;Kabel;2;"a;b ""USB""\nÄ";Zubehör;1;0;USB-C;HDMI;200;DK\r\n'
V1 = (HEADER + CABLE + CABLE +
      "1;Dominik Keller;DK01;Computer;Hülle;;;;0;0;;;;DK\r\n"
      "1;Dominik Keller;DK03;;Kabel;0;;;0;1;;;;DK\r\n"
      "1;Dominik Keller;DK04;;;;;;;;;;;DK\r\n"
      "1;Dachboden Klein;;;;;;;;;;;;DKA\r\n").encode("utf-8-sig")


class CSVBackup(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "inventory.sqlite3"
        db.initialize(path)
        self.conn = self.enterContext(db.transaction(path, write=True))

    def load(self, data, preview=False):
        return backup.import_csv(self.conn, data, preview=preview)

    def test_v1_compatibility_and_preview(self):
        before = db.snapshot(self.conn)
        preview = self.load(V1, preview=True)
        self.assertEqual(preview, dict(places=2, boxes=3, items=4, skipped=0, starter=True))
        self.assertEqual(before, db.snapshot(self.conn))
        self.assertEqual(self.load(V1), preview)
        state = db.changed_snapshot(self.conn)
        self.assertEqual([p["prefix"] for p in state["places"]], ["DK", "DKA"])
        first, second, empty = state["boxes"]
        self.assertEqual((first["code"], first["name"]), ("DK01", "Computer"))
        self.assertGreater(int(first["id"][1:]), 10)
        self.assertEqual([i["n"] for i in first["items"]], [2, 2, None])
        self.assertEqual(second["items"][0]["n"], 0)
        self.assertTrue(second["items"][0]["missing"])
        self.assertEqual(empty["items"], [])
        self.assertEqual(backup.export_csv(self.conn), V1)
        self.assertEqual(self.load(V1), dict(places=0, boxes=0, items=0, skipped=4, starter=False))
        self.assertEqual(db.snapshot(self.conn), state)

    def test_category_spelling_is_matched_before_duplicate_check(self):
        self.load(V1)
        state = db.changed_snapshot(self.conn)
        self.assertEqual(state["categories"], ["Zubehör"])
        alias = V1.replace("Zubehör".encode(), b"ZUBEHOER")
        self.assertEqual(self.load(alias)["skipped"], 4)
        extra = V1.replace("Zubehör".encode(), b"HDMI")
        self.assertEqual(self.load(extra, preview=True)["items"], 2)
        self.assertEqual(db.snapshot(self.conn), state)
        self.assertEqual(self.load(extra)["items"], 2)
        self.assertCountEqual(db.snapshot(self.conn)["categories"], ["Zubehör", "HDMI"])

    def test_read_only_source_matches_database_bytes_without_test_edits(self):
        self.load(V1)
        state = db.changed_snapshot(self.conn)
        places = [SimpleNamespace(**p) for p in state["places"]]
        boxes = [SimpleNamespace(**b) for b in state["boxes"]]
        for box in boxes:
            box.items = [SimpleNamespace(**item) for item in box.items]
        source = SimpleNamespace(places=places, boxes=boxes)
        self.assertEqual(backup.export_source(source), backup.export_csv(self.conn))
        self.conn.execute("UPDATE items SET quantity=7")
        self.assertEqual(backup.export_source(source), V1)
        self.assertNotEqual(backup.export_csv(self.conn), V1)

    def test_no_overwrites_or_lost_duplicates(self):
        self.load(V1.replace(CABLE.encode(), b"", 1))
        self.conn.execute("UPDATE boxes SET photo=X'ABCD',rev=rev+1 WHERE code='DK01'")
        self.conn.execute("INSERT INTO item_photos(item_id,photo,thumb) VALUES (1,X'FF00',X'00')")
        db.changed_snapshot(self.conn)
        self.assertEqual(self.load(V1), dict(places=0, boxes=0, items=1, skipped=3, starter=False))
        self.assertEqual(self.conn.execute("SELECT photo FROM boxes WHERE code='DK01'").fetchone()[0], b"\xab\xcd")
        self.assertEqual(self.conn.execute("SELECT photo FROM item_photos").fetchone()[0], b"\xff\0")
        self.assertEqual(self.load(V1)["skipped"], 4)
        self.assertEqual(db.version(self.conn), 2)

    def test_preexisting_boxes_are_not_templates(self):
        original = backup.export_csv(self.conn)
        self.assertFalse(self.load(original)["starter"])
        db.changed_snapshot(self.conn)
        self.assertFalse(self.load(V1)["starter"])
        self.assertEqual(len(db.snapshot(self.conn)["boxes"]), 13)
        self.assert_rejected(original.replace(b"K01;;", b"K01;Computer;"), 409)
        self.assert_rejected(original.replace(b";Keller;", b";Kueche;"), 409)

    def test_formula_escaping_is_reversible_and_photos_are_excluded(self):
        values = ["=x", " +x", "-x", "@x", "'=x", "'x", "\t+x", "＝x", "'"]
        self.conn.executemany("INSERT INTO items(box_id,name,quantity,note) VALUES (1,?,99999,?)",
                              [(name, "'@" + name) for name in values])
        self.conn.execute("UPDATE boxes SET name='=x', photo=X'FFFF' WHERE id=1")
        raw = backup.export_csv(self.conn)
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";"))[1:1+len(values)]
        self.assertEqual([row[4] for row in rows], ["'" + v for v in values])
        self.assertTrue(all(row[3] == "'=x" for row in rows))
        self.conn.execute("DELETE FROM items")
        self.load(raw)
        self.assertEqual([r[0] for r in self.conn.execute("SELECT name FROM items ORDER BY id")], values)
        self.assertEqual(backup.export_csv(self.conn), raw)

    def assert_rejected(self, data, status=422):
        before = db.snapshot(self.conn)
        with self.assertRaises(HTTPException) as error:
            self.load(data)
        self.assertEqual(error.exception.status_code, status, error.exception.detail)
        self.assertEqual(db.snapshot(self.conn), before)

    def test_atomic_rejection_of_bad_data_even_in_late_rows(self):
        for bad in (b"", HEADER.encode(), V1[:-2]+b"\xff", V1.replace(b"Name;", b"Other;"),
                    V1.replace(b"1;Dach", b"2;Dach"), V1 + b'1;"unterminated',
                    V1.replace(b";DK03;", b";K03;"), V1.replace(b";DK03;", b";DK00;"),
                    V1.replace(b"Kabel;0;", b"Kabel;-1;"), V1.replace(b"Kabel;0;", b"Kabel;100000;"),
                    V1.replace(b"Kabel;0;", b";0;"), V1.replace(b"Kabel;0;", b"K\0abel;0;"),
                    V1.replace(b"Kabel;0;", b"a" * 101 + b";0;"), V1.replace(b";200;", b";0;"),
                    V1.replace(b";0;1;", b";0;2;"), V1 + b"1;incomplete"):
            with self.subTest(data=bad[-100:]):
                self.assert_rejected(bad)
        self.assert_rejected(V1.replace(b"DK04;;", b"DK01;Different;"), 409)
        self.assert_rejected(V1.replace(b";DKA\r\n", b";DK\r\n"), 409)

    def test_symmetric_size_limit_and_optional_bom(self):
        self.assertEqual(self.load(V1[3:])["items"], 4)
        with patch.object(backup, "MAX_CSV", len(V1) - 1):
            self.assert_rejected(V1, 413)
            with self.assertRaises(HTTPException) as error:
                backup.export_csv(self.conn)
            self.assertEqual(error.exception.status_code, 413)
