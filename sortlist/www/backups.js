export function openBackups({icon, escape, modal, back, close, toast, handleDenial, mirrored,
                             list, create, link, restore, apply, version}) {
  const sheet = document.querySelector('#sheet')
  const date = seconds => new Date(seconds * 1000).toLocaleString('de-DE', {dateStyle:'medium',timeStyle:'medium'})
  const size = bytes => (bytes / (1024 * 1024)).toLocaleString('de-DE', {maximumFractionDigits:2}) + ' MB'
  const labels = {auto:'Automatisch', manual:'Manuell', before:'Vor Wiederherstellung'}
  const scope = mirrored ? 'Teständerungen' : 'Bestand'
  const error = message => { sheet.querySelector('#error').textContent = message }

  function show({entries, warning}) {
    modal('Datensicherungen', `<div class="backup-list">
      <h3><span class="itemicon tint-blue">${icon('archive',22)}</span>Täglich mit Fotos</h3>
      ${mirrored ? '<p class="hint">Hier sicherst du nur Teständerungen und eigene Testfotos. Daten und Fotos der Haupt-App bleiben dort.</p>' : ''}
      <details class="cable-details">
        <summary>${icon('info',17)}Welche Kopien bleiben erhalten?${icon('chevron-down',17)}</summary>
        <p class="hint">Sortlist behält bis zu sieben Tagessicherungen, drei manuelle Stände und die letzte Kopie vor einer Wiederherstellung. Nach spätestens 14 Tagen entfernt Sortlist die Kopien. Der Papierkorb bleibt außen vor.</p>
      </details>
      <p class="hint">Die Kopien liegen in dieser App. Bewahre Downloads mit persönlichen Daten geschützt auf.</p>
      ${warning ? '<p class="danger" role="alert">'+escape(warning)+'</p>' : ''}
      <button id="backup-create" class="primary wide">${icon('save',18)}Jetzt sichern</button>
      ${entries.map(entry=>`<section class="backup-row">
        <h3>${escape(date(entry.created))}</h3>
        <p class="hint">${labels[entry.kind]} · ${size(entry.size)}</p>
        <div class="pair">
          <a class="outline" download href="${escape(link(entry.id))}">${icon('download',16)}Download</a>
          <button class="outline" data-restore="${escape(entry.id)}">Wiederherstellen</button>
        </div>
      </section>`).join('') || '<p class="hint">Noch keine Sicherung vorhanden.</p>'}
    </div>`, back)
    const button = sheet.querySelector('#backup-create')
    button.onclick = async () => {
      button.disabled = true
      button.textContent = 'Sicherung läuft …'
      try {
        const saved = await create()
        if (button.isConnected) show(saved)
      } catch (err) {
        if (!button.isConnected || handleDenial(err)) return
        error(err.status ? err.message : 'Sicherung nicht bestätigt. Bitte prüfe die Liste erneut.')
        button.disabled = false
        button.textContent = 'Erneut versuchen'
      }
    }
    for (const btn of sheet.querySelectorAll('[data-restore]')) {
      btn.onclick = () => {
        if (!button.disabled) confirmRestore(entries.find(e => e.id === btn.dataset.restore))
      }
    }
  }

  function confirmRestore(entry) {
    modal('Stand wiederherstellen?', `<div class="backup-list">
      <h3>${escape(date(entry.created))} · ${labels[entry.kind]}</h3>
      <p>${mirrored ? 'Du ersetzt deine Teständerungen für alle Testgeräte. Die Haupt-App bleibt unverändert.' :
        'Du ersetzt den aktuellen Bestand einschließlich Fotos auf allen Geräten dieser App.'}</p>
      <p>Sortlist sichert vorher automatisch den aktuellen Stand. Spätere Änderungen gehen in der wiederhergestellten Ansicht verloren.</p>
      <button class="primary warn wide" id="restore-confirm">${scope} wiederherstellen</button>
      <button class="outline wide" id="restore-cancel">Abbrechen</button>
    </div>`, load)
    const cancel = sheet.querySelector('#restore-cancel')
    const confirm = sheet.querySelector('#restore-confirm')
    cancel.onclick = load
    confirm.onclick = async () => {
      confirm.disabled = cancel.disabled = true
      confirm.textContent = 'Wird wiederhergestellt …'
      try {
        const result = await restore(entry.id, version)
        apply(result.inventory)
        close()
        toast('Sicherung wiederhergestellt')
      } catch (err) {
        if (handleDenial(err)) return
        if (!confirm.isConnected) return
        confirm.remove()
        cancel.disabled = false
        cancel.textContent = 'Schließen'
        cancel.onclick = close
        error(err.status ? err.message : 'Wiederherstellung nicht bestätigt. Bitte lade den Bestand neu.')
      }
    }
  }

  async function load() {
    modal('Datensicherungen', '<p id="backup-loading" class="hint">Sicherungen laden …</p>', back)
    const waiting = sheet.querySelector('#backup-loading')
    try {
      const result = await list()
      if (waiting.isConnected) show(result)
    } catch (err) {
      if (!waiting.isConnected || handleDenial(err)) return
      waiting.textContent = err.status ? err.message : 'Sicherungen sind gerade nicht erreichbar.'
    }
  }
  load()
}
