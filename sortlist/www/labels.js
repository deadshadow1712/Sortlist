import { boxSymbol } from './box-links.js'
import { defaultFormat } from './formats.js'

export const placeColors = Object.freeze({
  blue: '#305cf3', teal: '#088781', green: '#218647', yellow: '#e9ae09',
  orange: '#e67619', red: '#d63942', purple: '#8352d4', pink: '#ce3882'
})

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
    return { id: entry, code: entry, name: '' }
  }
  const { id, code } = entry ?? {}
  if (typeof id !== 'string' || !/^K(?:0[1-9]|[1-9][0-9]{1,4})$/.test(id) ||
      typeof code !== 'string' || !/^[A-Z0-9]{1,16}$/.test(code)) {
    throw new Error('Ungültige Kistenkennung.')
  }
  // Only print an actual name, never the UI's generated placeholder.
  const name = typeof entry.name === 'string' ? entry.name.trim().replace(/\s+/gu, ' ').normalize('NFC') : ''
  const color = Object.hasOwn(placeColors, entry.color) ? placeColors[entry.color] : null
  return { id, code, name, color }
}

// Helvetica widths in thousandths of an em, indexed by printable ASCII.
const widths = [
  278,278,355,556,556,889,667,191,333,333,389,584,278,333,278,278,
  556,556,556,556,556,556,556,556,556,556,278,278,584,584,584,556,
  1015,667,667,722,722,667,611,778,722,278,500,667,556,833,722,778,
  667,778,722,667,611,722,667,944,667,667,611,278,278,278,469,556,
  333,556,556,500,556,556,278,556,556,222,222,500,222,833,556,556,
  556,556,333,500,278,556,500,722,500,500,500,334,260,334,584
]
function nameWidth(text) {
  let em = 0
  for (const ch of text) {
    const base = ch.normalize('NFD').charCodeAt(0)
    em += (widths[base - 32] ?? (ch === 'ß' ? 611 : 1000)) / 1000
  }
  return em
}

// Fit whole words where possible. Even an unbroken 55-character name must fit.
function fitName(name, width, height, maxSize) {
  const single = Math.min(maxSize, width / nameWidth(name))
  if (single >= 0.8 * maxSize) return { lines: [name], size: single }
  for (let size = maxSize; size > single; size *= 0.94) {
    const lines = []
    let line = ''
    for (const word of name.split(' ')) {
      if (line && nameWidth(line + ' ' + word) * size > width) {
        lines.push(line)
        line = ''
      }
      if (line) line += ' '
      for (const ch of word) {
        if (line && nameWidth(line + ch) * size > width) {
          lines.push(line)
          line = ''
        }
        line += ch
      }
    }
    lines.push(line)
    if (lines.length * size * 1.18 <= height) return { lines, size }
  }
  return { lines: [name], size: single }
}

