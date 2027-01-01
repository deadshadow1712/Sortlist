// Recognition only proposes fields. The normal item form validates and saves the draft.
export const microphoneIcon = '<svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M9 22h6"/></svg>'

const small = 'null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn'.split(' ')
const numbers = new Map(small.map((word,i)=>[word,i]))
for (const word of ['ein','eine','einen']) numbers.set(word,1)
for (const [i,tens] of 'zwanzig dreißig vierzig fünfzig sechzig siebzig achtzig neunzig'.split(' ').entries()) {
  numbers.set(tens,(i+2)*10)
  for (let n=1;n<10;n++) numbers.set((n===1?'ein':small[n])+'und'+tens,(i+2)*10+n)
}
numbers.set('hundert',100)
numbers.set('einhundert',100)
const numeric = token => /^\d+$/.test(token) ? token : numbers.get(token.toLowerCase())

function label(text) {
  // German dictation can split a printed label into letters and spoken digits.
  const tokens = text.replace(/([a-z])(\d)/gi,'$1 $2').toLowerCase().split(/[\s-]+/)
  const index = tokens.findIndex(t=>numeric(t) != null)
  if (index <= 0) return ''
  const prefix = tokens.slice(0,index).join('').toUpperCase()
  const digits = tokens.slice(index).map(numeric)
  if (!/^[A-Z]+$/.test(prefix) || digits.some(n=>n == null)) return ''
  const number = Number(digits.join(''))
  return number > 0 && number <= 99999 ? prefix + String(number).padStart(2,'0') : ''
}

export function parseSpeech(text) {
  let name = text.trim().replace(/\s+/g,' ').replace(/[.!?]+$/,'')
    .replace(/^(?:bitte )?(?:füge|füg|lege|leg|packe|pack|erfasse) (?:bitte )?/i,'')
  const ending = /[, ]+(?:hinzu|hinein|rein|hinzufügen)$/i
  const command = ending.test(name)
  name = name.replace(ending,'')
  // null means no destination was spoken. An unclear destination must be
  // selected explicitly instead of silently falling back to the current box.
  let code = null
  const separator = /[, ]+(?:(?:in|zu|zur|zum|nach) (?:die |der )?(?:kiste |box )?|kiste |box )/gi
  const dest = [...name.matchAll(separator)].at(-1)
  if (dest) {
    const target = name.slice(dest.index + dest[0].length)
    const printed = label(target)
    if (command || printed || /kiste|box/i.test(dest[0]) || /\d$/.test(target)) {
      name = name.slice(0,dest.index)
      code = printed
    }
  }
  let n = 1
  const amount = /^(\d+|[a-zäöüß]+)(?:\s*[x×]|mal)?\s+(?:stück\s+)?/i.exec(name)
  if (amount && numeric(amount[1]) != null) {
    n = Number(numeric(amount[1]))
    name = name.slice(amount[0].length)
  }
  return {name:name.trim(),n,code}
}

