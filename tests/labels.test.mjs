import test from 'node:test'
import assert from 'node:assert/strict'
import { buildLabels, validateLayout } from '../sortlist/www/labels.js'
import { scannedId } from '../sortlist/www/box-links.js'
import { defaultFormat, formats } from '../sortlist/www/formats.js'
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

test('Etikettenbögen sind numerisch sortiert, die Standardvorlage bleibt 3490', () => {
  const sheets = formats.filter(f => !f.cutLines)
  const numbers = sheets.map(f => Number(f.id.match(/\d+/)[0]))
  assert.deepEqual(numbers, [...numbers].sort((a, b) => a - b))
  assert.equal(defaultFormat.id, '3490')
  assert.equal(new Set(formats.map(f => f.id)).size, formats.length)
})

test('Avery 3490 verteilt 25 Kisten auf zwei A4-Seiten mit lesbaren QR-Codes', async () => {
  const ids = Array.from({ length: 25 }, (_, i) => 'K' + String(i + 1).padStart(2, '0'))
  const file = buildLabels(ids)
  assert.equal(file.type, 'application/pdf')
  const pdf = await file.text()
  assert.match(pdf, /^%PDF-/)
  assert.equal(pdf.match(/\/MediaBox \[0 0 595\.2756 841\.8898\]/g)?.length, 2)
  const pages = [...pdf.matchAll(/^stream\n([\s\S]*?)endstream/gm)].map(m => m[1])
  assert.deepEqual(pages.map(page => page.match(/\(K\d+\) Tj/g)?.length), [24, 1])
  const labels = [...pdf.matchAll(/ cm\n([\s\S]*?)\nf\nQ\n/g)]
  assert.deepEqual(labels.map(m => readQR(m[1])), ids.map(id => 'sortlist:v1:' + id))
})

test('App-Link öffnet die feste ID im eigenen Bestand, auch nach Umzug und Umbenennung', async () => {
  for (const slug of ['5ce245ea_sortlist', '1c6fd3e8_sortlist', 'local_sortlist']) {
    for (const code of ['DK01', 'MK02']) {
      const pdf = await buildLabels([{id: 'K11', code, name: code + ' Kabel'}], defaultFormat, 0, slug).text()
      const [, path] = pdf.match(/ cm\n([\s\S]*?)\nf\nQ\n/)
      const payload = readQR(path)
      assert.equal(payload, 'homeassistant://navigate/app/' + slug + '/box/K11')
      assert.equal(scannedId(payload, slug), 'K11')
      assert.equal(scannedId(payload, 'other_sortlist'), null)
    }
  }
})

test('Testetiketten verwechseln gleich nummerierte Kisten in beiden Ansichten nicht', async () => {
  const slug = '5ce245ea_sortlist'
  const test = {slug, mirror:true}
  const pdf = await buildLabels(['K01'], defaultFormat, 0, test).text()
  const [, path] = pdf.match(/ cm\n([\s\S]*?)\nf\nQ\n/)
  const payload = readQR(path)
  assert.equal(payload, 'homeassistant://navigate/app/5ce245ea_sortlist/test-box/K01')
  assert.equal(scannedId(payload, test), 'K01')
  assert.equal(scannedId(payload, slug), null)
  assert.equal(scannedId(payload.replace('test-box','box'), test), null)
  assert.equal(scannedId('sortlist:v1:K01', test), null)
})

test('Scanner akzeptiert alte Etiketten, verwirft fremde Links und ungültige Kennungen', () => {
  const slug = '5ce245ea_sortlist'
  const prefix = 'homeassistant://navigate/app/' + slug + '/box/'
  assert.equal(scannedId('sortlist:v1:K12', slug), 'K12')
  assert.equal(scannedId(prefix + 'K99999', slug), 'K99999')
  for (const value of ['https://example.org/K01', 'K01', prefix + 'K1', prefix + 'K00',
    prefix + 'K0001', prefix + 'K100000', prefix + 'DK01', prefix + 'K01?server=x',
    prefix + 'K01/other', 'homeassistant://call_service/test', prefix + '../K01']) {
    assert.equal(scannedId(value, slug), null)
  }
  assert.throws(() => buildLabels(['K01'], defaultFormat, 0, slug + '/extra'))
})

