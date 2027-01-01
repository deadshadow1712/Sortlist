import { defaultFormat, formats, paperSizes as sizes } from './formats.js'
import { buildLabels, previewPages, validateLayout } from './labels.js'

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
    const {id, custom, favorites} = JSON.parse(localStorage.getItem(preference))
    const saved = custom && ownFormat(custom)
    const current = id === 'custom' ? saved : preset(id)
    const ids = Array.isArray(favorites) ? favorites.filter(id => id === 'custom' ? saved : preset(id)) : []
    return {current:current || defaultFormat, saved, favorites:new Set(ids)}
  } catch { /* Storage is optional, for example in private browsing. */ }
  return {current:defaultFormat, saved:null, favorites:new Set()}
}

// A partly used sheet belongs to this print job, not the saved preferences.
export function createPrintOptions({icon, modal, close, getAppSlug}) {
  let {current, saved, favorites} = loadPaper()
  let skip = 0
  let mapOpen = true
  let root, boxes, previewButton
  const get = selector => root.querySelector(selector)

  function savePaper() {
    try {
      localStorage.setItem(preference, JSON.stringify({id:current.id, custom:saved, favorites:[...favorites]}))
    } catch { /* Still usable for this session. */ }
  }

  function setFormat(next) {
    current = next
    if (next.id === 'custom') saved = next
    skip = 0
    savePaper()
    mount(root, boxes, previewButton)
    get('#label-format').focus({preventScroll:true})
  }

  function renderFormats() {
    const choose = get('#label-format')
    const star = get('#label-favorite')
    const marked = favorites.has(current.id)
    star.setAttribute('aria-pressed', marked)
    star.title = marked ? 'Aus Favoriten entfernen' : 'Zu Favoriten hinzufügen'
    const pinned = formats.filter(f => favorites.has(f.id))
    const others = formats.filter(f => !favorites.has(f.id))
    if (saved && favorites.has('custom')) pinned.push(saved)
    choose.replaceChildren()
    for (const [title, items] of [
      ['Favoriten', pinned],
      ['Normalpapier', others.filter(f => f.cutLines)],
      ['Etikettenbögen', others.filter(f => !f.cutLines)]
    ]) {
      if (!items.length) continue
      const group = document.createElement('optgroup')
      group.label = title
      for (const f of items) {
        // Keep the product number visible in narrow native selects.
        const label = f.name.endsWith(' ' + f.id) ? f.id + ' · ' + f.name.slice(0,-f.id.length-1) : f.name
        group.append(new Option(label, f.id))
      }
      choose.append(group)
    }
    if (!favorites.has('custom')) choose.add(new Option('Eigenes Format …','custom'))
    choose.value = current.id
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
    boxes = selected
    previewButton = button
    const total = capacity(current)
    root.innerHTML = `<div class="label-controls">
      <div class="label-format-line"><label for="label-format">Druckformat</label>
        <button type="button" class="link" id="label-adjust">${icon('pencil',15)}Maße anpassen</button></div>
      <div class="label-choice">
        <div class="select"><select id="label-format"></select>${icon('chevron-down',17)}</div>
        <button type="button" class="outline" id="label-favorite" aria-label="Druckformat als Favorit">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            stroke-width="1.8" stroke-linejoin="round" aria-hidden="true">
            <path d="M12 2.5 15 8.6 21.8 9.6 16.9 14.4 18 21 12 17.9 6 21 7.1 14.4 2.2 9.6 9 8.6Z"/>
          </svg>
        </button>
      </div>
      <small id="label-measures"></small>
      <div class="label-offset">
        <label for="label-skip">Felder freilassen</label>
        <div class="label-step">
          <button type="button" aria-label="Ein Feld weniger">${icon('minus',17)}</button>
          <input type="number" inputmode="numeric" id="label-skip" min="0" max="${total - 1}" step="1" value="${skip}" required aria-describedby="label-start">
          <button type="button" aria-label="Ein Feld mehr">${icon('plus',17)}</button>
        </div>
      </div>
      <div class="label-position">
        <p id="label-start" aria-live="polite"></p>
        <button type="button" class="link" id="label-reset" hidden>${icon('rotate-ccw',15)}Ab Feld 1</button>
      </div>
    </div>
    <details class="label-map" ${mapOpen?'open':''}>
      <summary>
        <span class="label-map-heading"><b>Startfeld wählen</b><span>Erster Bogen</span>${icon('chevron-down',17)}</span>
        <span class="label-usage">
          <span class="label-track" aria-hidden="true"><i></i><i></i></span>
          <span class="label-breakdown"></span>
        </span>
      </summary>
      <div id="label-grid" role="group" aria-label="Erstes Feld zum Drucken"></div>
    </details>
    <p id="label-reuse" hidden>Bei abgelösten Etiketten kann sich der Bogen im Drucker verfangen. Avery und HERMA empfehlen einen einzigen Durchlauf.</p>`

    const choose = get('#label-format')
    renderFormats()
    get('#label-favorite').onclick = () => {
      if (favorites.has(current.id)) favorites.delete(current.id)
      else favorites.add(current.id)
      savePaper()
      renderFormats()
    }
    choose.onchange = () => {
      if (choose.value !== 'custom') return setFormat(preset(choose.value))
      if (favorites.has('custom')) return setFormat(saved)
      choose.value = current.id
      editFormat(saved || current)
    }
    get('#label-adjust').onclick = () => editFormat(current)
    get('#label-measures').textContent = [
      paperName(current) || dimensions(current.paperWidth, current.paperHeight),
      dimensions(current.width,current.height),
      total + (total === 1 ? ' Etikett' : ' Etiketten'),
      current.cutLines ? 'mit Schnittlinien' : current.columns + ' × ' + current.rows + ' Felder'
    ].filter(Boolean).join(' · ')
    const input = get('#label-skip')
    input.oninput = () => {
      update(boxes)
      if (input.validity.valid) revealStart()
    }
    get('#label-reset').onclick = () => {
      move(-skip)
      get('.label-map summary').focus({preventScroll:true})
    }
    get('.label-step button:first-child').onclick = () => move(-1)
    get('.label-step button:last-child').onclick = () => move(1)
    const grid = get('#label-grid')
    get('.label-map').ontoggle = event => {
      mapOpen = event.currentTarget.open
      if (mapOpen) revealStart()
    }
    grid.style.setProperty('--columns', current.columns)
    // Keep even large custom sheets to one Tab stop.
    grid.onkeydown = event => {
      const {key} = event
      if (event.altKey || event.ctrlKey || event.metaKey) return
      const deltas = {ArrowLeft:-1, ArrowRight:1, ArrowUp:-current.columns, ArrowDown:current.columns,
        Home:-skip, End:total-1-skip}
      if (!Object.hasOwn(deltas, key)) return
      event.preventDefault()
      move(deltas[key])
      grid.children[skip].focus({preventScroll:true})
    }
    for (let index = 0; index < total; index++) {
      const slot = document.createElement('button')
      slot.type = 'button'
      slot.dataset.slot = index
      slot.onclick = () => {
        input.value = index
        update(boxes)
      }
      grid.append(slot)
    }
    update(boxes)
    revealStart()
  }

  function move(delta) {
    const input = get('#label-skip')
    input.value = Math.max(0, Math.min(capacity(current)-1, skip+delta))
    update(boxes)
    revealStart()
  }

  function revealStart() {
    const grid = get('#label-grid')
    const first = grid.children[skip]
    if (!grid.clientHeight) return
    // Only scroll the map, never the outer Home Assistant panel.
    if (first.offsetTop < grid.scrollTop) grid.scrollTop = first.offsetTop
    if (first.offsetTop + first.offsetHeight > grid.scrollTop + grid.clientHeight)
      grid.scrollTop = first.offsetTop + first.offsetHeight - grid.clientHeight
    if (first.offsetLeft < grid.scrollLeft) grid.scrollLeft = first.offsetLeft
    if (first.offsetLeft + first.offsetWidth > grid.scrollLeft + grid.clientWidth)
      grid.scrollLeft = first.offsetLeft + first.offsetWidth - grid.clientWidth
  }

  function update(selected) {
    boxes = selected
    const input = get('#label-skip')
    const total = capacity(current)
    const valid = input.validity.valid && Number.isInteger(input.valueAsNumber)
    if (valid) skip = input.valueAsNumber
    const count = boxes.length
    const pages = count ? Math.ceil((skip + count) / total) : 0
    const status = get('#label-start')
    input.setAttribute('aria-invalid', !valid)
    status.classList.toggle('label-error', !valid)
    status.textContent = valid
      ? 'Feld ' + (skip+1) + ' · ' + (pages ? pages + (pages === 1 ? ' Seite' : ' Seiten') : 'Keine Auswahl')
      : 'Gib eine ganze Zahl von 0 bis ' + (total - 1) + ' ein.'
    get('#label-reset').hidden = valid && !skip
    const used = Math.min(count, total-skip)
    const usage = get('.label-usage')
    usage.hidden = !valid
    usage.style.setProperty('--skip-width', 100 * skip / total + '%')
    usage.style.setProperty('--used-width', 100 * used / total + '%')
    get('.label-breakdown').textContent = (skip ? skip + ' ausgelassen · ' : '') +
      used + ' zum Druck · ' + (total-skip-used) + ' frei'
    get('#label-reuse').hidden = !valid || skip === 0 || current.cutLines || current.id === 'custom'
    get('.label-step button:first-child').disabled = valid && skip === 0
    get('.label-step button:last-child').disabled = valid && skip === total-1
    previewButton.disabled = !valid || !count
    for (const slot of get('#label-grid').children) {
      const i = Number(slot.dataset.slot)
      const code = valid && i >= skip ? boxes[i-skip]?.code : null
      slot.className = valid && i < skip ? 'skipped' : code ? 'used' : ''
      slot.textContent = code || i+1
      slot.tabIndex = i === skip ? 0 : -1
      slot.setAttribute('aria-label', 'Ab Feld ' + (i+1) + ' drucken' + (code ? ' · ' + code : ''))
      slot.setAttribute('aria-pressed', valid && i === skip)
      slot.title = 'Zeile ' + (Math.floor(i / current.columns)+1) + ', Spalte ' + (i%current.columns+1)
    }
  }

  function preview() {
    if (previewButton.disabled || document.getElementById('print-preview')) return
    const slug = getAppSlug()
    const pages = previewPages(boxes, current, skip, slug)
    const view = document.createElement('main')
    view.id = 'print-preview'
    view.innerHTML = `<header class="preview-tools"><div class="wrap">
      <button class="link" id="preview-back">${icon('arrow-left',18)}Zurück</button>
      <div class="preview-title"><h1>Druckvorschau</h1><small></small></div>
      <button class="outline" id="preview-save">${icon('file-down',18)}PDF speichern</button>
      <button class="primary" id="preview-print">${icon('printer',18)}Drucken</button>
      </div></header>
      <p class="label-tip">Bei 100 % ohne Seitenanpassung drucken.</p>
      <p class="label-error" role="alert"></p>`
    view.querySelector('small').textContent = current.name + ' · ' + pages.length + (pages.length === 1 ? ' Seite' : ' Seiten')
    view.append(...pages)

    // Use the physical sheet size for the system print dialog, including custom stock.
    const styles = document.querySelector('link[rel="stylesheet"]').sheet
    let rule
    try {
      rule = styles.insertRule('@page { size: ' + current.paperWidth + 'mm ' + current.paperHeight + 'mm; margin: 0 }',
        styles.cssRules.length)
    } catch {
      view.querySelector('.label-tip').textContent = 'Wähle im Druckdialog ' +
        dimensions(current.paperWidth, current.paperHeight) + ' und 100 % ohne Seitenanpassung.'
    }
    const scroll = window.scrollY
    const back = view.querySelector('#preview-back')
    function leave() {
      if (rule !== undefined) styles.deleteRule(rule)
      document.removeEventListener('keydown', onKey)
      document.body.classList.remove('previewing')
      view.remove()
      previewButton.focus({ preventScroll: true })
      window.scrollTo(0, scroll)
    }
    function onKey(event) {
      if (event.key === 'Escape') leave()
    }
    back.onclick = leave
    view.querySelector('#preview-print').onclick = () => {
      try { window.print() } catch {
        view.querySelector('[role=alert]').textContent = 'Drucken ist hier nicht verfügbar. Du kannst die PDF speichern.'
      }
    }
    view.querySelector('#preview-save').onclick = () => {
      try {
        const name = current.id === 'custom' ? 'Eigenes-Format' : current.id
        const link = document.createElement('a')
        const url = URL.createObjectURL(buildLabels(boxes, current, skip, slug))
        link.href = url
        link.download = 'Sortlist-' + name + '-' + (boxes.length === 1 ? boxes[0].code : 'Kisten') + '.pdf'
        view.append(link)
        link.click()
        link.remove()
        setTimeout(() => URL.revokeObjectURL(url), 90000)
      } catch {
        view.querySelector('[role=alert]').textContent = 'PDF konnte nicht gespeichert werden.'
      }
    }
    document.addEventListener('keydown', onKey)
    document.body.append(view)
    document.body.classList.add('previewing')
    window.scrollTo(0, 0)
    back.focus({ preventScroll: true })
    // On partially used sheets, don't open on an apparently empty page.
    const first = pages[0].querySelector('path')
    if (first.getBoundingClientRect().bottom > window.innerHeight) first.scrollIntoView({ block: 'center' })
  }

  return {mount, update, preview}
}
