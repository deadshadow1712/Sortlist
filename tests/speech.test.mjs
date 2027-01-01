import test from 'node:test'
import assert from 'node:assert/strict'
import {parseSpeech} from '../sortlist/www/speech.js'

test('Spracheingabe trennt Zahl, Bezeichnung und sichtbare Kistennummer', () => {
  for (const phrase of [
    'Füge drei HDMI-Kabel zu DK01 hinzu.',
    'Bitte lege 3 Stück HDMI-Kabel in die Kiste D K null eins.',
    '3x HDMI-Kabel in Box DK-1',
    'Füg bitte 3 HDMI-Kabel zur Kiste dk 0 1 hinzu!',
    '3 × HDMI-Kabel Kiste DK eins',
  ]) assert.deepEqual(parseSpeech(phrase), {name:'HDMI-Kabel', n:3, code:'DK01'}, phrase)
  assert.deepEqual(parseSpeech('Zweiundzwanzig Adapter USB zu HDMI in A vierzig'),
    {name:'Adapter USB zu HDMI', n:22, code:'A40'})
  assert.deepEqual(parseSpeech('Eine Maus in die Box K 104'), {name:'Maus', n:1, code:'K104'})
})

test('Ohne Ziel bleibt die ausgewählte Kiste erhalten, Modellnummern bleiben Teil des Namens', () => {
  for (const name of ['4K Monitor','USB 3.2','2,5 m Kabel','Adapter USB-C zu HDMI','GTX 970']) {
    assert.deepEqual(parseSpeech(name),{name,n:1,code:null})
  }
  assert.deepEqual(parseSpeech('ein Netzteil'),{name:'Netzteil',n:1,code:null})
})

test('Unklare Kistenangaben erfordern eine Auswahl', () => {
  for (const target of ['DK00','eins','K 100000','DK 7 oder K02','unbekannt']) {
    assert.deepEqual(parseSpeech('Vier Schrauben in Kiste '+target),{name:'Schrauben',n:4,code:''})
  }
  assert.deepEqual(parseSpeech('Füge fünf Stecker zu DK hinzu'),{name:'Stecker',n:5,code:''})
})
