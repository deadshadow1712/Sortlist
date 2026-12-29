# Sortlist-API · 0.2.0

Alle Pfade sind relativ zur geöffneten App. Der Browser nutzt dieselbe Home-Assistant-Sitzung wie die Oberfläche. Die maschinenlesbare Beschreibung liegt unter `./api/openapi.json`. Beim lokalen Test ist sie [hier erreichbar](http://127.0.0.1:8099/api/openapi.json).

## Bestand lesen

`GET ./api/inventory` liefert gemeinsam die Versionsnummer `version`, die zuletzt vergebene Kistennummer `last`, die Liste `places` und die Liste `boxes`. Jede Kiste enthält ihre `items`. Die Antwort enthält ein `ETag`. Sende es als `If-None-Match`, damit die App bei unverändertem Bestand nur den Status 304 zurückgibt.

## Änderungen

Eine erfolgreiche Änderung liefert HTTP 200 mit `id` und dem aktualisierten `inventory`. Sende Daten als JSON mit `Content-Type: application/json`. Die maximale Größe beträgt 1 MiB pro Anfrage.

| Aktion | Pfad | Beispiel für den JSON-Inhalt |
| --- | --- | --- |
| Lagerort anlegen | `POST ./api/places` | `{"name":"Büro"}` |
| Kiste anlegen | `POST ./api/boxes` | `{"name":"USB-Kabel","loc":1}` |
| Gegenstand anlegen | `POST ./api/items` | `{"box":"K02","name":"HDMI-Kabel","n":3,"note":"2 m"}` |
| Stückzahl anpassen | `POST ./api/items/1/adjust` | `{"delta":-1}` |
| Eintrag bearbeiten | `PUT ./api/items/1` | `{"box":"K01","name":"HDMI-Kabel","n":2,"note":"2 m"}` |
| Eintrag löschen | `DELETE ./api/items/1` | Kein Inhalt |

`PUT` und `DELETE` funktionieren auch für `places/{id}` und `boxes/{code}`. Sende bei beiden Methoden den Wert `rev` des jeweiligen Eintrags als Header in Anführungszeichen, beispielsweise `If-Match: "1"`. Die Versionsnummer des gesamten Inventars dient nur zum Aktualisieren der Ansicht.

- `box` ist die Kistennummer wie `K02`. `loc` ist die numerische ID des Lagerorts.
- `n` ist eine ganze Zahl von 0 bis 99999 oder `null` für einen Eintrag ohne Mengenzählung. Der Endpunkt `adjust` erlaubt nur +1 oder −1 und addiert direkt zum letzten gespeicherten Wert.
- `img` ist beim Lesen ein relativer Pfad zum Foto oder −1. Ein Foto ist über `GET ./api/boxes/K02/photo` abrufbar. Beim Schreiben übergibst du eine JPEG-Daten-URL mit höchstens 1024 Pixeln je Seite. Lass `img` bei unverändertem Bild weg. Der Wert −1 löscht das Foto.

## Fehler behandeln

Bei 404 fehlt der Datensatz. Bei 409 widerspricht die Änderung dem Bestand, etwa beim Löschen einer befüllten Kiste. 428 bedeutet, dass `If-Match` fehlt. 412 meldet eine veraltete Bearbeitung. Lies den Bestand dann erneut und prüfe die Änderungen vor dem nächsten Speichern. 422 kennzeichnet ungültige Eingaben.

Bei abgebrochener Verbindung können Änderungen bereits gespeichert sein. Wiederhole eine Mengenänderung oder Neuanlage erst nach Prüfung des aktuellen Bestands.
