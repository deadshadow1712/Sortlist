"""Optional Chromium tests. From the repository root, run
python -m unittest discover -s tests -p label_printing.py -v
with Playwright and its Chromium browser installed.
"""

import os
import re
import socket
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn
from playwright.sync_api import expect, sync_playwright

from sortlist.server import create_app


def qr_positions(sheet):
    """Convert each QR transform's translation from PDF points to millimetres."""
    coords = re.findall(rb"([\d.]+) ([\d.]+) cm$", sheet, re.M)
    return [(float(x) * 25.4 / 72, float(y) * 25.4 / 72) for x, y in coords]


class LabelBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(cls.enterClassContext(TemporaryDirectory())) / "inventory.sqlite"
        sock = cls.enterClassContext(socket.create_server(("127.0.0.1", 0)))
        cls.url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
        config = uvicorn.Config(create_app(path, ingress=False), proxy_headers=False, log_level="error")
        server = uvicorn.Server(config)
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, timeout=5)
        cls.addClassCleanup(setattr, server, "should_exit", True)
        pw = cls.enterClassContext(sync_playwright())
        cls.browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        cls.addClassCleanup(cls.browser.close)

    def open_labels(self, mobile=False):
        width, height = (375, 812) if mobile else (1280, 900)
        page = self.browser.new_page(
            viewport={"width": width, "height": height}, is_mobile=mobile, has_touch=mobile
        )
        self.addCleanup(page.close)
        errors = []
        self.addCleanup(self.assertEqual, errors, [])
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(6000)
        page.goto(self.url)
        link = page.locator('[data-action="page"][data-id="print"]:visible')
        if mobile:
            link.tap()
        else:
            link.click()
        self.format = page.locator("#label-format")
        self.skip = page.locator("#label-skip")
        self.preview_button = page.locator('#main [data-action="print-preview"]')
        self.preview = page.locator("#print-preview")
        self.sheets = self.preview.locator("svg.print-page")
        self.back = self.preview.get_by_role("button", name="Zurück", exact=True)
        expect(self.preview_button).to_have_accessible_name("Druckvorschau")
        expect(self.format).to_have_value("3490")
        expect(self.skip).to_have_value("0")
        return page

    def download_pages(self, page):
        self.preview_button.click()
        return self.save_preview(page)

    def save_preview(self, page):
        with page.expect_download() as download:
            self.preview.get_by_role("button", name="PDF speichern", exact=True).click()
        data = download.value.path().read_bytes()
        self.assertTrue(data.startswith(b"%PDF-"))
        # The generator writes one ASCII content stream per sheet.
        pages = re.findall(rb"^stream\n(.*?)^endstream", data, re.M | re.S)
        expect(self.preview).to_be_visible()
        expect(self.sheets).to_have_count(len(pages))
        self.back.click()
        expect(self.preview).to_be_hidden()
        return pages


