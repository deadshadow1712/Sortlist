"""Optional Chromium tests for Undo and the shared trash dialog."""

import os
import socket
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn
from playwright.sync_api import expect, sync_playwright

from sortlist.server import create_app
from test_api import jpeg


class TrashUI(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "inventory.sqlite"
        sock = self.enterContext(socket.create_server(("127.0.0.1", 0)))
        self.url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
        config = uvicorn.Config(create_app(path, ingress=False), proxy_headers=False, log_level="error")
        server = uvicorn.Server(config)
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, timeout=5)
        self.addCleanup(setattr, server, "should_exit", True)
        pw = self.enterContext(sync_playwright())
        self.browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        self.addCleanup(self.browser.close)
        self.errors = []
        self.addCleanup(self.assertEqual, self.errors, [])

    def open(self, mobile=False):
        size = {"width": 320, "height": 700} if mobile else {"width": 1280, "height": 900}
        page = self.browser.new_page(viewport=size, is_mobile=mobile, has_touch=mobile)
        page.on("pageerror", lambda exc: self.errors.append(str(exc)))
        page.set_default_timeout(5000)
        return page

    def add_item(self, page):
        data = {"box": "K01", "name": 'HDMI <Adapter>', "n": 3, "img": jpeg(), "note": "blau"}
        self.assertTrue(page.request.post(self.url + "api/items", data=data).ok)

    def test_undo_in_box_and_after_closing_it(self):
        page = self.open(mobile=True)
        self.add_item(page)
        page.goto(self.url)
        page.locator('[data-action="box"][data-id="K01"]').tap()
        sheet = page.locator("#sheet")
        for leave in (False, True):
            sheet.locator(".rowbody").tap()
            sheet.locator('[data-action="delitem"]').tap()
            sheet.locator("#confirm").tap()
            undo = page.get_by_role("button", name="Rückgängig")
            expect(undo).to_be_in_viewport()
            expect(sheet.locator(".row")).to_have_count(0)
            expect(sheet.locator('.box-footer [data-action="newitem"]')).to_be_in_viewport(ratio=1)
            self.assertTrue(sheet.evaluate("el => el.scrollWidth <= el.clientWidth"))
            if leave:
                sheet.locator('[data-action="close"]').tap()
                expect(undo).to_be_in_viewport()
            undo.tap()
            expect(undo).not_to_be_visible()
            if leave:
                page.locator('[data-action="box"][data-id="K01"]').tap()
            expect(sheet.locator(".row")).to_contain_text("HDMI <Adapter>")
            expect(sheet.locator(".step button").nth(1)).to_have_text("3")
            expect(sheet.locator(".thumbnail img")).to_be_visible()
        self.assertEqual(page.request.get(self.url + "api/trash").json()["entries"], [])

    def test_undo_timeout_then_restore_from_another_device(self):
        page = self.open()
        self.add_item(page)
        page.clock.install()
        page.goto(self.url)
        page.locator('#head [data-id="items"]').click()
        page.locator("#results .rowbody").click()
        page.locator('[data-action="delitem"]').click()
        page.locator("#confirm").click()
        expect(page.locator("#undo")).to_be_visible()
        page.clock.fast_forward(8000)
        expect(page.locator("#undo")).to_be_visible()
        page.clock.fast_forward(2200)
        expect(page.locator("#undo")).not_to_be_visible()
        phone = self.open(mobile=True)
        phone.goto(self.url)
        phone.locator('[data-action="trash"]').tap()
        entry = phone.locator(".bin-entry")
        expect(entry).to_contain_text("HDMI <Adapter>")
        expect(entry).to_contain_text("3 Stück")
        expect(entry).to_contain_text("K01")
        expect(entry).to_contain_text("Endgültige Löschung")
        self.assertTrue(phone.locator("#sheet").evaluate("el => el.scrollWidth <= el.clientWidth"))
        entry.locator("[data-restore]").tap()
        expect(phone.locator(".bin-empty")).to_be_visible()
        page.reload()
        page.locator('[data-action="box"][data-id="K01"]').click()
        expect(page.locator("#sheet .row")).to_contain_text("HDMI <Adapter>")

    def test_restore_shows_replacement_number_after_reuse(self):
        page = self.open(mobile=True)
        self.assertTrue(page.request.delete(self.url + "api/boxes/K01", headers={"If-Match": '"1"'}).ok)
        self.assertTrue(page.request.post(self.url + "api/boxes", data={"loc": 1, "name": "Neu"}).ok)
        page.goto(self.url)
        page.locator('[data-action="trash"]').tap()
        page.locator(".bin-entry [data-restore]").tap()
        expect(page.locator(".bin-notice")).to_contain_text("K01 als K11 wiederhergestellt")
        page.locator('#sheet [data-action="close"]').tap()
        expect(page.locator('[data-action="box"][data-id="K01"]')).to_have_accessible_name("K11 Freie Kiste öffnen")
        expect(page.locator('[data-action="box"][data-id="K11"]')).to_have_accessible_name("K01 Neu öffnen")

    def test_choose_another_box_and_confirm_permanent_deletion(self):
        page = self.open(mobile=True)
        self.add_item(page)
        for path in ("items/1", "boxes/K01"):
            response = page.request.delete(self.url + "api/" + path, headers={"If-Match": '"1"'})
            self.assertTrue(response.ok, response.text())
        page.goto(self.url)
        page.locator('[data-action="trash"]').tap()
        entries = page.locator(".bin-entry")
        expect(entries).to_have_count(2)
        entries.filter(has_text="HDMI").locator("[data-restore]").tap()
        target = page.locator("#restore-target")
        expect(target.locator("button")).to_be_disabled()
        target.locator("select").select_option("K02")
        target.locator("button").tap()
        expect(entries).to_have_count(1)
        entries.locator("[data-purge]").tap()
        page.locator("#cancel").tap()
        expect(entries).to_have_count(1)
        entries.locator("[data-purge]").tap()
        page.locator("#confirm").tap()
        expect(page.locator(".bin-empty")).to_be_visible()
        page.reload()
        page.locator('[data-action="box"][data-id="K02"]').tap()
        expect(page.locator("#sheet .row")).to_contain_text("HDMI <Adapter>")
        self.assertEqual(page.request.get(self.url + "api/trash").json()["entries"], [])
