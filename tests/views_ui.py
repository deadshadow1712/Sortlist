"""Optional Chromium checks for Sortlist's responsive navigation and motion."""
from playwright.sync_api import expect

from label_printing import LabelBrowser


class Views(LabelBrowser):
    def setUp(self):
        self.page = page = self.browser.new_page(viewport={"width": 390, "height": 844},
                                                  is_mobile=True, has_touch=True, locale="de-DE")
        self.addCleanup(page.close)
        page.set_default_timeout(4500)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])
        self.sheet = page.locator("#sheet")

    def add(self, box, name, **fields):
        result = self.page.request.post(self.url+"api/items", data={"box": box, "name": name, "n": 1, **fields})
        self.assertTrue(result.ok, result.text())
        return result.json()["id"]

    def test_find_in_box_and_return_from_edit(self):
        page = self.page
        self.add("K01", "Ladekabel", category="USB", note="Blau")
        self.add("K01", "Tastatur")
        self.add("K01", "Adapter")
        page.goto(self.url)
        page.locator('#mobile [data-id="items"]').tap()
        page.locator('#q').fill("USB")
        page.locator('.record .find-box').tap()
        sheet = self.sheet
        expect(sheet.locator("h2")).to_have_text("Kiste K01")
        sheet.locator("[data-find]").tap()
        query = sheet.locator("#inside-query")
        expect(query).to_be_focused()
        query.fill("USB blau")
        expect(sheet.locator(".row")).to_have_count(1)
        sheet.locator('[data-action="inc"]').tap()
        expect(sheet.locator(".step button").nth(1)).to_have_text("2")
        expect(query).to_have_value("USB blau")
        sheet.locator(".rowbody").tap()
        sheet.locator('[data-action="back"]').tap()
        expect(query).to_have_value("USB blau")
        query.fill("kein Treffer")
        expect(sheet.locator(".inside")).to_contain_text("Keine Treffer")
        sheet.locator("[data-find]").tap()
        expect(sheet.locator(".row")).to_have_count(3)
        sheet.locator('[data-action="close"]').tap()
        expect(page.locator("#q")).to_have_value("USB")

    def test_box_occupancy_mode_and_reduced_motion(self):
        page = self.page
        page.emulate_media(reduced_motion="reduce")
        self.add("K04", "Stecker")
        page.goto(self.url)
        card = page.locator('.card:has(.tile[data-id="K04"])')
        page.locator('.occupancy [data-id="empty"]').tap()
        expect(card).to_have_count(0)
        page.locator('.occupancy [data-id="full"]').tap()
        expect(card).to_be_visible()
        page.locator('[data-action=mode][data-id=list]').tap()
        page.reload()
        expect(page.locator(".tiles.list")).to_be_visible()
        expect(page.locator('.occupancy [aria-pressed=true]')).to_have_attribute("data-id", "all")
        page.locator('[data-action=quick-stats]').tap()
        expect(self.sheet.locator(".stats")).to_be_visible()
        self.assertEqual(page.evaluate("document.getAnimations().length"), 0)

    def test_responsive_actions_and_form(self):
        page = self.page
        page.goto(self.url)
        page.locator(".card").first.wait_for()
        for width in (320, 390, 440, 768, 881, 1024, 1440):
            page.set_viewport_size({"width":width, "height":640})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
            self.assertTrue(page.locator(".top").evaluate("el => el.scrollWidth <= el.clientWidth + 1"), width)
        page.set_viewport_size({"width":320, "height":640})
        page.locator('#mobile [data-id="print"]').tap()
        page.evaluate("window.scrollTo(0,document.documentElement.scrollHeight)")
        expect(page.locator(".heading .primary")).to_be_in_viewport(ratio=1)
        page.locator('#mobile [data-id="items"]').tap()
        page.locator('.heading [data-action=newitem]').tap()
        save = self.sheet.locator('#itemform button[type=submit]')
        expect(save).to_be_in_viewport(ratio=1)
        fields = self.sheet.locator(".entry-fields")
        fields.evaluate("el=>el.scrollTop=el.scrollHeight")
        self.assertLessEqual(fields.evaluate("el=>el.getBoundingClientRect().bottom"),save.bounding_box()["y"])
        expect(self.sheet.locator("input[name=missing]")).to_be_in_viewport(ratio=1)

    def test_filter_trash_and_restore(self):
        page = self.page
        for i in range(5):
            ident = self.add("K09", f"Archiv {i}")
            response = page.request.delete(self.url+f"api/items/{ident}", headers={"If-Match": '"1"'})
            self.assertTrue(response.ok, response.text())
        page.goto(self.url)
        page.locator('#head [data-action=trash]').tap()
        search = self.sheet.locator('input[type=search]')
        search.fill("abcXYZ")
        expect(self.sheet.locator(".bin-entry:visible")).to_have_count(0)
        search.fill("Archiv 3")
        expect(self.sheet.locator(".bin-entry:visible")).to_have_count(1)
        self.sheet.locator(".bin-entry:visible [data-restore]").tap()
        expect(self.sheet.locator(".bin-notice")).to_contain_text("Archiv 3")