// Both the browser and the optional PDF use this geometry (mm from top left).
function label({ id, code, name, color }, index, layout, slug) {
  const { columns, width, height, left, top, gapX, gapY } = layout
  const cx = left + (index % columns) * (width + gapX) + width / 2
  const cy = top + Math.floor(index / columns) * (height + gapY) + height / 2
  // Preserve the QR geometry and its four clear modules on all sheets.
  const stacked = width < height * 1.6
  const unit = Math.min(width / (stacked ? 28 : 64), height / 36, 2.5)
  const x = cx - (stacked ? 10 : 28) * unit
  const y = cy - (stacked ? 14 : 11) * unit
  const symbol = boxSymbol(id, slug)
  const n = symbol.getModuleCount()
  const scale = (stacked ? 20 : 22) * unit / n
  const runs = []
  for (let row = 0; row < n; row++) {
    for (let col = 0; col < n;) {
      if (!symbol.isDark(row, col)) {
        col++
        continue
      }
      const start = col++
      while (col < n && symbol.isDark(row, col)) col++
      runs.push([start, row, col - start])
    }
  }

  // Bound the text using conservative Helvetica-Bold glyph widths.
  let em = 0
  for (const char of code) {
    em += /[0-9]/.test(char) ? 0.556 : /[MWmw]/.test(char) ? 0.945 : 0.778
  }
  const available = stacked ? width - 4 * unit : Math.min(width / 2 - 4.5 * unit, 42 * unit)
  const size = Math.min((stacked ? 12 : 23) * unit, available * pointsPerMm / em)
  const textX = stacked ? cx - em * size / pointsPerMm / 2 : cx
  const texts = [{ text: code, x: textX, y: cy + (stacked ? 12.7 : -1.5) * unit, size, bold: true }]
  // Use only the free space above the number, or beside it on narrow labels.
  // The QR quiet zone, the name and the writing line keep their original size.
  let marker
  if (color) {
    if (stacked) {
      const w = Math.min(3 * unit, textX - (cx - width / 2) - unit)
      marker = { x: textX - w - 0.5 * unit, y: cy + 10.1 * unit, width: w, height: 2.6 * unit, fill: color }
    } else {
      marker = { x: textX, y: cy - 13 * unit, width: 12 * unit, height: 2.5 * unit, fill: color }
    }
  }
  let rule
  if (name) {
    const { lines, size } = fitName(name, available * pointsPerMm, (stacked ? 4.2 : 11) * unit * pointsPerMm,
      (stacked ? 8.5 : 13.5) * unit)
    const middle = cy + (stacked ? 15.4 : 4.9) * unit
    lines.forEach((text, i) => {
      const offset = (i - (lines.length - 1) / 2) * 1.18 + 0.3
      texts.push({ text, size, x: stacked ? cx - nameWidth(text) * size / pointsPerMm / 2 : textX,
        y: middle + offset * size / pointsPerMm })
    })
  } else {
    rule = { x: stacked ? cx - available / 2 : textX, y: cy + (stacked ? 16.8 : 9) * unit, width: available }
  }
  const cut = layout.cutLines && { x: cx - width / 2, y: cy - height / 2, width, height }
  return { cut, marker, symbol: { x, y, scale, n, runs }, texts, rule }
}

// Only the first sheet can start part-way through.
function sheets(selection, layout, skip, slug) {
  validateLayout(layout)
  const capacity = layout.columns * layout.rows
  if (!Number.isInteger(skip) || skip < 0 || skip >= capacity) {
    throw new Error('Wähle ein freies Startfeld auf dem ersten Bogen.')
  }
  if (!Array.isArray(selection) || !selection.length) throw new Error('Keine Kisten ausgewählt.')
  const boxes = Array.from(selection, labelData)
  const pages = []
  for (let start = 0; start < boxes.length;) {
    const first = start === 0 ? skip : 0
    const page = boxes.slice(start, start + capacity - first)
    pages.push(page.map((box, i) => label(box, first + i, layout, slug)))
    start += page.length
  }
  return pages
}

function svg(tag, attributes) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value)
  return node
}

export function previewPages(selection, layout, skip, slug) {
  const { paperWidth, paperHeight } = layout
  return sheets(selection, layout, skip, slug).map((page, index) => {
    const sheet = svg('svg', { class: 'print-page', viewBox: '0 0 ' + paperWidth + ' ' + paperHeight,
      width: paperWidth + 'mm', height: paperHeight + 'mm', 'aria-label': 'Seite ' + (index + 1) })
    for (const { cut, marker, symbol, texts, rule } of page) {
      if (cut) sheet.append(svg('rect', { ...cut, fill: 'none', stroke: '#adadad', 'stroke-width': 0.35 / pointsPerMm }))
      if (marker) sheet.append(svg('rect', marker))
      const { x, y, scale, runs } = symbol
      const d = runs.map(([col, row, width]) => 'M' + col + ' ' + row + 'h' + width + 'v1h-' + width + 'Z').join('')
      sheet.append(svg('path', { d, fill: 'black', transform: 'translate(' + x + ' ' + y + ') scale(' + scale + ')' }))
      for (const { text, x, y, size, bold } of texts) {
        const node = svg('text', { x, y, 'font-size': size / pointsPerMm, 'font-family': 'Helvetica, Arial, sans-serif',
          'font-weight': bold ? 700 : 400, fill: bold ? '#151d31' : '#525e73' })
        node.textContent = text
        sheet.append(node)
      }
      if (rule) sheet.append(svg('line', { x1: rule.x, x2: rule.x + rule.width, y1: rule.y, y2: rule.y,
        stroke: '#616161', 'stroke-width': 0.6 / pointsPerMm }))
    }
    return sheet
  })
}

