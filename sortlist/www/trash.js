import {readTrash} from './api.js'
import {createMatcher} from './search.js'

const kinds = {item: ['layers', 'Gegenstand'], box: ['package', 'Kiste'], place: ['map-pin', 'Lagerort']}
const date = new Intl.DateTimeFormat('de-DE', {day:'2-digit', month:'2-digit', year:'numeric',
  hour:'2-digit', minute:'2-digit'})
const label = entry => [entry.code, entry.name].filter(Boolean).join(' · ')

// Only request archived names and details while the trash is open.
export function createTrash({icon, escape, modal, confirmDialog, select, write, handleDenial,
                             inventory, busy, cableDescription}) {
  let timer
  function stop() { clearTimeout(timer) }

  function row(entry, serverTime) {
    const [symbol, kind] = kinds[entry.kind]
    const expires = date.format(entry.expires_at * 1000)
    const details = [kind, entry.n == null ? '' : entry.n + ' Stück', entry.parent_label, entry.category,
      cableDescription(entry), entry.note].filter(Boolean).join(' · ')
    const urgent = entry.expires_at - serverTime < 86400
    return `<article class="bin-entry">
      <span class="itemicon tint-blue">${icon(symbol,20)}</span>
      <div><b>${escape(label(entry))}</b>
        <small>${escape(details)}</small>
        <small class="${urgent?'danger':''}">Endgültige Löschung am ${escape(expires)} Uhr</small>
      </div>
      <div class="bin-actions">
        <button class="link" data-restore="${entry.id}">${icon('archive-restore',17)}Wiederherstellen</button>
        <button class="icon danger" data-purge="${entry.id}" title="Endgültig löschen"
          aria-label="${escape(label(entry))} endgültig löschen">${icon('trash-2',17)}</button>
      </div>
    </article>`
  }

  function restore(entry) {
    const save = target => write('POST', 'trash/'+entry.id+'/restore', target, null, id => {
      const code = entry.kind === 'box' && inventory().boxes.find(box => box.id === id)?.code
      const change = code && code !== entry.code ? ' als '+code : ''
      open(label(entry)+change+' wiederhergestellt')
    })
    const db = inventory()
    const item = entry.kind === 'item'
    const parents = item ? db.boxes : db.places
    if (entry.kind === 'place' || parents.some(parent => parent.id === entry.parent)) {
      save({})
      return
    }

    // Never choose a different box or location without an explicit selection.
    const options = parents.map(p => [p.id, item ? [p.code,p.name].filter(Boolean).join(' · ') : p.name])
    const target = item ? 'Kiste' : 'Lagerort'
    const message = item ? 'Die ursprüngliche Kiste fehlt.' : 'Der ursprüngliche Lagerort fehlt.'
    modal('Wiederherstellen', `<b>${escape(label(entry))}</b><p class="hint">${message}</p>
      ${options.length ? `<form id="restore-target">
        <label>${target}${select('target', [['', 'Bitte wählen …'], ...options], '')}</label>
        <button class="primary wide" type="submit" disabled>Wiederherstellen</button>
      </form>` : '<p>Stelle zuerst eine Kiste wieder her oder lege eine neue an.</p>'}`, () => open())
    const form = document.getElementById('restore-target')
    if (!form) return
    const field = form.elements.namedItem('target')
    field.onchange = () => { form.querySelector('button').disabled = !field.value }
    form.onsubmit = event => {
      event.preventDefault()
      if (field.value && !busy()) save(item ? {box: field.value} : {loc: Number(field.value)})
    }
  }

  function remove(entry) {
    confirmDialog('Endgültig löschen?', '„'+label(entry)+'“ wird sofort gelöscht. Das lässt sich nicht rückgängig machen.',
      'Endgültig löschen', () => write('DELETE','trash/'+entry.id,undefined,null,
        () => open('Eintrag endgültig gelöscht')), () => open())
  }

  async function open(message = '') {
    modal('Papierkorb', '<div id="trash" aria-busy="true">Papierkorb wird geladen …</div>')
    const root = document.getElementById('trash')
    let data
    try {
      data = await readTrash()
    } catch (error) {
      if (!root.isConnected || handleDenial(error)) return
      root.removeAttribute('aria-busy')
      root.innerHTML = '<p>Der Papierkorb ist gerade nicht erreichbar.</p><button class="link">Erneut versuchen</button>'
      root.querySelector('button').onclick = () => open()
      return
    }
    if (!root.isConnected) return
    const {entries, server_time} = data
    root.removeAttribute('aria-busy')
    root.innerHTML = `${message ? `<div class="bin-notice" role="status">${icon('circle-check',18)}<span>${escape(message)}</span></div>` : ''}
      ${entries.length ? `<p class="bin-hint">Nach 30 Tagen löscht Sortlist die Einträge samt Fotos endgültig.</p>
        ${entries.length > 4 ? `<label class="search">${icon('search',19)}<input type="search" autocomplete="off" placeholder="Papierkorb durchsuchen" aria-label="Papierkorb durchsuchen"></label>
          <p role="status" class="hint" hidden>Keine Treffer im Papierkorb.</p>` : ''}
        ${entries.map(entry => row(entry, server_time)).join('')}` :
        `<div class="bin-empty">${icon('trash-2',34)}<h3>Der Papierkorb ist leer</h3>
        <p>Gelöschte Einträge bleiben hier 30 Tage lang verfügbar.</p></div>`}`
    const filter = root.querySelector('input[type=search]')
    if (filter) {
      const rows = root.querySelectorAll('.bin-entry')
      filter.oninput = () => {
        const match = createMatcher(filter.value)
        let found = 0
        entries.forEach((entry,i) => {
          rows[i].hidden = !match(label(entry),entry.parent_label,entry.category,entry.note,kinds[entry.kind][1])
          if (!rows[i].hidden) found++
        })
        root.querySelector('p[role=status]').hidden = found !== 0
      }
    }
    root.onclick = event => {
      const button = event.target.closest('button')
      if (!button || busy()) return
      const {restore: id, purge} = button.dataset
      const entry = entries.find(e => e.id === Number(id || purge))
      if (entry) id ? restore(entry) : remove(entry)
    }
    // Entries are newest first. Even a tab left open must lose expired rows.
    if (entries.length) {
      const delay = (entries.at(-1).expires_at - server_time) * 1000
      timer = setTimeout(() => {
        if (root.isConnected && !busy()) open()
      }, Math.max(1000, Math.min(delay, 2_000_000_000)))
    }
  }
  return {open, stop}
}
