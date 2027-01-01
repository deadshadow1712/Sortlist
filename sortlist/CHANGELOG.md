# Änderungen

## 0.7.0

- Unter **Meine Kisten** wechselst du zwischen allen, belegten und leeren Kisten. Sortlist merkt sich Raster oder Liste auf dem Gerät. Die Suche in einer geöffneten Kiste erreichst du über die Lupe.
- Tippe unter **Inhalte** auf die Kistennummer, um direkt zur Kiste zu springen. Bei langen Formularen bleibt der Speichern-Knopf erreichbar.
- Das Diagrammsymbol oben öffnet die Statistik. Tippe auf einen Lagerort oder eine Kategorie für die passenden Einträge.
- Bei den Etiketten zeigt der erste Bogen belegte und freie Felder. Mit **Ab Feld 1** setzt du die Startposition zurück.
- Ab fünf gelöschten Einträgen kannst du den Papierkorb durchsuchen. Kurze Animationen zeigen Änderungen an. Sortlist beachtet die Einstellung für reduzierte Bewegung.

- Über **+ → Serie** erfasst du mehrere Gegenstände in derselben Kiste, ohne das Formular jedes Mal neu zu öffnen.
- Mit **+ → Spracheingabe** kannst du Bezeichnung, Menge und Kiste diktieren und vor dem Speichern prüfen.
- In der **Draufsicht** markierst du Gegenstände von Hand auf dem Kistenfoto und öffnest sie später per Fingertipp.
- Unter **Inhalte → Kategorien** kannst du Kategorien anlegen und die zugehörigen Gegenstände aufrufen. Am Computer findest du den Reiter unter **Gegenstände**.
- Im Formular wählst du eine Kategorie aus oder legst direkt eine neue an. Die Zuordnung ist freiwillig.
- Sortlist übernimmt bestehende Kategorien und fasst passende Schreibweisen zusammen. Die Geräte behalten ihre Zuordnung. Das Format Sortlist CSV v1 bleibt erhalten.
- **Zahnrad → Statistik & Export** zeigt Einträge, Mengen, leere Kisten und vermisste Gegenstände. Vergleiche Lagerorte oder Kategorien und lade das Inventar als Excel-Datei oder PDF herunter.
- **Zahnrad → Datensicherungen** bietet tägliche und manuelle Sicherungen mit Fotos. Vor jeder Wiederherstellung sichert Sortlist den aktuellen Stand. Beim eingeblendeten Hauptbestand betrifft das nur deine Teständerungen und Testfotos.
- Sichere die App vor dem Update. Beim ersten Start erweitert Sortlist die Datenbank.

## 0.6.1

- Geöffnete Kisten nutzen die verfügbare Breite für mehr Bilder pro Reihe. Die Anzahl der Spalten passt sich beim Drehen des Handys und beim Ändern der Fenstergröße automatisch an.

## 0.6.0

- Über **Zahnrad → CSV-Sicherung** sicherst du Orte, Kisten und Gegenstände mit Mengen als Sortlist CSV v1. Der Import zeigt eine Vorschau und lässt bestehende Einträge erhalten.
- **Sortlist Test** liest den Hauptbestand automatisch. Änderungen im Test bleiben getrennt. Das Zahnrad öffnet den bisherigen eigenen Testbestand oder setzt nach Bestätigung nur die Teständerungen zurück.
- In jeder Kiste stehen zwei Gegenstände pro Reihe. Die Bezeichnung steht am unteren Bildrand, die Mengenregler darunter. Tippe auf das Foto zum Vergrößern und auf den Namen zum Bearbeiten.
- Über **Umpacken** kannst du mehrere Einträge mitsamt Stückzahlen und Fotos in eine andere Kiste verschieben.
- Markiere fehlende Gegenstände als **vermisst** und filtere unter **Inhalte** danach.
- Unter **Orte → Stapelansicht** siehst du die Reihenfolge der Kisten. Position 1 ist unten.
- Wähle am Lagerort eine Farbe für die Kistennummern und die gedruckten Etiketten.
- Sichere die App vor dem Update. Beim ersten Start erweitert Sortlist die Datenbank. Die bisherigen QR-Codes bleiben gültig.

