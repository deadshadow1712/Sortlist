"""Speech UI with a simulated recognizer. These tests never access a microphone."""
from playwright.sync_api import expect

from item_photos import picture
from label_printing import LabelBrowser


class SpeechUI(LabelBrowser):
    def setUp(self):
        self.page = page = self.browser.new_page(viewport={"width": 320, "height": 700},
                                                  is_mobile=True, has_touch=True)
        self.addCleanup(page.close)
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])

    def open_form(self, recognition="undefined"):
        page = self.page
        page.add_init_script("window.webkitSpeechRecognition = undefined; window.SpeechRecognition = " + recognition)
        page.goto(self.url)
        page.locator('[data-action="box"][data-id="K01"]').tap()
        page.locator('#sheet [data-action="newitem"]').tap()
        self.form = page.locator("#itemform")
        self.open = self.form.locator('[data-action="speech"]')
        self.speech = page.locator("#speech-form")
        self.text = self.speech.locator("textarea")
        self.apply = self.speech.locator("button[type=submit]")

    def test_keyboard_dictation_selects_real_box_and_preserves_draft(self):
        api = self.url + "api/"
        loc = self.page.request.post(api + "places", data={"name": "Dominik Keller"}).json()["id"]
        target = self.page.request.post(api + "boxes", data={"loc": loc, "name": "Computerzubehör"}).json()["id"]
        self.open_form()
        before = self.page.request.get(api + "inventory").json()
        self.form.locator('[name="note"]').fill("2 m")
        self.open.tap()
        expect(self.speech.locator("#speech-mic")).to_have_count(0)
        self.text.fill("Füge drei HDMI-Kabel zu DK01 hinzu.")
        expect(self.speech.locator("output")).to_have_text("HDMI-Kabel")
        expect(self.speech.locator("select")).to_have_value(target)
        expect(self.speech.locator("input")).to_have_value("3")
        self.assertTrue(self.speech.evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.text.fill("Drei Stecker in Kiste DK99")
        expect(self.apply).to_be_disabled()
        expect(self.speech.locator("output")).to_contain_text("Kiste nicht erkannt")
        self.speech.locator("select").select_option(target)
        self.speech.locator("input").fill("5")
        self.apply.tap()
        expect(self.form.locator('[name="name"]')).to_have_value("Stecker")
        expect(self.form.locator('[name="target"]')).to_have_value(target)
        expect(self.form.locator('[name="qty"]')).to_have_value("5")
        expect(self.form.locator('[name="note"]')).to_have_value("2 m")
        self.assertEqual(self.page.request.get(api + "inventory").json(), before)
        self.form.locator('button[type="submit"]').tap()
        expect(self.page.locator("#sheet .inside .rowbody")).to_contain_text("Stecker")

    def test_back_keeps_pending_photo_and_series(self):
        self.open_form()
        self.form.locator("#series").tap()
        self.form.locator('[name="name"]').fill("Entwurf")
        self.form.locator('[name="target"]').select_option("K03")
        gallery = self.form.locator('input[type="file"][accept="image/*"]:not([capture])')
        gallery.set_input_files(picture((320, 240), "blue"))
        photo = self.form.locator(".photoform img")
        expect(photo).to_be_visible()
        src = photo.get_attribute("src")
        self.open.tap()
        self.text.fill("zwei Kabel")
        expect(self.speech.locator("select")).to_have_value("K03")
        self.page.locator('#sheet [data-action="back"]').tap()
        expect(self.form.locator('[name="name"]')).to_have_value("Entwurf")
        expect(self.form.locator("#series")).to_have_attribute("aria-pressed", "true")
        expect(photo).to_have_attribute("src", src)

    def test_mic_opt_in_denial_abort_and_late_results(self):
        self.open_form("""class {
            processLocally = false
            static async available() { return 'available' }
            start() { window.session = this; this.onstart() }
            abort() { this.aborted = true }
            emit(text) { this.onresult({results:[[{transcript:text}]]}) }
        }""")
        self.open.tap()
        expect(self.speech.locator("#speech-privacy")).to_be_visible()
        mic = self.speech.locator("#speech-mic")
        self.assertFalse(self.page.evaluate("!!window.session"))
        mic.tap()
        self.assertEqual(self.page.evaluate("[session.lang,session.processLocally]"), ["de-DE", True])
        self.page.evaluate("session.onerror({error:'not-allowed'})")
        expect(self.text).to_be_enabled()
        expect(self.speech.locator("[role=status]")).to_contain_text("verweigert")
        mic.tap()
        mic.tap()
        self.assertTrue(self.page.evaluate("session.aborted"))
        self.page.evaluate("session.emit('Falsche Antwort')")
        expect(self.text).to_be_empty()
        mic.tap()
        self.page.locator('#sheet [data-action="back"]').tap()
        self.assertTrue(self.page.evaluate("session.aborted"))
        self.page.evaluate("session.emit('Falsche Antwort')")
        expect(self.form.locator('[name="name"]')).to_be_empty()
        self.open.tap()
        mic.tap()
        self.page.evaluate("session.emit('Zwei Adapter zu K 02')")
        self.apply.tap()
        expect(self.form.locator('[name="name"]')).to_have_value("Adapter")
        expect(self.form.locator('[name="target"]')).to_have_value("K02")
        expect(self.form.locator('[name="qty"]')).to_have_value("2")