class LabelPrinting(LabelBrowser):
    def test_phone_map_usage_and_restart(self):
        page = self.open_labels(mobile=True)
        page.set_viewport_size({"width": 320, "height": 720})
        usage = page.locator(".label-breakdown")
        grid = page.locator("#label-grid")
        reset = page.locator("#label-reset")
        summary = page.locator(".label-map summary")
        expect(reset).to_be_hidden()
        expect(usage).to_have_text("10 zum Druck · 14 frei")
        grid.locator('[data-slot="20"]').tap()
        expect(usage).to_have_text("20 ausgelassen · 4 zum Druck · 0 frei")
        expect(page.locator("#label-start")).to_have_text("Feld 21 · 2 Seiten")
        summary.tap()
        expect(grid).to_be_hidden()
        page.locator('[data-action="selectall"]').tap()
        expect(usage).to_have_text("20 ausgelassen · 0 zum Druck · 4 frei")
        reset.tap()
        expect(self.skip).to_have_value("0")
        expect(usage).to_have_text("0 zum Druck · 24 frei")
        expect(self.preview_button).to_be_disabled()
        page.locator('[data-label="K03"]').check()
        summary.tap()
        expect(grid.locator('[data-slot="0"]')).to_have_text("K03")
        expect(self.preview_button).to_be_enabled()
        self.skip.fill("24")
        expect(usage).to_be_hidden()
        expect(self.preview_button).to_be_disabled()
        reset.tap()
        expect(self.preview_button).to_be_enabled()
        expect(usage).to_have_text("1 zum Druck · 23 frei")
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def test_keyboard_moves_start_position(self):
        page = self.open_labels()
        self.format.select_option("3420")
        grid = page.locator("#label-grid")
        active = grid.locator('[tabindex="0"]')
        expect(active).to_have_count(1)
        active.focus()
        for key, index in [("ArrowDown", 3), ("ArrowRight", 4), ("End", 50),
                           ("ArrowDown", 50), ("ArrowUp", 47), ("Home", 0)]:
            page.keyboard.press(key)
            expect(self.skip).to_have_value(str(index))
            expect(active).to_have_attribute("data-slot", str(index))
            expect(active).to_be_focused()
            expect(active).to_have_attribute("aria-pressed", "true")
            expect(active).to_be_in_viewport()

    def test_preview_print_and_cancel_on_phone(self):
        page = self.open_labels(mobile=True)
        downloads = []
        page.on("download", lambda file: downloads.append(file.suggested_filename))
        page.evaluate("() => { window.printCalls = 0; window.print = () => window.printCalls++ }")
        self.format.select_option("A6")
        page.locator('#label-grid [data-slot="2"]').tap()
        page.locator('.sticker[for="selectK02"]').tap()
        self.preview_button.tap()
        expect(self.preview).to_be_visible()
        self.assertTrue(self.preview.evaluate("el => el.scrollWidth <= el.clientWidth"))
        expect(self.sheets).to_have_count(3)
        for i, codes in enumerate([["K01", "K03"], ["K04", "K05", "K06", "K07"], ["K08", "K09", "K10"]]):
            sheet = self.sheets.nth(i)
            self.assertEqual(sheet.evaluate("el => [el.viewBox.baseVal.width, el.viewBox.baseVal.height]"), [105, 148])
            expect(sheet.locator("text")).to_have_text(codes)
        self.assertEqual(page.evaluate("window.printCalls"), 0)
        self.preview.get_by_role("button", name="Drucken", exact=True).tap()
        self.assertEqual(page.evaluate("window.printCalls"), 1)
        expect(self.preview).to_be_visible()
        self.back.tap()
        expect(self.preview).to_be_hidden()
        self.preview_button.tap()
        expect(self.sheets).to_have_count(3)
        page.keyboard.press("Escape")
        expect(self.preview).to_be_hidden()
        expect(self.format).to_have_value("A6")
        expect(self.skip).to_have_value("2")
        expect(page.locator("[data-label]:checked")).to_have_count(9)
        expect(page.locator('[data-label="K02"]')).not_to_be_checked()
        self.assertEqual(page.evaluate("window.printCalls"), 1)
        self.assertEqual(downloads, [])

    def test_partial_sheet_and_single_box(self):
        page = self.open_labels()
        page.locator('#label-grid button[data-slot="5"]').click()
        expect(self.skip).to_have_value("5")
        self.format.select_option("3483")
        expect(self.skip).to_have_value("0")
        self.skip.fill("4")
        expect(self.preview_button).to_be_disabled()
        self.skip.fill("3")
        expect(page.locator('#label-grid button[data-slot="3"]')).to_have_text("K01")
        expect(page.locator("#label-start")).to_contain_text("4 Seiten")
        sheets = self.download_pages(page)
        ids = [re.findall(rb"\((K\d+)\) Tj", sheet) for sheet in sheets]
        self.assertEqual(list(map(len, ids)), [1, 4, 4, 1])
        self.assertEqual(
            [code for row in ids for code in row], [f"K{i:02}".encode() for i in range(1, 11)]
        )

        page.locator('[data-action="selectall"]').click()
        expect(self.preview_button).to_be_disabled()
        page.locator('[data-label="K01"]').check()
        expect(self.preview_button).to_be_enabled()
        page.get_by_role("button", name="Kisten", exact=True).click()
        page.locator('[data-action="qr"][data-id="K07"]').click()
        page.locator('#sheet [data-action="singlepdf"]').click()
        expect(page.locator("[data-label]:checked")).to_have_count(1)
        expect(page.locator('[data-label="K07"]')).to_be_checked()
        expect(self.format).to_have_value("3483")
        page.locator('#label-grid button[data-slot="3"]').click()
        (single,) = self.download_pages(page)
        self.assertEqual(re.findall(rb"\((K\d+)\) Tj", single), [b"K07"])
        # Numeric skip and a click on field 4 must target the same bottom-right cell.
        self.assertEqual(qr_positions(single), qr_positions(sheets[0]))
        [(x, y)] = qr_positions(single)
        self.assertGreater(x, 105)
        self.assertLess(y, 148.5)

    def test_sheet_numbers_across_brands(self):
        self.open_labels()
        sheets = self.format.locator("optgroup[label=Etikettenbögen] option")
        ids = sheets.evaluate_all("opts => opts.map(o => o.value)")
        self.assertLess(ids.index("3489"), ids.index("3490"))
        self.assertLess(ids.index("4453"), ids.index("4780"))
        self.assertEqual(ids, sorted(ids, key=lambda code: int(re.search(r"\d+", code)[0])))

    def test_favorite_formats_on_phone(self):
        page = self.open_labels(mobile=True)
        star = page.locator("#label-favorite")
        favorites = self.format.locator("optgroup[label=Favoriten]")
        expect(favorites).to_have_count(0)
        self.skip.fill("5")
        star.tap()
        expect(star).to_have_attribute("aria-pressed", "true")
        expect(self.format).to_have_value("3490")
        expect(self.skip).to_have_value("5")
        self.format.select_option("A5")
        expect(star).to_have_attribute("aria-pressed", "false")
        star.tap()
        page.reload()
        page.locator('[data-action="page"][data-id="print"]:visible').tap()
        expect(self.format).to_have_value("A5")
        expect(star).to_have_attribute("aria-pressed", "true")
        expect(self.format.locator("optgroup").first).to_have_attribute("label", "Favoriten")
        ids = favorites.locator("option").evaluate_all("opts => opts.map(o => o.value)")
        self.assertCountEqual(ids, ["3490", "A5"])
        star.tap()
        expect(star).to_have_attribute("aria-pressed", "false")
        expect(favorites.locator("option")).to_have_count(1)
        self.format.select_option("3490")
        star.tap()
        expect(favorites).to_have_count(0)
        expect(self.format).to_have_value("3490")

    def test_cut_paper_on_phone(self):
        page = self.open_labels(mobile=True)
        paper = self.format.locator("optgroup[label=Normalpapier] option")
        self.assertEqual(paper.evaluate_all("opts => opts.map(o => o.value)"), ["A4", "A5", "A6"])
        for size, slots in [("A4", 27), ("A5", 12), ("A6", 4)]:
            self.format.select_option(size)
            expect(page.locator("#label-grid button")).to_have_count(slots)
            expect(page.locator("#label-measures")).to_contain_text("60 × 30 mm")
            page.locator('#label-grid [data-slot="1"]').tap()
            expect(page.locator("#label-reuse")).to_be_hidden()
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        sheets = self.download_pages(page)
        self.assertEqual([sheet.count(b" re S") for sheet in sheets], [3, 4, 3])
        page.locator("#label-adjust").tap()
        form = page.locator("#label-custom")
        expect(form.locator('[name="size"]')).to_have_value("A6")
        expect(form.locator('option[value="A3"]')).to_have_count(0)
        lines = form.locator('[name="cutLines"]')
        expect(lines).to_be_checked()
        lines.uncheck()
        form.locator("button[type=submit]").tap()
        self.assertNotIn(b" re S", b"".join(self.download_pages(page)))
        self.format.select_option("3490")
        self.skip.fill("1")
        expect(page.locator("#label-reuse")).to_be_visible()
        self.assertNotIn(b" re S", b"".join(self.download_pages(page)))

    def test_custom_format_on_phone(self):
        page = self.open_labels(mobile=True)
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        self.format.select_option("custom")
        form = page.locator("#sheet #label-custom")
        expect(form).to_be_visible()
        self.assertTrue(page.locator("#sheet").evaluate("el => el.scrollWidth <= el.clientWidth"))
        form.locator('[name="size"]').select_option("A5")
        expect(form.locator('[name="paperWidth"]')).to_have_value("148")
        expect(form.locator('[name="paperHeight"]')).to_have_value("210")
        values = {"columns": 2, "rows": 3, "left": 5, "top": 4,
                  "gapX": 8, "gapY": 4, "height": 60, "width": 80}
        for field, value in values.items():
            form.locator(f'[name="{field}"]').fill(str(value))
        submit = form.locator("button[type=submit]")
        submit.tap()
        expect(form).to_be_visible()
        expect(form.locator("[role=alert]")).not_to_be_empty()
        form.locator('[name="width"]').fill("60,5")
        submit.tap()
        expect(form).not_to_be_visible()
        expect(page.locator("#label-grid button[data-slot]")).to_have_count(6)
        page.locator('#label-grid button[data-slot="5"]').tap()
        expect(self.skip).to_have_value("5")
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        sheets = self.download_pages(page)
        self.assertEqual([len(re.findall(rb"\(K\d+\) Tj", s)) for s in sheets], [1, 6, 3])
        first, second, *_ = qr_positions(sheets[1])
        self.assertAlmostEqual(second[0] - first[0], 60.5 + 8, places=3)
        # Paper is a preference. A fresh print job starts on a new sheet.
        page.reload()
        page.locator('[data-action="page"][data-id="print"]:visible').tap()
        expect(self.format).to_have_value("custom")
        expect(page.locator("#label-grid button[data-slot]")).to_have_count(6)
        expect(self.skip).to_have_value("0")
        page.locator("#label-favorite").tap()
        self.format.select_option("3490")
        expect(self.format.locator("optgroup[label=Favoriten] option[value=custom]")).to_have_count(1)
        self.format.select_option("custom")
        expect(self.format).to_have_value("custom")
        expect(page.locator("#label-grid button[data-slot]")).to_have_count(6)


