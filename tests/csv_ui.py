"""Optional mobile Playwright checks for CSV v1 restoration and export."""

from playwright.sync_api import expect

from label_printing import LabelBrowser
from test_csv_backup import V1


class CSVUI(LabelBrowser):
    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 320, "height": 700}, is_mobile=True, has_touch=True)
        self.addCleanup(self.page.close)
        errors = []
        self.page.on("pageerror", lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])
        self.page.set_default_timeout(5000)
        self.page.goto(self.url)
        self.sheet = self.page.locator("#sheet")
        self.confirm = self.sheet.locator("#csv-confirm")
        self.settings()

    def settings(self):
        self.page.locator('#head [data-action="about"]').tap()
        self.sheet.locator('[data-action="csv"]').tap()

    def inventory(self):
        return self.page.request.get(self.url + "api/inventory").json()

    def choose(self, data, name="Sortlist.csv"):
        with self.page.expect_file_chooser() as picker:
            self.sheet.locator("#csv-choose").tap()
        picker.value.set_files({"name": name, "mimeType": "text/csv", "buffer": data})

    def test_import_confirm_export_and_skip_duplicates(self):
        before = self.inventory()
        self.choose(V1, "Ä" * 70 + "<img>.csv")
        expect(self.sheet).to_contain_text("2 Lagerorte · 3 Kisten · 4 Gegenstände")
        expect(self.sheet).to_contain_text("zehn leeren Startkisten")
        expect(self.sheet.locator("img")).to_have_count(0)
        self.assertTrue(self.sheet.evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.sheet.locator("#csv-cancel").tap()
        self.assertEqual(self.inventory(), before)
        self.choose(V1)
        self.confirm.evaluate("button => { button.click(); button.click() }")
        expect(self.sheet).not_to_be_visible()
        self.assertEqual(self.inventory()["version"], before["version"] + 1)
        expect(self.page.locator('[data-action="box"]').filter(has_text="Computer")).to_be_visible()
        self.settings()
        with self.page.expect_download() as downloaded:
            self.sheet.locator("#csv-save").tap()
        self.assertRegex(downloaded.value.suggested_filename, r"^Sortlist-\d{4}-\d{2}-\d{2}\.csv$")
        self.assertEqual(downloaded.value.path().read_bytes(), V1)
        self.choose(V1)
        expect(self.sheet).to_contain_text("4 identische Gegenstände bleiben unverändert")
        expect(self.confirm).to_have_count(0)

        # A concurrent edit invalidates the preview. Require a new file check.
        self.sheet.locator("#csv-cancel").tap()
        self.choose(V1.replace(b"Kabel", b"Stecker"))
        expect(self.confirm).to_be_enabled()
        self.assertTrue(self.page.request.post(self.url + "api/places", data={"name": "Büro"}).ok)
        after = self.inventory()
        self.confirm.tap()
        expect(self.sheet.locator("#error")).to_be_visible()
        expect(self.confirm).to_have_count(0)
        self.assertEqual(self.inventory(), after)

    def test_invalid_and_cancelled_files(self):
        before = self.inventory()
        with self.page.expect_file_chooser() as picker:
            self.sheet.locator("#csv-choose").tap()
        picker.value.set_files([])
        expect(self.sheet.locator("#csv-save")).to_be_visible()
        self.choose(b"keine CSV")
        expect(self.sheet.locator("#error")).to_contain_text("CSV v1")
        expect(self.confirm).to_have_count(0)
        self.assertEqual(self.inventory(), before)
