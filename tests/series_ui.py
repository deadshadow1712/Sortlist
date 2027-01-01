"""Optional phone checks for saving consecutive items from one open box."""

from playwright.sync_api import expect

from item_photos import picture
from label_printing import LabelBrowser
from test_api import find


class SeriesUI(LabelBrowser):
    def setUp(self):
        self.page = page = self.browser.new_page(viewport={"width": 320, "height": 700},
                                                 is_mobile=True, has_touch=True)
        self.addCleanup(page.close)
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])
        self.api = self.url + "api/"
        self.sheet = page.locator("#sheet")
        self.form = self.sheet.locator("#itemform")
        self.toggle = self.form.locator("#series")
        self.status = self.form.locator(".series-status")
        self.name = self.form.locator('[name="name"]')
        self.qty = self.form.locator('[name="qty"]')
        self.note = self.form.locator('[name="note"]')
        self.target = self.form.locator('[name="target"]')
        self.save = self.form.locator('button[type="submit"]')

    def begin(self, box):
        self.page.goto(self.url)
        self.page.locator(f'[data-action="box"][data-id="{box}"]').tap()
        self.sheet.locator('[data-action="newitem"]').tap()
        expect(self.toggle).to_have_attribute("aria-pressed", "false")
        self.toggle.tap()
        expect(self.save).to_have_text("Speichern und weiter")

    def items(self, box):
        inventory = self.page.request.get(self.api + "inventory").json()
        return find(inventory["boxes"], box)["items"]

    def test_multiple_saves_reset_fields_keep_target_and_finish(self):
        self.begin("K01")
        self.name.fill("Adapter")
        self.target.select_option("K02")
        self.qty.clear()
        self.note.fill("2 m")
        self.form.locator('.pick-photo input').set_input_files(picture((320, 240), "blue"))
        expect(self.form.locator(".thumbnail")).to_be_visible()
        self.save.tap()
        expect(self.status).to_contain_text("1 erfasst")
        expect(self.name).to_be_empty()
        expect(self.qty).to_have_value("1")
        expect(self.note).to_be_empty()
        expect(self.form.locator(".thumbnail")).to_be_hidden()
        expect(self.target).to_have_value("K02")
        expect(self.toggle).to_have_attribute("aria-pressed", "true")
        self.assertTrue(self.sheet.evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.name.fill("Netzteil")
        self.save.tap()
        expect(self.status).to_contain_text("2 erfasst")
        self.status.get_by_text("Fertig").tap()
        expect(self.sheet.locator("h2")).to_have_text("Kiste K02")
        self.assertEqual(self.items("K01"), [])
        first, second = self.items("K02")
        self.assertEqual((first["name"], first["n"], first["note"]), ("Adapter", None, "2 m"))
        self.assertIsInstance(first["img"], str)
        self.assertEqual((second["name"], second["n"], second["note"], second["img"]), ("Netzteil", 1, "", -1))

    def test_increase_duplicate_and_continue(self):
        result = self.page.request.post(self.api + "items", data={"name": "Kabel", "n": 3, "box": "K03"})
        self.assertTrue(result.ok, result.text())
        self.begin("K03")
        self.name.fill("Kabel")
        self.qty.fill("2")
        self.form.locator(".duplicate button").tap()
        step = self.sheet.locator("#increase-stock")
        expect(step).to_contain_text("3 → 5 Stück")
        step.locator('button[type="submit"]').tap()
        expect(self.status).to_contain_text("1 erfasst")
        expect(self.name).to_be_empty()
        expect(self.qty).to_have_value("1")
        expect(self.target).to_have_value("K03")
        self.name.fill("Maus")
        self.save.tap()
        expect(self.status).to_contain_text("2 erfasst")
        self.status.get_by_text("Fertig").tap()
        expect(self.sheet.locator(".inside .row")).to_have_count(2)
        self.assertEqual([(i["name"], i["n"]) for i in self.items("K03")], [("Kabel", 5), ("Maus", 1)])

    def test_duplicate_elsewhere_keeps_selected_box(self):
        self.page.request.post(self.api + "items", data={"name": "Netzkabel", "n": 2, "box": "K07"})
        self.begin("K08")
        self.target.select_option("K09")
        self.name.fill("Netzkabel")
        self.form.locator(".duplicate button").tap()
        self.sheet.locator('#increase-stock button[type="submit"]').tap()
        expect(self.status).to_contain_text("1 erfasst")
        expect(self.target).to_have_value("K09")
        self.name.fill("Hub")
        self.save.tap()
        expect(self.status).to_contain_text("2 erfasst")
        self.assertEqual(self.items("K07")[0]["n"], 3)
        self.assertEqual([i["name"] for i in self.items("K09")], ["Hub"])

    def test_rejected_draft_is_kept_then_switch_to_single(self):
        self.begin("K04")
        self.name.fill("Tastatur")
        self.note.fill("USB")
        self.page.route(self.api + "items", lambda r: r.fulfill(status=422, json={"detail": "Bitte prüfen."}), times=1)
        self.save.tap()
        expect(self.sheet.locator("#error")).to_have_text("Bitte prüfen.")
        expect(self.name).to_have_value("Tastatur")
        expect(self.note).to_have_value("USB")
        expect(self.toggle).to_have_attribute("aria-pressed", "true")
        self.assertEqual(self.items("K04"), [])
        self.save.tap()
        expect(self.status).to_contain_text("1 erfasst")
        self.name.fill("Lüfter")
        self.page.once("dialog", lambda dialog: dialog.dismiss())
        self.status.get_by_text("Fertig").tap()
        expect(self.name).to_have_value("Lüfter")
        self.toggle.tap()
        expect(self.status).to_be_hidden()
        expect(self.save).to_have_text("Hinzufügen")
        self.save.tap()
        expect(self.sheet.locator("h2")).to_have_text("Kiste K04")
        self.assertEqual([i["name"] for i in self.items("K04")], ["Tastatur", "Lüfter"])
