import test from 'node:test'
import assert from 'node:assert/strict'
import { buildLabels } from '../sortlist/www/labels.js'
import jsQR from '../sortlist/www/lib/jsQR.js'

// Rasterize the actual PDF rectangles, with a four-module quiet zone.
function readQR(path) {
  const runs = [...path.matchAll(/^(\d+) (\d+) (\d+) 1 re$/gm)]
  const modules = 1 + Math.max(...runs.map(run => Number(run[2])))
  const size = (modules + 8) * 4
  const pixels = new Uint8ClampedArray(size * size * 4).fill(255)
  for (const [, x, y, width] of runs) {
    const top = (modules - y + 3) * 4
    for (let row = top; row < top + 4; row++) {
      const start = row * size + (Number(x) + 4) * 4
      for (let p = start; p < start + width * 4; p++) pixels.fill(0, p * 4, p * 4 + 3)
    }
  }
  return jsQR(pixels, size, size)?.data
}

test('Avery 3490 verteilt 25 Kisten auf zwei A4-Seiten mit lesbaren QR-Codes', async () => {
  const ids = Array.from({ length: 25 }, (_, i) => 'K' + String(i + 1).padStart(2, '0'))
  const file = buildLabels(ids)
  assert.equal(file.type, 'application/pdf')
  const pdf = await file.text()
  assert.match(pdf, /^%PDF-/)
  assert.equal(pdf.match(/\/MediaBox \[0 0 595\.2756 841\.8898\]/g)?.length, 2)
  const pages = [...pdf.matchAll(/^stream\n([\s\S]*?)endstream/gm)].map(m => m[1])
  assert.deepEqual(pages.map(page => page.match(/\(SORTLIST\) Tj/g)?.length), [24, 1])
  const labels = [...pdf.matchAll(/ cm\n([\s\S]*?)\nf\nQ\n/g)]
  assert.deepEqual(labels.map(m => readQR(m[1])), ids.map(id => 'sortlist:v1:' + id))
})

test('Leere Auswahl und ungültige Kistenkennung werden abgewiesen', () => {
  assert.throws(() => buildLabels([]), /Keine Kisten/)
  assert.throws(() => buildLabels(['K01)']), /Ungültige Kistenkennung/)
})
