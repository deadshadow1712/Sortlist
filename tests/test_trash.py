"""Trash lifecycle through the same HTTP interface as the shared inventory."""

import sqlite3
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from fastapi.testclient import TestClient

from sortlist.server import create_app

if __package__:
    from .test_api import CABLE, ITEM, SUPERVISOR, find, item_in, jpeg, match
else:
    from test_api import CABLE, ITEM, SUPERVISOR, find, item_in, jpeg, match


THIRTY_DAYS = 30 * 24 * 60 * 60


class TrashTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch("sortlist.trash.now", return_value=1_900_000_000))
        self.path = Path(self.enterContext(TemporaryDirectory())) / "inventory.sqlite"
        self.app = create_app(self.path)
        self.client = self.enterContext(TestClient(self.app, client=SUPERVISOR))

    def api(self, method, path, data=None, record=None, status=200):
        response = self.client.request(method, "/api/" + path, json=data,
                                       headers=match(record) if record else {})
        self.assertEqual(response.status_code, status, response.text)
        if status == 200:
            return response.json()

    def entries(self):
        result = self.api("GET", "trash")
        self.assertEqual(result["server_time"], self.clock.return_value)
        return result["entries"]

    def trash_rows(self):
        with closing(sqlite3.connect(self.path)) as conn:
            return conn.execute("SELECT id FROM trash ORDER BY id").fetchall()

    def test_upgrade_from_schema_4_and_5_keeps_item_photo_and_archived_box(self):
        added = self.api("POST", "items", {**ITEM, **CABLE, "img": jpeg()})
        item = item_in(added["inventory"], "K01", added["id"])
        photo = self.client.get(item["img"]).content
        deleted = self.api("DELETE", "boxes/K02", record=find(added["inventory"]["boxes"], "K02"))
        for version in (4, 5):
            path = self.path.with_name(f"v{version}.sqlite")
            with closing(sqlite3.connect(self.path)) as source, closing(sqlite3.connect(path)) as old:
                source.backup(old)
                old.executescript("""
                    DROP TABLE categories;
                    DROP INDEX box_slots;
                    ALTER TABLE boxes DROP COLUMN position;
                    ALTER TABLE boxes DROP COLUMN stack;
                    ALTER TABLE boxes DROP COLUMN stack_key;
                    ALTER TABLE items DROP COLUMN missing;
                    ALTER TABLE places DROP COLUMN color;
                    ALTER TABLE trash DROP COLUMN missing;
                    ALTER TABLE trash DROP COLUMN stack;
                    ALTER TABLE trash DROP COLUMN position;
                    ALTER TABLE trash DROP COLUMN color;
                    PRAGMA user_version=5;
                """)
                if version == 4:
                    old.executescript("DROP TABLE trash; PRAGMA user_version=4;")
            with TestClient(create_app(path), client=SUPERVISOR) as upgraded:
                expected = deleted["inventory"]
                self.assertEqual(upgraded.get("/api/inventory").json(),
                                 {**expected, "version": expected["version"] + 1})
                self.assertEqual(upgraded.get(item["img"]).content, photo)
                self.assertEqual(upgraded.get("/api/trash").json()["entries"],
                                 self.entries() if version == 5 else [])
                if version == 5:
                    saved = upgraded.post(f"/api/trash/{deleted['trash_id']}/restore", json={}).json()
                    box = find(saved["inventory"]["boxes"], "K02")
                    self.assertEqual((box["stack"], box["position"]), ("", None))

    def test_archived_legacy_category_is_matched_on_restore(self):
        saved = self.api("POST", "items", {**ITEM, "category": "Werkzeuge"})
        item = item_in(saved["inventory"], "K01", saved["id"])
        deleted = self.api("DELETE", f"items/{item['id']}", record=item)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.executescript("DROP TABLE categories; PRAGMA user_version=6;")
        with TestClient(create_app(self.path), client=SUPERVISOR) as upgraded:
            self.assertEqual(upgraded.get("/api/inventory").json()["categories"], [])
            upgraded.post("/api/categories", json={"name": "Werkzeug"}).raise_for_status()
            state = upgraded.post(f"/api/trash/{deleted['trash_id']}/restore", json={}).json()["inventory"]
            self.assertEqual(state["categories"], ["Werkzeug"])
            self.assertEqual(item_in(state, "K01", item["id"])["category"], "Werkzeug")

    def test_restore_item_after_restart_preserves_all_fields_and_both_images(self):
        added = self.api("POST", "items", {**ITEM, **CABLE, "missing": True, "img": jpeg((480, 320))})
        key = added["id"]
        original = item_in(added["inventory"], "K01", key)
        photos = {field: self.client.get(original[field]).content for field in ("img", "thumb")}
        deleted = self.api("DELETE", f"items/{key}", record=original)
        self.assertEqual(deleted["id"], key)
        self.assertFalse(find(deleted["inventory"]["boxes"], "K01")["items"])
        for field in photos:
            self.assertEqual(self.client.get(original[field]).status_code, 404)
        entry, = self.entries()
        self.assertEqual((entry["id"], entry["kind"], entry["parent"]), (deleted["trash_id"], "item", "K01"))
        self.assertEqual((entry["name"], entry["n"], entry["note"]), (ITEM["name"], 3, "2 m"))
        self.assertTrue({"photo", "thumb"}.isdisjoint(entry))
        with TestClient(create_app(self.path), client=SUPERVISOR) as second:
            restored = second.post(f"/api/trash/{entry['id']}/restore", json={})
            self.assertEqual(restored.status_code, 200, restored.text)
        state = restored.json()["inventory"]
        self.assertGreater(state["version"], deleted["inventory"]["version"])
        item = item_in(state, "K01", key)
        for field, value in original.items():
            if field not in ("rev", "img", "thumb"):
                self.assertEqual(item[field], value, field)
        self.assertGreater(item["rev"], original["rev"])
        for field, content in photos.items():
            self.assertEqual(self.client.get(item[field]).content, content)
        self.api("DELETE", f"items/{key}", record=original, status=412)
        self.assertEqual(self.entries(), [])

    def test_restore_parent_then_child_preserves_label_and_box_photo(self):
        place = self.api("POST", "places", {"name": "Dominik Keller", "color": "blue"})
        added = self.api("POST", "boxes", {"name": "Audio", "loc": place["id"], "img": jpeg(),
                                           "stack": "Fenster", "position": 3})
        box = find(added["inventory"]["boxes"], added["id"])
        photo = self.client.get(box["img"]).content
        loc = find(added["inventory"]["places"], box["loc"])
        self.api("DELETE", f"places/{loc['id']}", record=loc, status=409)
        self.assertEqual(self.entries(), [])
        self.api("DELETE", "boxes/" + box["id"], record=box)
        self.clock.return_value += 1
        self.api("DELETE", f"places/{loc['id']}", record=loc)
        parent, child = self.entries()
        self.assertEqual((parent["kind"], child["kind"], child["code"]), ("place", "box", "DK01"))
        self.api("POST", f"trash/{child['id']}/restore", {}, status=409)
        saved = self.api("POST", f"trash/{parent['id']}/restore", {})
        self.assertGreater(find(saved["inventory"]["places"], loc["id"])["rev"], loc["rev"])
        self.assertEqual(find(saved["inventory"]["places"], loc["id"])["color"], "blue")
        saved = self.api("POST", f"trash/{child['id']}/restore", {})
        current = find(saved["inventory"]["boxes"], box["id"])
        self.assertEqual((current["code"], current["loc"]), ("DK01", loc["id"]))
        self.assertEqual((current["stack"], current["position"]), ("Fenster", 3))
        self.assertGreater(current["rev"], box["rev"])
        self.assertEqual(self.client.get(current["img"]).content, photo)
        self.assertEqual(self.entries(), [])

    def test_restore_when_stack_position_is_occupied_leaves_restored_box_unassigned(self):
        data = {"name": "Audio", "loc": 1, "stack": "Fenster", "position": 3}
        added = self.api("POST", "boxes", data)
        key = added["id"]
        deleted = self.api("DELETE", "boxes/" + key, record=find(added["inventory"]["boxes"], key))
        other = self.api("POST", "boxes", {**data, "stack": "fenster"})
        restored = self.api("POST", f"trash/{deleted['trash_id']}/restore", {})
        boxes = restored["inventory"]["boxes"]
        self.assertEqual(find(boxes, other["id"])["position"], 3)
        self.assertEqual((find(boxes, key)["stack"], find(boxes, key)["position"]), ("", None))

    def test_restore_keeps_qr_id_and_fills_next_gap_if_number_was_reused(self):
        boxes = self.api("GET", "inventory")["boxes"]
        removed = self.api("DELETE", "boxes/K01", record=find(boxes, "K01"))
        self.api("DELETE", "boxes/K03", record=find(boxes, "K03"))
        new = self.api("POST", "boxes", {"name": "Ersatz", "loc": 1})
        restored = self.api("POST", f"trash/{removed['trash_id']}/restore", {})
        boxes = restored["inventory"]["boxes"]
        self.assertEqual(restored["id"], "K01")
        self.assertEqual(find(boxes, "K01")["code"], "K03")
        self.assertEqual(find(boxes, new["id"])["code"], "K01")

    def test_missing_parent_and_name_conflict_keep_entries_recoverable(self):
        added = self.api("POST", "items", {**ITEM, "n": None})
        item = item_in(added["inventory"], "K01", added["id"])
        deleted = self.api("DELETE", f"items/{item['id']}", record=item)
        box = find(deleted["inventory"]["boxes"], "K01")
        removed = self.api("DELETE", "boxes/K01", record=box)
        path = f"trash/{deleted['trash_id']}/restore"
        self.api("POST", path, {}, status=409)
        self.api("POST", path, {"loc": 1}, status=422)
        moved = self.api("POST", path, {"box": "K02"})
        self.assertIsNone(item_in(moved["inventory"], "K02", item["id"])["n"])
        place = self.api("POST", "places", {"name": "Büro"})
        saved = self.api("POST", f"trash/{removed['trash_id']}/restore", {"loc": place["id"]})
        self.assertEqual(find(saved["inventory"]["boxes"], "K01")["code"], "B01")
        old = self.api("POST", "places", {"name": "Dach"})
        loc = find(old["inventory"]["places"], old["id"])
        removed = self.api("DELETE", f"places/{loc['id']}", record=loc)
        self.api("POST", "places", {"name": "dach"})
        self.api("POST", f"trash/{removed['trash_id']}/restore", {}, status=409)
        self.assertEqual([x["id"] for x in self.entries()], [removed["trash_id"]])

    def test_only_one_device_can_restore_and_old_undo_cannot_revive_a_later_deletion(self):
        box = find(self.api("GET", "inventory")["boxes"], "K01")
        key = self.api("DELETE", "boxes/K01", record=box)["trash_id"]
        start = Barrier(2, timeout=10)

        def undo(client):
            start.wait()
            return client.post(f"/api/trash/{key}/restore", json={}).status_code

        with TestClient(create_app(self.path), client=SUPERVISOR) as other, ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(undo, [self.client, other])), [200, 404])
        current = find(self.api("GET", "inventory")["boxes"], "K01")
        other_key = self.api("DELETE", "boxes/K01", record=current)["trash_id"]
        self.assertNotEqual(other_key, key)
        self.api("POST", f"trash/{key}/restore", {}, status=404)
        self.api("DELETE", f"trash/{other_key}")
        self.assertEqual(self.trash_rows(), [])
        self.api("POST", f"trash/{other_key}/restore", {}, status=404)

    def test_thirty_day_deadline_is_per_entry_and_enforced_even_before_reading_trash(self):
        first, second = self.api("GET", "inventory")["boxes"][:2]
        key = self.api("DELETE", "boxes/K01", record=first)["trash_id"]
        entry, = self.entries()
        self.assertEqual(entry["deleted_at"], self.clock.return_value)
        self.assertEqual(entry["expires_at"], self.clock.return_value + THIRTY_DAYS)
        self.clock.return_value += 1
        next_key = self.api("DELETE", "boxes/K02", record=second)["trash_id"]
        self.clock.return_value = entry["expires_at"] - 1
        self.assertEqual([e["id"] for e in self.entries()], [next_key, key])
        self.clock.return_value += 1
        self.api("POST", f"trash/{key}/restore", {}, status=404)
        self.assertEqual(self.trash_rows(), [(next_key,)])
        self.assertEqual([e["id"] for e in self.entries()], [next_key])
        self.api("POST", f"trash/{next_key}/restore", {})

    def test_restart_purges_expired_rows_and_photos_before_first_request(self):
        added = self.api("POST", "items", {**ITEM, "img": jpeg()})
        item = item_in(added["inventory"], "K01", added["id"])
        deleted = self.api("DELETE", f"items/{item['id']}", record=item)
        self.assertEqual(self.trash_rows(), [(deleted["trash_id"],)])
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM item_photos").fetchone()[0], 0)
            flags = conn.execute("SELECT photo IS NOT NULL, thumb IS NOT NULL FROM trash").fetchone()
            self.assertEqual(flags, (1, 1))
        self.clock.return_value += THIRTY_DAYS
        create_app(self.path)
        self.assertEqual(self.trash_rows(), [])

    def test_idle_app_purges_without_a_request(self):
        box = find(self.api("GET", "inventory")["boxes"], "K01")
        with patch("sortlist.trash.RETENTION_SECONDS", 0.1):
            self.api("DELETE", "boxes/K01", record=box)
            with TestClient(create_app(self.path), client=SUPERVISOR):
                self.assertTrue(self.trash_rows())
                self.clock.return_value += 1
                timeout = time.monotonic() + 3
                while self.trash_rows() and time.monotonic() < timeout:
                    time.sleep(0.02)
                self.assertEqual(self.trash_rows(), [])

    def test_trash_is_private(self):
        box = find(self.api("GET", "inventory")["boxes"], "K01")
        key = self.api("DELETE", "boxes/K01", record=box)["trash_id"]
        with TestClient(create_app(self.path), client=("192.0.2.1", 4800)) as outside:
            self.assertEqual(outside.get("/api/trash").status_code, 403)
            self.assertEqual(outside.post(f"/api/trash/{key}/restore", json={}).status_code, 403)
            self.assertEqual(outside.delete(f"/api/trash/{key}").status_code, 403)
        self.assertEqual(self.client.get("/api/trash").headers["cache-control"], "no-store")
        self.assertEqual([e["id"] for e in self.entries()], [key])
