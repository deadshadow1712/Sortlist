# Sortlist CSV v1

Die Datei sichert Lagerorte, Kisten und Gegenstände als lesbaren Text. Sie eignet sich für den Umzug in eine leere Sortlist-Installation. Sichere die Originaldatei vor jedem größeren Update und bewahre sie außerhalb von Sortlist auf. Fotos, Stapel, Farben, Papierkorb und interne IDs sind nur in der vollständigen App-Sicherung enthalten. Nach einer Wiederherstellung per CSV die QR-Etiketten neu drucken.

## Import

1. Prüfe in der Vorschau, wie viele Orte, Kisten und Gegenstände hinzukommen.
2. Bestätige erst danach den Import. Ein Fehler verwirft den gesamten Import.
3. Kontrolliere die Kistennummern, Namen und Stückzahlen.

Die zehn leeren Startkisten werden nur bei einer fabrikneuen Installation durch den gesicherten Bestand ersetzt. Sonst ergänzt Sortlist den Bestand. Die Kistennummer muss zu Lagerort und Kistenname passen. Bei einem Konflikt bricht der Import ab.

Eine identische Zeile in derselben Kiste zählt als bereits vorhanden. Enthält die Datei zwei gleiche Gegenstände und die Kiste erst einen, ergänzt Sortlist den zweiten. Bei einer **anderen Menge oder anderen Details** entsteht ein zusätzlicher Eintrag. Der bisherige Eintrag bleibt erhalten. Für eine genaue Wiederherstellung nutze eine frische Installation.

Die Spalte `Kategorie` sichert die Zuordnung am Gegenstand. Sortlist erkennt beim Import auch [alternative Schreibweisen](sortlist/DOCS.md#kategorien). Eine Kategorie ohne Gegenstände hat keine eigene CSV-Zeile. Sie ist im vollständigen App-Backup enthalten.

## Festes Dateiformat

Die Versionsnummer der Datei bleibt **1**, unabhängig von der App-Version. Die Tests in `tests/test_csv_backup.py` prüfen das Einlesen einer fest hinterlegten v1-Datei und den exakten Export. Neue Dateiformate brauchen eine eigene Versionsnummer. Der v1-Import muss dabei erhalten bleiben.

- UTF-8 mit BOM, Semikolon als Trennzeichen, CRLF als Zeilenende. Der Import akzeptiert auch UTF-8 ohne BOM und LF.
- Felder mit Semikolon, Zeilenumbruch oder Anführungszeichen stehen in doppelten Anführungszeichen. Ein enthaltenes Anführungszeichen wird verdoppelt.
- Pro Gegenstand eine Zeile. Bei leeren Kisten bleiben die Gegenstandsfelder leer, bei leeren Lagerorten zusätzlich die Kistenfelder. Das Kürzel steht immer am Ende der Zeile.
- Die Dateigröße ist beim Lesen und Schreiben auf 8 MiB begrenzt. Ein zu großer Export bricht ganz ab. Verwende dann eine vollständige App-Sicherung.

```csv
Version;Lagerort;Kistennummer;Kistenname;Name;Menge;Notiz;Kategorie;Favorit;Vermisst;AnschlussA;AnschlussB;LaengeCm;Kuerzel
1;Dominik Keller;DK01;Computerzubehör;HDMI-Kabel;3;"Schwarz; 2 m";Kabel;1;0;HDMI;HDMI;200;DK
1;Dominik Keller;DK01;Computerzubehör;Kabelbinder;;;;0;0;;;;DK
1;Dominik Keller;DK02;;;;;;;;;;;DK
1;Büro;;;;;;;;;;;;B
```

| Feld | Inhalt |
| --- | --- |
| Version | Immer `1` |
| Lagerort | Name des Ortes, bis 45 Zeichen |
| Kistennummer | Sichtbare Nummer aus Kürzel und mindestens zwei Ziffern, z. B. DK01 |
| Kistenname | Bis 55 Zeichen, darf leer bleiben |
| Name | Bezeichnung des Gegenstands, bis 100 Zeichen |
| Menge | Ganze Zahl von 0 bis 99999. Leer bedeutet „Ohne Menge“, auch nach dem Import. |
| Notiz, Kategorie | Bis 200 bzw. 45 Zeichen |
| Favorit, Vermisst | Bei Gegenständen jeweils 0 für nein oder 1 für ja |
| AnschlussA, AnschlussB | Je bis 40 Zeichen |
| LaengeCm | Leer oder ganze Zahl von 1 bis 999999 |
| Kuerzel | Eindeutiges Kürzel des Lagerorts in Großbuchstaben |

Beim Export erhalten Texte mit möglichem Formelanfang wie `=`, `+`, `-` oder `@` ein vorangestelltes Apostroph. Ein bereits führendes Apostroph wird verdoppelt. Der Import kehrt diesen Schutz um. Öffne die Datei in einer Tabellenkalkulation möglichst als Text und bewahre das unveränderte Original auf.