export function openSpeech({boxes,box,icon,escape,modal,back,apply}) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
  const example = 'Füge drei HDMI-Kabel zu '+box.code+' hinzu.'
  modal('Spracheingabe', `<form id="speech-form">
    ${Recognition ? `<div>
      <button type="button" class="outline wide" id="speech-mic" aria-describedby="speech-privacy">${microphoneIcon}Diktieren</button>
      <p class="hint" id="speech-privacy">Dein Browser kann die Aufnahme an seinen Sprachdienst senden.</p>
    </div>` : ''}
    <div>
      <label>Satz<textarea rows="2" name="sentence" maxlength="240" placeholder="${escape(example)}"></textarea></label>
      <p class="hint">Du kannst auch das Mikrofon deiner Tastatur nutzen oder tippen.</p>
      <p role="status"></p>
    </div>
    <div class="speech-preview">
      <label>Stückzahl<input name="quantity" type="number" min="0" max="99999" required inputmode="numeric"></label>
      <label>Kiste<div class="select"><select name="target" required>
        <option value="">Bitte wählen</option>
        ${boxes.map(b=>`<option value="${escape(b.id)}">${escape(b.code)}${b.name?' · '+escape(b.name):''}</option>`).join('')}
      </select>${icon('chevron-down',17)}</div></label>
    </div>
    <output aria-live="polite"></output>
    <button class="primary wide" type="submit">${icon('check',18)}Ins Formular übernehmen</button>
  </form>`,back)

  const sheet = document.getElementById('sheet')
  const form = sheet.querySelector('#speech-form')
  const {sentence,quantity,target} = form.elements
  const mic = form.querySelector('#speech-mic')
  const feedback = form.querySelector('[role=status]')
  const preview = form.querySelector('output')
  const submit = form.querySelector('[type=submit]')
  let draft, listening

  function validate() {
    const error = !target.value ? 'Kiste nicht erkannt. Bitte wähle sie aus.' :
      !quantity.validity.valid ? 'Bitte gib eine ganze Zahl zwischen 0 und 99999 ein.' :
      !draft.name ? (sentence.value.trim() ? 'Die Bezeichnung fehlt.' : '') :
      draft.name.length > 100 ? 'Bitte kürze die Bezeichnung auf 100 Zeichen.' : ''
    preview.textContent = error || draft.name
    preview.classList.toggle('danger',Boolean(error))
    submit.disabled = Boolean(error || !draft.name || listening)
  }
  function parse(reset=false) {
    const previous = draft
    draft = parseSpeech(sentence.value)
    if (reset || previous.n !== draft.n) quantity.value = draft.n
    if (reset || previous.code !== draft.code) {
      target.value = draft.code === null ? box.id : boxes.find(b=>b.code === draft.code)?.id || ''
    }
    validate()
  }
  sentence.oninput = () => { feedback.textContent = ''; parse() }
  quantity.oninput = target.onchange = validate
  parse(true)
  form.onsubmit = event => {
    event.preventDefault()
    if (submit.disabled || !form.isConnected) return
    apply({name:draft.name,n:quantity.valueAsNumber,box:target.value})
  }
  if (!mic) return

  function finish(message='') {
    const session = listening
    if (!session) return
    listening = null
    clearTimeout(session.timer)
    try { session.recognition?.abort() } catch {}
    sentence.disabled = quantity.disabled = target.disabled = false
    mic.innerHTML = microphoneIcon+'Diktieren'
    feedback.textContent = message
    validate()
  }
  const interrupted = () => finish('Aufnahme abgebrochen.')
  const onHide = () => { if (document.hidden) interrupted() }
  const observer = new MutationObserver(() => {
    if (!form.isConnected || !sheet.open) {
      finish()
      observer.disconnect()
      document.removeEventListener('visibilitychange',onHide)
      window.removeEventListener('pagehide',interrupted)
    }
  })
  observer.observe(sheet,{childList:true,attributes:true,attributeFilter:['open']})
  document.addEventListener('visibilitychange',onHide)
  window.addEventListener('pagehide',interrupted)

  mic.onclick = async () => {
    if (listening) return interrupted()
    const session = listening = {}
    const current = () => listening === session && form.isConnected && sheet.open
    const failed = () => finish('Diktieren ist gerade nicht möglich. Nutze das Textfeld.')
    sentence.disabled = quantity.disabled = target.disabled = submit.disabled = true
    mic.innerHTML = icon('x',18)+'Abbrechen'
    feedback.textContent = 'Mikrofon wird vorbereitet …'
    session.timer = setTimeout(failed,25000)
    try {
      const rec = session.recognition = new Recognition()
      rec.lang = 'de-DE'
      rec.continuous = rec.interimResults = false
      if ('processLocally' in rec && Recognition.available) {
        try {
          const status = await Recognition.available({langs:[rec.lang],processLocally:true})
          if (status === 'available') rec.processLocally = true
        } catch { /* No support for checking local language packs. */ }
      }
      if (!current()) return
      rec.onstart = () => { if (current()) feedback.textContent = 'Sprich jetzt.' }
      rec.onerror = event => {
        if (!current()) return
        if (event.error === 'not-allowed') finish('Mikrofonzugriff verweigert. Nutze das Textfeld.')
        else failed()
      }
      rec.onend = () => { if (current()) finish('Nichts verstanden. Bitte versuche es erneut.') }
      rec.onresult = event => {
        if (!current()) return
        const part = event.results[event.resultIndex ?? 0]
        if (part?.isFinal === false || !part?.[0]?.transcript) return
        sentence.value = part[0].transcript
        finish()
        parse(true)
      }
      rec.start()
    } catch { if (current()) failed() }
  }
}