test('Das Etikett zeigt die Nummer am Lagerort, der QR-Code behält die Kisten-ID', async () => {
  for (const code of ['DK01', 'MK02']) {
    const pdf = await buildLabels([{ id: 'K11', code }]).text()
    assert.ok(pdf.includes('(' + code + ') Tj'))
    assert.doesNotMatch(pdf, /\(K11\) Tj/)
    const [, path] = pdf.match(/ cm\n([\s\S]*?)\nf\nQ\n/)
    assert.equal(readQR(path), 'sortlist:v1:K11')
  }
})

test('Nur eine gewählte Lagerortfarbe ergänzt den Druck, auch auf einem gemischten Bogen', async () => {
  const boxes = [
    { id: 'K01', code: 'DK01', color: 'blue' },
    { id: 'K02', code: 'W01', name: 'Audio', color: 'red' },
    { id: 'K03', code: 'B01', color: '' },
    { id: 'K04', code: 'B02', color: 'constructor' }
  ]
  const stream = async selection => (await buildLabels(selection).text()).match(/^stream\n([\s\S]*?)endstream/m)[1]
  const printed = await stream(boxes)
  const marks = /^([\d. ]+) rg\n[\d. ]+ re f\n/gm
  assert.deepEqual([...printed.matchAll(marks)].map(m => m[1]), ['0.1882 0.3608 0.9529', '0.8392 0.2235 0.2588'])
  assert.equal(printed.replace(marks, ''), await stream(boxes.map(({id, code, name}) => ({id, code, name}))))
})

test('Eigener Name oder Schreiblinie unter der Nummer, unabhängig vom Inhalt', async () => {
  const cases = ['Diverse Kabel', '', '  \t ', 'Freie Kiste', 'Kiste DK05']
  const pdf = await buildLabels(cases.map((name, i) => ({
    id: 'K0' + (i + 1), code: 'DK0' + (i + 1), name, items: [{name: 'Privat'}]
  }))).text()
  assert.doesNotMatch(pdf, /SORTLIST|Privat/)
  const labels = pdf.split(/\nf\nQ\n/).slice(1)
  assert.equal(labels.length, cases.length)
  for (const [i, label] of labels.entries()) {
    const [, x, y] = label.match(/1 0 0 1 ([\d.]+) ([\d.]+) Tm/)
    assert.ok(label.includes('(DK0' + (i + 1) + ') Tj'))
    const rule = label.match(/^([\d.]+) ([\d.]+) m ([\d.]+) ([\d.]+) l S$/m)
    if (cases[i].trim()) {
      assert.equal(rule, null)
      const [, left, base, text] = label.match(/\/F2 [\d.]+ Tf\n0 Tc\n1 0 0 1 ([\d.]+) ([\d.]+) Tm\n\((.*)\) Tj/)
      assert.equal(text, cases[i])
      assert.equal(x, left)
      assert.ok(+base < +y)
    } else {
      assert.doesNotMatch(label, /\/F2 [\d.]+ Tf/)
      const [, left, base, right, end] = rule
      assert.equal(left, x)
      assert.equal(base, end)
      assert.ok(+base < +y && mm(right - left) >= 28)
    }
  }
})

test('Umlaute und PDF-Sonderzeichen bleiben lesbar, lange Namen werden umbrochen', async () => {
  const name = 'Zubeho\u0308r (weiß) \\ USB – 5 €'
  const pdf = await buildLabels([{id: 'K07', code: 'DK01', name}]).text()
  assert.doesNotMatch(pdf, /[^\x00-\x7f]/)
  const lines = [...pdf.matchAll(/\((.*?)\) Tj/g)].slice(1).map(m => m[1])
  assert.equal(lines.join(' '), 'Zubeh\\366r \\050wei\\337\\051 \\134 USB \\226 5 \\200')
  assert.equal(pdf.indexOf('xref\n'), +pdf.match(/startxref\n(\d+)/)[1])
  for (const layout of formats) {
    const long = await buildLabels([{id: 'K07', code: 'DK01', name: 'W'.repeat(55)}], layout).text()
    const rows = [...long.matchAll(/1 0 0 1 ([\d.]+) ([\d.]+) Tm\n\((W+)\) Tj/g)]
    assert.equal(rows.map(r => r[3]).join(''), 'W'.repeat(55))
    const size = mm(long.match(/\/F2 ([\d.]+) Tf/)[1])
    for (const [, x, y, text] of rows) {
      assert.ok(mm(x) >= layout.left && mm(x) + size * text.length * 0.944 <= layout.left + layout.width)
      assert.ok(layout.paperHeight - mm(y) + size * 0.22 <= layout.top + layout.height)
    }
  }
})

