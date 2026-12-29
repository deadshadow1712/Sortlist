"""HTTP integration tests against an isolated SQLite file per test."""

import base64
import io
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from fastapi.testclient import TestClient
from PIL import Image

from sortlist.server import create_app


SUPERVISOR = ("172.30.32.2", 4800)
ITEM = {"box": "K01", "name": "HDMI-Kabel", "n": 3, "note": "2 m"}


def find(records, key):
    return next(row for row in records if row["id"] == key)


def item_in(state, box, key):
    return find(find(state["boxes"], box)["items"], key)


def match(record):
    return {"If-Match": f'"{record["rev"]}"'}


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "inventory.sqlite"
        self.app = create_app(self.path)
        self.client = self.enterContext(TestClient(self.app, client=SUPERVISOR))

    def read(self, client=None):
        response = (client or self.client).get("/api/inventory")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def write(self, method, path, body=None, record=None, status=200):
        headers = match(record) if record is not None else {}
        response = self.client.request(method, "/api/" + path, json=body, headers=headers)
        self.assertEqual(response.status_code, status, response.text)
        if status == 200:
            result = response.json()
            return result["id"], result["inventory"]

    def test_ingress_ignores_forwarded_address(self):
        with TestClient(self.app, client=("192.0.2.1", 4800)) as outsider:
            headers = {"X-Forwarded-For": SUPERVISOR[0]}
            self.assertEqual(outsider.get("/api/inventory", headers=headers).status_code, 403)
            denied = outsider.post("/api/items", headers=headers, json=ITEM)
            self.assertEqual(denied.status_code, 403)
        self.assertFalse(find(self.read()["boxes"], "K01")["items"])

    def test_initial_inventory_and_conditional_refresh(self):
        initial = self.read()
        self.assertEqual(initial["last"], 10)
        self.assertEqual(find(initial["places"], 1)["name"], "Keller")
        self.assertEqual([b["id"] for b in initial["boxes"]], [f"K{i:02}" for i in range(1, 11)])
        self.assertTrue(all(b["loc"] == 1 and not b["items"] for b in initial["boxes"]))
        headers = {"If-None-Match": f'"{initial["version"]}"'}
        cached = self.client.get("/api/inventory", headers=headers)
        self.assertEqual(cached.status_code, 304)
        self.assertEqual(cached.content, b"")
        _, updated = self.write("POST", "items", ITEM)
        fresh = self.client.get("/api/inventory", headers=headers)
        self.assertEqual(fresh.status_code, 200)
        self.assertEqual(fresh.json(), updated)
        self.assertGreater(updated["version"], initial["version"])

    def test_reopening_keeps_changes_and_never_recycles_printed_ids(self):
        _, state = self.write("POST", "items", ITEM)
        last = find(state["boxes"], "K10")
        _, saved = self.write("DELETE", "boxes/K10", record=last)
        with TestClient(create_app(self.path), client=SUPERVISOR) as reopened:
            self.assertEqual(self.read(reopened), saved)
            response = reopened.post("/api/boxes", json={"name": "Video", "loc": 1})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["id"], "K11")

    def test_move_and_remove_records_without_orphans(self):
        loc, state = self.write("POST", "places", {"name": "Büro"})
        self.write("POST", "places", {"name": "Büro"}, status=409)
        place = find(state["places"], loc)
        _, state = self.write("PUT", f"places/{loc}", {"name": "Werkstatt"}, place)
        self.assertEqual(find(state["places"], loc)["name"], "Werkstatt")
        box = find(state["boxes"], "K02")
        _, state = self.write("PUT", "boxes/K02", {"name": "Video", "loc": loc}, box)
        self.assertEqual(find(state["boxes"], "K02")["loc"], loc)
        key, state = self.write("POST", "items", ITEM)
        path = f"items/{key}"
        item = item_in(state, "K01", key)
        _, state = self.write("PUT", path, {**ITEM, "box": "K02", "n": None}, item)
        self.assertFalse(find(state["boxes"], "K01")["items"])
        target = find(state["boxes"], "K02")
        moved = find(target["items"], key)
        self.assertIsNone(moved["n"])
        self.write("DELETE", "boxes/K02", record=target, status=409)
        self.write("DELETE", f"places/{loc}", record=find(state["places"], loc), status=409)
        self.assertEqual(self.read(), state)
        _, state = self.write("DELETE", path, record=moved)
        _, state = self.write("DELETE", "boxes/K02", record=find(state["boxes"], "K02"))
        _, state = self.write("DELETE", f"places/{loc}", record=find(state["places"], loc))
        self.assertEqual([p["id"] for p in state["places"]], [1])
        self.assertNotIn("K02", [b["id"] for b in state["boxes"]])

    def test_old_edit_or_delete_cannot_replace_a_new_quantity(self):
        key, before = self.write("POST", "items", ITEM)
        path = f"items/{key}"
        old = item_in(before, "K01", key)
        _, after = self.write("POST", path + "/adjust", {"delta": -1})
        for verb, body in [("PUT", ITEM), ("DELETE", None)]:
            self.write(verb, path, body, status=428)
            self.write(verb, path, body, old, status=412)
        self.assertEqual(self.read(), after)
        self.assertEqual(item_in(after, "K01", key)["n"], 2)

    def test_invalid_or_impossible_quantities_leave_inventory_intact(self):
        initial = self.read()
        for n in (-1, 100000, 1.5):
            self.write("POST", "items", {**ITEM, "n": n}, status=422)
        self.write("POST", "items/123/adjust", {"delta": 1}, status=404)
        self.assertEqual(self.read(), initial)
        for n, delta in [(None, 1), (0, -1), (99999, 1)]:
            with self.subTest(n=n):
                key, state = self.write("POST", "items", {**ITEM, "n": n})
                path = f"items/{key}/adjust"
                self.write("POST", path, {"delta": delta}, status=409)
                self.write("POST", path, {"delta": 2}, status=422)
                self.assertEqual(self.read(), state)

    def test_two_devices_increment_without_lost_updates(self):
        key, _ = self.write("POST", "items", ITEM)
        start = Barrier(2, timeout=10)

        def increment(client):
            start.wait()
            for _ in range(5):
                response = client.post(f"/api/items/{key}/adjust", json={"delta": 1})
                self.assertEqual(response.status_code, 200, response.text)

        with TestClient(create_app(self.path), client=SUPERVISOR) as second:
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(increment, [self.client, second]))
            state = self.read()
            self.assertEqual(self.read(second), state)
            self.assertEqual(item_in(state, "K01", key)["n"], 13)

    def test_box_photos_are_separate_and_survive_renaming(self):
        image = io.BytesIO()
        Image.new("RGB", (4, 3), "teal").save(image, format="JPEG")
        data = "data:image/jpeg;base64," + base64.b64encode(image.getvalue()).decode()
        props = {"name": "Kabel", "loc": 1}
        key, state = self.write("POST", "boxes", {**props, "img": data})
        record = find(state["boxes"], key)
        self.assertNotIn("base64", str(state))
        path = f"boxes/{key}"
        response = self.client.get(record["img"])
        self.assertEqual(response.headers["content-type"], "image/jpeg")
        self.assertEqual(Image.open(io.BytesIO(response.content)).size, (4, 3))
        _, renamed = self.write("PUT", path, {**props, "name": "Video"}, record)
        current = find(renamed["boxes"], key)
        self.assertEqual(self.client.get(current["img"]).content, response.content)
        _, cleared = self.write("PUT", path, {**props, "img": -1}, current)
        self.assertEqual(find(cleared["boxes"], key)["img"], -1)
        self.assertEqual(self.client.get(record["img"]).status_code, 404)

    def test_invalid_images_and_large_bodies_do_not_modify_the_database(self):
        initial = self.read()
        for img in ["https://example.invalid", "data:image/jpeg;base64,YWJj", "broken", 1]:
            self.write("POST", "boxes", {"name": "Foto", "loc": 1, "img": img}, status=422)
        self.write("POST", "boxes", {"name": "Foto", "loc": 1, "img": "a" * 1048576}, status=413)
        self.assertEqual(self.read(), initial)

    def test_conflict_for_one_record_does_not_block_independent_edits(self):
        first, second = self.read()["boxes"][:2]
        _, state = self.write("PUT", "boxes/K01", {"loc": 1, "name": "Video"}, first)
        self.write("PUT", "boxes/K01", {"loc": 1, "name": "Audio"}, first, status=412)
        self.assertEqual(self.read(), state)
        _, state = self.write("PUT", "boxes/K02", {"loc": 1, "name": "Audio"}, second)
        self.assertEqual([box["name"] for box in state["boxes"][:2]], ["Video", "Audio"])
        self.write("POST", "places", {"name": "kELLER"}, status=409)
        self.write("POST", "items", {**ITEM, "box": "K20"}, status=404)
        self.write("POST", "items", {**ITEM, "name": "  "}, status=422)
        self.write("DELETE", "places/1", record=state["places"][0], status=409)
        self.assertEqual(self.read(), state)

    def test_static_ui_and_openapi_are_served_via_ingress(self):
        for path in ["/", "/app.js", "/lib/encode.mjs", "/api.js"]:
            self.assertEqual(self.client.get(path).status_code, 200)
        routes = self.client.get("/api/openapi.json").json()["paths"]
        self.assertIn("/api/items/{item_id}/adjust", routes)
        self.assertIn("/api/inventory", routes)
        self.assertEqual(self.client.get("/schema.sql").status_code, 404)
        self.assertEqual(self.client.get("/inventory.sqlite").status_code, 404)
        headers = {"Sec-Fetch-Site": "cross-site"}
        self.assertEqual(self.client.post("/api/items", headers=headers, json=ITEM).status_code, 403)
        self.assertEqual(self.client.post("/api/items", content="{}").status_code, 415)
