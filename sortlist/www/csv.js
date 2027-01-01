export function openCsv({icon, escape, modal, back, download, downloadSource, preview, commit,
                         apply, handleDenial, close, toast}) {
  const sheet = document.getElementById('sheet')
  const error = message => { sheet.querySelector('#error').textContent = message }

  function choose() {
    modal('CSV-Sicherung', `<div class="about">
      <h3><span class="itemicon tint-blue">${icon('file-down',22)}</span>Bestand sichern</h3>
      <p>Sortlist CSV v1 enthält Lagerorte, Kisten, Gegenstände und Mengen.
        Fotos, Farben, Stapel und Papierkorb sind ausgenommen.</p>
      ${downloadSource ? `<button class="primary wide" id="csv-source">${icon('file-down',18)}Hauptbestand sichern</button>
        <button class="outline wide" id="csv-save">${icon('file-down',18)}Testbestand sichern</button>
        <p>Nur der Testbestand enthält deine Teständerungen.</p>`
        : `<button class="primary wide" id="csv-save">${icon('file-down',18)}CSV speichern</button>`}
      <div class="sect"><h3><span class="itemicon tint-teal">${icon('folder-open',22)}</span>Bestand einlesen</h3></div>
      <p>${downloadSource ? 'Der Import ergänzt nur den geöffneten Testbestand.' :
        'Prüfe die Vorschau, bevor du den Import bestätigst.'} Bestehende Einträge bleiben erhalten.</p>
      <input type="file" id="csv-file" accept=".csv,text/csv" hidden>
      <button class="outline wide" id="csv-choose">${icon('folder-open',18)}CSV auswählen</button>
    </div>`, back)
    const save = sheet.querySelector('#csv-save')
    const source = sheet.querySelector('#csv-source')
    const file = sheet.querySelector('#csv-file')
    const pick = sheet.querySelector('#csv-choose')

    async function run(button, task) {
      if (save.disabled) return
      error('')
      const label = [...button.childNodes]
      button.textContent = button === pick ? 'CSV wird geprüft …' : 'CSV wird erstellt …'
      save.disabled = pick.disabled = true
      if (source) source.disabled = true
      try {
        await task()
      } catch (err) {
        if (save.isConnected && !handleDenial(err)) {
          error(err.status ? err.message : 'CSV konnte nicht verarbeitet werden. Bitte prüfe die Verbindung.')
        }
      } finally {
        button.replaceChildren(...label)
        save.disabled = pick.disabled = false
        if (source) source.disabled = false
      }
    }

    const store = (button, getBlob, prefix) => run(button, async () => {
      const blob = await getBlob()
      if (!save.isConnected) return
      const link = document.createElement('a')
      const now = new Date()
      const date = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map(n => String(n).padStart(2, '0')).join('-')
      const url = URL.createObjectURL(blob)
      link.href = url
      link.download = 'Sortlist-' + prefix + date + '.csv'
      sheet.append(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 90000)
    })
    save.onclick = () => store(save, download, source ? 'Testbestand-' : '')
    if (source) source.onclick = () => store(source, downloadSource, 'Hauptbestand-')
    pick.onclick = () => file.click()
    file.onchange = () => {
      const selected = file.files[0]
      file.value = ''
      if (!selected) return
      if (!/\.csv$/i.test(selected.name)) return error('Bitte wähle eine CSV-Datei.')
      if (selected.size > 8 * 1024 * 1024) return error('Die CSV darf höchstens 8 MiB groß sein.')
      run(pick, async () => {
        const result = await preview(selected)
        if (pick.isConnected) confirmImport(selected, result)
      })
    }
  }

  function confirmImport(file, {places, boxes, items, skipped, starter, version}) {
    const more = places + boxes + items > 0
    modal('CSV-Vorschau', `<div class="about">
      <p class="hint">${escape(file.name)}</p>
      <h3>${more ? 'Diese Einträge kommen hinzu' : 'Alles bereits vorhanden'}</h3>
      <p>${places} ${places === 1 ? 'Lagerort' : 'Lagerorte'} · ${boxes} ${boxes === 1 ? 'Kiste' : 'Kisten'}
        · ${items} ${items === 1 ? 'Gegenstand' : 'Gegenstände'}</p>
      ${skipped ? `<p>${skipped === 1 ? '1 identischer Gegenstand bleibt' : skipped + ' identische Gegenstände bleiben'} unverändert.</p>` : ''}
      ${starter ? '<p>Die zehn leeren Startkisten werden durch die Kisten der Datei ersetzt.</p>' : ''}
      ${!starter && items ? '<p>Bei abweichender Menge oder anderen Details entsteht ein weiterer Eintrag.</p>' : ''}
      ${boxes ? '<p>Die neuen Kisten erhalten neue QR-Codes.</p>' : ''}
      ${more ? '<button class="primary wide" id="csv-confirm">Jetzt importieren</button>' : ''}
      <button class="outline wide" id="csv-cancel">${more ? 'Abbrechen' : 'Zurück'}</button>
    </div>`, choose)
    const cancel = sheet.querySelector('#csv-cancel')
    cancel.onclick = choose
    if (!more) return
    const confirm = sheet.querySelector('#csv-confirm')
    confirm.onclick = async () => {
      if (confirm.disabled) return
      confirm.disabled = cancel.disabled = true
      confirm.textContent = 'Import läuft …'
      try {
        const result = await commit(file, version)
        apply(result.inventory)
        close()
        toast('CSV importiert')
      } catch (err) {
        if (!confirm.isConnected || handleDenial(err)) return
        // A dropped response may still mean success. Require a fresh preview.
        confirm.remove()
        cancel.disabled = false
        cancel.textContent = 'Zurück zur Dateiauswahl'
        error(err.status ? err.message : 'Import nicht bestätigt. Bitte prüfe deinen Bestand.')
      }
    }
  }
  choose()
}
