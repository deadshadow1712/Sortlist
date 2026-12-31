import qr from './lib/encode.mjs'

// Only the stable Home Assistant app slug and permanent box ID belong on paper.
// In particular, never use an ingress URL (it contains a session-specific path).
const slugPattern = /^[a-z0-9]{1,32}_sortlist$/
const idPattern = /^K(?:0[1-9]|[1-9][0-9]{1,4})$/

function linkPrefix(target) {
  // The two views in Sortlist Test can both have a K01. Never resolve a
  // label printed for one view against the other inventory.
  const slug = target?.mirror ? target.slug : target
  if (typeof slug !== 'string' || !slugPattern.test(slug)) throw new Error('Ungültige Sortlist-App.')
  return 'homeassistant://navigate/app/' + slug + (target?.mirror ? '/test-box/' : '/box/')
}

export function boxSymbol(id, slug) {
  if (!idPattern.test(id)) throw new Error('Ungültige Kistenkennung.')
  const symbol = qr(0, 'Q')
  symbol.addData((slug ? linkPrefix(slug) : 'sortlist:v1:') + id, 'Byte')
  symbol.make()
  return symbol
}

// The scanner resolves IDs against this inventory only. Never follow a scanned URL.
export function scannedId(value, slug) {
  const legacy = /^sortlist:v1:(K\d{2,5})$/i.exec(value)
  if (legacy) return slug?.mirror ? null : legacy[1].toUpperCase()
  if (!slug) return null
  const prefix = linkPrefix(slug)
  if (!value.startsWith(prefix)) return null
  const id = value.slice(prefix.length)
  return idPattern.test(id) ? id : null
}

// Home Assistant hosts the app at /app/<slug> or /<slug> in the sidebar.
// The iframe URL itself does not change when a second box is scanned.
export function subscribeToBoxes(onRoute) {
  if (window.parent === window) return
  const host = window.parent
  const origin = window.location.origin
  const send = data => host.postMessage(data, origin)
  let currentSlug, previous
  function receive(fullPath) {
    const route = /^(\/(?:app\/)?([a-z0-9]{1,32}_sortlist))(?:\/(box|test-box)\/(K\d{2,5}))?\/?$/.exec(fullPath)
    if (!route) return
    const [, prefix, slug, view, id] = route
    if (currentSlug && slug !== currentSlug) return
    if (!currentSlug) {
      currentSlug = slug
      onRoute(slug, null)
    }
    // A resize also sends properties. Consume a box route once, then return
    // the outer path to the panel so the same label can be scanned again.
    if (!id) { previous = undefined; return }
    if (id === previous || !idPattern.test(id)) return
    previous = id
    onRoute(slug, id, view === 'test-box')
    send({ type: 'home-assistant/navigate', path: prefix, options: { replace: true } })
  }
  window.addEventListener('message', event => {
    if (event.source !== host || event.origin !== origin || event.data?.type !== 'home-assistant/properties') return
    const route = event.data.route
    if (typeof route?.prefix !== 'string' || typeof route.path !== 'string') return
    receive(route.prefix + route.path)
  })
  // Resolve the print target immediately, even before the first properties message.
  // Local standalone previews have no HA target and keep using internal codes.
  try { receive(host.location.pathname) } catch { /* Cross-origin frames cannot supply an app target. */ }
  send({ type: 'home-assistant/subscribe-properties' })
}
