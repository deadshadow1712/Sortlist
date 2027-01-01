"""Automatic local snapshots, safe restores and one-way test data."""
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from sortlist import backups, database as db
from sortlist.server import create_app
from test_api import ITEM, SUPERVISOR, find, item_in, jpeg, match


def version(data):
    return {"If-Match": f'"{data["version"]}"'}


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.home / "inventory.sqlite3"
        self.store = backups.Backups(self.path)

    def start(self, test=False):
        return self.enterContext(TestClient(create_app(self.path, test_mode=test), client=SUPERVISOR))

    def test_schedule_and_rotation(self):
        db.initialize(self.path)
        with patch.object(backups, "time") as clock:
            now = 1800000000
            clock.time.side_effect = lambda: now
            clock.time_ns.side_effect = lambda: now * 10**9
            self.store.scheduled()
            self.assertEqual(self.store.listing()["entries"], [])
            with db.transaction(self.path, write=True) as conn:
                db.changed_snapshot(conn)
            for _ in range(9):
                self.store.scheduled()
                now += 60
                self.store.scheduled()
                now += backups.DAY - 60
            for _ in range(4):
                self.store.listing(create=True)
                now += 1
            rows = self.store.listing()["entries"]
            self.assertEqual([r["kind"] for r in rows], ["manual"] * 3 + ["auto"] * 7)
            now += 15 * backups.DAY
            self.store.scheduled()
            self.assertEqual([r["kind"] for r in self.store.listing()["entries"]], ["auto"])

    def test_restore_photos_preserves_qr_sequence_and_invalidates_old_forms(self):
        client = self.start()
        first = client.get("/api/inventory").json()
        client.put("/api/boxes/K01", headers=match(first["boxes"][0]),
                   json={"name": "Ersatzteile", "loc": 1, "img": jpeg()}).raise_for_status()
        data = client.post("/api/items", json={**ITEM, "img": jpeg((12, 8)), "category": "Kabel",
                                               "n": None}).json()["inventory"]
        item = item_in(data, "K01", 1)
        photos = [client.get(url).content for url in (data["boxes"][0]["img"], item["img"], item["thumb"])]
        self.assertTrue(all(b.startswith(b"\xff\xd8") for b in photos))
        other = client.post("/api/items", json={**ITEM, "name": "Nur Papierkorb"}).json()["inventory"]
        client.delete("/api/items/2", headers=match(item_in(other, "K01", 2))).raise_for_status()
        saved = client.post("/api/backups", json={}).json()["entries"][0]
        url = "/api/backups/" + saved["id"]
        download = client.get(url)
        self.assertEqual(len(download.content), saved["size"])
        self.assertEqual(download.headers["cache-control"], "no-store")
        self.assertNotIn(b"Nur Papierkorb", download.content)
        with closing(sqlite3.connect(self.store.folder / (saved["id"] + ".sqlite3"))) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM trash").fetchone()[0], 0)
        changed = client.put("/api/items/1", json=ITEM, headers=match(item)).json()["inventory"]
        stale = match(item_in(changed, "K01", 1))
        removed = client.delete("/api/items/1", headers=stale).json()
        client.delete("/api/trash/" + str(removed["trash_id"])).raise_for_status()
        client.put("/api/boxes/K01", headers=match(changed["boxes"][0]),
                   json={"name": "", "loc": 1, "img": None}).raise_for_status()
        new = client.post("/api/boxes", json={"loc": 1, "name": "Neu"}).json()
        endpoint = url + "/restore"
        restored = client.post(endpoint, json={"confirm": True}, headers=version(new["inventory"])).json()["inventory"]
        self.assertGreater(restored["version"], new["inventory"]["version"])
        old = item_in(restored, "K01", 1)
        self.assertEqual((old["n"], old["category"]), (None, "Kabel"))
        self.assertEqual([client.get(u).content for u in (restored["boxes"][0]["img"], old["img"], old["thumb"])],
                         photos)
        self.assertEqual(client.delete("/api/items/1", headers=stale).status_code, 412)
        self.assertEqual(len(client.get("/api/trash").json()["entries"]), 1)
        next_box = client.post("/api/boxes", json={"loc": 1, "name": "Neue Kiste"}).json()
        self.assertNotEqual(next_box["id"], new["id"])
        before = next(r for r in client.get("/api/backups").json()["entries"] if r["kind"] == "before")
        undo = client.post("/api/backups/" + before["id"] + "/restore", json={"confirm": True},
                           headers=version(next_box["inventory"])).json()["inventory"]
        self.assertEqual(find(undo["boxes"], new["id"])["name"], "Neu")
        self.assertEqual(undo["boxes"][0]["items"], [])

    def test_no_partial_restore_on_conflict_or_error(self):
        client = self.start()
        saved = client.post("/api/backups", json={}).json()["entries"][0]
        endpoint = "/api/backups/" + saved["id"] + "/restore"
        stock = client.post("/api/items", json=ITEM).json()["inventory"]
        for headers, confirm, status in (({}, True, 428), ({"If-Match": '"1"'}, True, 412),
                                         (version(stock), 1, 422), (version(stock), False, 422)):
            self.assertEqual(client.post(endpoint, json={"confirm": confirm}, headers=headers).status_code, status)
        for target in ("Backups._snapshot", "_restore_inventory"):
            with patch("sortlist.backups." + target, side_effect=OSError("disk full")), self.assertLogs("sortlist.backups"):
                r = client.post(endpoint, json={"confirm": True}, headers=version(stock))
            self.assertEqual(r.status_code, 503)
        self.assertEqual(client.get("/api/backups").json()["entries"], [saved])
        self.assertEqual(client.get("/api/backups/inventory.sqlite3").status_code, 404)
        self.assertEqual(client.get("/api/backups", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
        with closing(sqlite3.connect(self.store.folder / (saved["id"] + ".sqlite3"))) as conn:
            conn.execute("PRAGMA user_version=1")
        self.assertEqual(client.post(endpoint, json={"confirm": True}, headers=version(stock)).status_code, 409)
        self.assertEqual(client.get("/api/inventory").json(), stock)

    def test_test_edits_restore_on_current_source_without_copying_main_photos(self):
        main = self.enterContext(TestClient(create_app(self.home / "main.sqlite3", test_mode=False), client=SUPERVISOR))
        app = self.start(test=True)
        prefix = "/mirror/api/"
        self.assertEqual(app.get(prefix + "backups").status_code, 428)
        source = main.post("/api/items", json={**ITEM, "img": jpeg((99, 77))}).json()["inventory"]
        original = main.get(item_in(source, "K01", 1)["img"]).content
        app.post(prefix + "source", json=source).raise_for_status()
        app.post(prefix + "items/1/adjust", json={"delta": 1}).raise_for_status()
        test = app.post(prefix + "items", json={**ITEM, "name": "Test", "category": "Nur Test",
                                                "img": jpeg((15, 17))}).json()["inventory"]
        photo = app.get("/mirror/" + item_in(test, "K01", 2)["img"]).content
        self.assertTrue(photo.startswith(b"\xff\xd8"))
        ident = app.post(prefix + "backups", json={}).json()["entries"][0]["id"]
        url = prefix + "backups/" + ident
        download = app.get(url)
        self.assertIn(photo, download.content)
        self.assertNotIn(original, download.content)
        self.assertEqual(app.get("/api/backups/" + ident).status_code, 404)
        app.post(prefix + "reset", json={}, headers=version(test)).raise_for_status()
        newer = main.post("/api/items", json={**ITEM, "name": "Neu in Sortlist"}).json()["inventory"]
        base = app.post(prefix + "source", json=newer).json()
        restored = app.post(url + "/restore", json={"confirm": True}, headers=version(base)).json()["inventory"]
        self.assertEqual([i["n"] for i in restored["boxes"][0]["items"]], [4, 3, 3])
        self.assertEqual(restored["categories"], ["Nur Test"])
        self.assertEqual(app.get("/api/inventory").json()["boxes"][0]["items"], [])
        self.assertEqual(main.get("/api/inventory").json(), newer)
        with TestClient(create_app(self.path, test_mode=True), client=SUPERVISOR) as second:
            fresh = second.post(prefix + "source", json=newer).json()
            self.assertEqual(item_in(fresh, "K01", 3)["name"], "Neu in Sortlist")
            self.assertEqual(second.get("/mirror/" + item_in(fresh, "K01", 2)["img"]).content, photo)
            reconnected = second.post(prefix + "reconnect", json=source, headers=version(fresh)).json()
            before = second.get(prefix + "backups").json()
            rejected = second.post(url + "/restore", json={"confirm": True}, headers=version(reconnected))
            self.assertEqual(rejected.status_code, 409)
            self.assertEqual(second.get(prefix + "backups").json(), before)
