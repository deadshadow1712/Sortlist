import { formats, paperSizes as sizes } from './formats.js'
import { buildLabels, validateLayout } from './labels.js'

const preference = 'sortlist.label-paper.v1'
const fields = [
  ['paperWidth','Papierbreite'], ['paperHeight','Papierhöhe'],
  ['columns','Spalten'], ['rows','Zeilen'],
  ['width','Etikettenbreite'], ['height','Etikettenhöhe'],
  ['left','Rand links'], ['top','Rand oben'],
  ['gapX','Abstand horizontal'], ['gapY','Abstand vertikal']
]
const mm = n => String(n).replace('.', ',')
const dimensions = (w,h) => mm(w) + ' × ' + mm(h) + ' mm'
const paperName = f => Object.keys(sizes).find(k => sizes[k][0] === f.paperWidth && sizes[k][1] === f.paperHeight)
const capacity = f => f.columns * f.rows
const preset = id => formats.find(f => f.id === id)

function ownFormat(values) {
  const clean = Object.fromEntries(fields.map(([key]) => [key, values[key]]))
  return validateLayout({...clean, id:'custom', name:'Eigenes Format', cutLines:values.cutLines === true})
}

function loadPaper() {
  try {
    const {id, custom} = JSON.parse(localStorage.getItem(preference))
    const saved = custom && ownFormat(custom)
    const current = id === 'custom' ? saved : preset(id)
    if (current) return {current, saved}
  } catch { /* Storage is optional, for example in private browsing. */ }
  return {current:formats[0], saved:null}
}

