# Sortlist

Inventarverwaltung für Kisten und Zubehör. Suche nach „HDMI“, öffne K02 und passe die Stückzahl an. Jede Kiste behält ihren QR-Code, auch wenn sich ihr Inhalt ändert.

**Stand 0.1.0** · Die Oberfläche startet mit zehn Beispielkisten. Änderungen und Fotos bleiben im jeweiligen Browser. Die gemeinsame Datenbank ist der nächste Entwicklungsschritt.

## Am PC ausprobieren

Im Projektordner mit Python 3 starten und [Sortlist öffnen](http://127.0.0.1:8080).

```sh
python3 -m http.server 8080 --bind 127.0.0.1 --directory sortlist/www
```

## Home Assistant

Der Ordner [sortlist](sortlist/) enthält die experimentelle App für Home Assistant OS. Die Einbindung über Ingress ist vorbereitet. Der Test mit dem Supervisor steht noch aus. Hinweise zur Bedienung stehen in [DOCS.md](sortlist/DOCS.md).

## Tests

Mit Node.js 24 im Projektordner ausführen. Die Tests erzeugen ein PDF, prüfen den Seitenwechsel nach 24 Etiketten und lesen die QR-Codes wieder ein.

```sh
node --test tests/*.test.mjs
```

Die Lizenzen für Inter und Lucide liegen in [assets](sortlist/www/assets/), die für qrcode-generator und jsQR in [lib](sortlist/www/lib/).
