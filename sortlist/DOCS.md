# Sortlist in Home Assistant

**Woran erkenne ich die Test-App?** In **Sortlist Test** siehst du oben einen orangefarbenen Streifen mit der Versionsnummer. Die Test-App hat ein eigenes Inventar. Änderungen an Kisten, Stückzahlen und Fotos bleiben dort auch nach einem Update getrennt vom Bestand in **Sortlist**.

## Erste Schritte

1. Öffne eine der zehn leeren Kisten im Keller, etwa K02. Gib ihr unter **Bearbeiten** einen Namen und bei Bedarf ein Foto.
2. Tippe auf **Gegenstand hinzufügen**. Lass die Stückzahl frei, wenn du keine Menge pflegen möchtest. Mit **+** und **−** passt du gezählte Bestände an.
3. Suche später nach dem Gegenstand oder scanne das Etikett direkt in Sortlist. Falls die Kamera fehlt, kannst du ein Foto auswählen oder die Kistennummer eingeben.
4. Unter **Etiketten** wählst du die Kisten für den PDF-Druck aus. Teste den Bogen für Avery Zweckform 3490 zunächst bei 100 % auf Normalpapier.

Jeder QR-Code enthält eine dauerhafte Kistennummer. Beim Umbenennen oder Verschieben bleibt sie gleich. Nach dem Löschen einer leeren Kiste wird ihre Nummer nie wieder vergeben.

## Gemeinsam arbeiten

Öffne auf allen Geräten dieselbe Sortlist-Installation. Die Ansicht aktualisiert sich alle fünf Sekunden und beim Zurückkehren zur App. Offene Eingabeformulare bleiben unverändert. Hat jemand denselben Eintrag bereits geändert, weist Sortlist dich beim Speichern darauf hin. Lade den aktuellen Stand, bevor du deine Änderung erneut eingibst.

Bei unterbrochener Verbindung kann eine Bestätigung fehlen, obwohl die Änderung gespeichert wurde. Prüfe den Bestand, bevor du den Vorgang wiederholst.

## Daten und Betrieb

Die App speichert Orte, Kisten, Gegenstände und Fotos in `/data/sortlist/inventory.sqlite3`. Sichere die App samt Daten über Home Assistant. Die separate Browser-Vorschau behält ihren eigenen Stand. Sortlist übernimmt daraus keine Beispieldaten oder lokalen Änderungen.

Für einen lokalen Test unter Home Assistant OS gehört der Ordner `sortlist` mit der `config.yaml` in `/addons/`. Die App startet manuell. Der Seitenleisteneintrag ist zunächst auf Administratoren beschränkt. Es gibt keinen freigegebenen Netzwerkport. Die Konfiguration ist experimentell und wurde noch nicht im Supervisor getestet.
