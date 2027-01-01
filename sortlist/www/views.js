// Display hints only. These symbols never change an item's category or photo.
const symbols = [
  [/netzwerk|ethernet|router|rj.?45|patchkabel/i, 'plug', 'teal'],
  [/kabel|hdmi|audio|displayport/i, 'cable', 'blue'],
  [/werkzeug|schraub|zange|bohrer|ersatzteil/i, 'wrench', 'orange'],
  [/akku|batterie|strom|lade|netzteil/i, 'plug', 'green'],
  [/adapter|stecker|usb/i, 'usb', 'purple'],
  [/elektr|computer|lüfter|controller|speicher|ssd|cpu/i, 'cpu', 'blue'],
  [/foto|kamera/i, 'camera', 'pink'],
  [/büro|material|heft/i, 'folder-open', 'orange'],
  [/maus|tastatur|eingabe/i, 'keyboard', 'teal']
]
function motif(text, fallback) {
  const match = symbols.find(([pattern]) => pattern.test(text))
  return match ? [match[1], match[2]] : [fallback, 'blue']
}

export function emblem(text, icon, fallback = 'tag') {
  const [name, tone] = motif(text, fallback)
  return `<span class="itemicon tint-${tone}">${icon(name,21)}</span>`
}

export function boxIllustration(box, icon) {
  const [name, tone] = box.items.length ? motif(box.name, 'package') : ['package-open','slate']
  return `<div class="bin-art tint-${tone}" aria-hidden="true">
    <svg viewBox="0 0 160 120">
      <use href="#tote"/>
      <g class="tote-lid"><use href="#lid"/></g>
    </svg>
    <div>${icon(name,24)}</div>
  </div>`
}

// Limit motion to deliberate interactions. Background sync and quantity changes
// also rebuild the DOM and must never replay a page entrance.
export function reveal(element, distance = 6) {
  if (!element?.animate || matchMedia('(prefers-reduced-motion: reduce)').matches) return
  element.animate([{opacity:.55,transform:`translateY(${distance}px)`},{opacity:1,transform:'none'}],
    {duration:185, easing:'cubic-bezier(.15,.7,.25,1)'})
}

export function feedback(root, key, action) {
  const button = root.querySelector(`[data-action="${action}"][data-key="${key}"]`)
  if (!button) return
  if (action === 'favorite') {
    button.focus({preventScroll:true})
    button.classList.add('star-changed')
  } else {
    const number = button.parentElement.querySelector('[data-action="item"]')
    number.classList.add('amount-changed')
  }
}

// Slide the highlight between the real button positions, including translated
// or unusually long labels. Only the decoration moves, never the hit target.
export function changeTab(group, update) {
  const selector='[aria-pressed=true],[aria-current=page]'
  const previous=document.querySelector(group)?.querySelector(selector)?.getBoundingClientRect()
  update()
  const current=document.querySelector(group)?.querySelector(selector)
  if (!previous?.width || !current?.animate || matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const next=current.getBoundingClientRect()
  if (!next.width || next.left===previous.left) return
  current.style.setProperty('--shift', (previous.left-next.left)+'px')
  current.style.setProperty('--scale', previous.width/next.width)
  current.classList.add('tab-arrival')
}
