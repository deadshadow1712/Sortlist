// Coordinates belong to the full, uncropped box photo, regardless of screen size.
export async function openOverview({box, version, icon, escape, modal, back, handleDenial,
                                    load, save, editBox, editItem}) {
  const title = 'Draufsicht · ' + box.code
  if (typeof box.img !== 'string') {
    modal(title, `<p class="hint">Fotografiere die geöffnete Kiste von oben. Auf dem Kistenfoto kannst du anschließend Gegenstände markieren.</p>
      <button class="primary wide" id="overview-photo">${icon('image-plus')}Kistenfoto hinzufügen</button>`, back)
    document.querySelector('#overview-photo').onclick = editBox
    return
  }

  let editing = false, saved, draft
  modal(title, '<section class="box-overview"><p class="hint" role="status">Draufsicht laden …</p></section>',
    () => editing ? view() : back())
  const root = document.querySelector('.box-overview')
  const image = new Image()
  image.alt = 'Kiste ' + box.code + ' von oben'
  image.draggable = false
  image.src = box.img
  function problem(message) {
    root.innerHTML = `<p role="alert"></p><button class="outline wide" data-action="refresh">${icon('refresh-cw',17)}Bestand neu laden</button>`
    root.querySelector('p').textContent = message
    editing = false
  }
  try {
    const [data] = await Promise.all([load(), image.decode()])
    if (!root.isConnected) return
    if (version !== data.version) return problem('Der Bestand hat sich geändert. Öffne die Kiste nach dem Neuladen erneut.')
    saved = new Map(data.markers.map(marker => [marker.item, marker]))
  } catch (error) {
    if (!root.isConnected || handleDenial(error)) return
    return problem(error.status ? error.message : 'Das Foto oder die Markierungen konnten nicht geladen werden.')
  }

  root.innerHTML = `<div class="overview-map">
      <button class="overview-place" aria-label="Position setzen. Mit den Pfeiltasten verschieben." hidden></button>
      <div class="overview-pins"></div>
    </div><div class="overview-tools"></div>`
  const map = root.querySelector('.overview-map')
  map.prepend(image)
  map.style.setProperty('--photo-ratio', image.naturalWidth / image.naturalHeight)
  const target = map.querySelector('.overview-place')
  const pins = map.querySelector('.overview-pins')
  const tools = root.querySelector('.overview-tools')
  function draw(selected) {
    pins.replaceChildren()
    const legend = tools.querySelector('.overview-legend')
    box.items.forEach(({id, name, n}, i) => {
      const point = draft.get(id)
      if (!point) return
      const pin = document.createElement('button')
      pin.className = 'overview-pin'
      pin.dataset.item = id
      pin.title = name
      pin.setAttribute('aria-label', (i + 1) + ' · ' + name)
      pin.innerHTML = `<b>${i + 1}</b>`
      pin.style.left = `clamp(16px, ${100 * point.x}%, 100% - 16px)`
      pin.style.top = `clamp(16px, ${100 * point.y}%, 100% - 16px)`
      if (editing) {
        pin.setAttribute('aria-pressed', id === selected)
        pin.onclick = () => {
          tools.querySelector('select').value = id
          update()
        }
      } else {
        const row = document.createElement('button')
        row.innerHTML = `<b>${i + 1}</b><span>${escape(name)}</span>${n == null ? '' : '<small>× ' + n + '</small>'}${icon('chevron-right',17)}`
        row.onclick = pin.onclick = () => editItem(id)
        legend.append(row)
      }
      pins.append(pin)
    })
  }
  function view() {
    editing = false
    draft = new Map(saved)
    target.hidden = true
    if (!box.items.length) {
      tools.innerHTML = '<p class="hint">Lege zuerst Gegenstände in dieser Kiste an.</p><button class="outline wide">Zur Kiste</button>'
      tools.querySelector('button').onclick = back
      return
    }
    tools.innerHTML = saved.size ? `<div class="inline">
        <strong>${saved.size} von ${box.items.length} markiert</strong>
        <button class="link">${icon('pencil',16)}Bearbeiten</button></div>
        <div class="overview-legend"></div>` :
      `<p class="hint">Markiere Gegenstände auf dem Foto, um sie später mit einem Tipp zu öffnen.</p>
        <button class="primary wide">${icon('map-pin',18)}Gegenstände markieren</button>`
    tools.querySelector('button').onclick = edit
    draw()
  }
  function edit() {
    editing = true
    tools.innerHTML = `<div class="overview-choice">
        <div class="select"><select aria-label="Gegenstand auswählen"></select>${icon('chevron-down',17)}</div>
        <button class="outline danger" id="overview-remove" aria-label="Markierung entfernen" title="Markierung entfernen">${icon('trash-2',17)}</button>
      </div>
      <p class="hint" role="status"></p>
      <div class="pair"><button class="outline">Abbrechen</button><button class="primary" id="overview-save">Speichern</button></div>`
    const choice = tools.querySelector('select')
    for (const item of box.items) choice.add(new Option('', item.id))
    choice.value = (box.items.find(item => !draft.has(item.id)) || box.items[0]).id
    choice.onchange = update
    tools.querySelector('#overview-remove').onclick = () => {
      draft.delete(Number(choice.value))
      update()
    }
    tools.querySelector('.pair .outline').onclick = view
    tools.querySelector('#overview-save').onclick = async () => {
      root.inert = true
      try {
        const result = await save([...draft.values()], version)
        if (!root.isConnected) return
        version = result.inventory.version
        saved = draft
        view()
      } catch (error) {
        if (!root.isConnected || handleDenial(error)) return
        problem(error.status ? error.message : 'Speichern nicht bestätigt. Bitte prüfe die Draufsicht nach dem Neuladen.')
      } finally {
        root.inert = false
      }
    }
    target.hidden = false
    update()
  }
  function update() {
    const choice = tools.querySelector('select')
    const selected = Number(choice.value)
    box.items.forEach(({id, name}, i) => {
      choice.options[i].text = (i + 1) + ' · ' + name + (draft.has(id) ? ' ✓' : '')
    })
    tools.querySelector('[role=status]').textContent = draft.has(selected)
      ? 'Tippe zum Verschieben ins Foto oder wähle den nächsten Gegenstand.'
      : 'Tippe im Foto auf die Position des ausgewählten Gegenstands.'
    tools.querySelector('#overview-remove').disabled = !draft.has(selected)
    tools.querySelector('#overview-save').disabled = draft.size === saved.size &&
      [...draft].every(([id, point]) => point === saved.get(id))
    draw(selected)
  }
  const clamp = value => Math.max(0, Math.min(1, value))
  function position(x, y) {
    const item = Number(tools.querySelector('select').value)
    draft.set(item, {item, x:clamp(x), y:clamp(y)})
    update()
  }
  target.onclick = event => {
    const rect = image.getBoundingClientRect()
    if (event.detail === 0) position(.5, .5)
    else position((event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height)
  }
  target.onkeydown = event => {
    const step = {ArrowLeft:[-.02,0],ArrowRight:[.02,0],ArrowUp:[0,-.02],ArrowDown:[0,.02]}[event.key]
    if (!step) return
    event.preventDefault()
    const {x,y} = draft.get(Number(tools.querySelector('select').value)) || {x:.5, y:.5}
    position(x + step[0], y + step[1])
  }
  view()
}