# Moving a box changes the initial inventory used by the other print tests.
class LocationLabels(LabelBrowser):
    def test_move_keeps_old_qr_and_prints_new_code(self):
        page = self.open_labels()
        boxes = page.get_by_role("button", name="Kisten", exact=True)
        boxes.click()
        page.locator('[data-action="qr"][data-id="K01"]').click()
        old_qr = page.locator("#sheet .qrbig svg").screenshot()
        close = page.locator('#sheet [data-action="close"]')
        close.click()

        page.locator('[data-action="page"][data-id="places"]:visible').click()
        page.locator('[data-action="newplace"]').click()
        page.locator('#placeform input[name="name"]').fill("Dominik Keller")
        page.locator('#placeform button[type="submit"]').click()
        expect(page.locator("#placeform")).not_to_be_visible()
        boxes.click()
        page.locator('[data-action="box"][data-id="K01"]').click()
        page.locator('#sheet [data-action="editbox"]').click()
        page.locator('#boxform input[name="name"]').fill("Diverse Kabel")
        page.locator('#boxform select[name="loc"]').select_option(label="Dominik Keller")
        expect(page.locator("#boxform .number-preview")).to_contain_text("K01 → DK01")
        page.locator('#boxform button[type="submit"]').click()
        title = page.locator("#sheet h2")
        expect(title).to_have_text("Kiste DK01")
        close.click()

        scan = page.locator('[data-action="scan"]:visible')
        scan.click()
        page.locator("#manual input").fill("DK01")
        page.locator("#manual button").click()
        expect(title).to_have_text("Kiste DK01")
        close.click()
        scan.click()
        page.locator("#loadqr").set_input_files(
            {"name": "K01.png", "mimeType": "image/png", "buffer": old_qr}
        )
        expect(title).to_have_text("Kiste DK01")
        page.locator('#sheet [data-action="qr"]').click()
        page.locator('#sheet [data-action="singlepdf"]').click()
        expect(page.locator('[data-label="K01"]')).to_be_checked()
        expect(page.locator('#label-grid [data-slot="0"]')).to_have_text("DK01")
        expect(page.locator('.sticker:has([data-label="K01"])')).to_contain_text("Diverse Kabel")
        expect(page.locator('.sticker:has([data-label="K02"]) .write-line')).to_have_count(1)
        write_line = re.compile(rb"^.* m .* l S$", re.M)
        self.preview_button.click()
        expect(self.sheets.locator("text")).to_have_text(["DK01", "Diverse Kabel"])
        expect(self.sheets.locator("line")).to_have_count(0)
        (sheet,) = self.save_preview(page)
        self.assertIn(b"(DK01) Tj", sheet)
        self.assertIn(b"(Diverse Kabel) Tj", sheet)
        self.assertNotIn(b"(K01) Tj", sheet)
        self.assertNotRegex(sheet, write_line)

        page.locator('[data-label="K02"]').check()
        self.preview_button.click()
        expect(self.sheets.locator("text")).to_have_text(["DK01", "Diverse Kabel", "K02"])
        expect(self.sheets.locator("line")).to_have_count(1)
        (mixed,) = self.save_preview(page)
        self.assertIn(b"(DK01) Tj", mixed)
        self.assertIn(b"(K02) Tj", mixed)
        self.assertEqual(mixed.count(b"(Diverse Kabel) Tj"), 1)
        self.assertEqual(len(write_line.findall(mixed)), 1)
        self.assertNotIn(b"Freie Kiste", mixed)
        self.assertNotIn(b"SORTLIST", mixed)

        # K01 is free again, but the original QR must still open the moved box.
        response = page.request.post(self.url + "api/boxes", data={"loc": 1, "name": "Video"})
        self.assertTrue(response.ok)
        page.reload()
        for entry, expected in [("K01", "Kiste K01"), ("sortlist:v1:K01", "Kiste DK01")]:
            scan.click()
            page.locator("#manual input").fill(entry)
            page.locator("#manual button").click()
            expect(title).to_have_text(expected)
            close.click()


