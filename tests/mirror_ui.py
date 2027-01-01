"""Optional Playwright checks through a same-origin Home Assistant test panel."""

import csv
import os
import socket
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from openpyxl import load_workbook
from playwright.sync_api import expect, sync_playwright

from sortlist.server import create_app
from test_api import jpeg


MAIN = "/api/hassio_ingress/" + "a" * 32
TEST = "/api/hassio_ingress/" + "b" * 32
PANEL = "/app/5ce245ea_sortlist"


class MirrorUI(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        main = create_app(root / "main.sqlite", ingress=False, test_mode=False)
        test = create_app(root / "test.sqlite", ingress=False, test_mode=True)

        @asynccontextmanager
        async def lifespan(_host):
            # FastAPI only runs the outer application's lifespan by default.
            async with main.router.lifespan_context(main), test.router.lifespan_context(test):
                yield

        host = FastAPI(lifespan=lifespan)

        @host.get(PANEL)
        def panel():
            return HTMLResponse(f"""
                <home-assistant></home-assistant>
                <script>
                document.querySelector("home-assistant").hass = {{
                  user: {{is_admin: true}},
                  async callWS(message) {{
                    if (message.type !== "supervisor/ingress/info" || message.slug !== "1c6fd3e8_sortlist")
                      throw Error("Unexpected request");
                    return {{slug:message.slug, name:"Sortlist", state:"started", ingress_url:"{MAIN}"}};
                  }}
                }};
                </script>
                <iframe src="{TEST}/" width="375" height="760"></iframe>
            """)

        host.mount(MAIN, main)
        host.mount(TEST, test)
        sock = self.enterContext(socket.create_server(("127.0.0.1", 0)))
        self.origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(host, proxy_headers=False, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, timeout=5)
        self.addCleanup(setattr, server, "should_exit", True)
        pw = self.enterContext(sync_playwright())
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        self.addCleanup(browser.close)
        self.page = browser.new_page(is_mobile=True, has_touch=True)
        self.page.set_default_timeout(6000)
        self.app = self.page.frame_locator("iframe")
        self.box = self.app.locator('[data-action="box"]').filter(has_text="Hauptlager")
        self.sheet = self.app.locator("#sheet")
        self.rows = self.sheet.locator(".inside .row")
        self.failure = None

        def test_banner(route):
            response = route.fetch()
            if 'class="test-banner"' in response.text():
                route.fulfill(response=response)
                return
            banner = '<body><div class="test-banner">Sortlist Test · Eigener Bestand · 0.6.0 (1)</div>'
            route.fulfill(response=response, body=response.text().replace("<body>", banner))

        def main_inventory(route):
            if self.failure:
                route.fulfill(status=self.failure, body="Unavailable")
                return
            response = route.fetch()
            if response.status != 200:
                route.fulfill(response=response)
                return
            # The installed 0.5.x app has no stack, color or missing fields yet.
            inventory = response.json()
            inventory.pop("categories", None)  # No separate catalog through 0.6.1.
            for place in inventory["places"]:
                place.pop("color", None)
            for box in inventory["boxes"]:
                box.pop("stack", None)
                box.pop("position", None)
                for item in box["items"]:
                    item.pop("missing", None)
            route.fulfill(response=response, json=inventory)

        self.page.route(self.origin + TEST + "/", test_banner)
        self.page.route(self.origin + MAIN + "/api/inventory*", main_inventory)
        errors, writes = [], []
        self.page.on("pageerror", lambda exc: errors.append(str(exc)))
        self.page.on("request", lambda req: writes.append((req.method, req.url))
                     if req.url.startswith(self.origin + MAIN + "/") and req.method != "GET" else None)
        self.addCleanup(self.assertEqual, errors, [])
        self.addCleanup(self.assertEqual, writes, [])
        self.main = self.origin + MAIN + "/api/"
        self.private = self.origin + TEST + "/api/"
        saved = self.page.request.post(self.private + "items", data={"box": "K01", "name": "Alter Testbestand"})
        self.assertTrue(saved.ok, saved.text())
        self.before = saved.json()["inventory"]
        saved = self.page.request.put(self.main + "boxes/K01", headers={"If-Match": '"1"'},
                                      data={"loc": 1, "name": "Hauptlager"})
        self.assertTrue(saved.ok, saved.text())
        self.add_main("Tastatur", img=jpeg(), n=3)

    def add_main(self, name, **details):
        # A separate API client stands in for another device editing the main app.
        response = self.page.request.post(self.main + "items", data={"box": "K01", "name": name, **details})
        self.assertTrue(response.ok, response.text())
        return response.json()["inventory"]

    def test_category_picker_over_legacy_inventory(self):
        main = self.add_main("Maus", category="Computerzubehör")
        self.page.goto(self.origin + PANEL)
        self.app.locator('#mobile [data-id="items"]').tap()
        self.app.locator('#main [data-id="categories"]').tap()
        row = self.app.locator(".category-row")
        expect(row).to_contain_text("Computerzubehör")
        row.tap()
        self.app.locator("#results .rowbody").tap()
        picker = self.sheet.locator('select[name="category"]')
        expect(picker).to_have_value("Computerzubehör")
        picker.select_option(label="+ Neue Kategorie …")
        self.sheet.locator('[name="new_category"]').fill("Nur im Test")
        self.sheet.locator('button[type="submit"]').tap()
        expect(self.sheet).not_to_be_visible()
        self.page.reload()
        self.app.locator('#mobile [data-id="items"]').tap()
        self.app.locator('#main [data-id="categories"]').tap()
        expect(row).to_have_count(2)
        row.filter(has_text="Nur im Test").tap()
        expect(self.app.locator("#results .rowbody")).to_contain_text("Maus")
        self.assertEqual(self.page.request.get(self.main + "inventory").json(), main)

    def test_statistics_and_export_only_use_mirror(self):
        self.page.goto(self.origin + PANEL)
        self.box.tap()
        self.rows.locator('[data-action="inc"]').tap()
        expect(self.rows.locator('.step [data-action="item"]')).to_have_text("4")
        self.sheet.locator('[data-action="close"]').tap()
        self.app.locator('#head [data-action="about"]').tap()
        self.sheet.locator('[data-action="statistics"]').tap()
        expect(self.sheet.locator(".stats .chip")).to_contain_text("Teständerungen")
        expect(self.sheet.locator(".stats dd").nth(1)).to_have_text("4 0 ohne Menge")
        with self.page.expect_download() as downloaded:
            self.sheet.locator('[data-report="xlsx"]').tap()
        self.assertTrue(downloaded.value.suggested_filename.startswith("Sortlist-Testbestand-"))
        with downloaded.value.path().open("rb") as file:
            rows = load_workbook(file)["Gegenstände"].iter_rows(min_row=3, max_col=2, values_only=True)
            self.assertEqual(list(rows), [("Tastatur", 4)])
        self.assertEqual(self.page.request.get(self.main + "inventory").json()["boxes"][0]["items"][0]["n"], 3)

    def test_marker_on_main_photo_survives_sync_and_reload(self):
        photo = self.page.request.put(self.main + "boxes/K01", headers={"If-Match": '"2"'},
                                      data={"loc": 1, "name": "Hauptlager", "img": jpeg((600, 400))})
        self.assertTrue(photo.ok, photo.text())
        self.page.goto(self.origin + PANEL)
        self.box.tap()
        overview = self.sheet.locator('[data-action="overview"]')
        overview.tap()
        expect(self.sheet.locator(".overview-map img")).to_have_js_property("naturalWidth", 600)
        self.sheet.get_by_text("Gegenstände markieren").tap()
        self.sheet.locator(".overview-place").tap()
        self.sheet.locator("#overview-save").tap()
        expect(self.sheet.locator(".overview-legend button")).to_contain_text("Tastatur")
        self.sheet.locator('[data-action="back"]').tap()
        main = self.add_main("Maus")
        expect(self.rows.filter(has_text="Maus")).to_be_visible(timeout=12000)
        self.page.reload()
        self.box.tap()
        overview.tap()
        self.sheet.locator(".overview-pin").tap()
        expect(self.sheet.locator('#itemform input[name="name"]')).to_have_value("Tastatur")
        for api, inventory in ((self.main, main), (self.private, self.before)):
            self.assertEqual(self.page.request.get(api + "inventory").json(), inventory)
            self.assertEqual(self.page.request.get(api + "boxes/K01/markers").json()["markers"], [])

    def test_one_way_changes_live_updates_and_reset(self):
        self.page.goto(self.origin + PANEL)
        self.box.tap()
        expect(self.rows).to_have_count(1)
        keyboard = self.rows.filter(has_text="Tastatur")
        count = keyboard.locator('.step [data-action="item"]')
        expect(keyboard.locator(".thumbnail img")).to_have_js_property("naturalWidth", 4)
        expect(count).to_have_text("3")
        keyboard.locator('[data-action="inc"]').tap()
        expect(count).to_have_text("4")
        self.sheet.locator('[data-action="newitem"]').tap()
        self.sheet.locator('#itemform [name="name"]').fill("Nur im Test")
        self.sheet.locator('#itemform button[type="submit"]').tap()
        expect(self.rows.filter(has_text="Nur im Test")).to_be_visible()
        # Both apps have just allocated an item. A shared ID must not hide either one.
        main = self.add_main("Maus")
        self.assertEqual([(i["name"], i["n"]) for i in main["boxes"][0]["items"]], [("Tastatur", 3), ("Maus", 1)])
        expect(self.rows.filter(has_text="Maus")).to_be_visible(timeout=12000)
        expect(self.rows).to_have_count(3)
        expect(count).to_have_text("4")
        self.rows.filter(has_text="Maus").locator(".rowbody").tap()
        self.sheet.locator('[data-action="delitem"]').tap()
        self.sheet.locator("#confirm").tap()
        expect(self.rows).to_have_count(2)
        self.page.reload()
        self.box.tap()
        expect(self.rows.filter(has_text="Maus")).to_have_count(0)
        expect(self.rows.filter(has_text="Nur im Test")).to_be_visible()
        expect(count).to_have_text("4")
        self.sheet.locator('[data-action="close"]').tap()
        self.app.locator('#head [data-action="about"]').tap()
        self.sheet.locator('[data-action="reset-mirror"]').tap()
        self.sheet.locator("#confirm").tap()
        self.box.tap()
        expect(count).to_have_text("3")
        expect(self.rows).to_have_count(2)
        expect(self.rows.filter(has_text="Maus")).to_be_visible()
        self.assertEqual(self.page.request.get(self.main + "inventory").json(), main)
        self.assertEqual(self.page.request.get(self.private + "inventory").json(), self.before)

    def test_failed_main_read_never_switches_to_private_data(self):
        self.failure = 503
        self.page.goto(self.origin + PANEL)
        warning = self.app.locator("#connection")
        expect(warning).to_be_visible()
        expect(self.app.locator('[data-action="box"]')).to_have_count(0)
        self.failure = None
        self.app.locator('#connection [data-action="refresh"]').tap()
        expect(self.box).to_be_visible()
        expect(warning).to_be_hidden()

    def test_denial_clears_displayed_source_until_retry(self):
        self.page.goto(self.origin + PANEL)
        self.box.tap()
        expect(self.rows).to_contain_text("Tastatur")
        self.failure = 403
        warning = self.app.locator("#connection")
        expect(warning).to_be_visible(timeout=12000)
        expect(self.sheet).to_be_hidden()
        expect(self.app.locator("#main")).to_be_empty()
        expect(self.app.locator("body")).not_to_contain_text("Hauptlager")
        self.failure = None
        self.app.locator('#connection [data-action="refresh"]').tap()
        expect(self.box).to_be_visible()
        expect(warning).to_be_hidden()

    def test_open_independent_inventory_and_switch_back(self):
        self.page.goto(self.origin + PANEL)

        def switch():
            self.app.locator('#head [data-action="about"]').tap()
            self.sheet.locator('[data-action="switch-inventory"]').tap()

        expect(self.box).to_be_visible()
        switch()
        private_box = self.app.locator('[data-action="box"][data-id="K01"]').filter(has_text="Kiste K01")
        private_box.tap()
        expect(self.rows).to_have_count(1)
        expect(self.rows).to_contain_text("Alter Testbestand")
        self.sheet.locator('[data-action="close"]').tap()
        switch()
        self.box.tap()
        expect(self.rows).to_have_count(1)
        expect(self.rows).to_contain_text("Tastatur")

    def test_csv_import_and_exports_keep_inventories_separate(self):
        main = self.page.request.get(self.main + "inventory").json()
        self.page.goto(self.origin + PANEL)

        def settings():
            self.app.locator('#head [data-action="about"]').tap()
            self.sheet.locator('[data-action="csv"]').tap()

        def download(button, label):
            with self.page.expect_download() as file:
                self.sheet.locator(button).tap()
            self.assertTrue(file.value.suggested_filename.startswith("Sortlist-" + label + "-"))
            return file.value.path().read_bytes()

        settings()
        original = download("#csv-source", "Hauptbestand")
        with self.page.expect_file_chooser() as picker:
            self.sheet.locator("#csv-choose").tap()
        picker.value.set_files({"name": "Keller.csv", "mimeType": "text/csv",
                                "buffer": original.replace(b"Tastatur", b"Stecker")})
        self.sheet.locator("#csv-confirm").tap()
        expect(self.sheet).to_be_hidden()
        settings()
        changed = download("#csv-save", "Testbestand")
        rows = csv.DictReader(changed.decode("utf-8-sig").splitlines(), delimiter=";")
        self.assertCountEqual([(r["Name"], r["Menge"], r["Kistennummer"]) for r in rows if r["Name"]],
                              [("Tastatur", "3", "K01"), ("Stecker", "3", "K01")])
        self.assertEqual(download("#csv-source", "Hauptbestand"), original)
        self.assertEqual(self.page.request.get(self.main + "inventory").json(), main)
        self.assertEqual(self.page.request.get(self.private + "inventory").json(), self.before)
