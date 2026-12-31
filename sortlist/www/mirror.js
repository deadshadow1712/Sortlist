// Only the generated Test panel participates. The production slug is the
// repository ID for https://github.com/deadshadow1712/Sortlist (without #ha-test).
const MAIN = '1c6fd3e8_sortlist'
const preference = 'sortlist.test.independent'
const banner = document.querySelector('.test-banner')
export const panel = Boolean(banner && parent !== window && location.pathname.startsWith('/api/hassio_ingress/'))
let independent = false
if (panel) {
  try { independent = localStorage.getItem(preference) === '1' } catch { /* use the default */ }
}
export const mirrored = panel && !independent
if (mirrored) banner.textContent = banner.textContent.replace('Eigener Bestand', 'Hauptbestand + Teständerungen')

export function switchInventory() {
  localStorage.setItem(preference, mirrored ? '1' : '0')
  location.reload()
}

let sourcePath, sourceVersion
export class AccessDenied extends Error {}
async function findMain() {
  // Use the administrator's existing HA ingress session. Never send a token,
  // ingress path or HA connection to the test server.
  const hass = parent.document.querySelector('home-assistant')?.hass
  if (!hass) throw new Error()
  if (!hass.user?.is_admin) throw new AccessDenied()
  let info
  try {
    info = await hass.callWS({type:'supervisor/ingress/info', slug:MAIN})
  } catch (error) {
    if (error?.code !== 'unknown_command') throw error
    info = await hass.callWS({type:'supervisor/api', method:'GET', endpoint:'/addons/'+MAIN+'/info'})
  }
  if (info?.slug !== MAIN || info.name !== 'Sortlist' || info.state !== 'started' ||
      !/^\/api\/hassio_ingress\/[a-zA-Z0-9_-]+\/?$/.test(info.ingress_url)) throw new Error()
  const path = info.ingress_url.replace(/\/$/, '') + '/'
  if (location.pathname.startsWith(path)) throw new Error()
  return path + 'api/'
}

export async function refreshSource(send, force = false) {
  if (!mirrored) return
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 15000)
  try {
    if (!sourcePath || sourceVersion == null) {
      sourcePath = await Promise.race([findMain(), new Promise((_, reject) =>
        controller.signal.addEventListener('abort', () => reject(new Error()), {once:true}))])
    }
    const headers = !force && sourceVersion != null ? {'If-None-Match':'"'+sourceVersion+'"'} : {}
    const response = await fetch(sourcePath + 'inventory', {
      method:'GET', headers, credentials:'same-origin', mode:'same-origin',
      cache:'no-store', redirect:'error', signal:controller.signal
    })
    if ([401,403].includes(response.status)) throw new AccessDenied()
    if (response.status === 304 && headers['If-None-Match']) return
    if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) throw new Error()
    const source = await response.json()
    if (!Number.isSafeInteger(source.version) || !Array.isArray(source.boxes) || !Array.isArray(source.places)) throw new Error()
    const state = await send(source)
    sourceVersion = state.source_version
    return state
  } catch (error) {
    sourceVersion = null
    if (error instanceof AccessDenied || error.code === 'unauthorized' || [401,403].includes(error.status)) {
      sourcePath = null
      throw new AccessDenied()
    }
    if (error.status) throw error
    throw new Error('Hauptbestand nicht erreichbar. Prüfe, ob Sortlist läuft.')
  } finally { clearTimeout(timer) }
}

// Original images remain in the main app. No image bytes are mirrored.
export function resolvePhotos(inventory) {
  if (!mirrored) return
  function photo(row) {
    if (row.source_photo && /^((items\/\d+)|(boxes\/K\d+))\/photo\?v=\d+$/.test(row.source_photo)) {
      row.img = sourcePath + row.source_photo
      row.thumb = row.img + '&thumbnail=1'
    } else if (typeof row.img === 'string') {
      row.img = row.img.replace('./api/', './mirror/api/')
      if (row.thumb) row.thumb = row.thumb.replace('./api/', './mirror/api/')
    }
  }
  for (const box of inventory.boxes) {
    photo(box)
    box.items.forEach(photo)
  }
}
