# <img src="sortlist/logo.png" width="250" height="100" alt="Sortlist">

Kisten und Gegenstände finden, Stückzahlen ändern und QR-Etiketten drucken. Die erste Datenbank enthält die zehn leeren Kisten K01 bis K10 im Keller.

Jeder Lagerort hat ein eigenes Kürzel. Im „Dominik Keller“ beginnt die Nummerierung mit **DK01**. Beim Verschieben ändert sich die sichtbare Nummer, der QR-Code bleibt gültig.

Sortlist schlägt die kleinste freie Kistennummer am Lagerort vor. Du kannst die Zahl ändern. Legst du [mehrere Kisten auf einmal](sortlist/DOCS.md#mehrere-kisten-anlegen) an, füllt Sortlist die Lücken automatisch. Anschließend kannst du die passenden Etiketten vorbereiten.

Mit **Belegt** und **Leer** filterst du deine Kisten direkt. Das Diagrammsymbol öffnet die Statistik. Über die Kistennummer eines Gegenstands kommst du zur Kiste und kannst mit der Lupe darin suchen.

In der geöffneten Kiste passen sich die Bildreihen automatisch an die Fensterbreite an. Tippe auf das Foto zum Vergrößern oder auf den Namen zum Bearbeiten. Die Mengenregler sitzen unter jedem Bild. Das blaue **+** unten rechts bleibt beim Scrollen frei.

Über **+ → Serie** erfasst du mehrere Gegenstände nacheinander. Mit **Spracheingabe** kannst du zum Beispiel „Füge drei HDMI-Kabel zu DK01 hinzu“ diktieren. Prüfe den Vorschlag vor dem Speichern.

Über **Draufsicht** markierst du von Hand, wo die Gegenstände auf dem Kistenfoto liegen. Tippe auf eine gespeicherte Nummer, um den Gegenstand zu öffnen.

Mit **Umpacken** verschiebst du mehrere Einträge gemeinsam. Du kannst Gegenstände als vermisst markieren und [Kisten nach Stapel und Position sortieren](sortlist/DOCS.md#stapel-und-farben). Jeder Lagerort kann eine eigene Farbe für die Kistennummern und Etiketten bekommen.

Scanne [neue QR-Etiketten](sortlist/DOCS.md#kiste-mit-dem-handy-öffnen) mit der Handykamera und tippe auf den App-Link. Die Home-Assistant-App öffnet die Kiste. Ältere Etiketten funktionieren weiterhin mit **Scannen** in Sortlist.

Mit [Favoriten, eigenen Kategorien, der Suche mit Synonymen und dem Kabelfinder](sortlist/DOCS.md#gegenstände-finden) findest du deine Gegenstände. Wähle etwa USB-C und HDMI mit einer Mindestlänge von 2 Metern. Die Reihenfolge der Anschlüsse ist egal.

Unter **Inhalte → Kategorien** (am Computer **Gegenstände → Kategorien**) legst du [Kategorien](sortlist/DOCS.md#kategorien) vorab an. Beim Bearbeiten eines Gegenstands wählst du die passende Kategorie aus. Deine bisherigen Zuordnungen übernimmt Sortlist automatisch.

Beim Anlegen zeigt Sortlist passende Gegenstände in anderen Kisten an. Du kannst den Bestand erhöhen oder einen neuen Eintrag anlegen. Gelöschte Einträge lassen sich zehn Sekunden lang direkt zurückholen und bleiben bis zu 30 Tage im [Papierkorb](sortlist/DOCS.md#papierkorb).

Für den Druck gibt es 32 Etikettenvorlagen von Avery Zweckform und HERMA sowie Schnittlinien für Normalpapier in A4, A5 und A6. Du kannst auch [eigene Maße und das erste Druckfeld wählen](sortlist/DOCS.md#etiketten-drucken). Avery Zweckform 3490 bleibt voreingestellt.

Die App speichert das gemeinsame Inventar samt Fotos lokal in SQLite. Die Oberfläche nutzt die [HTTP-Schnittstelle](API.md) von FastAPI. Geöffnete Übersichten und Kisten prüfen alle fünf Sekunden, ob sich etwas geändert hat.

## Statistik und Datensicherungen

Unter **Zahnrad → Statistik & Export** siehst du Stückzahlen und Einträge je Lagerort oder Kategorie. Lade dein Inventar als Excel-Arbeitsmappe oder als PDF für A4 herunter.

Unter **Zahnrad → Datensicherungen** findest du [tägliche Sicherungen mit Fotos](sortlist/DOCS.md#datensicherungen). In der Ansicht mit eingeblendetem Hauptbestand sichert Sortlist Test nur die eigenen Änderungen und Testfotos. Sichere die Haupt-App separat in Home Assistant.

## CSV-Sicherung

Über **Zahnrad → CSV-Sicherung** kannst du Lagerorte, Kisten, Gegenstände und Stückzahlen als [Sortlist CSV v1](CSV.md) sichern. Beim Einlesen prüfst du zuerst die Vorschau. Die Datei enthält keine Fotos. Für eine vollständige Sicherung nutze zusätzlich das Backup der App in Home Assistant.

**Sortlist Test** zeigt im Home-Assistant-Panel den Hauptbestand mit getrennten Teständerungen. Das Zahnrad öffnet auf Wunsch wieder dein bisheriges eigenes Testinventar. [Details zum Abgleich](sortlist/DOCS.md#hauptbestand-im-test)

## Home Assistant

[Anleitung zur App](sortlist/DOCS.md) · [Änderungen](sortlist/CHANGELOG.md)

[Sortlist als Repository zu Home Assistant hinzufügen](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fdeadshadow1712%2FSortlist). Installiere **Sortlist** im App-Store, starte die App und wähle **Weboberfläche öffnen**. Der Zugriff läuft über Ingress.

**Update von einer Version vor 0.7.0** – Sichere die App samt Daten vor dem Update. Beim ersten Start erweitert Sortlist die Datenbank automatisch. Für eine Rückkehr zur vorherigen Version brauchst du das vorherige Backup.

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

Die Tests nutzen temporäre Datenbanken. Sie prüfen unter anderem gleichzeitige Änderungen, Neustarts, Lagerorte, Fotos, QR-Codes und die Druckpositionen auf mehreren Bögen.

Die optionalen Browsertests prüfen Fotos, Suche, Duplikate, Papierkorb und Etikettendruck in der mobilen Ansicht und am Desktop.

```sh
python -m pip install playwright
python -m playwright install chromium
python -m unittest discover -s tests -p statistics_ui.py -v
python -m unittest discover -s tests -p backup_ui.py -v
python -m unittest discover -s tests -p views_ui.py -v
python -m unittest discover -s tests -p series_ui.py -v
python -m unittest discover -s tests -p speech_ui.py -v
python -m unittest discover -s tests -p overview_ui.py -v
python -m unittest discover -s tests -p item_photos.py -v
python -m unittest discover -s tests -p item_search.py -v
python -m unittest discover -s tests -p duplicates.py -v
python -m unittest discover -s tests -p organization_ui.py -v
python -m unittest discover -s tests -p csv_ui.py -v
python -m unittest discover -s tests -p mirror_ui.py -v
python -m unittest discover -s tests -p trash_ui.py -v
python -m unittest discover -s tests -p label_printing.py -v
python -m unittest discover -s tests -p box_links.py -v
```

Das [Sortlist-Symbol](sortlist/www/assets/mark.svg) ist die Vorlage für das App-Symbol und das Logo mit dem Schriftzug in Inter.
Die Lizenzen für Inter und Lucide liegen in [assets](sortlist/www/assets/), die für qrcode-generator und jsQR in [lib](sortlist/www/lib/).
