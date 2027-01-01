import {colorDot} from './organization.js'

const number = new Intl.NumberFormat('de-DE')
const percent = new Intl.NumberFormat('de-DE', {style:'percent', maximumFractionDigits:1})

function summarize({places, boxes, categories}) {
  const locations = new Map(places.map(({id,name,color}) => [id, {id,name,color,boxes:0,count:0}]))
  const counts = new Map(categories.map(name => [name, 0]))
  let entries = 0, missing = 0, quantity = 0, unknown = 0, empty = 0
  for (const box of boxes) {
    const place = locations.get(box.loc)
    place.boxes++
    place.count += box.items.length
    if (!box.items.length) empty++
    for (const item of box.items) {
      entries++
      if (item.missing) missing++
      if (item.n == null) unknown++
      else quantity += item.n
      const name = item.category || ''
      counts.set(name, (counts.get(name) || 0) + 1)
    }
  }
  const byCategory = Array.from(counts, ([id, count]) => ({id, name:id || 'Ohne Kategorie', count}))
  const used = categories.filter(name => counts.get(name)).length
  return {entries, missing, quantity, unknown, empty, used, byPlace:[...locations.values()], byCategory}
}

export function openStatistics({inventory, mirrored, icon, escape, modal, back, handleDenial, download}) {
  const stats = summarize(inventory)
  const {entries, missing, quantity, unknown, empty, used} = stats
  const fmt = number.format
  const metric = (symbol, label, value, note) =>
    `<div><dt>${icon(symbol,16)}${label}</dt><dd>${value == null ? '–' : fmt(value)}
      <small>${note}</small></dd></div>`

  modal('Inventarstatistik', `<div class="stats">
    ${mirrored ? '<p class="chip">Hauptbestand mit Teständerungen</p>' : ''}
    <dl>
      ${metric('layers', 'Einträge', entries, fmt(missing) + ' vermisst')}
      ${metric('boxes', 'Stückzahl', entries && entries === unknown ? null : quantity, fmt(unknown) + ' ohne Menge')}
      ${metric('package', 'Kisten', inventory.boxes.length, fmt(empty) + ' leer')}
      ${metric('tag', 'Kategorien', inventory.categories.length, fmt(used) + ' genutzt')}
    </dl>
    ${missing ? '<small>Vermisste Einträge zählen mit.</small>' : ''}
    <div class="pair" role="group" aria-label="Inventar herunterladen">
      <button class="outline" type="button" data-report="xlsx">${icon('file-down',18)}Excel</button>
      <button class="outline" type="button" data-report="pdf">${icon('file-down',18)}PDF</button>
    </div>
    <p role="alert"></p>
    <div class="inline">
      <h3>Einträge nach</h3>
      <button type="button" class="link" data-empty aria-controls="stats-list" hidden></button>
    </div>
    <div class="box-mode" role="group" aria-label="Einträge gruppieren">
      <button type="button" data-group="byPlace" aria-controls="stats-list">${icon('map-pin',16)}Lagerort</button>
      <button type="button" data-group="byCategory" aria-controls="stats-list">${icon('tag',16)}Kategorie</button>
    </div>
    <ul id="stats-list"></ul>
  </div>`, back)

  const root = document.querySelector('#sheet .stats')
  const groups = root.querySelectorAll('[data-group]')
  const list = root.querySelector('ul')
  const toggle = root.querySelector('[data-empty]')
  let hideEmpty = false
  function show(group) {
    for (const button of groups) button.setAttribute('aria-pressed', button.dataset.group === group)
    const places = group === 'byPlace'
    const rows = stats[group].sort((a,b) => b.count - a.count || a.name.localeCompare(b.name, 'de', {numeric:true}))
    toggle.hidden = !entries || !rows.some(row => !row.count)
    toggle.textContent = hideEmpty ? 'Alle anzeigen' : 'Leere ausblenden'
    toggle.onclick = () => { hideEmpty = !hideEmpty; show(group) }
    list.setAttribute('aria-label', places ? 'Einträge pro Lagerort' : 'Einträge pro Kategorie')
    list.innerHTML = rows.filter(row => !hideEmpty || row.count).map(({id,name,color,count,boxes}) => {
      const share = entries ? percent.format(count / entries) : '–'
      const target = places ? 'Kisten anzeigen' : 'Gegenstände anzeigen'
      return `<li><button type="button" data-action="${places ? 'byplace' : 'bycategory'}" data-id="${escape(id)}"
        aria-label="${escape(name)}, ${fmt(count)} ${count === 1 ? 'Eintrag' : 'Einträge'}, ${share}. ${target}">
        <span>${colorDot(color)}${escape(name)}${places ? `<small>${fmt(boxes)} ${boxes === 1 ? 'Kiste' : 'Kisten'}</small>` : ''}</span>
        <span class="stats-share">${share}</span><b>${fmt(count)}</b>${icon('chevron-right',17)}
        <span class="stats-track"><progress aria-hidden="true" max="${entries || 1}" value="${count}"></progress></span>
      </button></li>`
    }).join('') || '<li class="hint">Noch keine Kategorien angelegt.</li>'
  }
  for (const button of groups) button.onclick = () => {
    if (button.getAttribute('aria-pressed') !== 'true') show(button.dataset.group)
  }
  show('byPlace')

  const reports = root.querySelectorAll('[data-report]')
  const error = root.querySelector('[role=alert]')
  for (const button of reports) button.onclick = async () => {
    if (button.disabled) return
    const format = button.dataset.report
    const label = [...button.childNodes]
    error.textContent = ''
    for (const action of reports) action.disabled = true
    button.textContent = 'Bitte warten …'
    try {
      const file = await download(format)
      if (!root.isConnected) return
      const link = document.createElement('a')
      const url = URL.createObjectURL(file)
      const now = new Date()
      const date = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map(n => String(n).padStart(2, '0')).join('-')
      link.href = url
      link.download = `Sortlist-${mirrored ? 'Testbestand' : 'Inventar'}-${date}.${format}`
      root.append(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 90000)
    } catch (err) {
      if (!handleDenial(err) && root.isConnected) {
        error.textContent = err.status ? err.message : 'Export fehlgeschlagen. Prüfe bitte die Verbindung.'
      }
    } finally {
      button.replaceChildren(...label)
      for (const action of reports) action.disabled = false
    }
  }
}
