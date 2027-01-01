const number = new Intl.NumberFormat('de-DE')

function summarize({places, boxes, categories}) {
  const locations = new Map(places.map(p => [p.id, {name:p.name, boxes:0, count:0}]))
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
  const byCategory = Array.from(counts, ([name, count]) => ({name:name || 'Ohne Kategorie', count}))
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
    <h3>Verteilung der Einträge</h3>
    <div class="box-mode" role="group" aria-label="Einträge gruppieren">
      <button type="button" data-group="byPlace">${icon('map-pin',16)}Lagerort</button>
      <button type="button" data-group="byCategory">${icon('tag',16)}Kategorie</button>
    </div>
    <ul></ul>
  </div>`, back)

  const root = document.querySelector('#sheet .stats')
  const groups = root.querySelectorAll('[data-group]')
  const list = root.querySelector('ul')
  function show(group) {
    for (const button of groups) button.setAttribute('aria-pressed', button.dataset.group === group)
    const rows = stats[group].sort((a,b) => b.count - a.count || a.name.localeCompare(b.name, 'de', {numeric:true}))
    list.setAttribute('aria-label', group === 'byPlace' ? 'Einträge pro Lagerort' : 'Einträge pro Kategorie')
    list.innerHTML = rows.map(({name,count,boxes}) => `<li>
      <span>${escape(name)}${boxes == null ? '' : `<small>${fmt(boxes)} ${boxes === 1 ? 'Kiste' : 'Kisten'}</small>`}</span>
      <b>${fmt(count)}</b>
      <progress aria-hidden="true" max="${entries || 1}" value="${count}"></progress>
    </li>`).join('') || '<li>Noch keine Kategorien angelegt.</li>'
  }
  for (const button of groups) button.onclick = () => show(button.dataset.group)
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
