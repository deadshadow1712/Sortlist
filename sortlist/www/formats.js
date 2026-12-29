export const paperSizes = {A4:[210,297], A5:[148,210], A6:[105,148], 'US Letter':[215.9,279.4]}

// All dimensions are millimetres. Centre the grid unless a template overrides it.
function sheet(paper, id, name, columns, rows, width, height, gapX = 0, gapY = 0) {
  const [paperWidth, paperHeight] = paperSizes[paper]
  const left = (paperWidth - columns * width - (columns - 1) * gapX) / 2
  const top = (paperHeight - rows * height - (rows - 1) * gapY) / 2
  return {id, name, columns, rows, width, height, paperWidth, paperHeight,
    gapX, gapY, left: +left.toFixed(3), top: +top.toFixed(3)}
}

const a4 = (...values) => sheet('A4', ...values)
const plain = (paper, columns, rows) => ({
  ...sheet(paper, paper, paper + ' · Zum Ausschneiden', columns, rows, 60, 30),
  cutLines: true
})

// Manufacturer sizes: https://www.avery-zweckform.com/produkt/universal-etiketten-3490
// The final number in the product URL identifies each sheet below.
const avery = (code, ...values) => a4(code, 'Avery Zweckform ' + code, ...values)
const productNumber = format => Number(format.id.replace(/^\D+/, ''))
export const formats = [
  avery('3420', 3, 17, 70, 16.9),
  avery('3421', 3, 11, 70, 25.4),
  avery('3422', 3, 8, 70, 35),
  avery('3424', 2, 6, 105, 48),
  avery('3425', 2, 5, 105, 57),
  avery('3426', 2, 4, 105, 70),
  avery('3427', 2, 4, 105, 74),
  avery('3474', 3, 8, 70, 37),
  avery('3475', 3, 8, 70, 36),
  avery('3477', 2, 7, 105, 41),
  avery('3478', 1, 1, 210, 297),
  avery('3479', 3, 9, 70, 32),
  avery('3481', 3, 7, 70, 41),
  avery('3483', 2, 2, 105, 148),
  avery('3484', 2, 8, 105, 37),
  avery('3489', 3, 10, 70, 29.7),
  avery('3490', 3, 8, 70, 36),
  avery('3651', 4, 10, 52.5, 29.7),
  avery('3652', 3, 7, 70, 42.3),
  avery('3653', 2, 7, 105, 42.3),
  avery('3659', 2, 6, 97, 42.3),
  avery('3669', 3, 5, 70, 50.8),
  avery('4780', 4, 10, 48.5, 25.4),
  avery('4781', 2, 6, 97, 42.3),
  // The pitches of the two brands differ even though label sizes match.
  {...avery('L7160', 3, 7, 63.5, 38.1, 2.5), left: 7.2, top: 15.2},
  {...avery('J8160', 3, 7, 63.5, 38.1, 2.5), left: 7.2, top: 15.2},
  // https://www.herma.de/buero-zuhause/service/etiketten-finder/
  a4('4453', 'HERMA 4453', 3, 8, 70, 36),
  a4('4456', 'HERMA 4456', 3, 10, 70, 29.7),
  a4('4461', 'HERMA 4461', 4, 10, 52.5, 29.7),
  a4('4658', 'HERMA 4658', 2, 1, 105, 297),
  a4('4664', 'HERMA 4664', 1, 3, 210, 99),
  {...a4('4677', 'HERMA 4677', 3, 7, 63.5, 38.1, 3), left: 6.8, top: 15.5},
  plain('A4', 3, 9),
  plain('A5', 2, 6),
  plain('A6', 1, 4),
].sort((a, b) => productNumber(a) - productNumber(b))

export const defaultFormat = formats.find(f => f.id === '3490')