test('Leere Auswahl und ungültige Kistenkennung werden abgewiesen', () => {
  assert.throws(() => buildLabels([]), /Keine Kisten/)
  assert.throws(() => buildLabels(['K01)']), /Ungültige Kistenkennung/)
  for (const box of [
    null, { id: 'K11' }, { code: 'DK01' }, { id: 'K11)', code: 'DK01' },
    { id: 'K11', code: 'DK01)' }, { id: 'K11', code: 'Ä01' }, { id: 'K11', code: 'X'.repeat(17) }
  ]) assert.throws(() => buildLabels([box]), /Ungültige Kistenkennung/)
})

const mm = points => Number(points) * 25.4 / 72
const near = (a, b) => assert.ok(Math.abs(a - b) < 0.001, `${a} mm statt ${b} mm`)
const custom = {
  paperWidth: 162.8, paperHeight: 88.8, columns: 2, rows: 2,
  width: 70, height: 36, left: 6.75, top: 8.5, gapX: 3.5, gapY: 5.75
}

test('Start im letzten Feld, volle Folgeseite und Rest mit eigenen Rändern und Abständen', async () => {
  const ids = ['K01', 'K02', 'K03', 'K04', 'K05', 'K06']
  const pdf = await buildLabels(ids, custom, 3).text()
  assert.match(pdf, /\/PrintScaling \/None/)
  const sheets = [...pdf.matchAll(/\/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/g)]
  assert.equal(sheets.length, 3)
  for (const [, w, h] of sheets) {
    near(mm(w), custom.paperWidth)
    near(mm(h), custom.paperHeight)
  }
  const pages = [...pdf.matchAll(/^stream\n([\s\S]*?)endstream/gm)].map(m => m[1])
  assert.deepEqual(pages.map(page => [...page.matchAll(/\((K\d+)\) Tj/g)].map(m => m[1])),
    [['K01'], ['K02', 'K03', 'K04', 'K05'], ['K06']])
  // Bottom-left QR corners, 7 mm inside each slot.
  const expected = [[87.25, 9.55], [13.75, 51.3], [87.25, 51.3], [13.75, 9.55], [87.25, 9.55], [13.75, 51.3]]
  const positions = [...pdf.matchAll(/([\d.]+) ([\d.]+) cm\n/g)]
  assert.equal(positions.length, expected.length)
  positions.forEach(([, x, y], i) => {
    near(mm(x), expected[i][0])
    near(mm(y), expected[i][1])
  })
  assert.equal((await buildLabels(ids.slice(0, 5), custom, 3).text()).match(/\/MediaBox/g).length, 2)
})