class OptionalBoxName(LabelBrowser):
    def test_create_without_name_then_label_and_clear(self):
        page = self.open_labels()
        place = {"name": "Dominik Keller", "color": "teal"}
        self.assertTrue(page.request.post(self.url + "api/places", data=place).ok)
        self.assertTrue(page.request.post(self.url + "api/boxes", data={"loc": 2, "name": "Audio"}).ok)
        page.reload()
        page.locator('[data-action="newbox"]').click()
        page.locator('#boxform select[name="loc"]').select_option(label="Dominik Keller")
        expect(page.locator("#boxform .number-preview")).to_contain_text("DK02")

        def save_and_preview(name=""):
            page.locator('#boxform button[type="submit"]').click()
            expect(page.locator("#sheet h2")).to_have_text("Kiste DK02")
            page.reload()
            page.locator('[data-action="qr"][data-id="K12"]').click()
            page.locator('#sheet [data-action="singlepdf"]').click()
            self.preview_button.click()
            expect(self.sheets.locator("text")).to_have_text(["DK02", name] if name else ["DK02"])
            expect(self.sheets.locator('rect[fill="#088781"]')).to_have_count(1)
            expect(self.sheets.locator("line")).to_have_count(0 if name else 1)
            path = self.sheets.locator("path").get_attribute("d")
            self.assertTrue(path)
            self.back.click()
            page.get_by_role("button", name="Kisten", exact=True).click()
            return path

        qr = save_and_preview()
        for name in ("Diverse Kabel", "   "):
            page.locator('[data-action="box"][data-id="K12"]').click()
            page.locator('#sheet [data-action="editbox"]').click()
            page.locator('#boxform input[name="name"]').fill(name)
            self.assertEqual(save_and_preview(name.strip()), qr)


