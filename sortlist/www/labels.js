import qr from './lib/encode.mjs'

const pt = mm => (mm * 72 / 25.4).toFixed(4)

// PDF paths use a bottom-left origin. Each run of adjacent modules is one rectangle.
function label(code, index) {
  const x = (index % 3) * 70
  const y = 297 - 4.5 - (Math.floor(index / 3) + 1) * 36
  const symbol = qr(0, 'Q')
  symbol.addData('sortlist:v1:' + code, 'Byte')
  symbol.make()
  const n = symbol.getModuleCount()
  const scale = pt(22 / n)
  const commands = ['q', '0 g', scale + ' 0 0 ' + scale + ' ' + pt(x + 7) + ' ' + pt(y + 7) + ' cm']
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

  // Cap the code width at 28 mm, using conservative Helvetica-Bold glyph widths.
  let width = 0
  for (const char of code) {
    width += /[0-9]/.test(char) ? 0.556 : /[MWmw]/.test(char) ? 0.945 : 0.778
  }
  const size = Math.min(38, Math.floor(pt(28) / width))
  commands.push('f', 'Q', 'BT', '0.14 0.34 0.82 rg', '/F1 10 Tf', '1.6 Tc',
    pt(x + 36) + ' ' + pt(y + 23.3) + ' Td', '(SORTLIST) Tj',
    '0.06 0.1 0.18 rg', '/F1 ' + size + ' Tf', '0 Tc',
    '0 ' + pt(-8.5 - 0.36 * size * 25.4 / 72) + ' Td', '(' + code + ') Tj', 'ET')
  return commands.join('\n') + '\n'
}

// Avery Zweckform 3490: 24 labels per A4 page, printed at actual size.
export function buildLabels(codes) {
  if (!Array.isArray(codes) || !codes.length) throw new Error('Keine Kisten ausgewählt.')
  for (const code of codes) {
    if (typeof code !== 'string' || !/^[A-Za-z0-9_-]{1,16}$/.test(code)) {
      throw new Error('Ungültige Kistenkennung.')
    }
  }
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R /ViewerPreferences << /PrintScaling /None >> >>',
    '',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>'
  ]
  const pages = []
  for (let start = 0; start < codes.length; start += 24) {
    const id = objects.length + 1
    pages.push(id + ' 0 R')
    const stream = codes.slice(start, start + 24).map(label).join('')
    objects.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + pt(210) + ' ' + pt(297) +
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
