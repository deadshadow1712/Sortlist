"""Optional Chromium tests for Home Assistant's same-origin app panel.
Run python -m unittest discover -s tests -p box_links.py -v with Playwright.
"""

from playwright.sync_api import expect

from label_printing import LabelBrowser


# HA loads the app at its ingress root. Only the parent URL contains the box ID.
PANEL = """
<script>
const prefix = location.pathname.split('/box/')[0];
let subscriptions = 0;
let resets = 0;
function send() {
  const route = {prefix, path: location.pathname.slice(prefix.length)};
  frames[0].postMessage({type:'home-assistant/properties', route}, location.origin);
}
function visit(path) {
  history.replaceState(null, '', path);
  send();
}
addEventListener('message', ({source, data}) => {
  if (source !== frames[0]) return;
  if (data.type === 'home-assistant/subscribe-properties') {
    subscriptions++;
    send();
    send(); // The panel also publishes properties on resize.
  }
  if (data.type === 'home-assistant/navigate' && data.options?.replace) {
    resets++;
    visit(data.path);
  }
});
</script>
<iframe src="/" width="375" height="760"></iframe>
"""


class BoxLinks(LabelBrowser):
    def setUp(self):
        self.page = self.browser.new_page(is_mobile=True, has_touch=True)
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(6000)
        errors = []
        self.page.on("pageerror", lambda e: errors.append(str(e)))
        self.addCleanup(self.assertEqual, errors, [])
        self.app = self.page.frame_locator("iframe")
        self.title = self.app.locator("#sheet h2")

    def open_panel(self, path):
        url = self.url + path
        self.page.route(url, lambda route: route.fulfill(content_type="text/html", body=PANEL))
        self.page.goto(url, wait_until="domcontentloaded")
        self.page.wait_for_function("subscriptions > 0")

    def test_cold_start_and_subsequent_scans_use_permanent_id(self):
        page = self.page
        loc = page.request.post(self.url + "api/places", data={"name": "Dominik Keller"}).json()["id"]
        moved = page.request.put(self.url + "api/boxes/K01", headers={"If-Match": '"1"'},
                                 data={"loc": loc, "name": "Kabel"})
        self.assertTrue(moved.ok)
        # Deliver the initial route before the first inventory response.
        page.add_init_script("""
        if (window !== parent) {
          const route = new Promise(resolve => addEventListener('message', ({data}) => {
            if (data.type === 'home-assistant/properties') resolve();
          }));
          const send = window.fetch;
          window.fetch = (...args) => route.then(() => send(...args));
        }
        """)
        self.open_panel("app/5ce245ea_sortlist/box/K01")
        expect(self.title).to_have_text("Kiste DK01")
        expect(self.app.locator("#sheet .hero h3")).to_have_text("Kabel")
        page.evaluate("visit(prefix + '/box/K02')")
        expect(self.title).to_have_text("Kiste K02")
        page.wait_for_function("location.pathname === prefix")
        self.app.locator('#sheet [data-action="close"]').click()
        page.evaluate("send()")
        expect(self.app.locator("#sheet")).to_be_hidden()
        page.evaluate("visit(prefix + '/box/K02')")
        expect(self.title).to_have_text("Kiste K02")
        page.evaluate("visit(prefix + '/box/K99999')")
        expect(self.app.locator("#toast")).to_have_text("Diese Kiste ist nicht im Bestand.")
        expect(self.app.locator("#sheet")).to_be_hidden()
        self.assertEqual(page.evaluate("subscriptions"), 1)
        self.assertEqual(page.evaluate("resets"), 4)

    def test_sidebar_scan_preserves_unsaved_input(self):
        self.open_panel("5ce245ea_sortlist")
        self.app.get_by_role("button", name="Neue Kiste").click()
        name = self.app.locator('#boxform input[name="name"]')
        name.fill("Entwurf")
        # A non-parent window, foreign origin or another inventory cannot navigate this frame.
        name.evaluate("""() => {
          const route = {prefix:'/5ce245ea_sortlist', path:'/box/K04'};
          const data = {type:'home-assistant/properties', route};
          dispatchEvent(new MessageEvent('message', {source:window, origin:location.origin, data}));
          dispatchEvent(new MessageEvent('message', {source:parent, origin:'https://example.invalid', data}));
          route.prefix = '/app/1c6fd3e8_sortlist';
          dispatchEvent(new MessageEvent('message', {source:parent, origin:location.origin, data}));
        }""")
        self.page.evaluate("visit(prefix + '/box/K03')")
        self.page.wait_for_function("location.pathname === prefix")
        expect(name).to_have_value("Entwurf")
        self.app.locator('#sheet [data-action="close"]').click()
        expect(self.title).to_have_text("Kiste K03")
        self.assertEqual(self.page.evaluate("resets"), 1)
