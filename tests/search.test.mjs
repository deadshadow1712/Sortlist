import test from 'node:test'
import assert from 'node:assert/strict'
import { createMatcher, matchesCable, normalize } from '../sortlist/www/search.js'

test('Suche ignoriert Großschreibung, Akzente und Trennzeichen', () => {
  assert.equal(normalize('  ÜSB - C '), 'usbc')
  assert.equal(normalize(undefined), '')
  assert.ok(createMatcher('')(null))
  assert.ok(createMatcher('  -  ')())
  assert.ok(createMatcher('dk01 gross')(null, 'DK-01', 'Große Kiste'))
  assert.ok(createMatcher('BÜRO')('Buro'))
  assert.ok(createMatcher('Schuko')('Schu Ko'))
  assert.ok(createMatcher('K0')('K01'))
  assert.ok(!createMatcher('DK01')('DK', '01'))
})

test('Suchbegriffe können in unterschiedlicher Reihenfolge und in verschiedenen Feldern stehen', () => {
  const search = createMatcher('Keller hdmi schwarz')
  assert.ok(search('HDMI-Kabel', 'schwarz', 'Dominik Keller'))
  assert.ok(!search('HDMI-Kabel', 'weiß', 'Dominik Keller'))
  assert.ok(createMatcher('usb c HDMI')('HDMI', 'USB-C-Kabel'))
  assert.ok(createMatcher('USB-C')('USB C'))
  assert.ok(createMatcher('USB-C')('USBCKabel'))
  assert.ok(!createMatcher('USB C')('USB-A', 'USB Charger'))
})

test('Synonyme funktionieren in beide Richtungen und nur für ganze Begriffe', () => {
  const names = ['LAN-Kabel', 'Netzwerkkabel', 'Ethernet Kabel', 'Patchkabel']
  for (const query of names) {
    const search = createMatcher(query + ' blau')
    for (const name of names) assert.ok(search('blau', name + ', 2 m'))
    assert.ok(!search('blau', 'WLAN-Kabel'))
    assert.ok(!search('blau', 'LAN', 'Kabel'))
  }
  assert.ok(createMatcher('Schraubenzieher')('Kreuz-Schraubendreher'))
  assert.ok(createMatcher('Steckerleiste')('Mehrfachsteckdose'))
  assert.ok(!createMatcher('Smartphone')('Handyhülle'))
})

test('Kabelfinder vergleicht beide Enden unabhängig von der Reihenfolge', () => {
  const cable = {connector_a: 'USB-C', connector_b: 'HDMI', length_cm: 200}
  assert.ok(matchesCable(cable, {a: 'hdmi', b: 'usb c', minCm: 200}))
  assert.ok(matchesCable(cable, {a: 'HDMI'}))
  assert.ok(matchesCable(cable, {b: 'USBC'}))
  assert.ok(!matchesCable(cable, {a: 'USB'}))
  assert.ok(!matchesCable(cable, {a: 'USB-C', b: 'USB-C'}))
  assert.ok(matchesCable({...cable, connector_b: 'USB C'}, {a: 'USB-C', b: 'USB-C'}))
  assert.ok(!matchesCable(cable, {a: 'HDMI', minCm: 201}))
  assert.ok(!matchesCable({length_cm: null}, {minCm: 1}))
  assert.ok(matchesCable({}, {a: '', b: '', minCm: 0}))
})