class BoxNumbers(LabelBrowser):
    def test_phone_picks_a_number_then_fills_gaps_in_print_order(self):
        page = self.open_labels(mobile=True)
        place = page.request.post(self.url + "api/places", data={"name": "Dominik Keller"}).json()["id"]
        self.assertTrue(page.request.post(self.url + "api/boxes", data={"loc": place, "name": "Audio"}).ok)
        page.reload()
        create = page.get_by_role("button", name="Neue Kiste")
        form = page.locator("#boxform")
        number = form.get_by_label("Kistennummer")
        save = form.locator("button[type=submit]")
        create.tap()
        expect(form.locator("#box-prefix")).to_have_text("K")
        expect(number).to_have_value("11")
        form.locator("select").select_option(label="Dominik Keller")
        expect(form.locator("#box-prefix")).to_have_text("DK")
        expect(number).to_have_value("02")
        for invalid in ("", "0", "1"):
            number.fill(invalid)
            expect(save).to_be_disabled()
        expect(form.locator(".number-preview")).to_contain_text("DK01")
        number.fill("3")
        self.assertTrue(form.evaluate("el => el.scrollWidth <= el.clientWidth"))
        save.tap()
        expect(page.locator("#sheet h2")).to_have_text("Kiste DK03")
        page.locator('#sheet [data-action="close"]').tap()

        create.tap()
        form.locator("select").select_option(label="Dominik Keller")
        expect(number).to_have_value("02")
        form.get_by_role("button", name="Mehrere").tap()
        expect(form.locator(".box-range")).to_have_text("DK02, DK04")
        form.locator(".box-names summary").tap()
        form.get_by_label("DK02").fill("USB")
        form.get_by_label("DK04").fill("Video")
        save.tap()
        expect(page.locator(".batch-created strong")).to_have_text("DK02, DK04")
        page.get_by_role("button", name="Etiketten vorbereiten").tap()
        self.preview_button.tap()
        expect(self.sheets.locator("text")).to_have_text(["DK02", "USB", "DK04", "Video"])


