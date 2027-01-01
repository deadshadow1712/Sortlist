"""Optional Playwright checks for inventory statistics and file downloads."""

from playwright.sync_api import expect

from label_printing import LabelBrowser


class StatisticsUI(LabelBrowser):
    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 320, "height": 700}, is_mobile=True, has_touch=True)
        self.addCleanup(self.page.close)
        errors = []
        self.page.on("pageerror", lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])
        self.page.set_default_timeout(6000)
        self.sheet = self.page.locator("#sheet")
        self.stats = self.sheet.locator(".stats")

    def show(self):
        self.page.goto(self.url)
        self.page.locator('#head [data-action="about"]').tap()
        self.sheet.locator('[data-action="statistics"]').tap()
        expect(self.stats).to_be_visible()

    def test_counts_groups_and_downloads(self):
        def post(path, **data):
            response = self.page.request.post(self.url + "api/" + path, data=data)
            self.assertTrue(response.ok, response.text())
            return response.json()["id"]

        place = post("places", name="Büro")
        box = post("boxes", loc=place, name="Kabel")
        post("categories", name="Leer")
        post("items", box=box, name="USB", n=None, category="Kabel")
        self.show()
        totals = self.stats.locator("dd")
        expect(totals.nth(1)).to_contain_text("–")
        post("items", box="K01", name="LAN", category="Kabel", n=4, missing=True)
        unsafe = "<img>" + "x" * 40
        post("items", box="K01", name="Netzteil", category=unsafe, n=0)
        post("items", box="K01", name="Adapter", n=2)
        self.show()
        expect(totals).to_have_text(["4 1 vermisst", "6 1 ohne Menge", "11 9 leer", "3 2 genutzt"])
        rows = self.stats.locator("li")
        expect(rows).to_have_count(2)
        expect(rows.first).to_contain_text("Keller")
        expect(rows.locator("b")).to_have_text(["3", "1"])
        expect(rows.locator(".stats-share")).to_have_text(["75 %", "25 %"])
        expect(self.stats.locator("[data-empty]")).to_be_hidden()
        self.stats.locator('[data-group="byCategory"]').tap()
        expect(rows).to_have_count(4)
        for name, count in (("Kabel", 2), (unsafe, 1), ("Ohne Kategorie", 1), ("Leer", 0)):
            expect(rows.filter(has_text=name).locator("progress")).to_have_attribute("value", str(count))
        expect(self.stats.locator("img")).to_have_count(0)
        self.assertTrue(self.sheet.evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.stats.get_by_role("button", name="Leere ausblenden").tap()
        expect(rows).to_have_count(3)
        expect(rows.filter(has_text="Leer")).to_have_count(0)
        self.stats.get_by_role("button", name="Alle anzeigen").tap()
        expect(rows).to_have_count(4)
        for ext, signature in (("pdf", b"%PDF-"), ("xlsx", b"PK")):
            with self.page.expect_download() as downloaded:
                self.stats.locator(f'[data-report="{ext}"]').tap()
            self.assertRegex(downloaded.value.suggested_filename, r"^Sortlist-Inventar-\d{4}-\d{2}-\d{2}\." + ext + "$")
            self.assertTrue(downloaded.value.path().read_bytes().startswith(signature))
        self.sheet.locator('[data-action="back"]').tap()
        expect(self.sheet.locator('[data-action="statistics"]')).to_be_visible()
        self.sheet.locator('[data-action="statistics"]').tap()
        rows.filter(has_text="Büro").get_by_role("button").tap()
        expect(self.sheet).not_to_be_visible()
        expect(self.page.locator('#results [data-action="box"]')).to_have_count(1)
        expect(self.page.locator('#results [data-action="box"]')).to_have_attribute("data-id", box)
        self.show()
        self.stats.locator('[data-group="byCategory"]').tap()
        rows.filter(has_text="Ohne Kategorie").get_by_role("button").tap()
        expect(self.sheet).not_to_be_visible()
        expect(self.page.locator("#results .rowbody")).to_have_count(1)
        expect(self.page.locator("#results .rowbody")).to_contain_text("Adapter")

    def test_error_and_access_denied(self):
        self.show()
        self.page.route("**/api/export.pdf", lambda r: r.fulfill(status=503, json={"detail": "Fehler"}))
        pdf = self.stats.locator('[data-report="pdf"]')
        pdf.tap()
        expect(self.stats.get_by_role("alert")).to_be_visible()
        expect(pdf).to_be_enabled()
        self.page.route("**/api/export.xlsx", lambda r: r.fulfill(status=403))
        self.stats.locator('[data-report="xlsx"]').tap()
        expect(self.sheet).not_to_be_visible()
        expect(self.page.locator("#connection")).to_contain_text("Kein Zugriff")
