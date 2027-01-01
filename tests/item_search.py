"""Optional Chromium tests. Run python -m unittest discover -s tests -p item_search.py -v
with Playwright and its Chromium browser installed.
"""

import os
import socket
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn
from playwright.sync_api import expect, sync_playwright

from sortlist.server import create_app


class ItemSearch(unittest.TestCase):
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
        self.phone = self.browser.new_page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        errors = []
        self.phone.on("pageerror", lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])
        self.phone.set_default_timeout(6000)
        self.rows = self.phone.locator("#results .row")

    def seed(self, box, name, **details):
        data = {"box": box, "name": name, "n": None, **details}
        response = self.phone.request.post(self.url + "api/items", data=data)
        self.assertTrue(response.ok, response.text())

    def test_denial_hides_inventory_until_manual_retry(self):
        page = self.phone
        self.seed("K01", "Ladekabel")
        page.goto(self.url)
        page.locator('[data-action="box"][data-id="K01"]').tap()
        expect(page.locator("#sheet")).to_contain_text("Ladekabel")
        reads = []

        def respond(route):
            reads.append(route.request.url)
            if len(reads) == 1:
                route.fulfill(status=503)
            elif len(reads) == 2:
                route.fulfill(status=403, content_type="text/html", body="Forbidden")
            else:
                route.continue_()

        page.route("**/api/inventory", respond)
        page.evaluate("window.dispatchEvent(new Event('online'))")
        notice = page.locator("#connection")
        expect(notice).to_contain_text("Verbindung unterbrochen")
        expect(page.locator("#sheet")).to_contain_text("Ladekabel")
        page.evaluate("window.dispatchEvent(new Event('online'))")
        expect(notice).to_contain_text("Kein Zugriff")
        expect(page.locator("#sheet")).not_to_be_visible()
        expect(page.locator("#main")).to_be_empty()
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.locator("#connection button").tap()
        expect(page.locator("#results .card")).to_have_count(10)
        self.assertEqual(len(reads), 3)

    def test_unauthorized_quantity_change_is_not_replayed(self):
        page = self.phone
        self.seed("K01", "Ladekabel", n=1)
        page.goto(self.url)
        page.locator('#mobile [data-id="items"]').tap()
        writes = []

        def deny(route):
            writes.append(route.request.url)
            route.fulfill(status=401)

        page.route("**/adjust", deny)
        page.locator('[data-action="inc"]').evaluate("el => { el.click(); el.click() }")
        expect(page.locator("#connection")).to_contain_text("Kein Zugriff")
        expect(self.rows).to_have_count(0)
        page.locator("#connection button").tap()
        expect(self.rows).to_contain_text("Ladekabel")
        expect(self.rows.locator('.step [data-action="item"]')).to_have_text("1")
        self.assertEqual(len(writes), 1)

    def test_dragging_text_onto_backdrop_keeps_place_open(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(6000)
        page.goto(self.url)
        page.locator('#head [data-id="places"]').click()
        page.locator('[data-action="place"]').click()
        sheet = page.locator("#sheet")
        name = sheet.locator('#placeform input[name="name"]')
        name.fill("Dominik Keller")
        field = name.bounding_box()
        y = field["y"] + field["height"] / 2
        outside = sheet.bounding_box()["x"] - 30
        page.mouse.move(field["x"] + field["width"] - 25, y)
        page.mouse.down()
        page.mouse.move(outside, y, steps=10)
        page.mouse.up()
        expect(sheet).to_be_visible(timeout=1000)
        expect(name).to_have_value("Dominik Keller")
        self.assertEqual(name.evaluate("el => el.value.slice(el.selectionStart, el.selectionEnd)"), "Dominik Keller")
        page.keyboard.type("Werkstatt")
        expect(name).to_have_value("Werkstatt")
        page.mouse.click(outside, y)
        expect(sheet).not_to_be_visible()
        page.locator('[data-action="place"]').click()
        expect(name).to_have_value("Keller")
        page.keyboard.press("Escape")
        expect(sheet).not_to_be_visible()

    def test_synonyms_categories_and_favorites(self):
        self.seed("K01", "Hammer", category="Werkzeug")
        self.seed("K02", "LAN-Kabel", category="Netzwerktechnik", note="blau", n=3)
        self.seed("K03", "Patchkabel", category="Netzwerktechnik", note="rot")
        phone = self.phone
        phone.goto(self.url)
        phone.locator("#q").fill("Netzwerkkabel blau")
        expect(phone.locator("#results .card")).to_have_count(1)
        expect(phone.locator("#results .card")).to_contain_text("K02")

        items = phone.locator('#mobile [data-id="items"]')
        items.tap()
        phone.locator("#q").fill("Netzwerkkabel")
        expect(self.rows).to_have_count(2)
        phone.locator("#q").fill("")
        expect(self.rows).to_have_count(3)
        phone.locator("#category-filter").select_option(label="Netzwerktechnik")
        expect(self.rows).to_have_count(2)
        starred = self.rows.filter(has_text="LAN-Kabel").locator('[data-action="favorite"]')
        starred.tap()
        expect(starred).to_have_attribute("aria-pressed", "true")

        phone.reload()
        items.tap()
        expect(self.rows.first).to_contain_text("LAN-Kabel")
        phone.locator('[data-action="favorites"]').tap()
        expect(self.rows).to_have_count(1)
        expect(self.rows).to_contain_text("LAN-Kabel")
        starred.tap()
        expect(self.rows).to_have_count(0)
        phone.locator('[data-action="favorites"]').tap()
        expect(self.rows).to_have_count(3)

    def test_create_category_and_assign_on_phone(self):
        phone = self.phone
        phone.goto(self.url)
        items = phone.locator('#mobile [data-id="items"]')
        categories = phone.locator('#main [data-id="categories"]')
        items.tap()
        categories.tap()
        expect(phone.locator("#results")).to_contain_text("Noch keine Kategorien")
        for name in ("Computerzubehör", "PC-Zubehoer"):
            phone.locator('.heading [data-action="newcategory"]').tap()
            form = phone.locator("#categoryform")
            form.locator('[name="name"]').fill(name)
            form.locator("button[type=submit]").tap()
            expect(form).not_to_be_visible()
        phone.reload()
        items.tap()
        categories.tap()
        category = phone.locator(".category-row")
        expect(category).to_have_count(1)
        expect(category).to_contain_text("Computerzubehör")
        category.tap()
        phone.locator('#results [data-action="newitem"]').tap()
        form = phone.locator("#itemform")
        form.locator('[name="name"]').fill("Maus")
        picker = form.locator('select[name="category"]')
        expect(picker).to_have_value("Computerzubehör")
        picker.select_option(label="Ohne Kategorie")
        picker.select_option(label="Computerzubehör")
        form.locator("button[type=submit]").tap()
        expect(phone.locator("#sheet .inside")).to_contain_text("Computerzubehör")
        phone.locator('#sheet [data-action="close"]').tap()
        categories.tap()
        expect(category).to_contain_text("1 Eintrag")
        category.tap()
        expect(self.rows).to_contain_text("Maus")
        self.rows.locator(".rowbody").tap()
        expect(picker).to_have_value("Computerzubehör")
        picker.select_option(label="Ohne Kategorie")
        form.locator("button[type=submit]").tap()
        expect(self.rows).to_have_count(0)
        categories.tap()
        expect(category).to_contain_text("Leer")

    def test_existing_category_on_desktop(self):
        name = 'Zubehör & "Kabel" <USB-C>'
        self.seed("K01", "Ladekabel", category=name)
        self.seed("K02", "Schraube")
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(6000)
        page.goto(self.url)
        page.locator('#head [data-id="items"]').click()
        page.locator('#main [data-id="categories"]').click()
        category = page.locator(".category-row")
        expect(category).to_contain_text(name)
        category.click()
        expect(page.locator("#results .rowbody")).to_contain_text("Ladekabel")
        page.locator("#results .rowbody").click()
        expect(page.locator('#itemform select[name="category"]')).to_have_value(name)

    def test_cable_entry_and_reversed_filter(self):
        self.seed("K02", "Kurz", connector_a="USB-C", connector_b="HDMI", length_cm=249)
        self.seed("K03", "Anderer Anschluss", connector_a="USB-A", connector_b="HDMI", length_cm=300)
        phone = self.phone
        phone.goto(self.url)
        phone.locator('#mobile [data-id="items"]').tap()
        phone.locator('#main [data-action="newitem"]').tap()
        form = phone.locator("#itemform")
        form.locator('[name="name"]').fill("Bildschirmkabel")
        form.locator('select[name="category"]').select_option(label="+ Neue Kategorie …")
        form.locator('[name="new_category"]').fill("Videotechnik")
        form.locator("details.cable-details summary").tap()
        form.locator('[name="connector_a"]').fill("USB-C")
        form.locator('[name="connector_b"]').fill("HDMI")
        form.locator('[name="length_m"]').fill("2,5")
        self.assertTrue(phone.locator("#sheet").evaluate("el => el.scrollWidth <= el.clientWidth"))
        form.locator("button[type=submit]").tap()
        expect(phone.locator("#sheet .inside")).to_contain_text("Bildschirmkabel")
        phone.locator('#sheet [data-action="close"]').tap()
        expect(self.rows).to_have_count(3)

        phone.locator('[data-action="cablefilter"]').tap()
        finder = phone.locator("#cablefilter")
        finder.locator('[name="connector_a"]').select_option(label="HDMI")
        finder.locator('[name="connector_b"]').select_option(label="USB-C")
        finder.locator('[name="length_m"]').fill("2,5")
        finder.locator("button[type=submit]").tap()
        expect(self.rows).to_have_count(1)
        expect(self.rows).to_contain_text("Bildschirmkabel")
        self.assertTrue(phone.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        self.rows.locator(".rowbody").tap()
        expect(form.locator('[name="category"]')).to_have_value("Videotechnik")
        expect(form.locator('[name="connector_a"]')).to_have_value("USB-C")
        expect(form.locator('[name="connector_b"]')).to_have_value("HDMI")
        expect(form.locator('[name="length_m"]')).to_have_value("2,5")