## 0.5.3.1

- Bei neuen Gegenständen ist die Stückzahl **1** voreingestellt. Du kannst sie ändern oder das Feld für **Ohne Menge** leeren. Bestehende Einträge bleiben unverändert.

## 0.5.3

- Das **+** zum Hinzufügen bleibt unten rechts in der geöffneten Kiste. Die Liste scrollt darüber, sodass du auch beim letzten Eintrag die Stückzahl ändern kannst.

## 0.5.2

- Mit dem **+** oben in der geöffneten Kiste kannst du direkt einen Gegenstand hinzufügen. Der Knopf bleibt beim Scrollen sichtbar. Unten steht weiterhin **Gegenstand hinzufügen**.

## 0.5.1

- **Neue Kiste** schlägt die kleinste freie Nummer am Lagerort vor. Du kannst die Zahl neben dem Kürzel ändern. Bereits vergebene Nummern sind gesperrt.
- **Mehrere** füllt Lücken in aufsteigender Reihenfolge. Sind DK01 und DK03 belegt, bekommen die ersten beiden neuen Kisten DK02 und DK04.
- Gelöschte Nummern sind sofort wieder frei. Beim Wiederherstellen bleibt die bisherige Nummer erhalten, sofern sie noch frei ist. Andernfalls bekommt die Kiste die kleinste freie Nummer.
- Vorhandene Kisten und QR-Codes bleiben unverändert. Für eine neu angelegte Kiste brauchst du auch bei gleicher Nummer ein neues Etikett.

## 0.5.0

- Neue QR-Codes aus Home Assistant enthalten einen App-Link direkt zur Kiste. Scanne den Code mit einer kompatiblen Handykamera und tippe auf den Link. **Scannen** in Sortlist liest auch bisherige Etiketten. Codes aus Sortlist Test führen zum getrennten Testbestand.
- Unter **Neue Kiste → Mehrere** legst du 2 bis 100 Kisten am selben Lagerort an. Du siehst die Nummern vorab, kannst Namen einzeln eintragen oder frei lassen und anschließend nur die neuen Etiketten vorbereiten.
- Beim Anlegen zeigt Sortlist vorhandene Gegenstände mit gleicher Bezeichnung oder einem bekannten Synonym. Du entscheidest, ob du eine Stückzahl erhöhst oder einen eigenen Eintrag anlegst.
- Hol dir den zuletzt gelöschten Eintrag mit **Rückgängig** zehn Sekunden lang direkt zurück. Den gemeinsamen **Papierkorb** findest du oben neben dem Zahnrad. Nach 30 Tagen entfernt Sortlist die gelöschten Einträge samt Fotos endgültig aus der App.
- Bei verweigertem Zugriff blendet Sortlist den Bestand aus und stoppt ausstehende Änderungen. Die Oberfläche beschränkt das Laden von Skripten und Fotos sowie das Einbetten auf die vorgesehenen Quellen.
- Beim Markieren von Text bleibt das Formular offen, auch wenn du die Maustaste außerhalb des Fensters loslässt. Ein Klick auf den Hintergrund schließt es weiterhin.
- Markiere Gegenstände mit dem Stern. Sie stehen auf allen Geräten oben in der Liste und in ihrer Kiste.
- Wähle eine Kategorie oder gib eine eigene ein. Unter „Inhalte“ kannst du die Liste danach filtern.
- Die Suche kombiniert mehrere Wörter und findet etwa LAN-Kabel und Netzwerkkabel unter beiden Bezeichnungen.
- Hinterlege bei Bedarf Anschlüsse und Länge. Der Kabelfinder filtert unabhängig von der Reihenfolge der Anschlüsse und nach Mindestlänge.
- Sichere Sortlist samt Daten vor dem Update. Beim ersten Start ergänzt die App die neuen Felder. Kistennummern, QR-Codes, Stückzahlen und Fotos bleiben erhalten.

