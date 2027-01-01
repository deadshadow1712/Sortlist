"""One-way reads with a physically separate source, test DB and edit layer."""
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from sortlist.server import create_app
from test_api import SUPERVISOR, find, item_in, jpeg, match
from test_csv_backup import V1


class TestMirror(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.home / "private.sqlite"
        self.main = self.enterContext(TestClient(
            create_app(self.home / "main.sqlite", test_mode=False), client=SUPERVISOR))
        self.clients = self.enterContext(ExitStack())
        self.restart()

    def restart(self):
        self.clients.close()
        self.client = self.clients.enter_context(TestClient(
            create_app(self.path, test_mode=True), client=SUPERVISOR))
        self.assertEqual(self.client.get("/mirror/api/inventory").status_code, 428)

    def send(self, path, body=None, *, method="POST", main=False, headers=None, status=200):
        client, prefix = (self.main, "/api/") if main else (self.client, "/mirror/api/")
        r = client.request(method, prefix + path, json=body, headers=headers or {})
        self.assertEqual(r.status_code, status, r.text)
        if status == 200:
            return r.json()

    def sync(self):
        return self.send("source", self.main.get("/api/inventory").json())

    def test_category_catalog_is_one_way_and_survives_without_items(self):
        self.send("categories", {"name": "Nur Hauptliste"}, main=True)
        state = self.sync()
        self.assertIn("Nur Hauptliste", state["categories"])
        self.send("categories", {"name": "Nur Test"})
        self.restart()
        state = self.sync()
        self.assertIn("Nur Test", state["categories"])
        with closing(sqlite3.connect(self.home / "test-changes.sqlite3")) as store:
            self.assertNotIn("Nur Hauptliste", "".join(store.iterdump()))
        self.send("items", {"box": "K01", "name": "Pumpe", "category": "Wasserkühlung"}, main=True)
        main = self.main.get("/api/inventory").json()
        state = self.sync()
        self.assertCountEqual(state["categories"], [*main["categories"], "Nur Test"])
        self.assertEqual(item_in(state, "K01", 1)["category"], "Wasserkühlung")
        self.send("items", {"box": "K02", "name": "Adapter", "category": "Nur Test"})
        self.restart()
        state = self.sync()
        self.assertEqual(item_in(state, "K02", 2)["category"], "Nur Test")
        reset = self.send("reset", {}, headers={"If-Match": f'"{state["version"]}"'})["inventory"]
        self.assertEqual(reset["categories"], main["categories"])
        self.assertEqual(self.main.get("/api/inventory").json(), main)
        self.assertNotIn("Nur Test", self.client.get("/api/inventory").json()["categories"])

    def test_legacy_source_categories_do_not_pin_later_changes(self):
        for i in range(3):
            self.send("items", {"box": "K01", "name": f"Adapter {i}"}, main=True)
        old = self.main.get("/api/inventory").json()
        del old["categories"]
        for item, name in zip(old["boxes"][0]["items"], ("Adapter", "ADAPTER", "Adapter")):
            item["category"] = name
        state = self.send("source", old)
        self.assertEqual(state["categories"], ["Adapter"])
        self.assertEqual([i["category"] for i in state["boxes"][0]["items"]], ["Adapter"] * 3)
        self.send("items/2/adjust", {"delta": 1})
        self.restart()
        old["version"] += 1
        old["boxes"][0]["items"][1]["category"] = "Zubehör"
        changed = item_in(self.send("source", old), "K01", 2)
        self.assertEqual((changed["n"], changed["category"]), (2, "Zubehör"))

    def test_equal_frequency_uses_first_source_item_across_boxes(self):
        self.send("items", {"box": "K02", "name": "Erster", "category": "Lüfter"}, main=True)
        self.send("items", {"box": "K01", "name": "Zweiter"}, main=True)
        old = self.main.get("/api/inventory").json()
        del old["categories"]
        old["boxes"][0]["items"][0]["category"] = "Luefter"
        state = self.send("source", old)
        self.assertEqual(state["categories"], ["Lüfter"])
        self.assertEqual([b["items"][0]["category"] for b in state["boxes"][:2]], ["Lüfter", "Lüfter"])

    def test_pre_catalog_test_edits_are_migrated(self):
        self.sync()
        self.send("items", {"box": "K01", "name": "Stativ", "category": "Fototechnik"})
        self.clients.close()
        with closing(sqlite3.connect(self.home / "test-changes.sqlite3")) as store:
            store.execute("DROP TABLE category_names")
        self.restart()
        state = self.sync()
        self.assertIn("Fototechnik", state["categories"])
        item = item_in(state, "K01", 1)
        self.assertEqual(item["category"], "Fototechnik")
        self.send("items/1", {"box": "K01", "name": "Stativ", "n": 1, "category": ""},
                  method="PUT", headers=match(item))
        self.restart()
        self.assertIn("Fototechnik", self.sync()["categories"])

    def test_invalid_source_categories_rejected_before_sync(self):
        self.send("items", {"box": "K01", "name": "Kabel"}, main=True)
        source = self.main.get("/api/inventory").json()
        for value in ("", "A" * 46, "USB\0C"):
            self.send("source", {**source, "categories": [value]}, status=422)
        source["boxes"][0]["items"][0]["category"] = "USB\0C"
        self.send("source", source, status=422)
        self.assertEqual(self.client.get("/mirror/api/inventory").status_code, 428)

    def test_isolation_and_explicit_reset(self):
        initial = self.client.get("/api/inventory").json()
        self.assertEqual(self.main.get("/mirror/api/inventory").status_code, 404)
        self.assertEqual(self.main.get("/api/csv/source").status_code, 404)
        self.assertEqual(self.client.get("/mirror/api/csv", headers={"Sec-Fetch-Site":"cross-site"}).status_code, 403)
        self.send("source", {}, headers={"Sec-Fetch-Site":"same-site"}, status=403)
        self.send("items", {"box":"K01", "name":"Hauptinventar", "n":3}, main=True)
        state = self.sync()
        self.assertEqual(state["source_version"], 2)
        main = self.main.get("/api/inventory").json()
        self.send("items/1/adjust", {"delta":1})
        self.send("items", {"box":"K01","name":"Zusatz","img":jpeg()})
        self.send("boxes/K02", method="DELETE", headers=match(find(state["boxes"], "K02")))
        self.assertTrue(self.client.get("/mirror/api/trash").json()["entries"])
        self.assertEqual(self.client.get("/mirror/api/csv/source").content, self.main.get("/api/csv").content)
        self.assertNotEqual(self.client.get("/mirror/api/csv").content, self.main.get("/api/csv").content)
        self.send("reset", {}, status=428)
        self.send("reset", {}, headers={"If-Match":'"2"'}, status=412)
        rev = self.sync()["version"]
        state = self.send("reset", {}, headers={"If-Match":f'"{rev}"'})["inventory"]
        self.assertEqual(len(state["boxes"]), 10)
        self.assertEqual([x["n"] for x in state["boxes"][0]["items"]], [3])
        self.assertFalse(self.client.get("/mirror/api/trash").json()["entries"])
        self.assertEqual(self.main.get("/api/inventory").json(), main)
        self.assertEqual(self.client.get("/api/inventory").json(), initial)
        self.assertEqual(self.client.get("/mirror/api/items/2/photo").status_code, 404)

    def test_rebase_preserves_edits_only_and_maps_colliding_ids(self):
        self.send("items", {"box":"K01","name":"Alt","img":jpeg(),"n":2}, main=True)
        state = self.sync()
        self.assertTrue(item_in(state, "K01", 1)["source_photo"].startswith("items/1/photo?"))
        self.send("items/1/adjust", {"delta":1})
        self.send("items", {"box":"K02","name":"Lokal","img":jpeg()})
        self.send("boxes", {"loc":1,"name":"Zusatzkiste","img":jpeg()})
        self.send("items/1", {"box":"K01","name":"Neu","n":10}, method="PUT",
                  headers={"If-Match":'"1"'}, main=True)
        self.send("items", {"box":"K02","name":"Nur Hauptliste"}, main=True)
        self.send("boxes", {"loc":1,"name":"Neue Hauptkiste"}, main=True)
        state = self.sync()
        self.assertEqual(item_in(state, "K01", 1)["n"], 3)
        self.assertEqual(item_in(state, "K01", 1)["name"], "Neu")
        self.assertEqual(item_in(state, "K02", 2)["name"], "Lokal")
        self.assertEqual(item_in(state, "K02", 3)["name"], "Nur Hauptliste")
        self.assertEqual(find(state["boxes"], "K11")["code"], "K12")
        self.assertEqual(find(state["boxes"], "K12")["code"], "K11")
        self.send("items/1", {"box":"K01","name":"Neu","n":3,"img":-1}, method="PUT",
                  headers=match(item_in(state, "K01", 1)))
        self.restart()
        after = self.sync()
        self.assertNotIn("source_photo", item_in(after, "K01", 1))
        self.assertEqual(item_in(after, "K02", 3)["name"], "Nur Hauptliste")
        self.assertEqual(find(after["boxes"], "K11")["name"], "Zusatzkiste")
        for path in ("boxes/K11/photo","items/2/photo","items/2/photo?thumbnail=1"):
            self.assertEqual(self.client.get("/mirror/api/"+path).headers["content-type"], "image/jpeg")
        with closing(sqlite3.connect(self.home / "test-changes.sqlite3")) as store:
            self.assertEqual(store.execute("SELECT COUNT(*) FROM changes").fetchone()[0], 3)
            self.assertNotIn("Nur Hauptliste", "".join(store.iterdump()))

    def test_deleted_container_gets_new_main_items_and_undo_is_safe(self):
        box = self.sync()["boxes"][0]
        self.send("boxes/K01", method="DELETE", headers=match(box))
        self.send("items", {"box":"K01", "name":"Neu"}, main=True)
        self.assertEqual(item_in(self.sync(), "K01", 1)["name"], "Neu")
        self.send("trash/1/restore", {}, status=409)
        self.assertEqual(len(self.client.get("/mirror/api/trash").json()["entries"]), 1)

    def test_undo_releases_override_and_local_trash_survives_restart(self):
        self.send("items", {"box":"K01","name":"Alt"}, main=True)
        self.sync()
        self.send("items/1/adjust", {"delta":1})
        self.send("items/1/adjust", {"delta":-1})
        self.send("items/1", method="DELETE", headers={"If-Match":'"1"'}, main=True)
        self.assertFalse(self.sync()["boxes"][0]["items"])
        self.send("places", {"name":"Garage"})
        self.send("places/2", method="DELETE", headers={"If-Match":'"1"'})
        self.restart()
        self.sync()
        restore = self.send("trash/1/restore", {})
        self.assertEqual(find(restore["inventory"]["places"], 2)["name"], "Garage")
        self.assertEqual(len(self.main.get("/api/inventory").json()["places"]), 1)

    def test_failed_or_outdated_source_cannot_clobber_edits(self):
        old = self.main.get("/api/inventory").json()
        self.send("items", {"box":"K01","name":"Kabel"}, main=True)
        self.sync()
        with ThreadPoolExecutor(max_workers=4) as threads:
            list(threads.map(lambda _: self.send("items/1/adjust", {"delta":1}), range(8)))
        edited = self.sync()
        self.assertEqual(item_in(edited, "K01", 1)["n"], 9)
        self.send("source", old, status=409)
        old["version"] = 20
        old["boxes"][1]["id"] = "K01"
        self.send("source", old, status=422)
        self.assertEqual(edited, self.sync())
        self.assertEqual(self.main.get("/api/inventory").json()["boxes"][0]["items"][0]["n"], 1)

    def test_older_source_needs_explicit_confirmation_even_after_restart(self):
        old = self.main.get("/api/inventory").json()
        self.send("items", {"box":"K01","name":"Aus Hauptbestand"}, main=True)
        self.sync()
        self.send("items/1/adjust", {"delta":1})
        self.restart()
        blocked = self.client.post("/mirror/api/source", json=old)
        self.assertEqual(blocked.status_code, 409)
        version = blocked.headers["X-Sortlist-Reconnect"]
        self.send("reconnect", old, status=428)
        self.send("reconnect", old, headers={"If-Match":'"1"'}, status=412)
        fresh = self.send("reconnect", old, headers={"If-Match":f'"{version}"'})
        self.assertEqual(fresh["boxes"][0]["id"], "K11")
        self.assertEqual(fresh["boxes"][0]["items"], [])

    def test_csv_import_preview_conflict_then_repeat_and_restart(self):
        self.sync()
        headers = {"Content-Type":"text/csv"}
        def post(path, status):
            response = self.client.post("/mirror/api/csv/"+path, content=V1, headers=headers)
            self.assertEqual(response.status_code, status, response.text)
            return response.json()
        preview = post("preview", 200)
        self.assertFalse(preview["starter"])
        post("import", 428)
        headers["If-Match"] = '"1"'
        post("import", 412)
        headers["If-Match"] = f'"{preview["version"]}"'
        self.assertEqual(post("import", 200)["items"], 4)
        self.restart()
        self.sync()
        self.assertEqual(post("preview", 200)["skipped"], 4)
        self.assertEqual(len(self.main.get("/api/inventory").json()["places"]), 1)
