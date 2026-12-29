"""Optional Playwright test. Run from the repository root with
python -m unittest discover -s tests -p item_photos.py -v
after installing Playwright and its Chromium browser.
"""

import io
import os
import socket
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from sortlist.server import create_app


def picture(size, color):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "PNG")
    return {"name": "Kabel.png", "mimeType": "image/png", "buffer": buffer.getvalue()}


def check_viewer(page, *, landscape):
    viewer = page.locator("#viewer")
    expect(viewer).to_be_visible()
    page.wait_for_function(
        """landscape => {
            const image = document.querySelector('#viewer img');
            return image?.naturalWidth > 200 && image.naturalHeight > 200
                && Math.max(image.naturalWidth, image.naturalHeight) <= 1024
                && (landscape ? image.naturalWidth > image.naturalHeight
                              : image.naturalHeight > image.naturalWidth);
        }""",
        arg=landscape,
    )
    viewer.get_by_role("button", name="Foto schließen").click()
    expect(viewer).not_to_be_visible()


class ItemPhotos(unittest.TestCase):
    def test_mobile_to_desktop(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "inventory.sqlite"
        sock = self.enterContext(socket.create_server(("127.0.0.1", 0)))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
        config = uvicorn.Config(create_app(path, ingress=False), proxy_headers=False, log_level="error")
        server = uvicorn.Server(config)
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, timeout=5)
        self.addCleanup(setattr, server, "should_exit", True)

        pw = self.enterContext(sync_playwright())
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        self.addCleanup(browser.close)
        phone = browser.new_page(viewport={"width": 440, "height": 956}, is_mobile=True, has_touch=True)
        desktop = browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        for page in (phone, desktop):
            page.set_default_timeout(6000)
            page.on("pageerror", lambda exc: errors.append(str(exc)))

        phone.goto(url)
        phone.locator('[data-action="box"][data-id="K01"]').tap()
        phone.locator('[data-action="newitem"]:visible').tap()
        form = phone.locator("#itemform")
        form.locator('[name="name"]').fill("USB-C-Kabel")
        form.locator('[name="qty"]').fill("5")
        gallery = form.locator('input[type="file"][accept="image/*"]:not([capture])')
        gallery.set_input_files({"name": "kaputt.jpg", "mimeType": "image/jpeg", "buffer": b"invalid"})
        error = form.locator(".photoform [role=alert]")
        expect(error).to_be_visible()
        expect(error).not_to_be_empty()
        expect(form.locator(".photoform img[src]")).to_have_count(0)
        with phone.expect_file_chooser() as picker:
            form.get_by_text("Galerie", exact=True).tap()
        picker.value.set_files(picture((1800, 1200), "blue"))
        expect(error).to_be_empty()
        zoom = form.get_by_role("button", name="Foto vergrößern")
        zoom.tap()
        check_viewer(phone, landscape=True)
        expect(form.locator('[name="name"]')).to_have_value("USB-C-Kabel")
        form.locator("button[type=submit]").tap()
        row = phone.locator("#sheet .row")
        row.locator('[data-action="dec"]').tap()
        expect(row.locator(".step button").nth(1)).to_have_text("4")
        preview = row.locator('[data-action="preview"]')
        expect(preview.locator("img")).to_be_visible()
        width = preview.locator("img").evaluate("async img => { await img.decode(); return img.naturalWidth; }")
        self.assertEqual(width, 160)
        preview.tap()
        check_viewer(phone, landscape=True)
        expect(row).to_be_visible()

        desktop.goto(url)
        desktop.locator('#head [data-id="items"]').click()
        listed = desktop.locator("#results .row")
        expect(listed).to_contain_text("USB-C-Kabel")
        listed.locator('[data-action="preview"]').click()
        check_viewer(desktop, landscape=True)

        row.locator(".rowbody").tap()
        with phone.expect_file_chooser() as picker:
            form.get_by_text("Kamera", exact=True).tap()
        self.assertEqual(picker.value.element.get_attribute("capture"), "environment")
        picker.value.set_files(picture((500, 900), "orange"))
        expect(form.locator("button[type=submit]")).to_be_enabled()
        zoom.tap()
        check_viewer(phone, landscape=False)
        form.locator("button[type=submit]").tap()
        expect(row).to_be_visible()
        desktop.reload()
        desktop.locator('#head [data-id="items"]').click()
        listed.locator('[data-action="preview"]').click()
        check_viewer(desktop, landscape=False)
        listed.locator(".rowbody").click()
        edit = desktop.locator("#itemform")
        edit.locator('button[aria-label="Foto entfernen"]').click()
        edit.locator("button[type=submit]").click()
        expect(edit).not_to_be_visible()
        phone.reload()
        phone.locator('[data-action="box"][data-id="K01"]').tap()
        expect(row).to_contain_text("USB-C-Kabel")
        expect(row.locator(".step button").nth(1)).to_have_text("4")
        expect(row.locator('[data-action="preview"]')).to_have_count(0)
        self.assertEqual(errors, [])
