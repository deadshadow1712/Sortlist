"""Optional phone checks for the box photo and its saved hotspots."""

import base64

from playwright.sync_api import expect

from label_printing import LabelBrowser
from test_api import jpeg


class OverviewUI(LabelBrowser):
    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 320, "height": 700}, is_mobile=True, has_touch=True)
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(6000)
        errors = []
        self.page.on("pageerror", lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])
        self.sheet = self.page.locator("#sheet")
        self.tools = self.sheet.locator(".overview-tools")
        self.place = self.sheet.locator(".overview-place")
        self.save = self.sheet.locator("#overview-save")
        self.pins = self.sheet.locator(".overview-pin")
        self.api = self.url + "api/"

    def open(self, box, photo=True):
        self.endpoint = self.api + "boxes/" + box + "/markers"
        if photo:
            result = self.page.request.put(self.api + "boxes/" + box, headers={"If-Match": '"1"'},
                                           data={"img": jpeg((480, 360)), "name": "Kabel", "loc": 1})
            self.assertTrue(result.ok, result.text())
            for name in ("HDMI", "USB <b> & " + "X" * 75):
                result = self.page.request.post(self.api + "items", data={"box": box, "name": name})
                self.assertTrue(result.ok, result.text())
        self.page.goto(self.url)
        self.box = self.page.locator(f'[data-action="box"][data-id="{box}"]')
        self.box.tap()
        self.sheet.locator('[data-action="overview"]').tap()

    def test_mobile_mark_resize_open_move_and_remove(self):
        self.open("K01")
        self.tools.get_by_text("Gegenstände markieren").tap()
        expect(self.save).to_be_disabled()
        area = self.place.bounding_box()
        self.place.tap(position={"x": area["width"] * .25, "y": area["height"] * .75})
        self.tools.locator("select").select_option(index=1)
        self.place.tap(position={"x": area["width"] * .75, "y": area["height"] * .25})
        self.save.tap()
        expect(self.tools.locator(".overview-legend button")).to_have_count(2)
        expect(self.tools.locator(".overview-legend button").last).to_contain_text("USB <b> &")
        self.assertTrue(self.sheet.evaluate("el => el.scrollWidth <= el.clientWidth"))
        points = self.page.request.get(self.endpoint).json()["markers"]
        for point, x, y in zip(points, [.25, .75], [.75, .25]):
            self.assertAlmostEqual(point["x"], x, delta=.01)
            self.assertAlmostEqual(point["y"], y, delta=.01)
        self.page.set_viewport_size({"width": 1200, "height": 900})
        self.page.reload()
        self.box.tap()
        self.sheet.locator('[data-action="overview"]').tap()
        expect(self.pins).to_have_count(2)
        image = self.sheet.locator(".overview-map img").bounding_box()
        pin = self.pins.first.bounding_box()
        self.assertAlmostEqual((pin["x"] + pin["width"]/2 - image["x"]) / image["width"], .25, delta=.01)
        self.pins.first.tap()
        expect(self.sheet.locator('#itemform input[name="name"]')).to_have_value("HDMI")
        self.sheet.locator('#itemform input[name="name"]').fill("HDMI neu")
        self.sheet.locator('#itemform button[type="submit"]').tap()
        expect(self.tools.locator(".overview-legend button").first).to_contain_text("HDMI neu")
        self.tools.locator(".overview-legend button").first.tap()
        self.sheet.locator('[data-action="back"]').tap()
        self.tools.get_by_text("Bearbeiten").tap()
        self.tools.locator("#overview-remove").tap()
        self.tools.get_by_text("Abbrechen").tap()
        expect(self.pins).to_have_count(2)
        self.tools.get_by_text("Bearbeiten").tap()
        self.place.press("ArrowRight")
        self.tools.locator("select").select_option(index=1)
        self.tools.locator("#overview-remove").tap()
        self.save.tap()
        expect(self.tools.locator(".overview-legend button")).to_have_count(1)
        remaining, = self.page.request.get(self.endpoint).json()["markers"]
        self.assertAlmostEqual(remaining["x"], points[0]["x"] + .02)

    def test_no_photo_and_failed_image(self):
        self.open("K02", photo=False)
        self.sheet.locator("#overview-photo").tap()
        form = self.sheet.locator("#boxform")
        expect(form.locator(".pick-photo")).to_be_visible()
        form.locator('.pick-photo input').set_input_files({
            "name": "Kiste.jpg", "mimeType": "image/jpeg",
            "buffer": base64.b64decode(jpeg((480, 640)).split(",")[1])
        })
        expect(form.locator(".thumbnail")).to_be_visible()
        form.locator('button[type="submit"]').tap()
        image = self.sheet.locator(".overview-map img")
        expect(image).to_be_visible()
        self.assertAlmostEqual(image.evaluate("el => el.width / el.height"), .75, delta=.01)
        expect(self.tools).to_contain_text("Lege zuerst")
        self.page.route("**/api/boxes/K03/photo*", lambda route: route.fulfill(status=404))
        self.open("K03")
        expect(self.sheet.locator(".box-overview [role=alert]")).to_contain_text("nicht geladen")
        expect(self.tools).not_to_be_visible()

    def test_conflict_requires_reload_without_overwriting_other_device(self):
        self.open("K04")
        self.tools.get_by_text("Gegenstände markieren").tap()
        self.place.tap()
        self.page.request.post(self.api + "items", data={"name": "Neu", "box": "K04"})
        with self.page.expect_response(self.endpoint) as result:
            self.save.tap()
        self.assertEqual(result.value.status, 412)
        expect(self.sheet.locator(".box-overview [role=alert]")).to_be_visible()
        self.assertEqual(self.page.request.get(self.endpoint).json()["markers"], [])
