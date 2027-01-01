# Sortlist-API · 0.7.0

Alle Pfade sind relativ zur geöffneten App. Der Browser nutzt dieselbe Home-Assistant-Sitzung wie die Oberfläche. Die maschinenlesbare Beschreibung liegt unter `./api/openapi.json`. Beim lokalen Test ist sie [hier erreichbar](http://127.0.0.1:8099/api/openapi.json).

Im Home-Assistant-Betrieb nimmt Sortlist nur Verbindungen vom Supervisor an. Der Browser ruft die API unter demselben Ursprung wie die App auf. Anfragen mit `Sec-Fetch-Site: cross-site` oder `same-site` werden abgewiesen. Die API hat keine CORS-Freigabe. Bei HTTP 401 oder 403 blendet die Oberfläche den Bestand aus, verwirft wartende Änderungen und pausiert die automatische Abfrage bis zum manuellen Neuabruf.

## Bestand lesen

`GET ./api/inventory` liefert gemeinsam die Versionsnummer `version`, den letzten internen Kistenzähler `last`, die Listen `places`, `boxes` und `categories`. Jede Kiste enthält ihre `items`. Die Antwort enthält ein `ETag`. Sende es als `If-None-Match`, damit die App bei unverändertem Bestand nur den Status 304 zurückgibt.

- `boxes[].id` ist die feste Kennung für API-Aufrufe und QR-Codes, etwa `K11`. In Home Assistant lautet der [App-Link](https://companion.home-assistant.io/docs/integrations/url-handler/) `homeassistant://navigate/app/<slug>/box/K11`. Sortlist liest den Slug aus dem aktuellen Home-Assistant-Panel. Der eingebaute Scanner akzeptiert Links zur eigenen App und das bisherige Format `sortlist:v1:K11`.
- `boxes[].code` ist die sichtbare Nummer für die Oberfläche, die manuelle Eingabe und das Etikett, z. B. `DK01`. Sie kann sich beim Verschieben oder Umbenennen eines Lagerorts ändern.
- `places[].prefix` und `places[].next_code` liefern das Kürzel und die kleinste freie Nummer. Nur aktive Kisten belegen eine Nummer. Der Papierkorb reserviert keine Nummern.

## Änderungen

Eine erfolgreiche Änderung liefert HTTP 200 mit `id` (bei mehreren Kisten `ids`) und dem aktualisierten `inventory`. Sende Daten als JSON mit `Content-Type: application/json`. Die maximale Größe beträgt 1 MiB pro Anfrage.

| Aktion | Pfad | Beispiel für den JSON-Inhalt |
| --- | --- | --- |
| Lagerort anlegen | `POST ./api/places` | `{"name":"Büro"}` |
| Kiste anlegen | `POST ./api/boxes` | `{"name":"USB-Kabel","loc":1,"code":"K15"}` |
| Mehrere Kisten anlegen | `POST ./api/boxes/batch` | `{"loc":1,"next_code":"K11","codes":["K11","K13"],"names":["","USB-Kabel"]}` |
| Kategorie anlegen | `POST ./api/categories` | `{"name":"Computerzubehör"}` |
| Gegenstand anlegen | `POST ./api/items` | `{"box":"K02","name":"HDMI-Kabel","n":3,"note":"2 m"}` |
| Favorit setzen oder entfernen | `PUT ./api/items/1/favorite` | `{"favorite":true}` oder `{"favorite":false}` |
| Stückzahl anpassen | `POST ./api/items/1/adjust` | `{"delta":-1}` |
| Eintrag bearbeiten | `PUT ./api/items/1` | `{"box":"K01","name":"HDMI-Kabel","n":2,"note":"2 m"}` |
| Eintrag löschen | `DELETE ./api/items/1` | Kein Inhalt |

`PUT` und `DELETE` funktionieren auch für `places/{id}` und `boxes/{code}`. Sende bei beiden Methoden den Wert `rev` des jeweiligen Eintrags als Header in Anführungszeichen, beispielsweise `If-Match: "1"`. Die Versionsnummer des gesamten Inventars dient nur zum Aktualisieren der Ansicht.

- Beim Anlegen einer einzelnen Kiste ist `code` optional. Ohne Angabe vergibt der Server die kleinste freie Nummer. Ein Wunschcode besteht aus dem Kürzel des Lagerorts und einer Zahl von 1 bis 99999 mit mindestens zwei Stellen, z. B. `DK07`. Ein fremdes Kürzel oder eine belegte Nummer führt zu HTTP 409.
- Bei Kisten ist `"name": ""` erlaubt. Die Kiste erhält auch ohne Namen eine Nummer und eine feste ID.
- `box` und der Pfadparameter in `boxes/{code}` verwenden immer die feste Kisten-ID wie `K02`. `loc` ist die numerische ID des Lagerorts.
- `n` ist eine ganze Zahl von 0 bis 99999 oder `null` für einen Eintrag ohne Mengenzählung. Fehlt `n` beim Anlegen, setzt Sortlist die Stückzahl auf 1. Beim Bearbeiten mit `PUT` bleibt `n` erforderlich. Der Endpunkt `adjust` erlaubt nur +1 oder −1 und addiert direkt zum letzten gespeicherten Wert.

## Mehrere Kisten anlegen

Übernimm für `loc` und `next_code` die ID und die nächste Nummer des gewählten Lagerorts aus `places`. Jeder Eintrag in `names` steht für eine Kiste. Erlaubt sind 2 bis 100 Einträge mit jeweils höchstens 55 Zeichen. Ein leerer Text lässt den Namen frei. Fotos kannst du später einzeln ergänzen.

Sortlist vergibt in aufsteigender Reihenfolge die niedrigsten freien Nummern. Sende die vollständige Vorschau als `codes`, um auch Änderungen an späteren Lücken zu erkennen. Weicht die Liste beim Speichern ab, antwortet der Server mit HTTP 409. Bei älteren Anfragen ohne `codes` prüft er nur `next_code`.

Der Server speichert alle Kisten gemeinsam und erhöht die Bestandsversion einmal. `ids` enthält die festen Kisten-IDs in der Reihenfolge von `names`. Hat sich die nächste Nummer seit der Vorschau geändert oder reichen die freien IDs nicht aus, liefert die API HTTP 409. Es wird keine Kiste angelegt. Lade den Bestand neu und prüfe die Nummern vor dem nächsten Versuch.

## Lagerortfarbe und Stapel

Bei einem Lagerort ist `color` optional. Erlaubt sind `blue`, `teal`, `green`, `yellow`, `orange`, `red`, `purple`, `pink` und `""` für keine Farbe. Bei einem Update ohne dieses Feld bleibt die bisherige Farbe erhalten.

Sende bei einzelnen Kisten `stack` (maximal 45 Zeichen) und `position` (ganze Zahl von 1 bis 999) zusammen, etwa `{"loc":1,"name":"Kabel","stack":"Regal links","position":2}`. Position 1 ist unten. Innerhalb eines Lagerorts und Stapels muss die Position frei sein, sonst folgt HTTP 409. Bei einem Update ohne beide Felder bleibt die Zuordnung am selben Ort erhalten. Beim Ortswechsel entfällt sie. Mit `"stack":"","position":null` löst du die Zuordnung.

## Umpacken

`POST ./api/items/move` verschiebt 1 bis 1000 ganze Einträge in einer Transaktion. Verwende die festen Kisten-IDs und die aktuelle `rev` jedes Gegenstands, beispielsweise `{"source":"K01","target":"K02","items":[{"id":7,"rev":2},{"id":9,"rev":1}]}`. Der Server gibt die ID der Zielkiste und den neuen Bestand zurück. Die Revision jedes verschobenen Eintrags steigt um eins. Bei identischer Quelle und Zielkiste oder doppelter Auswahl folgt HTTP 422, bei fehlender Kiste HTTP 404. Ist ein Eintrag veraltet, gelöscht oder nicht in der Quellkiste, folgt HTTP 412. In allen Fehlerfällen bleibt die gesamte Auswahl unverändert.

## Favoriten, Kategorien und Kabel

`inventory.categories` enthält alle gespeicherten Kategorienamen, auch unbenutzte. `POST ./api/categories` nimmt einen Namen mit 1 bis 45 Zeichen entgegen. Die Antwort enthält den gespeicherten Namen als `id` sowie den Bestand. Passt der Name zu einer vorhandenen Kategorie, bleibt die Version unverändert. Die [Regeln für ähnliche Namen](sortlist/DOCS.md#kategorien) gelten auch für Gegenstände und beim CSV-Import. Der Server legt unbekannte Kategorien automatisch an.

Jeder Gegenstand enthält die folgenden Felder. Beim Anlegen sind sie optional. Lässt du ein Feld beim Bearbeiten mit `PUT ./api/items/{id}` weg, bleibt sein Wert erhalten. Sende den Standardwert, um das Feld zurückzusetzen.

| Feld | Inhalt | Standardwert |
| --- | --- | --- |
| `favorite` | Gemeinsamer Favorit für alle Geräte, `true` oder `false` | `false` |
| `missing` | Als vermisst markiert, unabhängig von der Stückzahl | `false` |
| `category` | Kategorie mit maximal 45 Zeichen | `""` |
| `connector_a`, `connector_b` | Anschlüsse mit je maximal 40 Zeichen, z. B. `"USB-C"` und `"HDMI"` | jeweils `""` |
| `length_cm` | Länge in ganzen Zentimetern von 1 bis 999999, z. B. `200` für 2 m | `null` |

Der Endpunkt `PUT ./api/items/{id}/favorite` erwartet nur `favorite` und den Header `If-Match` mit der aktuellen Revision des Gegenstands. Er setzt den gewünschten Stern, erhöht die Revision und gibt wie die übrigen Änderungen den aktualisierten Bestand zurück.

## Fotos

Jede Kiste und jeder Gegenstand kann ein Foto haben. `img` enthält den relativen Pfad zum JPEG. Gegenstände haben zusätzlich `thumb` für eine Vorschau mit maximal 160 Pixeln je Seite. Ohne Foto steht in diesen Feldern `-1`. Verwende die gelieferten Pfade inklusive Versionsparameter, damit ein neues Foto beim nächsten Abruf erscheint.

| Bild | Beispiel |
| --- | --- |
| Kistenfoto | `GET ./api/boxes/K02/photo?v=3` |
| Gegenstand | `GET ./api/items/1/photo?v=7` |
| Vorschau | `GET ./api/items/1/photo?v=7&thumbnail=1` |

Beim Anlegen und Bearbeiten kannst du unter `img` eine JPEG-Daten-URL (`data:image/jpeg;base64,…`) mit höchstens 1024 Pixeln je Seite senden. Das Limit von 1 MiB gilt für die gesamte JSON-Anfrage. Der Server berücksichtigt die Bildausrichtung, entfernt Metadaten und erzeugt die Vorschau. Sende `thumb` nie mit. Lass `img` beim Bearbeiten weg, um das Foto beizubehalten. Mit `"img": -1` entfernst du es. Beim Löschen eines Gegenstands wandern Foto und Vorschau mit in den Papierkorb. Die bisherigen Foto-URLs liefern währenddessen HTTP 404.

## Markierungen auf dem Kistenfoto

`GET ./api/boxes/K02/markers` liefert die aktuelle Bestandsversion und alle Positionen, etwa `{"version":12,"markers":[{"item":1,"x":0.25,"y":0.8}]}`. Der Pfad verwendet die feste Kistenkennung. Die Koordinaten liegen zwischen 0 und 1 und zählen von links nach rechts und von oben nach unten.

`PUT ./api/boxes/K02/markers` ersetzt alle Positionen in einer Transaktion. Sende beispielsweise `{"markers":[{"item":1,"x":0.25,"y":0.8}]}` mit `If-Match: "12"` für die gelesene **Bestandsversion**. Die Antwort enthält `id` und `inventory`. Mit `{"markers":[]}` entfernst du alle Positionen.

Pro Gegenstand ist eine Position erlaubt. Ungültige Koordinaten und doppelte Einträge liefern HTTP 422. Fehlt das Kistenfoto oder gehört der Gegenstand zu einer anderen Kiste, antwortet der Server mit HTTP 409. Fehlt die Version, gilt HTTP 428. Bei HTTP 412 lade die Draufsicht erneut. Markierungen gehören zur Datensicherung und sind kein Bestandteil von Sortlist CSV v1.

## Papierkorb

Ein erfolgreiches `DELETE` für einen Gegenstand, eine leere Kiste oder einen leeren Lagerort liefert zusätzlich zu `id` und `inventory` die eindeutige `trash_id` für genau diesen Löschvorgang. Die Versionsprüfung über `If-Match` bleibt bestehen. Der Papierkorb gehört zum gemeinsamen Inventar. Die App holt seinen Inhalt separat ab.

| Aktion | Pfad | Inhalt |
| --- | --- | --- |
| Einträge lesen | `GET ./api/trash` | Antwort mit `server_time` und `entries`, neueste zuerst |
| Wiederherstellen | `POST ./api/trash/{trash_id}/restore` | `{}` für das ursprüngliche Ziel, alternativ `{"box":"K02"}` für einen Gegenstand oder `{"loc":1}` für eine Kiste |
| Endgültig löschen | `DELETE ./api/trash/{trash_id}` | Ohne Inhalt |

Jeder Eintrag liefert seine Papierkorb-ID als `id`, seinen Typ als `kind` (`item`, `box` oder `place`), Angaben zum ursprünglichen Ziel, `deleted_at` und `expires_at`. Zeitangaben sind Unix-Zeitstempel in Sekunden. Fotos und Vorschaubilder sind in der Liste nicht enthalten.

Beide Schreibaktionen im Papierkorb benötigen nur die eindeutige Papierkorb-ID, keinen `If-Match`-Header. Sie liefern `id` und `inventory`. Die Wiederherstellung erhält die ursprüngliche Inventar-ID und erhöht die Revision. Ist die alte Kistennummer wieder belegt, erhält die Kiste die kleinste freie Nummer am Zielort. Fehlt das Ziel oder ist der Name eines Lagerorts belegt, bleibt der Eintrag bei HTTP 409 im Papierkorb. Ab genau 30 Tagen sowie nach erfolgreicher Wiederherstellung oder endgültiger Löschung ist die Papierkorb-ID ungültig (HTTP 404).

## Fehler behandeln

Bei 404 fehlt der Datensatz. Bei 409 widerspricht die Änderung dem Bestand, etwa beim Löschen einer befüllten Kiste. 428 bedeutet, dass `If-Match` fehlt. 412 meldet eine veraltete Bearbeitung. Lies den Bestand dann erneut und prüfe die Änderungen vor dem nächsten Speichern. 422 kennzeichnet ungültige Eingaben.

Bei abgebrochener Verbindung können Änderungen bereits gespeichert sein. Wiederhole eine Mengenänderung oder Neuanlage erst nach Prüfung des aktuellen Bestands.

## Inventarberichte und Sicherungen

Die folgenden Routen gelten auch unter `./mirror/api/`, sobald die Quelle geladen ist. Ein Bericht zeigt die aktuelle Ansicht einschließlich Teständerungen. Eine Sicherung der Teständerungen enthält nur die lokale Änderungsebene. Die [Aufbewahrung und Wiederherstellung](sortlist/DOCS.md#datensicherungen) gilt separat je Bestand.

- `GET ./api/export.xlsx` und `GET ./api/export.pdf` liefern die Arbeitsmappe bzw. den A4-Bericht als Download.
- `GET ./api/backups` liefert `entries` in absteigender Zeitfolge sowie `warning` als Text oder `null`. Pro Eintrag gibt es `id`, `kind` (`auto`, `manual` oder `before`), `created` in Unix-Sekunden und `size` in Bytes.
- `POST ./api/backups` mit `{}` erstellt eine lokale Kopie und liefert die aktualisierte Liste. `GET ./api/backups/{id}` lädt eine vorhandene SQLite-Datei herunter. Es gibt keinen Datei-Upload.
- `POST ./api/backups/{id}/restore` benötigt `{"confirm":true}` und `If-Match` mit der aktuellen Bestandsversion in Anführungszeichen. Die Antwort enthält `inventory`. Fehlende Version ergibt 428, veraltete Version 412, unbekannte Sicherung 404 und inkompatibles Schema oder unpassende Kennungszuordnung 409. Scheitert die Sicherheitskopie, bleibt der Bestand erhalten.

## Sortlist CSV v1

Das [feste CSV-Format](CSV.md) ist unabhängig von der App-Version. Die folgenden CSV-Anfragen nutzen dieselben Zugriffskontrollen wie der Bestand.

- `GET ./api/csv` liefert die aktive Ansicht als UTF-8-Datei mit BOM und Semikolon.
- `POST ./api/csv/preview` erwartet die unveränderten Dateibytes mit `Content-Type: text/csv` und höchstens 8 MiB. Es prüft die Einfuhr in einer zurückgerollten Transaktion. `places`, `boxes` und `items` zählen neue Einträge. `skipped` zählt bereits vorhandene Einträge. `starter` kennzeichnet den Ersatz des unberührten Startbestands.
- `POST ./api/csv/import` erwartet dieselbe Datei und die `version` der Vorschau im Header `If-Match`, z. B. `"42"`. Der Server prüft erneut und liefert zusätzlich `inventory`. Veraltete Vorschauen führen zu HTTP 412. Ein Konflikt bricht den ganzen Import ab.

## Hauptbestand im Test

Nur das generierte Paket aus `ha-test` aktiviert zusätzlich `./mirror/api/`. Dieser Bereich verwendet eine separate Arbeitsansicht und dieselben Bearbeitungsrouten. `./api/` bleibt für den bisherigen eigenen Bestand reserviert. Die Testansicht sendet ausschließlich GET-Anfragen an die Haupt-App. Ihr Browser ermittelt die Adresse über Home Assistant für den festen Sortlist-Slug. Bilder werden anhand geprüfter IDs im Browser geladen. Der Testserver erhält keine Ingress-Adresse und startet keine ausgehende Verbindung.

- `POST ./mirror/api/source` nimmt den aktuellen JSON-Bestand der Haupt-App ohne Bilddaten an, maximal 8 MiB. Die Antwort enthält den zusammengesetzten Bestand samt `source_version`. Ohne geladene Quelle liefern die Bearbeitungsrouten HTTP 428. Veraltete Quellen werden abgelehnt. Nach erfolgreicher Übernahme prüft die Oberfläche beide Bestandsversionen mit ETags.
- `GET ./mirror/api/csv/source` exportiert die unveränderte Quelle. `GET ./mirror/api/csv` exportiert die Testansicht. Die CSV-Schreibrouten verändern nur Testdaten.
- `POST ./mirror/api/reset` mit `{}` und der Version der Testansicht als `If-Match` verwirft alle Teständerungen am eingeblendeten Bestand inklusive Test-Papierkorb. Bei einer älteren Quellversion erlaubt `POST ./mirror/api/reconnect` nach Bestätigung eine neue Zuordnung. Body ist die ältere Quelle, `If-Match` enthält den in `X-Sortlist-Reconnect` gemeldeten Teststand. Die bisherigen Kennungen werden nicht erneut vergeben.
- Ein Testetikett verwendet für die Ansicht mit Hauptbestand den Pfad `/test-box/K01`. Der eigene Testbestand und Sortlist behalten `/box/K01`. Teständerungen gelangen auch beim Veröffentlichen des Codes nicht in die Haupt-App.