// PDF strings use WinAnsi. Escape delimiters and high bytes to keep xref offsets accurate.
const extended = '€_‚ƒ„…†‡ˆ‰Š‹Œ_Ž__‘’“”•–—˜™š›œ_žŸ'
function pdfString(text) {
  return text.replace(/[^ -~]|[()\\]/gu, ch => {
    const index = extended.indexOf(ch)
    const byte = index >= 0 ? index + 128 : ch.codePointAt(0)
    return '\\' + byte.toString(8).padStart(3, '0')
  })
}

// For scripts outside the PDF font, use the browser's fonts for this line only.
function rasterText(text, x, y, size) {
  const canvas = document.createElement('canvas')
  const px = 96
  const scale = size / px
  const width = Math.ceil(nameWidth(text) * px)
  canvas.width = width
  canvas.height = px * 1.25
  const ctx = canvas.getContext('2d')
  ctx.font = px + 'px Helvetica, Arial, sans-serif'
  ctx.fillText(text, 0, px, width)
  const data = ctx.getImageData(0, 0, width, canvas.height).data
  const stride = Math.ceil(width / 8)
  const mask = new Uint8Array(stride * canvas.height)
  for (let row = 0; row < canvas.height; row++) {
    for (let col = 0; col < width; col++) {
      if (data[(row * width + col) * 4 + 3] >= 100) mask[row * stride + (col >> 3)] |= 128 >> (col % 8)
    }
  }
  return ['q', '0.32 0.37 0.45 rg',
    [(width * scale).toFixed(4), 0, 0, (canvas.height * scale).toFixed(4), pt(x), (y - size / 4).toFixed(4), 'cm'].join(' '),
    'BI /W ' + width + ' /H ' + canvas.height + ' /IM true /BPC 1 /D [1 0] /F /AHx ID',
    Array.from(mask, b => b.toString(16).padStart(2, '0')).join('') + '>', 'EI', 'Q'].join('\n')
}

function pdfLabel({ cut, marker, symbol, texts, rule }, paperHeight) {
  const bottom = y => pt(paperHeight - y)
  const { x, y, n, scale, runs } = symbol
  const commands = ['q']
  if (cut) commands.push('0.68 G', '0.35 w',
    [pt(cut.x), bottom(cut.y + cut.height), pt(cut.width), pt(cut.height), 're S'].join(' '))
  if (marker) {
    const rgb = marker.fill.slice(1).match(/../g).map(hex => (parseInt(hex, 16) / 255).toFixed(4))
    commands.push(rgb.join(' ') + ' rg',
      [pt(marker.x), bottom(marker.y + marker.height), pt(marker.width), pt(marker.height), 're f'].join(' '))
  }
  commands.push('0 g', [pt(scale), 0, 0, pt(scale), pt(x), bottom(y + scale * n), 'cm'].join(' '))
  for (const [col, row, width] of runs) commands.push([col, n - row - 1, width, 1, 're'].join(' '))
  commands.push('f', 'Q', 'q')
  for (const { text, x, y, size, bold } of texts) {
    if (Array.from(text).some(ch => ch.codePointAt(0) > 255 && !extended.includes(ch))) {
      commands.push(rasterText(text, x, Number(bottom(y)), size))
      continue
    }
    commands.push('BT', bold ? '0.08 0.11 0.19 rg' : '0.32 0.37 0.45 rg',
      (bold ? '/F1 ' : '/F2 ') + size.toFixed(4) + ' Tf', '0 Tc',
      '1 0 0 1 ' + pt(x) + ' ' + bottom(y) + ' Tm', '(' + pdfString(text) + ') Tj', 'ET')
  }
  if (rule) commands.push('0.38 G', '0.6 w',
    [pt(rule.x), bottom(rule.y), 'm', pt(rule.x + rule.width), bottom(rule.y), 'l S'].join(' '))
  commands.push('Q')
  return commands.join('\n') + '\n'
}

export function buildLabels(selection, layout = defaultFormat, skip = 0, slug) {
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R /ViewerPreferences << /PrintScaling /None >> >>',
    '',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>'
  ]
  const pages = []
  for (const page of sheets(selection, layout, skip, slug)) {
    const id = objects.length + 1
    pages.push(id + ' 0 R')
    const stream = page.map(box => pdfLabel(box, layout.paperHeight)).join('')
    objects.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + pt(layout.paperWidth) + ' ' + pt(layout.paperHeight) +
      '] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents ' + (id + 1) + ' 0 R >>')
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
