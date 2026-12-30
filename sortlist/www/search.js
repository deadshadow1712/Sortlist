// Compare connector names and searchable text without case or punctuation.
function words(value) {
  return String(value ?? '').toLowerCase().normalize('NFD')
    .replace(/\p{M}/gu, '').replace(/ß/g, 'ss').match(/[\p{L}\p{N}]+/gu) ?? []
}

export function normalize(value) {
  return words(value).join('')
}

const usbPlug = /^usb[abc]$/
const aliases = new Map()
for (const group of [
  ['lankabel', 'netzwerkkabel', 'ethernetkabel', 'patchkabel'],
  ['schraubendreher', 'schraubenzieher'],
  ['steckerleiste', 'mehrfachsteckdose', 'steckdosenleiste'],
  ['handy', 'smartphone']
]) {
  for (const word of group) aliases.set(word, group)
}

// Keep “USB C” and “LAN Kabel” together, even within a longer query.
// Match aliases as whole terms so “WLAN-Kabel” cannot become “LAN-Kabel”.
function terms(value) {
  const parts = words(value)
  const result = []
  for (let i = 0; i < parts.length; i++) {
    const pair = parts[i + 1] && parts[i] + parts[i + 1]
    if (pair && (aliases.has(pair) || usbPlug.test(pair))) {
      result.push(pair)
      i++
    } else {
      result.push(parts[i])
    }
  }
  return result
}

export function createMatcher(term) {
  const query = terms(term)
  if (!query.length) return () => true
  return (...values) => {
    const fields = values.map(terms)
    const compact = fields.map(field => field.join(''))
    return query.every(word => {
      const group = aliases.get(word)
      if (group) return fields.some(field => field.some(token => group.includes(token)))
      if (usbPlug.test(word)) return fields.some(field => field.some(token => token.startsWith(word)))
      return compact.some(field => field.includes(word))
    })
  }
}

// Unlike substring search, suggestions require the whole item name to match.
// Ignore separators but keep 2,5 m and 25 m distinct.
export function duplicateKey(name) {
  return String(name ?? '').split(/(?<=\d)[.,](?=\d)/)
    .map(part => terms(part).map(word => aliases.get(word)?.[0] ?? word).join(''))
    .join('.')
}

export function matchesCable(item, {a, b, minCm = 0} = {}) {
  if (minCm > (item.length_cm ?? 0)) return false
  const first = normalize(a)
  const second = normalize(b)
  if (!first && !second) return true
  const left = normalize(item.connector_a)
  const right = normalize(item.connector_b)
  const pair = (x, y) => (!first || x === first) && (!second || y === second)
  return pair(left, right) || pair(right, left)
}
