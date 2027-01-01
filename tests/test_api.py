"""HTTP integration tests against an isolated SQLite file per test."""

import base64
import hashlib
import io
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from fastapi.testclient import TestClient
from PIL import Image

from sortlist.server import create_app


SUPERVISOR = ("172.30.32.2", 4800)
ITEM = {"box": "K01", "name": "HDMI-Kabel", "n": 3, "note": "2 m"}
EMPTY_DETAILS = {"favorite": False, "category": "", "connector_a": "", "connector_b": "", "length_cm": None}
CABLE = {"favorite": True, "category": "Kabel", "connector_a": "USB-C", "connector_b": "HDMI", "length_cm": 200}


def find(records, key):
    return next(row for row in records if row["id"] == key)


def item_in(state, box, key):
    return find(find(state["boxes"], box)["items"], key)


def match(record):
    return {"If-Match": f'"{record["rev"]}"'}


def jpeg(size=(4, 3), **options):
    buffer = io.BytesIO()
    Image.new("RGB", size, "teal").save(buffer, "JPEG", **options)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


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

    def test_category_picker_without_items_and_old_clients(self):
        state = self.read()
        self.assertEqual(state["categories"], [])
        for value in ("", "  ", "x" * 46, "USB\0Kabel", None):
            self.write("POST", "categories", {"name": value}, status=422)
        name, first = self.write("POST", "categories", {"name": "  Computer   Zubehör "})
        self.assertEqual(name, "Computer Zubehör")
        self.assertEqual(first["version"], state["version"] + 1)
        self.assertEqual(first["categories"], [name])
        with TestClient(create_app(self.path), client=SUPERVISOR) as second:
            self.assertEqual(self.read(second), first)
        for variant in ("COMPUTERZUBEHOER", "PC-Zubehör", "computer-zubeho\u0308r"):
            self.assertEqual(self.write("POST", "categories", {"name": variant}), (name, first))
        ident, state = self.write("POST", "items", {**ITEM, "category": "PC Zubehör"})
        item = item_in(state, "K01", ident)
        self.assertEqual(item["category"], name)
        path = f"items/{ident}"
        _, state = self.write("PUT", path, {**ITEM, "category": "Kabel"}, item)
        self.assertCountEqual(state["categories"], [name, "Kabel"])
        self.write("PUT", path, {**ITEM, "category": "Veraltet"}, item, status=412)
        _, state = self.write("PUT", path, {**ITEM, "category": ""}, item_in(state, "K01", ident))
        self.assertEqual(item_in(state, "K01", ident)["category"], "")
        self.assertCountEqual(state["categories"], [name, "Kabel"])

    def test_migration_from_061_reuses_names_and_preserves_every_item(self):
        original = ["Luefter", "Lüfter", "Lüfter", "USB-A", "USB-C", "LAN Kabel", "Netzwerkkabel",
                    "WLAN-Kabel", "Photozubehör", "Foto-Zubehoer", "2-5 mm", "25 mm", "", "  "]
        expected = ["Lüfter", "Lüfter", "Lüfter", "USB-A", "USB-C", "LAN Kabel", "LAN Kabel",
                    "WLAN-Kabel", "Photozubehör", "Photozubehör", "2-5 mm", "25 mm", "", ""]
        with closing(sqlite3.connect(self.path)) as conn:
            conn.executescript("DROP TABLE categories; PRAGMA user_version=6; UPDATE inventory SET version=12;")
            for ident, category in enumerate(original, 1):
                conn.execute("INSERT INTO items(id,box_id,name,quantity,note,category,rev) VALUES(?,?,?,?,?,?,5)",
                             (ident, 1 + ident % 2, f"Teil {ident}", ident, "Notiz", category))
            conn.execute("INSERT INTO item_photos(item_id,photo,thumb) VALUES(1,X'FF00',X'00')")
            conn.commit()
        with TestClient(create_app(self.path), client=SUPERVISOR) as upgraded:
            state = self.read(upgraded)
            self.assertEqual(state["version"], 13)
            self.assertCountEqual(state["categories"], set(expected) - {""})
            for ident, name in enumerate(expected, 1):
                item = item_in(state, "K02" if ident % 2 else "K01", ident)
                self.assertEqual((item["name"], item["n"], item["note"], item["category"]),
                                 (f"Teil {ident}", ident, "Notiz", name))
                self.assertEqual(item["rev"], 5 + (original[ident - 1] != name))
            self.assertEqual(upgraded.get(item_in(state, "K02", 1)["img"]).content, b"\xff\0")
        with TestClient(create_app(self.path), client=SUPERVISOR) as restarted:
            self.assertEqual(self.read(restarted), state)

    def test_ingress_ignores_forwarded_address(self):
        with TestClient(self.app, client=("192.0.2.1", 4800)) as outsider:
            headers = {"X-Forwarded-For": SUPERVISOR[0], "X-Remote-User-Id": "test"}
            for path in ("/", "/api/inventory", "/api/openapi.json", "/api/boxes/K01/photo"):
                denied = outsider.get(path, headers=headers)
                self.assertEqual(denied.status_code, 403)
                self.assertEqual(denied.headers["cache-control"], "no-store")
            denied = outsider.post("/api/items", headers=headers, json=ITEM)
            self.assertEqual(denied.status_code, 403)
        self.assertFalse(find(self.read()["boxes"], "K01")["items"])

    def test_api_is_for_the_current_origin(self):
        initial = self.read()
        for site in ("same-site", "cross-site"):
            headers = {"Sec-Fetch-Site": site}
            for method, path, body in (
                ("GET", "inventory", None), ("GET", "boxes/K01/photo", None),
                ("POST", "items", ITEM), ("PUT", "places/1", {"name": "Büro"}),
                ("DELETE", "boxes/K02", None),
            ):
                response = self.client.request(method, "/api/" + path, json=body, headers=headers)
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("access-control-allow-origin", response.headers)
        self.assertEqual(initial, self.read())
        saved = self.client.post("/api/items", json=ITEM, headers={"Sec-Fetch-Site": "same-origin"})
        self.assertEqual(saved.status_code, 200)

    def test_browser_policy_permits_only_the_shipped_inline_module_map(self):
        ui = self.client.get("/")
        policy = ui.headers["content-security-policy"]
        imports = ui.text.split('<script type="importmap">')[1].split('</script>')[0]
        digest = base64.b64encode(hashlib.sha256(imports.encode()).digest()).decode()
        self.assertIn(f"script-src 'self' 'sha256-{digest}'", policy)
        self.assertNotIn("unsafe-", policy)
        for rule in ("default-src 'none'", "frame-ancestors 'self'", "form-action 'none'",
                     "base-uri 'none'", "connect-src 'self'"):
            self.assertIn(rule, policy)
        self.assertEqual(ui.headers["permissions-policy"], "camera=(self), microphone=(self), geolocation=()")
        for response in (ui, self.client.get("/api/inventory"), self.client.get("/api/items/1/photo")):
            self.assertEqual(response.headers["referrer-policy"], "no-referrer")
            self.assertEqual(response.headers["cross-origin-resource-policy"], "same-origin")
            self.assertEqual(response.headers["x-content-type-options"], "nosniff")

    def test_initial_inventory_and_conditional_refresh(self):
        initial = self.read()
        self.assertEqual(initial["last"], 10)
        self.assertEqual(find(initial["places"], 1)["name"], "Keller")
        self.assertEqual([b["id"] for b in initial["boxes"]], [f"K{i:02}" for i in range(1, 11)])
        self.assertTrue(all(b["code"] == b["id"] for b in initial["boxes"]))
        self.assertEqual(find(initial["places"], 1)["next_code"], "K11")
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

    def test_reopening_reuses_deleted_number_but_never_the_qr_id(self):
        _, state = self.write("POST", "items", ITEM)
        last = find(state["boxes"], "K10")
        _, saved = self.write("DELETE", "boxes/K10", record=last)
        with TestClient(create_app(self.path), client=SUPERVISOR) as reopened:
            self.assertEqual(self.read(reopened), saved)
            response = reopened.post("/api/boxes", json={"name": "Video", "loc": 1})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["id"], "K11")
            self.assertEqual(find(response.json()["inventory"]["boxes"], "K11")["code"], "K10")

    def test_explicit_code_must_be_free_canonical_and_match_the_place(self):
        loc, _ = self.write("POST", "places", {"name": "Dominik Keller"})
        data = {"loc": loc, "name": "", "code": "DK07"}
        key, state = self.write("POST", "boxes", data)
        box = find(state["boxes"], key)
        self.assertEqual(box["code"], "DK07")
        self.assertEqual(find(state["places"], loc)["next_code"], "DK01")
        for code in ("DK00", "DK7", "DK007", "DK100000", "DK-1", 7):
            self.write("POST", "boxes", {**data, "code": code}, status=422)
        for code in ("DK07", "DKA07", "K11"):
            self.write("POST", "boxes", {**data, "code": code}, status=409)
        self.write("PUT", f"boxes/{key}", {**data, "code": "DK01"}, box, status=422)
        self.assertEqual(self.read(), state)
        key, state = self.write("POST", "boxes", {**data, "code": "DK99999"})
        self.assertEqual(find(state["boxes"], key)["code"], "DK99999")
        self.assertEqual(find(state["places"], loc)["next_code"], "DK01")

    def test_batch_fills_gaps_in_order_and_checks_the_entire_preview(self):
        _, state = self.write("PUT", "places/1", {"name": "Dominik Keller"}, find(self.read()["places"], 1))
        for key in ("K02", "K04"):
            _, state = self.write("DELETE", f"boxes/{key}", record=find(state["boxes"], key))
        self.assertEqual(find(state["places"], 1)["next_code"], "DK02")
        batch = {"loc": 1, "next_code": "DK02", "names": ["USB", "HDMI"]}
        # A second device freed DK04 after the first device previewed DK02 and DK11.
        self.write("POST", "boxes/batch", {**batch, "codes": ["DK02", "DK11"]}, status=409)
        self.assertEqual(self.read(), state)
        result = self.client.post("/api/boxes/batch", json={**batch, "codes": ["DK02", "DK04"]})
        self.assertEqual(result.status_code, 200, result.text)
        saved = result.json()
        boxes = [find(saved["inventory"]["boxes"], key) for key in saved["ids"]]
        self.assertEqual([(b["id"], b["code"], b["name"]) for b in boxes],
                         [("K11", "DK02", "USB"), ("K12", "DK04", "HDMI")])
        self.assertEqual(find(saved["inventory"]["places"], 1)["next_code"], "DK11")

    def test_unnamed_boxes_get_distinct_numbers_and_can_be_named_later(self):
        loc, _ = self.write("POST", "places", {"name": "Dominik Keller"})
        first, _ = self.write("POST", "boxes", {"name": "", "loc": loc})
        second, state = self.write("POST", "boxes", {"name": "   ", "loc": loc})
        self.assertNotEqual(first, second)
        for key, code in ((first, "DK01"), (second, "DK02")):
            box = find(state["boxes"], key)
            self.assertEqual((box["code"], box["name"]), (code, ""))
        box = find(state["boxes"], second)
        for name in ("Diverse Kabel", ""):
            self.write("PUT", f"boxes/{second}", {"name": name, "loc": loc}, box)
            box = find(self.read()["boxes"], second)
            self.assertEqual((box["code"], box["name"]), ("DK02", name))

    def test_box_batch_assigns_numbers_in_order_and_returns_one_snapshot(self):
        loc, initial = self.write("POST", "places", {"name": "Dominik Keller"})
        names = ["  USB  ", "   "] + [""] * 97 + ["X" * 55]
        batch = {"loc": loc, "next_code": "DK01", "names": names}
        response = self.client.post("/api/boxes/batch", json=batch)
        self.assertEqual(response.status_code, 200, response.text)
        saved = response.json()
        state = saved["inventory"]
        self.assertEqual(state, self.read())
        self.assertEqual(state["version"], initial["version"] + 1)
        self.assertEqual(saved["ids"], [f"K{i}" for i in range(11, 111)])
        for i, key in enumerate(saved["ids"], 1):
            box = find(state["boxes"], key)
            self.assertEqual((box["loc"], box["code"], box["name"]), (loc, f"DK{i:02}", names[i - 1].strip()))
        self.assertEqual(find(state["places"], loc)["next_code"], "DK101")
        self.assertEqual(find(state["places"], 1)["next_code"], "K11")
        self.write("POST", "boxes/batch", batch, status=409)
        self.assertEqual(self.read(), state)

    def test_invalid_box_batch_does_not_consume_numbers(self):
        initial = self.read()
        batch = {"loc": 1, "next_code": "K11", "names": ["", "USB"]}
        for names in ([], [""], [""] * 101, ["USB", "X" * 56], ["USB", 3], "USB"):
            self.write("POST", "boxes/batch", {**batch, "names": names}, status=422)
        for invalid in ({"loc": True}, {"loc": "1"}, {"img": -1}):
            self.write("POST", "boxes/batch", {**batch, **invalid}, status=422)
        self.write("POST", "boxes/batch", {"loc": 1, "names": batch["names"]}, status=422)
        self.write("POST", "boxes/batch", {**batch, "loc": 2}, status=404)
        self.assertEqual(self.read(), initial)

    def test_box_batch_near_id_limit_is_all_or_nothing(self):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("UPDATE sqlite_sequence SET seq=99997 WHERE name='boxes'")
            conn.commit()
        initial = self.read()
        batch = {"loc": 1, "next_code": "K11", "names": ["", ""]}
        self.write("POST", "boxes/batch", {**batch, "names": [""] * 3}, status=409)
        self.assertEqual(self.read(), initial)
        saved = self.client.post("/api/boxes/batch", json=batch)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["ids"], ["K99998", "K99999"])

    def test_two_devices_cannot_save_the_same_box_batch_twice(self):
        batch = {"loc": 1, "next_code": "K11", "names": ["", ""]}
        start = Barrier(2, timeout=10)

        def add(client):
            start.wait()
            return client.post("/api/boxes/batch", json=batch).status_code

        with TestClient(create_app(self.path), client=SUPERVISOR) as second:
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(add, [self.client, second])), [200, 409])
        key, state = self.write("POST", "boxes", {"loc": 1, "name": ""})
        self.assertEqual((key, find(state["boxes"], key)["code"]), ("K13", "K13"))

    def test_move_allocates_next_local_code_and_keeps_qr_id_contents_and_photo(self):
        source, _ = self.write("POST", "places", {"name": "Dominik Keller"})
        target, _ = self.write("POST", "places", {"name": "Marleen im Keller"})
        key, state = self.write("POST", "boxes", {"name": "Kabel", "loc": source, "img": jpeg()})
        original = find(state["boxes"], key)
        self.assertEqual(original["code"], "DK01")
        photo = self.client.get(original["img"])
        self.assertEqual(photo.status_code, 200)
        item, _ = self.write("POST", "items", {**ITEM, "box": key})
        other, state = self.write("POST", "boxes", {"name": "Audio", "loc": target})
        self.assertEqual(find(state["boxes"], other)["code"], "MK01")
        self.assertEqual(find(state["places"], target)["next_code"], "MK02")
        props = {"name": "Video", "loc": target}
        _, state = self.write("PUT", f"boxes/{key}", props, find(state["boxes"], key))
        moved = find(state["boxes"], key)
        self.assertEqual(moved["code"], "MK02")
        self.assertEqual(item_in(state, key, item)["n"], 3)
        self.assertEqual(self.client.get(moved["img"]).content, photo.content)
        _, state = self.write("PUT", f"boxes/{key}", {**props, "name": "HDMI"}, moved)
        self.assertEqual(find(state["boxes"], key)["code"], "MK02")
        self.assertEqual(find(state["places"], source)["next_code"], "DK01")
        self.assertEqual(find(state["places"], target)["next_code"], "MK03")
        with TestClient(create_app(self.path), client=SUPERVISOR) as reopened:
            self.assertEqual(self.read(reopened), state)

    def test_duplicate_initials_and_renaming_a_populated_place(self):
        first, _ = self.write("POST", "places", {"name": "Dominik Keller"})
        second, state = self.write("POST", "places", {"name": "Dach Kammer"})
        prefix = find(state["places"], second)["prefix"]
        self.assertNotEqual(prefix, "DK")
        one, _ = self.write("POST", "boxes", {"name": "Audio", "loc": first})
        two, state = self.write("POST", "boxes", {"name": "Video", "loc": second})
        self.assertEqual(find(state["boxes"], one)["code"], "DK01")
        self.assertEqual(find(state["boxes"], two)["code"], prefix + "01")
        _, state = self.write("PUT", f"places/{first}", {"name": "Dominik Büro"},
                              find(state["places"], first))
        self.assertEqual(find(state["boxes"], one)["code"], "DB01")
        self.assertEqual(find(state["boxes"], two)["code"], prefix + "01")

    def test_concurrent_boxes_get_different_numbers_and_reuse_freed_codes(self):
        loc, _ = self.write("POST", "places", {"name": "Über dem Büro"})
        start = Barrier(2, timeout=10)

        def add(client):
            start.wait()
            response = client.post("/api/boxes", json={"name": "USB", "loc": loc})
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()
            return find(data["inventory"]["boxes"], data["id"])

        with TestClient(create_app(self.path), client=SUPERVISOR) as second:
            with ThreadPoolExecutor(max_workers=2) as pool:
                first, last = sorted(pool.map(add, [self.client, second]), key=lambda b: b["code"])
        self.assertEqual([first["code"], last["code"]], ["UB01", "UB02"])
        self.write("DELETE", "boxes/" + last["id"], record=last)
        key, state = self.write("POST", "boxes", {"name": "LAN", "loc": loc})
        self.assertNotEqual(key, last["id"])
        self.assertEqual(find(state["boxes"], key)["code"], "UB02")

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

    def test_stack_positions_are_unique_per_place_and_survive_legacy_edits(self):
        data = {"loc": 1, "name": "", "stack": "  Süd ", "position": 1}
        key, state = self.write("POST", "boxes", data)
        first = find(state["boxes"], key)
        self.assertEqual((first["stack"], first["position"]), ("Süd", 1))
        clash = {**data, "stack": "SU\u0308D"}
        self.write("POST", "boxes", clash, status=409)
        self.write("PUT", "boxes/K01", clash, find(state["boxes"], "K01"), status=409)
        for invalid in ({"stack": "  "}, {"stack": "a" * 46}, {"position": None}, {"position": True},
                        {"position": 0}, {"position": 1000}, {"position": "1"}):
            self.write("POST", "boxes", {**data, **invalid}, status=422)
        self.assertEqual(self.read(), state)
        _, state = self.write("PUT", f"boxes/{key}", {"loc": 1, "name": "USB"}, first)
        current = find(state["boxes"], key)
        self.assertEqual((current["stack"], current["position"]), ("Süd", 1))
        other, state = self.write("POST", "boxes", {**clash, "position": 2})
        self.assertEqual(find(state["boxes"], other)["stack"], "Süd")
        loc, _ = self.write("POST", "places", {"name": "Regal"})
        self.write("POST", "boxes", {**data, "loc": loc})
        self.write("PUT", f"boxes/{key}", {**data, "loc": loc}, current, status=409)
        _, state = self.write("PUT", f"boxes/{key}", {"loc": loc, "name": "USB"}, current)
        moved = find(state["boxes"], key)
        self.assertEqual((moved["loc"], moved["stack"], moved["position"]), (loc, "", None))
        self.write("POST", "boxes", data)

    def test_color_and_missing_preserve_old_clients_and_allow_explicit_clearing(self):
        loc, state = self.write("POST", "places", {"name": "Regal", "color": "teal"})
        _, state = self.write("PUT", f"places/{loc}", {"name": "Regal oben"}, find(state["places"], loc))
        place = find(state["places"], loc)
        self.assertEqual(place["color"], "teal")
        self.write("PUT", f"places/{loc}", {"name": "Regal", "color": "invalid"}, place, status=422)
        _, state = self.write("PUT", f"places/{loc}", {"name": "Regal", "color": ""}, place)
        self.assertEqual(find(state["places"], loc)["color"], "")
        self.write("POST", "items", {**ITEM, "missing": 1}, status=422)
        key, state = self.write("POST", "items", {**ITEM, "missing": True})
        _, state = self.write("PUT", f"items/{key}", ITEM, item_in(state, "K01", key))
        item = item_in(state, "K01", key)
        self.assertIs(item["missing"], True)
        _, state = self.write("PUT", f"items/{key}", {**ITEM, "missing": False}, item)
        self.assertIs(item_in(state, "K01", key)["missing"], False)

    def test_repack_is_atomic_on_conflict_and_keeps_identity_photos_and_counts(self):
        self.write("POST", "items", {**ITEM, **CABLE, "img": jpeg(), "missing": True})
        self.write("POST", "items", {**ITEM, "n": None})
        _, state = self.write("POST", "items", {**ITEM, "box": "K02"})
        first, second = find(state["boxes"], "K01")["items"]
        existing, = find(state["boxes"], "K02")["items"]
        selected = [{"id": item["id"], "rev": item["rev"]} for item in (first, second)]
        move = {"source": "K01", "target": "K02", "items": selected}
        for invalid in ({"items": []}, {"items": selected * 2}, {"target": "K01"},
                        {"items": [{"id": first["id"], "rev": True}]}):
            self.write("POST", "items/move", {**move, **invalid}, status=422)
        self.write("POST", "items/move", {**move, "target": "K99"}, status=404)
        self.write("POST", "items/move", {**move, "source": "K03"}, status=412)
        self.assertEqual(self.read(), state)
        _, state = self.write("PUT", f"items/{second['id']}", {**ITEM, "n": None}, second)
        self.write("POST", "items/move", move, status=412)
        self.assertEqual(self.read(), state)
        second = item_in(state, "K01", second["id"])
        selected[1]["rev"] = second["rev"]
        target, after = self.write("POST", "items/move", move)
        self.assertEqual((target, after["version"]), ("K02", state["version"] + 1))
        self.assertFalse(find(after["boxes"], "K01")["items"])
        self.assertEqual(item_in(after, target, existing["id"]), existing)
        for item in (first, second):
            self.assertEqual(item_in(after, target, item["id"]), {**item, "rev": item["rev"] + 1})
        self.assertEqual(self.client.get(first["img"]).status_code, 200)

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

    def test_details_survive_restart_legacy_move_and_explicit_edits(self):
        key, state = self.write("POST", "items", {**ITEM, **CABLE, "img": jpeg()})
        original = item_in(state, "K01", key)
        self.assertIs(original["favorite"], True)
        self.assertEqual({name: original[name] for name in CABLE}, CABLE)
        with TestClient(create_app(self.path), client=SUPERVISOR) as reopened:
            self.assertEqual(self.read(reopened), state)
        path = f"items/{key}"
        legacy = {**ITEM, "box": "K02", "n": 0}
        _, state = self.write("PUT", path, legacy, original)
        moved = item_in(state, "K02", key)
        self.assertEqual(moved, {**original, "n": 0, "rev": original["rev"] + 1})
        _, state = self.write("PUT", path, {**legacy, "category": "  Zubehör ", "length_cm": None}, moved)
        edited = item_in(state, "K02", key)
        self.assertEqual(edited, {**moved, "category": "Zubehör", "length_cm": None, "rev": moved["rev"] + 1})
        _, state = self.write("PUT", path, {**legacy, **EMPTY_DETAILS}, edited)
        cleared = item_in(state, "K02", key)
        self.assertEqual({name: cleared[name] for name in CABLE}, EMPTY_DETAILS)
        _, state = self.write("PUT", path, {**legacy, **CABLE}, cleared)
        self.assertEqual(item_in(state, "K02", key), {**moved, "rev": cleared["rev"] + 1})

    def test_favorite_is_shared_and_checks_revision_without_replacing_item(self):
        key, before = self.write("POST", "items", {**ITEM, **CABLE, "favorite": False, "img": jpeg()})
        path = f"items/{key}/favorite"
        original = item_in(before, "K01", key)
        self.assertIs(original["favorite"], False)
        self.write("PUT", path, {"favorite": True}, status=428)
        returned, state = self.write("PUT", path, {"favorite": True}, original)
        self.assertEqual(returned, key)
        self.assertEqual(state["version"], before["version"] + 1)
        starred = item_in(state, "K01", key)
        self.assertEqual(starred, {**original, "rev": original["rev"] + 1, "favorite": True})
        self.write("PUT", path, {"favorite": False}, original, status=412)
        self.write("PUT", f"items/{key}", ITEM, original, status=412)
        with TestClient(create_app(self.path), client=SUPERVISOR) as second:
            self.assertEqual(self.read(second), state)
        _, state = self.write("PUT", path, {"favorite": False}, starred)
        self.assertIs(item_in(state, "K01", key)["favorite"], False)

    def test_invalid_item_details_and_favorites_do_not_modify_the_database(self):
        key, state = self.write("POST", "items", ITEM)
        item = item_in(state, "K01", key)
        for field, value in [("category", "a" * 46), ("connector_a", "b" * 41), ("connector_b", "c" * 41),
                             ("favorite", "true"), ("favorite", 1), ("category", None),
                             ("length_cm", 0), ("length_cm", 1000000), ("length_cm", 1.5),
                             ("length_cm", True), ("length_cm", "200")]:
            with self.subTest(field=field, value=value):
                self.write("POST", "items", {**ITEM, field: value}, status=422)
                self.write("PUT", f"items/{key}", {**ITEM, field: value}, item, status=422)
        for body in ({}, {"favorite": 1}, {"favorite": "true"}, {"favorite": True, "n": 0}):
            self.write("PUT", f"items/{key}/favorite", body, item, status=422)
        self.write("PUT", "items/123/favorite", {"favorite": True}, item, status=404)
        self.assertEqual(self.read(), state)

    def test_only_new_items_without_a_quantity_field_default_to_one(self):
        data = {"box": "K01", "name": "Kabel"}
        for fields, expected in (({}, 1), ({"n": None}, None), ({"n": 0}, 0), ({"n": 7}, 7)):
            with self.subTest(fields=fields):
                key, state = self.write("POST", "items", {**data, **fields})
                record = item_in(state, "K01", key)
                self.assertEqual(record["n"], expected)
                self.write("PUT", f"items/{key}", data, record, status=422)
                self.assertEqual(self.read(), state)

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
        props = {"name": "Kabel", "loc": 1}
        key, state = self.write("POST", "boxes", {**props, "img": jpeg()})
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

    def test_upgrade_from_020_preserves_inventory_and_allows_adding_a_photo(self):
        path = self.path.with_name("legacy.sqlite")
        baseline = Path(__file__).resolve().parents[1] / "sortlist" / "schema.sql"
        box_photo = base64.b64decode(jpeg().split(",")[1])
        with closing(sqlite3.connect(path)) as conn:
            conn.executescript(baseline.read_text(encoding="utf-8"))
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 1)
            conn.execute("UPDATE boxes SET name='Kabel', photo=? WHERE id=1", (box_photo,))
            conn.execute("DELETE FROM boxes WHERE id=10")
            conn.execute("INSERT INTO items(id,box_id,name,quantity,note,rev) "
                         "VALUES (7,1,'HDMI-Kabel',3,'2 m',4)")
            conn.execute("UPDATE inventory SET version=12")
            conn.commit()
        with TestClient(create_app(path), client=SUPERVISOR) as client:
            migrated = self.read(client)
            self.assertEqual((migrated["version"], migrated["last"], len(migrated["boxes"])), (12, 10, 9))
            box = find(migrated["boxes"], "K01")
            self.assertEqual(box["code"], "K01")
            self.assertEqual(find(migrated["places"], 1)["next_code"], "K10")
            self.assertEqual((box["name"], box["loc"]), ("Kabel", 1))
            self.assertEqual(client.get(box["img"]).content, box_photo)
            item = item_in(migrated, "K01", 7)
            self.assertEqual(item, {"id": 7, "name": "HDMI-Kabel", "n": 3, "note": "2 m",
                                    "rev": 4, "img": -1, "thumb": -1, "missing": False, **EMPTY_DETAILS})
            saved = client.put("/api/items/7", json={**ITEM, "img": jpeg()}, headers=match(item))
            self.assertEqual(saved.status_code, 200, saved.text)
        with TestClient(create_app(path), client=SUPERVISOR) as reopened:
            state = self.read(reopened)
            self.assertEqual(state, saved.json()["inventory"])
            self.assertEqual(reopened.get(item_in(state, "K01", 7)["img"]).status_code, 200)

    def test_version_two_upgrade_numbers_existing_boxes_per_place_only_once(self):
        path = self.path.with_name("v2.sqlite")
        baseline = Path(__file__).resolve().parents[1] / "sortlist" / "schema.sql"
        with closing(sqlite3.connect(path)) as conn:
            conn.executescript(baseline.read_text(encoding="utf-8"))
            conn.executescript("""
                CREATE TABLE item_photos (id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id INTEGER UNIQUE NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                    photo BLOB NOT NULL, thumb BLOB NOT NULL);
                INSERT INTO places(id, name, name_key) VALUES (2, 'Dominik Keller', 'dominik keller');
                UPDATE boxes SET place_id=2 WHERE id IN (3, 8);
                PRAGMA user_version=2;
            """)
        with TestClient(create_app(path), client=SUPERVISOR) as client:
            state = self.read(client)
            self.assertEqual(find(state["boxes"], "K03")["code"], "DK01")
            self.assertEqual(find(state["boxes"], "K04")["code"], "K04")
            self.assertEqual(find(state["boxes"], "K08")["code"], "DK02")
            self.assertEqual(find(state["places"], 2)["next_code"], "DK03")
        with TestClient(create_app(path), client=SUPERVISOR) as reopened:
            self.assertEqual(self.read(reopened), state)

    def test_upgrade_from_040_preserves_item_photo_number_and_revision(self):
        path = self.path.with_name("v3.sqlite")
        baseline = Path(__file__).resolve().parents[1] / "sortlist" / "schema.sql"
        photo = base64.b64decode(jpeg().split(",")[1])
        with closing(sqlite3.connect(path)) as conn:
            conn.executescript(baseline.read_text(encoding="utf-8"))
            conn.executescript("""
                CREATE TABLE item_photos (id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id INTEGER UNIQUE NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                    photo BLOB NOT NULL, thumb BLOB NOT NULL);
                CREATE TABLE number_series (prefix TEXT PRIMARY KEY, last INTEGER NOT NULL);
                INSERT INTO number_series VALUES ('DK', 15);
                ALTER TABLE places ADD COLUMN prefix TEXT REFERENCES number_series(prefix);
                UPDATE places SET name='Dominik Keller', name_key='dominik keller', prefix='DK';
                ALTER TABLE boxes ADD COLUMN code TEXT;
                UPDATE boxes SET code=printf('DK%02d',id);
                INSERT INTO items VALUES (7, 1, 'HDMI-Kabel', NULL, '2 m', 4);
                PRAGMA user_version=3;
            """)
            conn.execute("INSERT INTO item_photos(item_id,photo,thumb) VALUES (7,?,?)", (photo, photo))
            conn.commit()
        with TestClient(create_app(path), client=SUPERVISOR) as client:
            state = self.read(client)
            self.assertEqual(find(state["boxes"], "K01")["code"], "DK01")
            self.assertEqual(find(state["places"], 1)["next_code"], "DK11")
            item = item_in(state, "K01", 7)
            self.assertEqual({field: item[field] for field in EMPTY_DETAILS}, EMPTY_DETAILS)
            self.assertEqual((item["rev"], item["n"], item["note"]), (4, None, "2 m"))
            for field in ("img", "thumb"):
                self.assertEqual(client.get(item[field]).content, photo)
        with TestClient(create_app(path), client=SUPERVISOR) as reopened:
            self.assertEqual(self.read(reopened), state)

    def test_item_photo_and_thumbnail_are_oriented_private_and_stable(self):
        exif = Image.Exif()
        exif[274] = 6  # Clockwise quarter turn.
        exif[315] = "Private author"
        data = jpeg((640, 480), exif=exif, comment=b"Private comment")
        key, state = self.write("POST", "items", {**ITEM, "img": data})
        path = f"items/{key}"
        original = item_in(state, "K01", key)
        self.assertNotIn("base64", str(state))
        with TestClient(self.app, client=("192.0.2.1", 4800)) as outsider:
            for field, size in (("img", (480, 640)), ("thumb", (120, 160))):
                url = original[field]
                self.assertEqual(outsider.get(url).status_code, 403)
                response = self.client.get(url)
                self.assertEqual(response.headers["content-type"], "image/jpeg")
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertNotIn(b"Private", response.content)
                with Image.open(io.BytesIO(response.content)) as image:
                    self.assertEqual(image.size, size)
                    self.assertFalse(image.getexif())
        _, state = self.write("POST", path + "/adjust", {"delta": -1})
        self.write("PUT", path, {**ITEM, "img": -1}, original, status=412)
        current = item_in(state, "K01", key)
        _, state = self.write("PUT", path, {**ITEM, "box": "K02", "n": 2}, current)
        moved = item_in(state, "K02", key)
        for field in ("img", "thumb"):
            self.assertEqual(original[field], moved[field])
            self.assertEqual(self.client.get(moved[field]).status_code, 200)

    def test_item_photo_can_be_replaced_removed_and_deleted_with_item(self):
        key, state = self.write("POST", "items", {**ITEM, "img": jpeg()})
        original = item_in(state, "K01", key)
        path = f"items/{key}"
        _, state = self.write("PUT", path, {**ITEM, "img": jpeg((320, 160))}, original)
        updated = item_in(state, "K01", key)
        for field, size in (("img", (320, 160)), ("thumb", (160, 80))):
            self.assertNotEqual(updated[field], original[field])
            with Image.open(io.BytesIO(self.client.get(updated[field]).content)) as image:
                self.assertEqual(image.size, size)
        _, state = self.write("PUT", path, {**ITEM, "img": -1}, updated)
        cleared = item_in(state, "K01", key)
        for field in ("img", "thumb"):
            self.assertEqual(cleared[field], -1)
            self.assertEqual(self.client.get(updated[field]).status_code, 404)
        _, state = self.write("PUT", path, {**ITEM, "img": jpeg()}, cleared)
        restored = item_in(state, "K01", key)
        self.write("DELETE", path, record=restored)
        for field in ("img", "thumb"):
            self.assertEqual(self.client.get(restored[field]).status_code, 404)

    def test_invalid_images_and_large_bodies_do_not_modify_the_database(self):
        initial = self.read()
        for img in ["https://example.invalid", "data:image/jpeg;base64,YWJj", "broken", 1,
                    jpeg((1025, 200))]:
            self.write("POST", "boxes", {"name": "Foto", "loc": 1, "img": img}, status=422)
            self.write("POST", "items", {**ITEM, "img": img}, status=422)
        self.write("POST", "boxes", {"name": "Foto", "loc": 1, "img": "a" * 1048576}, status=413)
        self.write("POST", "items", {**ITEM, "img": "a" * 1048576}, status=413)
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
        self.assertEqual(self.client.post("/api/items", content="{}").status_code, 415)