test('A4, A5 und A6 rahmen nur belegte Felder ein, auch nach einem Seitenwechsel', async () => {
  for (const [id, width, height, cols, rows] of [
    ['A4', 210, 297, 3, 9], ['A5', 148, 210, 2, 6], ['A6', 105, 148, 1, 4]
  ]) {
    const sheet = formats.find(f => f.id === id)
    assert.ok(sheet?.cutLines, id)
    assert.deepEqual([sheet.columns, sheet.rows, sheet.gapX, sheet.gapY], [cols, rows, 0, 0])
    const pdf = await buildLabels(['K01', 'K02'], sheet, cols * rows - 1).text()
    const pages = [...pdf.matchAll(/^stream\n([\s\S]*?)endstream/gm)]
    assert.equal(pages.length, 2)
    const sizes = [...pdf.matchAll(/\/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/g)]
    assert.equal(sizes.length, 2)
    for (const [, w, h] of sizes) {
      near(mm(w), width)
      near(mm(h), height)
    }
    const left = (width - cols * 60) / 2
    const top = (height - rows * 30) / 2
    // The last cell is at bottom right. The next page starts at top left.
    pages.forEach(([, page], i) => {
      const cuts = [...page.matchAll(/([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+) re S/g)]
      assert.equal(cuts.length, 1)
      const [, x, y, w, h] = cuts[0]
      near(mm(x), i ? left : width - left - 60)
      near(mm(y), i ? height - top - 30 : top)
      near(mm(w), 60)
      near(mm(h), 30)
    })
  }
})

test('Alle Vorlagen, schmale und kleine Etiketten lassen QR-Rand und Platz für die Kennung', async () => {
  const sizes = [...formats, ...[[16, 16], [16, 80], [25.6, 16], [100, 16]].map(([width, height]) =>
    ({ paperWidth: width, paperHeight: height, width, height, rows: 1, columns: 1, gapX: 0, gapY: 0, top: 0, left: 0 }))]
  for (const layout of sizes) for (const slug of [null, '5ce245ea_sortlist']) {
    const pdf = await buildLabels([{id: 'K99999', code: 'K99999', color: 'blue'}], layout, 0, slug).text()
    if (/^(Avery|HERMA)/.test(layout.name)) assert.doesNotMatch(pdf, / re S/)
    const [, step, x, y, path] = pdf.match(/([\d.]+) ([\d.]+) ([\d.]+) cm\n([\s\S]*?)\nf\nQ/)
    const [, font, tx, ty] = pdf.match(/\/F1 ([\d.]+) Tf\n0 Tc\n1 0 0 1 ([\d.]+) ([\d.]+) Tm\n\(K99999\) Tj/)
    const { left, top, paperHeight, width, height } = layout
    const bottom = paperHeight - top - height
    const modules = 1 + Math.max(...[...path.matchAll(/^(\d+) (\d+) (\d+) 1 re$/gm)].map(run => +run[2]))
    const qrRight = mm(x) + (modules + 4) * mm(step)
    const [mx, my, mw, mh] = pdf.match(/^([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+) re f$/m).slice(1).map(mm)
    assert.ok(mx >= left && mx + mw <= left + width && my >= bottom && my + mh <= bottom + height)
    assert.ok(mx >= qrRight || my + mh <= mm(y) - 4 * mm(step))
    assert.ok(mx + mw <= mm(tx) || my >= mm(ty) + 0.73 * mm(font))
    assert.ok(mm(x) - 4 * mm(step) >= left && qrRight <= left + width)
    assert.ok(mm(y) - 4 * mm(step) >= bottom && mm(y) + (modules + 4) * mm(step) <= bottom + height)
    assert.ok(mm(tx) >= left && mm(tx) + 3.51 * mm(font) <= left + width)
    assert.ok(mm(ty) >= bottom && mm(ty) + 0.73 * mm(font) <= bottom + height)
    assert.ok(mm(tx) >= qrRight || mm(ty) + 0.73 * mm(font) <= mm(y) - 4 * mm(step))
    assert.equal(readQR(path), slug ? 'homeassistant://navigate/app/' + slug + '/box/K99999' : 'sortlist:v1:K99999')
  }
})

test('Ungültige Maße, überstehende Felder und ungeeignete Startpositionen werden abgewiesen', () => {
  for (const changes of [
    { rows: 0 }, { columns: 1.5 }, { rows: 241 }, { paperWidth: 501 }, { paperHeight: NaN },
    { width: '70' }, { height: 15 }, { left: -1 }, { top: Infinity }, { gapY: -1 }, { gapX: undefined }
  ]) {
    assert.throws(() => validateLayout({ ...custom, ...changes }))
  }
  assert.throws(() => buildLabels(['K01'], { ...custom, gapX: 20 }), /rechten Papierrand/)
  assert.throws(() => buildLabels(['K01'], { ...custom, top: 12 }), /unteren Papierrand/)
  for (const skip of [-1, 0.5, 4, '1', null, NaN]) {
    assert.throws(() => buildLabels(['K01'], custom, skip), /Startfeld/)
  }
})
