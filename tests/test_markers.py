"""Positions belong to the actual box photo and the current contents of that box."""
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from sortlist.server import create_app
from test_api import ITEM, SUPERVISOR, item_in, jpeg, match
from test_backups import version


PINS = "/api/boxes/K01/markers"
FIRST = {"item": 1, "x": 0.125, "y": 1}
SECOND = {"item": 2, "x": 0, "y": 0.875}
BOX = {"name": "Kabel", "loc": 1}


class BoxMarkers(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.home / "inventory.sqlite3"
        self.main = self.enterContext(TestClient(create_app(self.path, test_mode=False), client=SUPERVISOR))
        self.main.post("/api/items", json=ITEM).raise_for_status()
        self.main.post("/api/items", json={**ITEM, "name": "Netzteil"}).raise_for_status()

    def photo(self, img, client=None, prefix=""):
        client = client or self.main
        data = client.get(prefix + "/api/inventory").json()
        response = client.put(prefix + "/api/boxes/K01", json={**BOX, "img": img},
                              headers=match(data["boxes"][0]))
        response.raise_for_status()
        return response.json()["inventory"]

    def put(self, data, points, status=200, client=None):
        response = (client or self.main).put(("/mirror" if client else "") + PINS,
                                             headers=version(data), json={"markers": points})
        self.assertEqual(response.status_code, status, response.text)
        if status == 200:
            self.assertEqual(response.json()["id"], "K01")
            return response.json()["inventory"]

    def test_strict_coordinates_membership_and_atomic_replacement(self):
        original = self.main.get(PINS).json()
        self.put(original, [FIRST], 409)
        self.main.post("/api/items", json={**ITEM, "box": "K02"}).raise_for_status()
        data = self.photo(jpeg())
        self.assertEqual(self.main.put(PINS, json={"markers": []}).status_code, 428)
        saved = self.put(data, [FIRST, SECOND])
        self.assertEqual(saved["version"], data["version"] + 1)
        self.put(data, [], 412)
        for override in ({"x": -0.01}, {"y": 1.01}, {"item": True}, {"x": "0.1"}, {"x": False},
                         {"item": -1}, {"z": 2}):
            self.put(saved, [{**FIRST, **override}], 422)
        self.put(saved, [FIRST, FIRST], 422)
        self.put(saved, [FIRST, {**SECOND, "item": 3}], 409)
        response = self.main.get(PINS)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.json(), {"version": saved["version"], "markers": [FIRST, SECOND]})
        with TestClient(create_app(self.path, test_mode=False), client=SUPERVISOR) as second:
            self.assertEqual(second.get(PINS).json(), response.json())
        self.put(saved, [])
        self.assertEqual(self.main.get(PINS).json()["markers"], [])
        self.assertEqual(self.main.get("/api/boxes/K99/markers").status_code, 404)

    def test_changes_moves_photo_replacement_and_trash(self):
        data = self.put(self.photo(jpeg()), [FIRST, SECOND])
        renamed = self.main.put("/api/boxes/K01", json={**BOX, "name": "Zubehör"},
                                headers=match(data["boxes"][0])).json()["inventory"]
        self.assertEqual(self.main.get(PINS).json()["markers"], [FIRST, SECOND])
        self.main.put("/api/items/1", json={**ITEM, "box": "K02"},
                      headers=match(item_in(renamed, "K01", 1))).raise_for_status()
        self.assertEqual(self.main.get(PINS).json()["markers"], [SECOND])
        self.main.post("/api/items/move", json={"source": "K01", "target": "K02",
                       "items": [{"id": 2, "rev": 1}]}).raise_for_status()
        self.assertEqual(self.main.get(PINS).json()["markers"], [])
        data = self.main.post("/api/items/move", json={"source": "K02", "target": "K01",
                              "items": [{"id": 2, "rev": 2}]}).json()["inventory"]
        self.put(data, [SECOND])
        deleted = self.main.delete("/api/items/2", headers=match(item_in(data, "K01", 2))).json()
        restored = self.main.post(f"/api/trash/{deleted['trash_id']}/restore", json={}).json()["inventory"]
        self.assertEqual(self.main.get(PINS).json()["markers"], [])
        self.put(restored, [SECOND])
        data = self.photo(jpeg((10, 10)))
        self.assertEqual(self.main.get(PINS).json()["markers"], [])
        self.put(data, [SECOND])
        self.photo(-1)
        self.assertEqual(self.main.get(PINS).json()["markers"], [])

    def test_backups_include_pins_and_older_snapshots_have_none(self):
        self.put(self.photo(jpeg()), [FIRST])
        backup = self.main.post("/api/backups", json={}).json()["entries"][0]["id"]
        url = "/api/backups/" + backup + "/restore"
        data = self.photo(-1)
        restored = self.main.post(url, json={"confirm": True}, headers=version(data)).json()["inventory"]
        self.assertEqual(self.main.get(PINS).json()["markers"], [FIRST])
        with closing(sqlite3.connect(self.home / "inventory.sqlite3.backups" / (backup + ".sqlite3"))) as db:
            db.execute("DROP TABLE box_markers")
        self.main.post(url, json={"confirm": True}, headers=version(restored)).raise_for_status()
        self.assertEqual(self.main.get(PINS).json()["markers"], [])

    def test_mirror_pins_survive_sync_only_for_the_same_photo_and_item(self):
        source = self.photo(jpeg())
        path = self.home / "local.sqlite3"
        url = "/mirror" + PINS
        with TestClient(create_app(path, test_mode=True), client=SUPERVISOR) as test:
            self.assertEqual(test.get(url).status_code, 428)
            data = test.post("/mirror/api/source", json=source).json()
            saved = self.put(data, [FIRST, SECOND], client=test)
            self.assertEqual(self.main.get(PINS).json()["markers"], [])
            self.assertEqual(self.main.get("/api/inventory").json(), source)
            self.assertEqual(test.get(PINS).json()["markers"], [])
            backup = test.post("/mirror/api/backups", json={}).json()["entries"][0]["id"]
            self.assertNotIn(self.main.get(source["boxes"][0]["img"]).content,
                             test.get("/mirror/api/backups/" + backup).content)
        with TestClient(create_app(path, test_mode=True), client=SUPERVISOR) as test:
            data = test.post("/mirror/api/source", json=source).json()
            self.assertGreater(data["version"], saved["version"])
            self.assertEqual(test.get(url).json()["markers"], [FIRST, SECOND])
            moved = self.main.put("/api/items/2", json={**ITEM, "box": "K02"},
                                  headers=match(item_in(source, "K01", 2))).json()["inventory"]
            data = test.post("/mirror/api/source", json=moved).json()
            self.assertEqual(test.get(url).json()["markers"], [FIRST])
            reset = test.post("/mirror/api/reset", json={}, headers=version(data)).json()["inventory"]
            self.assertEqual(test.get(url).json()["markers"], [])
            test.post("/mirror/api/backups/" + backup + "/restore", json={"confirm": True},
                      headers=version(reset)).raise_for_status()
            self.assertEqual(test.get(url).json()["markers"], [FIRST])
            data = test.post("/mirror/api/source", json=self.photo(jpeg((9, 7)))).json()
            self.assertEqual(test.get(url).json()["markers"], [])
            data = self.photo(-1, test, "/mirror")
            self.put(data, [FIRST], 409, test)
            data = self.photo(jpeg((22, 18)), test, "/mirror")
            self.put(data, [FIRST], client=test)
            test.post("/mirror/api/source", json=self.photo(-1)).raise_for_status()
            self.assertEqual(test.get(url).json()["markers"], [FIRST])
