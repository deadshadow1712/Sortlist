import qr from './lib/encode.mjs'
import { defaultFormat } from './formats.js'

const pointsPerMm = 72 / 25.4
const pt = mm => (mm * pointsPerMm).toFixed(4)

export function validateLayout(layout) {
  const { paperWidth, paperHeight, columns, rows, width, height, left, top, gapX, gapY } = layout ?? {}
  if (![paperWidth, paperHeight].every(n => Number.isFinite(n) && n >= 16 && n <= 500)) {
    throw new Error('Breite und Höhe des Papiers müssen zwischen 16 und 500 mm liegen.')
  }
  if (![columns, rows].every(n => Number.isInteger(n) && n > 0) || columns * rows > 240) {
    throw new Error('Gib ganze, positive Zeilen- und Spaltenzahlen für maximal 240 Etiketten pro Bogen ein.')
  }
  if (![width, height].every(n => Number.isFinite(n) && n >= 16)) {
    throw new Error('Etiketten müssen mindestens 16 mm breit und hoch sein.')
  }
  if (![left, top, gapX, gapY].every(n => Number.isFinite(n) && n >= 0)) {
    throw new Error('Ränder und Abstände müssen mindestens 0 mm betragen.')
  }
  // Allow for floating point rounding in sums of decimal millimetres.
  if (left + columns * width + (columns - 1) * gapX > paperWidth + 1e-6) {
    throw new Error('Die Etiketten reichen über den rechten Papierrand.')
  }
  if (top + rows * height + (rows - 1) * gapY > paperHeight + 1e-6) {
    throw new Error('Die Etiketten reichen über den unteren Papierrand.')
  }
  return layout
}

// Original labels used the same string for the QR payload and printed text.
function labelData(entry) {
  if (typeof entry === 'string' && /^[A-Za-z0-9_-]{1,16}$/.test(entry)) {
    return { id: entry, code: entry }
  }
  const { id, code } = entry ?? {}
  if (typeof id !== 'string' || !/^K(?:0[1-9]|[1-9][0-9]{1,4})$/.test(id) ||
      typeof code !== 'string' || !/^[A-Z0-9]{1,16}$/.test(code)) {
    throw new Error('Ungültige Kistenkennung.')
  }
  return { id, code }
}

function label({ id, code }, index, layout) {
  const { paperHeight, columns, width, height, left, top, gapX, gapY } = layout
  // Count slots from the top left, then switch to PDF coordinates at the centre.
  const cx = left + (index % columns) * (width + gapX) + width / 2
  const cy = paperHeight - top - Math.floor(index / columns) * (height + gapY) - height / 2
  // The wide design preserves the original 3490 geometry. Narrow labels put
  // the number below the QR code. Both reserve at least four clear modules per side.
  const stacked = width < height * 1.6
  const unit = Math.min(width / (stacked ? 28 : 64), height / 36, 2.5)
  const x = cx - (stacked ? 10 : 28) * unit
  const y = cy - (stacked ? 6 : 11) * unit
  const symbol = qr(0, 'Q')
  symbol.addData('sortlist:v1:' + id, 'Byte')
  symbol.make()
  const n = symbol.getModuleCount()
  const scale = pt((stacked ? 20 : 22) * unit / n)
  const commands = ['q']
  // Draw only the occupied rectangles, in page coordinates before scaling the QR.
  if (layout.cutLines) {
    commands.push('0.68 G', '0.35 w',
      [pt(cx - width / 2), pt(cy - height / 2), pt(width), pt(height), 're S'].join(' '))
  }
  commands.push('0 g', scale + ' 0 0 ' + scale + ' ' + pt(x) + ' ' + pt(y) + ' cm')
  for (let row = 0; row < n; row++) {
    for (let col = 0; col < n;) {
      if (!symbol.isDark(row, col)) {
        col++
        continue
      }
      const start = col++
      while (col < n && symbol.isDark(row, col)) col++
      commands.push([start, n - row - 1, col - start, 1, 're'].join(' '))
    }
  }

  // Bound the text using conservative Helvetica-Bold glyph widths.
  let em = 0
  for (const char of code) {
    em += /[0-9]/.test(char) ? 0.556 : /[MWmw]/.test(char) ? 0.945 : 0.778
  }
  const brand = !stacked && unit >= 0.6
  const available = stacked ? width - 4 * unit : 28 * unit
  const size = Math.min((stacked ? 19 : 38) * unit, available * pointsPerMm / em)
  const textX = stacked ? cx - em * size / pointsPerMm / 2 : cx + unit
  const textY = stacked ? cy - 15 * unit : cy - (brand ? 3.2 * unit : 0) - 0.36 * size / pointsPerMm
  commands.push('f', 'Q', 'BT')
  if (brand) {
    commands.push('0.14 0.34 0.82 rg', '/F1 ' + (10 * unit).toFixed(4) + ' Tf',
      (1.6 * unit).toFixed(4) + ' Tc', '1 0 0 1 ' + pt(textX) + ' ' + pt(cy + 5.3 * unit) + ' Tm',
      '(SORTLIST) Tj')
  }
  commands.push('0.06 0.1 0.18 rg', '/F1 ' + size.toFixed(4) + ' Tf', '0 Tc',
    '1 0 0 1 ' + pt(textX) + ' ' + pt(textY) + ' Tm', '(' + code + ') Tj', 'ET')
  return commands.join('\n') + '\n'
}

// The first sheet may be partly used. Every subsequent sheet starts at slot 0.
export function buildLabels(selection, layout = defaultFormat, skip = 0) {
  validateLayout(layout)
  const capacity = layout.columns * layout.rows
  if (!Number.isInteger(skip) || skip < 0 || skip >= capacity) {
    throw new Error('Wähle ein freies Startfeld auf dem ersten Bogen.')
  }
  if (!Array.isArray(selection) || !selection.length) throw new Error('Keine Kisten ausgewählt.')
  const boxes = Array.from(selection, labelData)
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R /ViewerPreferences << /PrintScaling /None >> >>',
    '',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>'
  ]
  const pages = []
  for (let start = 0; start < boxes.length;) {
    const id = objects.length + 1
    pages.push(id + ' 0 R')
    const first = start === 0 ? skip : 0
    const page = boxes.slice(start, start + capacity - first)
    const stream = page.map((box, i) => label(box, first + i, layout)).join('')
    start += page.length
    objects.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + pt(layout.paperWidth) + ' ' + pt(layout.paperHeight) +
      '] /Resources << /Font << /F1 3 0 R >> >> /Contents ' + (id + 1) + ' 0 R >>')
    objects.push('<< /Length ' + stream.length + ' >>\nstream\n' + stream + 'endstream')
  }
  objects[1] = '<< /Type /Pages /Count ' + pages.length + ' /Kids [' + pages.join(' ') + '] >>'

  // ASCII-only streams keep byte offsets equal to JS string lengths.
  let pdf = '%PDF-1.6\n'
  const table = ['0000000000 65535 f ']
  objects.forEach((value, i) => {
    table.push(String(pdf.length).padStart(10, '0') + ' 00000 n ')
    pdf += (i + 1) + ' 0 obj\n' + value + '\nendobj\n'
  })
  const offset = pdf.length
  pdf += 'xref\n0 ' + table.length + '\n' + table.join('\n') + '\n'
  pdf += 'trailer\n<< /Size ' + table.length + ' /Root 1 0 R >>\nstartxref\n' + offset + '\n%%EOF\n'
  return new Blob([pdf], { type: 'application/pdf' })
}
