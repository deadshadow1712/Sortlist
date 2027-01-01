"""Optional phone test for an on-device snapshot with an item photo."""

import sqlite3
from contextlib import closing

from playwright.sync_api import expect

from label_printing import LabelBrowser
from test_api import ITEM, item_in, jpeg, match


class BackupUI(LabelBrowser):
    def test_download_cancel_concurrent_change_and_restore(self):
        page = self.browser.new_page(viewport={"width": 320, "height": 700}, is_mobile=True, has_touch=True)
        self.addCleanup(page.close)
        page.set_default_timeout(7000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])
        api = self.url + "api/"
        sheet = page.locator("#sheet")

        def open_backups():
            page.goto(self.url)
            page.locator('#head [data-action="about"]').tap()
            sheet.locator('[data-action="backups"]').tap()

        saved = page.request.post(api + "items", data={**ITEM, "img": jpeg((320, 240))}).json()
        key = saved["id"]
        item = item_in(saved["inventory"], "K01", key)
        photo = page.request.get(self.url + item["img"]).body()
        self.assertTrue(photo.startswith(b"\xff\xd8"))
        open_backups()
        with page.expect_response(lambda r: r.request.method == "POST" and r.url == api + "backups") as created:
            sheet.locator("#backup-create").tap()
        ident = created.value.json()["entries"][0]["id"]
        row = sheet.locator(".backup-row").filter(has=page.locator(f'[data-restore="{ident}"]'))
        with page.expect_download() as downloaded:
            row.locator("a[download]").tap()
        with closing(sqlite3.connect(downloaded.value.path())) as db:
            record = db.execute("SELECT i.name,i.quantity,p.photo FROM items i "
                                "JOIN item_photos p ON p.item_id=i.id WHERE i.id=?", (key,)).fetchone()
            self.assertEqual(record, (item["name"], item["n"], photo))
        self.assertTrue(sheet.evaluate("el => el.scrollWidth <= el.clientWidth"))

        changed = page.request.put(api + f"items/{key}", headers=match(item),
                                   data={**ITEM, "n": 0, "img": -1}).json()["inventory"]
        open_backups()
        restore = row.locator("[data-restore]")
        restore.tap()
        sheet.locator("#restore-cancel").tap()
        self.assertEqual(page.request.get(api + "inventory").json(), changed)

        restore.tap()
        # A change made after opening the confirmation must not be overwritten.
        concurrent = page.request.post(api + f"items/{key}/adjust", data={"delta": 1}).json()["inventory"]
        confirm = sheet.locator("#restore-confirm")
        endpoint = api + f"backups/{ident}/restore"
        with page.expect_response(endpoint) as rejected:
            confirm.tap()
        self.assertEqual(rejected.value.status, 412)
        expect(sheet.locator("#error")).to_be_visible()
        expect(confirm).not_to_be_visible()
        self.assertEqual(page.request.get(api + "inventory").json(), concurrent)
        open_backups()
        restore.tap()
        with page.expect_response(endpoint) as restored:
            confirm.tap()
        self.assertTrue(restored.value.ok)
        expect(sheet).not_to_be_visible()
        page.reload()
        page.locator('[data-action="box"][data-id="K01"]').tap()
        expect(sheet.locator(".step [data-action=item]")).to_have_text(str(item["n"]))
        expect(sheet.locator(".thumbnail img")).to_have_js_property("naturalWidth", 160)
        current = item_in(page.request.get(api + "inventory").json(), "K01", key)
        self.assertEqual(page.request.get(self.url + current["img"]).body(), photo)
