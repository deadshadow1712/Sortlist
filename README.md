# Sortlist

Kisten und Gegenstände finden, Stückzahlen ändern und QR-Etiketten drucken. Die erste Datenbank enthält die zehn leeren Kisten K01 bis K10 im Keller.

**Version 0.2.0** speichert das gemeinsame Inventar mit SQLite. Die Oberfläche nutzt die [HTTP-Schnittstelle](API.md) von FastAPI. Geöffnete Übersichten und Kisten prüfen alle fünf Sekunden, ob sich etwas geändert hat.

## Home Assistant

[Anleitung zur App](sortlist/DOCS.md) · [Änderungen](sortlist/CHANGELOG.md)

Der Ordner `sortlist/` enthält die experimentelle App für Home Assistant OS. Der Zugriff läuft über Ingress. Ein Test im Supervisor steht noch aus.

## Lokal ausprobieren

Im Projektordner mit Python 3.12 ausführen.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r sortlist/requirements.txt
python -m sortlist --local-db ./local.sqlite3
```

[Lokale Oberfläche öffnen](http://127.0.0.1:8099/). Der lokale Testserver ist nur vom selben Rechner erreichbar. Für einen Neustart dieselbe Datenbankdatei angeben.

## Tests

In derselben Python-Umgebung ausführen. Für die PDF-Tests wird zusätzlich Node.js 24 benötigt.

```sh
python -m pip install -r tests/requirements.txt
python -m unittest discover -s tests -v
node --test tests/*.test.mjs
```

Die Tests nutzen temporäre Datenbanken. Sie prüfen unter anderem gleichzeitige Änderungen, Neustarts, Lagerorte, Fotos und QR-Codes auf dem Avery-Bogen.

Die Lizenzen für Inter und Lucide liegen in [assets](sortlist/www/assets/), die für qrcode-generator und jsQR in [lib](sortlist/www/lib/).
