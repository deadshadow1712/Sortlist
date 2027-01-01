"""Optional Playwright tests for adding items and handling duplicates."""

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


class Duplicates(unittest.TestCase):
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

    def open_box(self, box, items, *, mobile=False):
        size = {"width": 320, "height": 700} if mobile else {"width": 1280, "height": 900}
        page = self.browser.new_page(viewport=size, is_mobile=mobile, has_touch=mobile)
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])
        for item in items:
            response = page.request.post(self.url + "api/items", data=item)
            self.assertTrue(response.ok, response.text())
        page.goto(self.url)
        page.locator(f'[data-action="box"][data-id="{box}"]').click()
        return page

    def open_form(self, items, *, mobile=False):
        page = self.open_box("K01", items, mobile=mobile)
        page.locator('#sheet [data-action="newitem"]').click()
        self.form = page.locator("#itemform")
        self.name = self.form.locator('[name="name"]')
        self.matches = self.form.locator(".duplicate")
        return page

    def test_new_item_default_quantity(self):
        page = self.open_form([{"box": "K01", "name": "Kabel", "n": 0}], mobile=True)
        qty = self.form.locator('[name="qty"]')
        save = self.form.locator("button[type=submit]")
        expect(qty).to_have_value("1")
        self.name.fill("Adapter")
        save.tap()
        page.locator('#sheet [data-action="newitem"]').tap()
        expect(qty).to_have_value("1")
        self.name.fill("Schrauben")
        qty.clear()
        save.tap()
        for name, value in (("Schrauben", ""), ("Kabel", "0")):
            page.locator("#sheet .rowbody").filter(has_text=name).tap()
            expect(qty).to_have_value(value)
            save.tap()
        expect(page.locator("#sheet .inside .row")).to_have_count(3)
        items = page.request.get(self.url + "api/inventory").json()["boxes"][0]["items"]
        self.assertEqual({i["name"]: i["n"] for i in items}, {"Adapter": 1, "Schrauben": None, "Kabel": 0})

    def test_mobile_box_grid_with_and_without_photos(self):
        long_name = "Netzwerkadapter" * 6
        page = self.open_box("K01", [
            {"box": "K01", "name": "Lüfter", "img": jpeg(), "n": 99998},
            {"box": "K01", "name": long_name, "n": None},
            {"box": "K01", "name": "Kabel", "n": 1},
        ], mobile=True)
        rows = page.locator("#sheet .inside .row")
        expect(rows).to_have_count(3)
        left, right, below = (row.bounding_box() for row in rows.all())
        self.assertEqual(left["y"], right["y"])
        self.assertLessEqual(left["x"] + left["width"], right["x"])
        self.assertEqual(left["x"], below["x"])
        self.assertGreaterEqual(below["y"], left["y"] + left["height"])
        self.assertTrue(page.locator("#sheet .sheetbody").evaluate("el => el.scrollWidth <= el.clientWidth"))

        photo = rows.first.locator(".thumbnail")
        image = photo.bounding_box()
        step = rows.first.locator(".step")
        self.assertGreaterEqual(image["width"], left["width"] * 0.9)
        self.assertGreaterEqual(step.bounding_box()["y"], image["y"] + image["height"])
        photo.tap()
        expect(page.locator("#viewer")).to_be_visible()
        page.get_by_role("button", name="Foto schließen").tap()
        step.locator('[data-action="inc"]').tap()
        count = step.locator('[data-action="item"]')
        expect(count).to_have_text("99999")
        self.assertTrue(count.evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.assertTrue(step.evaluate("el => el.scrollWidth <= el.clientWidth"))
        rows.nth(1).locator(".uncounted").tap()
        expect(page.locator('#itemform [name="name"]')).to_have_value(long_name)

    def test_box_grid_reflows_on_resize(self):
        items = [{"box": "K01", "name": f"Adapter {i}", "n": 1} for i in range(23)]
        page = self.open_box("K01", items)
        sheet = page.locator("#sheet")
        body = sheet.locator(".sheetbody")
        rows = sheet.locator(".inside > .row")
        expect(rows).to_have_count(len(items))
        for width, height, minimum in ((440, 956, 2), (956, 440, 4), (440, 956, 2),
                                       (768, 1024, 3), (1280, 900, 6), (1920, 1080, 9)):
            with self.subTest(width=width):
                page.set_viewport_size({"width": width, "height": height})
                columns = rows.evaluate_all("cards => cards.filter(c => c.offsetTop === cards[0].offsetTop).length")
                self.assertGreaterEqual(columns, minimum)
                if width == 440:
                    self.assertEqual(columns, 2)
                if height == 440:
                    expect(rows.first.locator(".rowbody")).to_be_in_viewport(ratio=1)
                self.assertTrue(body.evaluate("el => el.scrollWidth <= el.clientWidth"))
                self.assertAlmostEqual(rows.first.bounding_box()["width"], rows.last.bounding_box()["width"], delta=1)
                body.evaluate("el => el.scrollTop = el.scrollHeight")
                expect(rows.last.locator(".step")).to_be_in_viewport(ratio=1)
                expect(sheet.locator(".quick-add")).to_be_in_viewport(ratio=1)
                body.evaluate("el => el.scrollTop = 0")
        sheet.locator('[data-action="newitem"]').click()
        expect(page.locator("#itemform")).to_be_visible()
        self.assertLessEqual(sheet.bounding_box()["width"], 510)

    def test_mobile_add_from_footer_of_long_box(self):
        items = [{"box": "K02", "name": f"Kabel {i}", "n": 1} for i in range(25)]
        page = self.open_box("K02", items, mobile=True)
        sheet = page.locator("#sheet")
        body = sheet.locator(".sheetbody")
        footer = sheet.locator(".box-footer")
        add = footer.locator('[data-action="newitem"]')
        expect(sheet.locator('[data-action="newitem"]')).to_have_count(1)
        expect(add).to_be_in_viewport(ratio=1)
        plus = footer.locator(".quick-add")
        position = plus.bounding_box()
        self.assertGreater(position["x"], page.viewport_size["width"] / 2)
        self.assertGreater(position["y"], page.viewport_size["height"] - 100)
        for fraction in (0.5, 1):
            body.evaluate("(el, f) => el.scrollTop = f * (el.scrollHeight - el.clientHeight)", fraction)
            self.assertEqual(plus.bounding_box(), position)
        scroll = body.evaluate("el => el.scrollTop")
        self.assertGreater(scroll, 0)
        step = body.locator(".step").last
        expect(step).to_be_in_viewport(ratio=1)
        self.assertLessEqual(step.evaluate("el => el.getBoundingClientRect().bottom"), footer.bounding_box()["y"])
        for action, value in (("inc", "2"), ("dec", "1")):
            step.locator(f'[data-action="{action}"]').tap()
            expect(step.locator('[data-action="item"]')).to_have_text(value)
            self.assertEqual(body.evaluate("el => el.scrollTop"), scroll)
            self.assertEqual(plus.bounding_box(), position)
        add.tap()
        form = page.locator("#itemform")
        expect(form.locator('[name="target"]')).to_have_value("K02")
        form.locator('[name="name"]').fill("Messgerät")
        form.locator("button[type=submit]").tap()
        expect(sheet.locator("h2")).to_have_text("Kiste K02")
        expect(sheet.locator(".inside")).to_contain_text("Messgerät")
        expect(add).to_be_in_viewport(ratio=1)
        add.tap()
        expect(form.locator('[name="target"]')).to_have_value("K02")
        expect(form.locator('[name="name"]')).to_be_empty()

    def test_select_one_match_and_keep_existing_details(self):
        page = self.open_form([
            {"box": "K02", "name": "LAN-Kabel", "n": 5},
            {"box": "K03", "name": "Patchkabel", "n": 1, "note": "blau", "category": "Kabel",
             "favorite": True, "length_cm": 150, "img": jpeg()},
            {"box": "K04", "name": "WLAN-Kabel", "n": 8},
        ], mobile=True)
        self.name.fill("Netzwerkkabel")
        expect(self.matches).to_have_count(2)
        match = self.matches.filter(has_text="K03")
        expect(match).to_contain_text("1,5 m")
        expect(match).to_contain_text("blau")
        self.assertTrue(page.locator("#sheet").evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.form.locator('[name="qty"]').fill("3")
        self.form.locator('[name="note"]').fill("rot")
        match.locator("button").tap()
        step = page.locator("#increase-stock")
        expect(step).to_contain_text("1 → 4 Stück in K03")
        expect(step).to_contain_text("Entwurf")
        step.get_by_text("Abbrechen").tap()
        expect(self.form.locator('[name="note"]')).to_have_value("rot")
        match.locator("button").tap()
        original = page.request.get(self.url + "api/inventory").json()["boxes"]
        step.locator("button[type=submit]").tap()
        expect(page.locator("#sheet h2")).to_have_text("Kiste K03")
        updated = page.request.get(self.url + "api/inventory").json()["boxes"]
        original[2]["items"][0].update(n=4, rev=2)
        self.assertEqual(original, updated)

    def test_still_create_new_item_and_ignore_uncounted_or_full_matches(self):
        page = self.open_form([
            {"box": "K01", "name": "HDMI-Kabel", "n": None},
            {"box": "K02", "name": "HDMI-Kabel", "n": 99999},
        ])
        self.name.fill("hdmi kabel")
        expect(self.matches).to_have_count(2)
        expect(self.matches.locator("button")).to_have_count(0)
        self.name.fill("USB-Kabel")
        expect(self.matches).to_have_count(0)
        self.name.fill("HDMI-Kabel")
        self.form.get_by_text("Trotzdem neu anlegen").click()
        expect(page.locator("#sheet .inside .row")).to_have_count(2)
        page.locator("#sheet .rowbody").first.click()
        expect(self.form.locator(".duplicates")).to_have_count(0)

    def test_another_device_cannot_be_overwritten(self):
        page = self.open_form([{"box": "K01", "name": "Kabel", "n": 2}])
        self.name.fill("Kabel")
        self.matches.locator("button").click()
        step = page.locator("#increase-stock")
        expect(step).to_contain_text("2 → 3 Stück")
        response = page.request.post(self.url + "api/items/1/adjust", data={"delta": -1})
        self.assertTrue(response.ok)
        step.locator("button[type=submit]").click()
        expect(page.locator("#error")).to_contain_text("inzwischen geändert")
        boxes = page.request.get(self.url + "api/inventory").json()["boxes"]
        self.assertEqual(boxes[0]["items"][0]["n"], 1)