## 0.4.2

- Beim Anlegen einer Kiste kannst du den Namen leer lassen. Auf dem Etikett erscheint dann eine Schreiblinie. Den Namen kannst du später unter **Bearbeiten** ergänzen oder löschen. Kistennummer und QR-Code bleiben dabei gleich.

## 0.4.1

- Die **Druckvorschau** zeigt den ganzen Bogen. Über **Drucken** wählst du den Drucker aus. Mit **PDF speichern** lädst du bei Bedarf eine Datei herunter.
- Auf dem Etikett steht unter der Kistennummer der gespeicherte Name. Ohne eigenen Namen bleibt dort eine Linie zum Beschriften mit dem Stift. Der QR-Code bleibt unverändert.

## 0.4.0

- Kistennummern richten sich nach dem Lagerort, etwa DK01 für „Dominik Keller“. Beim Verschieben zeigt Sortlist die neue Nummer vor dem Speichern an. Gedruckte QR-Codes bleiben gültig. Bitte vor dem Update die App und ihre Daten sichern.
- Die Etikettenbögen sind nach Artikelnummer sortiert. Mit dem Stern neben dem Druckformat verschiebst du häufig genutzte Formate nach oben in die Gruppe „Favoriten“.
- Unter „Druckformat“ gibt es A4, A5 und A6 zum Ausschneiden. Feine Schnittlinien markieren nur die gedruckten Etiketten. Bei eigenen Maßen lassen sich die Linien ein- und ausschalten.
- Wähle aus 32 Vorlagen von Avery Zweckform und HERMA oder gib die Maße deines Bogens ein.
- Tippe auf das erste freie Feld oder gib unter „Felder freilassen“ die Anzahl ein. Ab der zweiten Seite druckt Sortlist wieder ab Feld 1.
- Auch bei einem Einzeletikett kannst du Format und Startfeld vor dem PDF-Download wählen.
- Der Browser merkt sich das Format. Nach dem Neuladen beginnt der Druck wieder bei Feld 1.

## 0.3.0

- Bei Gegenständen steht die Fotoauswahl direkt unter der Bezeichnung, auch in kleinen Fenstern.
- Sortlist Test lädt die Oberfläche passend zur angezeigten Testversion.
- Beim Abbrechen der Fotoauswahl bleiben Eingaben und Vorschau erhalten. Das gilt auch für Kisten und den QR-Scanner.
- Auf Geräten mit Maus öffnet „Foto hinzufügen“ die Dateiauswahl. Auf dem Handy stehen bei Gegenständen weiterhin Kamera und Galerie zur Wahl.
- Jeder Gegenstand kann ein eigenes Foto bekommen. Am Handy kannst du die Kamera oder die Galerie wählen.
- Tippe in der Kiste oder in der Gegenstandsliste auf das Vorschaubild, um das Foto groß zu sehen.
- Die App verkleinert Fotos, entfernt Metadaten und speichert sie zusammen mit dem Inventar.
- Das Sortlist-Symbol und das Logo erscheinen im App-Store und auf der App-Seite.
- Sichere die App vor dem Update. Beim ersten Start erweitert Sortlist die Datenbank von 0.2.0 automatisch. Für eine Rückkehr zu 0.2.0 benötigst du das alte Backup.

## 0.2.0

- Gemeinsame SQLite-Datenbank für Lagerorte, Kisten, Gegenstände und Fotos
- HTTP-Schnittstelle mit automatischer Aktualisierung und Schutz vor veralteten Bearbeitungen
- Mengenänderungen von mehreren Geräten werden nacheinander verbucht
- Zehn leere Kisten im Keller beim ersten Start
- Der Webserver liefert Oberfläche und API gemeinsam über Ingress aus

## 0.1.0

- Kisten, Lagerorte und Gegenstände mit optionalen Stückzahlen
- Suche, Fotos und QR-Scanner mit manueller Eingabe
- PDF-Etiketten für Avery Zweckform 3490
- Experimentelle Konfiguration für Home Assistant
