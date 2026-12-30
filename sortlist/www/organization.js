import { placeColors } from './labels.js'

const colorNames = {blue:'Blau', teal:'Türkis', green:'Grün', yellow:'Gelb',
  orange:'Orange', red:'Rot', purple:'Violett', pink:'Rosa'}

export function colorDot(color) {
  if (!Object.hasOwn(placeColors, color)) return ''
  return `<svg class="place-dot" viewBox="0 0 16 16" role="img" aria-label="${colorNames[color]}">
    <circle cx="8" cy="8" r="7" fill="${placeColors[color]}"/></svg>`
}

export function colorPicker(selected = '') {
  return `<fieldset class="place-colors"><legend>Farbe für Lagerort und Etiketten</legend>
    <div>${['', ...Object.keys(placeColors)].map(color => {
      const label = colorNames[color] || 'Ohne Farbe'
      return `<label title="${label}"><input type="radio" name="color" value="${color}"
        aria-label="${label}" ${color === selected ? 'checked' : ''}>
        ${colorDot(color) || '<span aria-hidden="true">∕</span>'}</label>`
    }).join('')}</div></fieldset>`
}

const stackKey = name => name.trim().normalize('NFC').toLocaleLowerCase('de')

export function setupStack(form, boxes) {
  const {loc, stack, position} = form.elements
  const names = new Map()
  function suggestions() {
    names.clear()
    for (const b of boxes) {
      if (b.loc !== Number(loc.value) || !b.stack) continue
      const key = stackKey(b.stack)
      if (!names.has(key) || names.get(key).position < b.position) names.set(key, b)
    }
    stack.list.replaceChildren(...Array.from(names.values(), b => new Option(b.stack, b.stack)))
  }
  suggestions()
  loc.addEventListener('change', () => {
    stack.value = position.value = ''
    suggestions()
  })
  stack.addEventListener('change', () => {
    const key = stackKey(stack.value)
    if (!key) position.value = ''
    else if (!position.value) {
      const highest = names.get(key)?.position || 0
      if (highest < 999) position.value = highest + 1
    }
  })
}

export function createOrganization({inventory, icon, escape, modal, select, write, detail, title, loc}) {
  function stacks(place) {
    const groups = new Map()
    for (const b of inventory().boxes) {
      if (b.loc !== place.id) continue
      const key = stackKey(b.stack || '')
      if (!groups.has(key)) groups.set(key, [])
      groups.get(key).push(b)
    }
    // A stack is read as seen from the front. Position 1 stays at the bottom.
    const keys = [...groups.keys()].sort((a,b) => Number(!a) - Number(!b) || a.localeCompare(b,'de',{numeric:true}))
    modal('Stapelansicht', `<h3>${colorDot(place.color)}${escape(place.name)}</h3>
      <p class="hint">Position 1 ist ganz unten. Über den Stift kannst du eine Kiste einem Stapel zuordnen.</p>
      ${keys.map(key => {
        const boxes = groups.get(key)
        if (key) boxes.sort((a,b) => b.position - a.position)
        return `<section class="stack-group"><h3>${key ? escape(boxes[0].stack) : 'Ohne Stapel'}</h3>
          ${boxes.map(b => `<div>
            <button data-action="box" data-id="${b.id}">
              ${key ? `<span aria-label="Position ${b.position}">${b.position}</span>` : ''}
              <b>${b.code}</b>${escape(title(b))}
            </button>
            <button class="icon" data-action="edit-stack" data-id="${b.id}" aria-label="Stapel für ${b.code} bearbeiten">${icon('pencil',17)}</button>
          </div>`).join('')}</section>`
      }).join('')}`)
  }

  function move(source) {
    const targets = inventory().boxes.filter(b => b.id !== source.id)
    const options = targets.map(b => [b.id, [b.code, b.name, loc(b)].filter(Boolean).join(' · ')])
    modal('Umpacken', `<form id="move-items">
      <label>Zielkiste${select('target', [['','Kiste auswählen'], ...options], '')}</label>
      <div class="inline"><b>Aus ${source.code}</b><button type="button" class="link">Alle auswählen</button></div>
      <div class="move-list">${source.items.map(a => `<label>
        <input type="checkbox" name="items" value="${a.id}">
        ${typeof a.thumb === 'string' ? `<img src="${escape(a.thumb)}" loading="lazy" alt="">` : ''}
        <span>${escape(a.name)}<small>${escape([a.n == null ? 'Ohne Menge' : a.n + ' Stück',
          a.missing ? 'Vermisst' : '', a.category, a.note].filter(Boolean).join(' · '))}</small></span>
      </label>`).join('')}</div>
      <button type="submit" class="primary wide" disabled>Einträge umpacken</button>
    </form>`, () => detail(source.id))
    const form = document.querySelector('#move-items')
    const all = form.querySelector('button[type=button]')
    const save = form.querySelector('button[type=submit]')
    const inputs = [...form.querySelectorAll('input[name=items]')]
    const selected = () => source.items.filter((_,i) => inputs[i].checked)
    function update() {
      const n = selected().length
      const target = targets.find(b => b.id === form.elements.target.value)
      all.textContent = n === inputs.length ? 'Auswahl aufheben' : 'Alle auswählen'
      save.disabled = !n || !target || n > 1000
      const count = n === 1 ? '1 Eintrag' : n + ' Einträge'
      save.textContent = n > 1000 ? 'Höchstens 1000 Einträge auswählen' :
        count + (target ? ' nach ' + target.code : '') + ' umpacken'
    }
    all.onclick = () => {
      const check = !inputs.every(input => input.checked)
      for (const input of inputs) input.checked = check
      update()
    }
    form.onchange = update
    form.onsubmit = event => {
      event.preventDefault()
      if (save.disabled) return
      const items = selected().map(({id,rev}) => ({id,rev}))
      const target = form.elements.target.value
      const request = write('POST','items/move',{source:source.id,target,items},null,id => detail(id))
      if (request) {
        form.inert = true
        request.finally(() => { form.inert = false })
      }
    }
  }
  return {stacks, move}
}