// Store paper dimensions only. A partly used sheet belongs to this print job.
export function createPrintOptions({icon, modal, close}) {
  let {current, saved} = loadPaper()
  let skip = 0
  let root, codes, download
  const get = selector => root.querySelector(selector)

  function setFormat(next) {
    current = next
    if (next.id === 'custom') saved = next
    skip = 0
    try { localStorage.setItem(preference, JSON.stringify({id:next.id, custom:saved})) } catch {}
    mount(root, codes, download)
    get('#label-format').focus({preventScroll:true})
  }

  function editFormat(source) {
    const inputs = fields.map(([key, title]) => {
      const count = key === 'columns' || key === 'rows'
      return `<label>${title}<span><input name="${key}" required inputmode="${count?'numeric':'decimal'}"
        value="${mm(source[key])}" maxlength="10" autocomplete="off">${count?'':'<i>mm</i>'}</span></label>`
    }).join('')
    modal('Eigenes Format', `<form id="label-custom">
      <label>Papierformat<div class="select"><select name="size">
        ${Object.keys(sizes).map(name=>`<option>${name}</option>`).join('')}
        <option value="other">Eigene Maße</option>
      </select>${icon('chevron-down',17)}</div></label>
      <div class="label-fields">${inputs}</div>
      <label class="label-cut"><input type="checkbox" name="cutLines" ${source.cutLines?'checked':''}>
        Schnittlinien zum Ausschneiden drucken</label>
      <p class="hint">Miss bis zur ersten Etikettenkante. Bei direkt aneinanderliegenden Etiketten ist der Abstand 0 mm.</p>
      <p role="alert" class="label-error"></p>
      <button class="primary wide" type="submit">${icon('check',18)}Format übernehmen</button>
    </form>`)
    const form = document.getElementById('label-custom')
    const {size, paperWidth, paperHeight} = form.elements
    size.value = paperName(source) || 'other'
    size.onchange = () => {
      const pair = sizes[size.value]
      if (pair) [paperWidth.value, paperHeight.value] = pair.map(mm)
      else paperWidth.select()
    }
    paperWidth.oninput = paperHeight.oninput = () => { size.value = 'other' }
    form.onsubmit = event => {
      event.preventDefault()
      const values = {}
      for (const [key] of fields) {
        const input = form.elements.namedItem(key)
        const value = input.value.trim().replace(',', '.')
        if (!/^(?:\d+(?:\.\d+)?|\.\d+)$/.test(value)) {
          form.querySelector('[role=alert]').textContent = 'Bitte gib eine Zahl ein, zum Beispiel 2,5.'
          input.focus()
          return
        }
        values[key] = Number(value)
      }
      try {
        const format = ownFormat({...values, cutLines:form.elements.cutLines.checked})
        close()
        setFormat(format)
      } catch (error) {
        form.querySelector('[role=alert]').textContent = error.message
      }
    }
  }

  function mount(node, selected, button) {
    root = node
    codes = selected
    download = button
    const total = capacity(current)
    root.innerHTML = `<div class="label-controls">
      <div class="label-format-line"><label for="label-format">Druckformat</label>
        <button type="button" class="link" id="label-adjust">${icon('pencil',15)}Maße anpassen</button></div>
      <div class="select"><select id="label-format"></select>${icon('chevron-down',17)}</div>
      <small id="label-measures"></small>
      <div class="label-offset">
        <label for="label-skip">Felder freilassen</label>
        <div class="label-step">
          <button type="button" aria-label="Ein Feld weniger">${icon('minus',17)}</button>
          <input type="number" inputmode="numeric" id="label-skip" min="0" max="${total - 1}" step="1" value="${skip}" required aria-describedby="label-start">
          <button type="button" aria-label="Ein Feld mehr">${icon('plus',17)}</button>
        </div>
      </div>
      <p id="label-start" aria-live="polite"></p>
      <p id="label-reuse" hidden>Bei abgelösten Etiketten kann sich der Bogen im Drucker verfangen. Avery und HERMA empfehlen einen einzigen Durchlauf.</p>
    </div>
    <div class="label-map">
      <div class="label-map-heading"><b>Startfeld wählen</b><span>Erster Bogen</span></div>
      <div id="label-grid" role="group" aria-label="Erstes Feld zum Drucken"></div>
    </div>`

    const choose = get('#label-format')
    for (const [title, items] of [
      ['Normalpapier', formats.filter(f => f.cutLines)],
      ['Etikettenbögen', formats.filter(f => !f.cutLines)]
    ]) {
      const group = document.createElement('optgroup')
      group.label = title
      for (const f of items) {
        const text = f.cutLines ? f.name : f.name + ' · ' + dimensions(f.width, f.height)
        group.append(new Option(text, f.id))
      }
      choose.append(group)
    }
    choose.add(new Option('Eigenes Format …','custom'))
    choose.value = current.id
    choose.onchange = () => {
      if (choose.value !== 'custom') return setFormat(preset(choose.value))
      choose.value = current.id
      editFormat(saved || current)
    }
    get('#label-adjust').onclick = () => editFormat(current)
    get('#label-measures').textContent = [
      paperName(current) || dimensions(current.paperWidth, current.paperHeight),
      current.cutLines || current.id === 'custom' ? dimensions(current.width,current.height) : '',
      total + (total === 1 ? ' Etikett' : ' Etiketten'),
      current.cutLines ? 'mit Schnittlinien' : current.columns + ' × ' + current.rows + ' Felder'
    ].filter(Boolean).join(' · ')
    const input = get('#label-skip')
    input.oninput = () => update(codes)
    get('.label-step button:first-child').onclick = () => move(-1)
    get('.label-step button:last-child').onclick = () => move(1)
    const grid = get('#label-grid')
    grid.style.setProperty('--columns', current.columns)
    for (let index = 0; index < total; index++) {
      const slot = document.createElement('button')
      slot.type = 'button'
      slot.dataset.slot = index
      slot.onclick = () => {
        input.value = index
        update(codes)
      }
      grid.append(slot)
    }
    update(codes)
  }

  function move(delta) {
    const input = get('#label-skip')
    input.value = Math.max(0, Math.min(capacity(current)-1, skip+delta))
    update(codes)
    const first = get('[data-slot="'+skip+'"]')
    const grid = get('#label-grid')
    if (first.offsetTop < grid.scrollTop || first.offsetTop + first.offsetHeight > grid.scrollTop + grid.clientHeight) {
      grid.scrollTop = first.offsetTop
    }
  }

  function update(selected) {
    codes = selected
    const input = get('#label-skip')
    const total = capacity(current)
    const valid = input.validity.valid && Number.isInteger(input.valueAsNumber)
    if (valid) skip = input.valueAsNumber
    const count = codes.length
    const pages = count ? Math.ceil((skip + count) / total) : 0
    const status = get('#label-start')
    input.setAttribute('aria-invalid', !valid)
    status.classList.toggle('label-error', !valid)
    status.textContent = valid
      ? 'Start bei Feld ' + (skip+1) + ' · ' + pages + (pages === 1 ? ' Seite' : ' Seiten')
      : 'Gib eine ganze Zahl von 0 bis ' + (total - 1) + ' ein.'
    get('#label-reuse').hidden = !valid || skip === 0 || current.cutLines || current.id === 'custom'
    get('.label-step button:first-child').disabled = valid && skip === 0
    get('.label-step button:last-child').disabled = valid && skip === total-1
    download.disabled = !valid || !count
    for (const slot of get('#label-grid').children) {
      const i = Number(slot.dataset.slot)
      const code = valid && i >= skip ? codes[i-skip] : null
      slot.className = valid && i < skip ? 'skipped' : code ? 'used' : ''
      slot.textContent = code || i+1
      slot.setAttribute('aria-label', 'Ab Feld ' + (i+1) + ' drucken' + (code ? ' · ' + code : ''))
      slot.setAttribute('aria-pressed', valid && i === skip)
      slot.title = 'Zeile ' + (Math.floor(i / current.columns)+1) + ', Spalte ' + (i%current.columns+1)
    }
  }

  function pdf() {
    if (download.disabled) return
    const blob = buildLabels(codes, current, skip)
    const name = current.id === 'custom' ? 'Eigenes-Format' : current.id
    return {blob, filename:'Sortlist-' + name + '-' + (codes.length===1 ? codes[0] : 'Kisten') + '.pdf'}
  }

  return {mount, update, pdf}
}