class BatchBoxes(LabelBrowser):
    def test_phone_creates_ten_boxes_and_selects_only_the_new_labels(self):
        page = self.open_labels(mobile=True)
        place = page.request.post(self.url + "api/places", data={"name": "Dominik Keller"}).json()["id"]
        self.assertTrue(page.request.post(self.url + "api/boxes", data={"loc": place, "name": "Audio"}).ok)
        page.reload()
        page.get_by_role("button", name="Neue Kiste").tap()
        form = page.locator("#boxform")
        form.get_by_role("button", name="Mehrere").tap()
        form.locator("select").select_option(label="Dominik Keller")
        amount = form.get_by_role("spinbutton", name="Anzahl Kisten")
        amount.fill("10")
        expect(form.locator(".box-range")).to_have_text("DK02 – DK11")
        form.locator(".box-names summary").tap()
        form.get_by_label("DK02").fill("USB")
        form.get_by_label("DK02").press("Enter")
        expect(form.get_by_label("DK03")).to_be_focused()
        form.get_by_label("DK11").fill("Werkzeug")
        form.get_by_role("button", name="Eine Kiste weniger").tap()
        expect(form.get_by_label("DK11")).to_be_hidden()
        form.get_by_role("button", name="Eine Kiste mehr").tap()
        expect(form.get_by_label("DK11")).to_have_value("Werkzeug")
        self.assertTrue(form.evaluate("el => el.scrollWidth <= el.clientWidth"))
        form.locator(".box-names summary").tap()
        with page.expect_response("**/api/boxes/batch") as response:
            form.get_by_role("button", name="10 Kisten anlegen").tap()
        ids = response.value.json()["ids"]
        expect(page.locator("#sheet h2")).to_have_text("10 Kisten angelegt")
        page.get_by_role("button", name="Etiketten vorbereiten").tap()
        checked = page.locator("[data-label]:checked")
        self.assertEqual(checked.evaluate_all("inputs => inputs.map(i => i.dataset.label)"), ids)
        self.preview_button.tap()
        codes = [f"DK{i:02}" for i in range(2, 12)]
        expect(self.sheets.locator("text")).to_have_text([codes[0], "USB", *codes[1:], "Werkzeug"])
        expect(self.sheets.locator("line")).to_have_count(8)
        paths = self.sheets.locator("path").evaluate_all("paths => paths.map(p => p.getAttribute('d'))")
        self.assertEqual(len(set(paths)), 10)

    def test_switch_modes_validate_count_and_reject_stale_numbers(self):
        page = self.open_labels()
        page.get_by_role("button", name="Kisten", exact=True).click()
        page.get_by_role("button", name="Neue Kiste").click()
        form = page.locator("#boxform")
        form.locator("[name=name]").fill("Entwurf")
        form.get_by_role("button", name="Mehrere").click()
        amount = form.locator("#box-count")
        save = form.locator("button[type=submit]")
        for invalid in ("1", "101", "2.5", ""):
            amount.fill(invalid)
            expect(save).to_be_disabled()
        form.get_by_role("button", name="Einzeln").click()
        expect(form.locator("[name=name]")).to_have_value("Entwurf")
        expect(save).to_be_enabled()
        form.get_by_role("button", name="Mehrere").click()
        amount.fill("2")
        expect(form.locator(".box-range")).to_have_text("K11 – K12")
        # A second device takes only the second number. The first is still free.
        other = page.request.post(self.url + "api/boxes", data={"loc": 1, "code": "K12", "name": "Audio"}).json()
        save.click()
        expect(page.locator("#error")).to_contain_text("Kistennummer")
        self.assertEqual(page.request.get(self.url + "api/inventory").json(), other["inventory"])
        page.locator("#reload-entry").click()
        expect(page.get_by_role("button", name="K12 Audio öffnen")).to_be_visible()
