# Sortlist in Home Assistant

**Woran erkenne ich die Test-App?** In **Sortlist Test** siehst du oben einen orangefarbenen Streifen mit der Versionsnummer. Die Test-App liest den Hauptbestand und speichert deine Teständerungen getrennt.

Die Zahl in Klammern bezeichnet das Testpaket. Mehrere Testpakete können zur selben geplanten Version gehören. Die vierte Zahl in **0.5.3.1** steht für die erste Korrektur von 0.5.3.

## Hauptbestand im Test

Starte beide Apps und öffne **Sortlist Test** im Home-Assistant-Panel als Administrator. Der orange Streifen zeigt **Hauptbestand + Teständerungen**. Die Ansicht lädt beim Öffnen, bei der Rückkehr zur App und alle fünf Sekunden in der sichtbaren Übersicht oder Kiste. Beim Bearbeiten bleibt dein Formular stehen.

- Neue Orte, Kisten, Gegenstände, Kategorien und Fotos aus **Sortlist** erscheinen automatisch. Es werden nur die aktiven Einträge gelesen. Die Test-App schreibt nie in Sortlist zurück.
- Beispiel mit drei Lüftern in DK01. Änderst du im Test die Menge auf vier, bleiben es in Sortlist drei. Legst du dort eine Maus in DK01, erscheint sie auch im Test. Nur die von dir im Test bearbeiteten Felder haben Vorrang. Lokal gelöschte Gegenstände bleiben dort ausgeblendet.
- Ist eine sichtbare Kistennummer doppelt vergeben, bekommt die zusätzliche Testkiste eine freie Nummer. Bekommt eine im Test gelöschte Kiste neuen Inhalt in der Haupt-App, wird die Kiste im Test wieder sichtbar.
- Über **Zahnrad → Eigenen Testbestand öffnen** erreichst du das bisherige unabhängige Inventar. Mit **Hauptbestand im Test öffnen** wechselst du zurück. Der Browser merkt sich deine Ansicht.
- **Teständerungen zurücksetzen** entfernt nach Bestätigung auf allen Geräten die Teständerungen am eingeblendeten Hauptbestand, zusätzliche Testeinträge, zugehörige Fotos und deren Papierkorb. Der Hauptbestand und der bisherige eigene Testbestand bleiben erhalten. Sichere bei Bedarf zuerst die Test-App.
- Bei einer Störung zeigt die App eine Warnung. Prüfe, ob beide Apps laufen und du als Administrator angemeldet bist. Erscheint nach der Wiederherstellung eines älteren Hauptbestands **Nach Wiederherstellung neu verbinden**, sichere zuerst die Test-App. Die Bestätigung verwirft die Teständerungen und trennt alte Testetiketten von den neuen Kisten.

Die Verbindung nutzt die Standardinstallation aus dem Sortlist-Repository und die bestehende Home-Assistant-Sitzung. Unveränderte Einträge werden im Arbeitsspeicher zusammengesetzt. Die Test-App speichert Kennungszuordnungen und Teständerungen einschließlich bearbeiteter Datensätze, eigener Bilder und Papierkorb in `/data/sortlist/test-changes.sqlite3`. Das bisherige Inventar bleibt in `inventory.sqlite3`. Der eigenständige lokale Entwicklungsserver bleibt unabhängig.

## Statistik und Export

Das Diagrammsymbol in der Kopfleiste öffnet die Statistik direkt. Die Balken zeigen, wie sich die Einträge verteilen. Tippe auf einen Lagerort oder eine Kategorie, um die zugehörigen Kisten oder Gegenstände anzuzeigen. Leere Gruppen kannst du ausblenden.

Öffne **Zahnrad → Statistik & Export**. Ein Eintrag „Lüfter“ mit der Menge 4 zählt als ein Eintrag und vier Stück. Fehlende Mengen werden getrennt ausgewiesen. Vermisste Gegenstände zählen mit. Wechsle zwischen **Lagerort** und **Kategorie**, um die Verteilung der Einträge zu sehen.

- **Excel** enthält drei filterbare Tabellen für Gegenstände, Kisten und Lagerorte.
- **PDF** gruppiert den Bestand auf A4 nach Lagerort und Kiste. Auf jeder Seite steht die Zusammenfassung.

Beide Berichte zeigen den geöffneten Bestand ohne Fotos und Papierkorb. In der Testansicht sind die Teständerungen enthalten. Zum späteren Import nutze weiterhin Sortlist CSV v1.

## Datensicherungen

Unter **Zahnrad → Datensicherungen** kannst du **Jetzt sichern** wählen oder einen der gespeicherten Stände herunterladen. Sortlist prüft beim Start und alle fünf Minuten, ob eine Sicherung fällig ist. Nach der ersten Änderung bzw. dem ersten Abgleich entsteht alle 24 Stunden eine lokale Kopie. Ist die App aus, holt sie die Sicherung beim nächsten Start nach.

- Sortlist behält pro Bestand bis zu sieben Tagessicherungen, drei manuelle Kopien und den letzten Stand vor einer Wiederherstellung. Kopien älter als 14 Tage entfernt die laufende App beim nächsten Prüflauf. Plane Platz für die Kopien samt Fotos ein.
- Der eigene Bestand enthält Kisten, Gegenstände, Mengen, Kategorien, Lagerorte, QR-Kennungen und Fotos. Beim eingeblendeten Hauptbestand sichert Sortlist Test nur Teständerungen, Zuordnungen und eigene Testfotos. Zur Wiederherstellung lädt es die Teständerungen über den aktuellen Hauptbestand. Dieser bleibt unverändert.
- **Wiederherstellen** ersetzt nach Bestätigung den geöffneten Bestand auf allen Geräten dieser App. Vorher legt Sortlist eine Sicherheitskopie an. Bei einer zwischenzeitlichen Änderung lade die App zuerst neu. Nach einer Neuverbindung mit einem älteren Hauptbestand können frühere Testsicherungen unbrauchbar sein.
- Der Papierkorb bleibt von der Sicherung ausgenommen. Wieder aktive Einträge entfernt Sortlist aus dem Papierkorb. Frühere Kopien können inzwischen gelöschte oder zurückgesetzte Daten bis zum Ablauf enthalten.

Die Sicherungen liegen neben der jeweiligen Datenbank in einem Ordner mit der Endung `.backups`. Bewahre heruntergeladene SQLite-Dateien geschützt auf. Sie sind unverschlüsselt. In der App kannst du nur die dort gespeicherten Stände wiederherstellen. Sichere beide Apps zusätzlich über Home Assistant auf einem anderen Gerät, damit du auch bei einem Laufwerksausfall ein Backup hast.

## CSV-Sicherung

1. Öffne **Zahnrad → CSV-Sicherung**. In der Testansicht speichert **Hauptbestand sichern** die unveränderten Daten aus der Haupt-App. **Testbestand sichern** nimmt die Teständerungen mit auf. In einem eigenständigen Bestand wähle **CSV speichern**.
2. Bewahre die Originaldatei außerhalb von Sortlist auf. Sortlist CSV v1 enthält Lagerorte, sichtbare Kistennummern, Kistennamen, Gegenstände und Mengen. Eine leere Menge bleibt leer. Für Fotos, Farben, Stapel, Papierkorb und interne QR-Kennungen brauchst du ein vollständiges App-Backup.
3. Über **CSV auswählen** prüfst du die Vorschau. **Jetzt importieren** ergänzt ausschließlich die aktuell geöffnete Ansicht. Im Test bleibt jede Einfuhr im Test. Für eine exakte Wiederherstellung nutze eine frische Installation mit CSV-Unterstützung. Drucke die Etiketten der neu angelegten Kisten anschließend neu.

Identische Einträge werden übersprungen. Eine abweichende Menge oder Notiz erzeugt einen zusätzlichen Eintrag. Nur in einer unveränderten Erstinstallation ersetzt die Datei die zehn leeren Startkisten. Ein Widerspruch bei Kistennummer, Ort oder Kistenname bricht den gesamten Import ab. Die CSV-Version bleibt unabhängig von der App-Version. Die Datei darf höchstens 8 MiB groß sein.

## Anmeldung und Zugriff

Öffne Sortlist in Home Assistant. [Ingress](https://contributors.home-assistant.io/apps/guides/ingress/) prüft deine Anmeldung. Das Panel ist für Administratoren konfiguriert. Du brauchst kein weiteres Passwort. Alle mit Zugriff teilen sich denselben Bestand. Ein QR-Etikett allein gewährt keinen Zugriff.

Bei **Kein Zugriff** blendet Sortlist den Bestand aus und schließt offene Formulare. Ungespeicherte Eingaben gehen dabei verloren. Prüfe deine Anmeldung, öffne Sortlist erneut über Home Assistant und kontrolliere vor einer erneuten Änderung den Bestand. Bei einer reinen Verbindungsstörung bleibt die letzte Ansicht sichtbar.

## Erste Schritte

1. Öffne eine der zehn leeren Kisten im Keller oder wähle **Neue Kiste** und einen Lagerort. Sortlist schlägt die kleinste freie Nummer vor. Du kannst die Zahl neben dem Kürzel ändern. Den Namen kannst du auch später unter **Bearbeiten** eintragen oder wieder löschen. Der QR-Code bleibt gültig.
2. Tippe unten rechts auf das blaue **+**, um einen Gegenstand hinzuzufügen. Die Stückzahl ist auf **1** voreingestellt. Ändere sie oder leere das Feld, wenn du keine Menge erfassen möchtest. Mit **+** und **−** unter dem Bild eines Gegenstands passt du seine Stückzahl an.
3. Suche später nach dem Gegenstand oder scanne das Etikett direkt in Sortlist. Falls die Kamera fehlt, kannst du ein Foto auswählen oder die Kistennummer eingeben.
4. Unter **Etiketten** wählst du die Kisten zum Drucken aus.

## Gegenstände nacheinander erfassen

Öffne eine Kiste und tippe auf **+ → Serie**. Mit **Speichern und weiter** speicherst du einen Gegenstand. Das nächste Formular öffnet sich in derselben Kiste mit Stückzahl 1. Auch wenn du bei einem Duplikat die Menge in einer anderen Kiste erhöhst, bleibt dein Ziel für die Serie erhalten. Tippe zum Abschluss auf **Fertig**.

## Spracheingabe

Öffne über **+ → Spracheingabe** das Satzfeld und sage beispielsweise „Füge drei HDMI-Kabel zu DK01 hinzu“. Prüfe Bezeichnung, Menge und Kiste. Mit **Ins Formular übernehmen** kannst du weitere Angaben ergänzen. Erst wenn du den Gegenstand speicherst, ändert sich dein Bestand.

**Diktieren** startet das Mikrofon auf Wunsch. Je nach Browser kann die Aufnahme an dessen Sprachdienst gehen. Fehlt der Knopf oder der Mikrofonzugriff, kannst du den Satz über die Tastatur diktieren oder tippen.

## Draufsicht

Öffne **Kiste → Draufsicht**. Füge bei Bedarf ein Kistenfoto hinzu. Tippe auf **Gegenstände markieren**, wähle einen Gegenstand und tippe auf seine Position im Bild. Mit den Pfeiltasten kannst du die Position anpassen. Markiere weitere Gegenstände und tippe auf **Speichern**. Die Nummer im Bild und der zugehörige Eintrag darunter öffnen denselben Gegenstand.

Unter **Bearbeiten** kannst du Markierungen versetzen oder entfernen. Beim Umpacken oder Löschen eines Gegenstands entfällt seine Markierung. Wenn du das Kistenfoto ersetzt oder entfernst, entfallen alle Markierungen auf diesem Bild.

Bei einem eingeblendeten Foto aus der Haupt-App bleiben Markierungen im Test. In Version 0.6.1 der Haupt-App kann bereits das erneute Speichern der Kiste die Fotoversion ändern. Dann setzt Sortlist Test die Markierungen auf diesem Foto zurück.

## Mehrere Kisten anlegen

1. Wähle **Neue Kiste → Mehrere** und den Lagerort.
2. Gib die Anzahl ein oder nutze **−** und **+**. Du kannst 2 bis 100 Kisten auf einmal anlegen. Die Vorschau überspringt belegte Nummern. Sind nur DK01 und DK03 belegt, bekommen zwei neue Kisten **DK02** und **DK04**.
3. Unter **Namen vergeben (optional)** kannst du einzelne Kisten benennen. Für jedes leere Namensfeld druckt Sortlist eine Schreiblinie. Namen und Fotos kannst du später ergänzen.
4. Bestätige zum Beispiel mit **2 Kisten anlegen**. Über **Etiketten vorbereiten** wählst du anschließend nur die gerade erstellten Kisten zum Drucken aus.

Hat ein anderes Gerät die freien Nummern in der Vorschau verändert, legt Sortlist keine der Kisten an. Lade den Bestand neu und prüfe die Nummern vor dem nächsten Versuch.

## Stapel und Farben

Öffne **Orte → Stapelansicht**. Tippe auf den Stift neben einer Kiste und trage zum Beispiel „Regal links“ ein. Position **1** ist ganz unten. Für die nächste Kiste im selben Stapel schlägt Sortlist die Position über der obersten Kiste vor, wenn du den Stapelnamen bestätigst und die Position noch leer ist. Jede Position ist pro Stapel und Lagerort nur einmal verfügbar. Tippe in der Stapelansicht auf eine Kiste, um sie zu öffnen.

Beim Anlegen oder Bearbeiten einer einzelnen Kiste findest du die gleichen Felder unter **Stapel**. Ohne Zuordnung erscheint sie unter **Ohne Stapel**. Bei einem Wechsel des Lagerorts kannst du einen neuen Stapel wählen. Beim Wiederherstellen aus dem Papierkorb erhält die Kiste ihren Platz zurück, wenn er am ursprünglichen Lagerort noch frei ist.

Über **Orte → Stift** wählst du eine Farbe. Die Kisten des Lagerorts erhalten einen Punkt neben der Nummer und die Etiketten eine Farbmarkierung. QR-Code und Schrift bleiben schwarz. Wähle den durchgestrichenen Kreis, um die Farbe zu entfernen.

## Gegenstände umpacken

Öffne die bisherige Kiste und tippe neben **Inhalt** auf **Umpacken**. Wähle die Zielkiste und die gewünschten Einträge. Bestätige die Auswahl. Die Zielkiste öffnet sich mit den verschobenen Gegenständen. Jeder Eintrag behält seine gesamte Stückzahl, sein Foto und seine übrigen Angaben. Gleichnamige Einträge bleiben getrennt.

Die Funktion erscheint bei gefüllten Kisten, sobald es eine zweite Kiste gibt. Hat jemand einen ausgewählten Gegenstand inzwischen geändert, bleibt der gesamte Vorgang aus. Lade den Bestand neu und wähle die Einträge erneut aus.

## Gegenstände finden

Unter **Meine Kisten** schränkst du die Treffer mit **Belegt** oder **Leer** ein. **Alle** hebt diese Einschränkung auf. Die gewählte Ansicht (Raster oder Liste) bleibt im Browser gespeichert, wenn dieser die lokale Speicherung erlaubt.

Tippe in der Liste der Gegenstände auf die Kistennummer, um die Kiste zu öffnen. Die Lupe oben durchsucht nur die geöffnete Kiste. Beim Anpassen einer Stückzahl oder Bearbeiten eines Treffers bleibt der Suchbegriff erhalten. Der Pfeil neben der Suche zeigt wieder alle Einträge der Kiste.

Sortlist berücksichtigt die Einstellung für reduzierte Bewegung auf deinem Gerät. Die kleinen Symbole bei fehlenden Fotos richten sich nach dem Namen oder der Kategorie. Sie ändern deine Angaben nicht.

In einer Kiste siehst du so viele Gegenstände nebeneinander, wie in das Fenster passen. Drehst du das Handy oder änderst die Fensterbreite, passt sich die Ansicht automatisch an. Tippe auf die Bezeichnung am unteren Bildrand, um die Details zu öffnen. Fehlt ein Foto, kannst du über das Bildsymbol eines ergänzen.

**Vermisst** – Öffne den Gegenstand, setze **Als vermisst markieren** und speichere. Unter **Inhalte → Filter → Nur vermisste Gegenstände** findest du alle so markierten Einträge. Entferne den Haken, sobald der Gegenstand wieder da ist. Die Stückzahl bleibt dabei gleich.

Unter **Inhalte** (am Computer **Gegenstände**) siehst du alle Einträge. Tippe auf den Stern in der Liste oder in einer Kiste. Favoriten stehen in beiden Ansichten oben. Der Stern über der Liste blendet die übrigen Gegenstände aus. Diese Favoriten gelten für alle Geräte mit demselben Inventar.

Suche in den Kisten oder Gegenständen nach mehreren Begriffen in beliebiger Reihenfolge. Zum Beispiel findet „Netzwerkkabel blau“ auch ein LAN-Kabel mit der Notiz „blau“. Die Suche läuft lokal und kennt einige Synonyme, darunter Schraubendreher und Schraubenzieher.

### Kategorien

1. Öffne **Inhalte** (am Computer **Gegenstände**) und wechsle zum Reiter **Kategorien**.
2. Tippe auf **Neue Kategorie** und gib einen Namen mit bis zu 45 Zeichen ein. Die Kategorie bleibt auch ohne Gegenstände gespeichert.
3. Wähle beim Anlegen oder Bearbeiten eines Gegenstands die Kategorie aus. Mit **+ Neue Kategorie …** kannst du sie auch direkt im Formular erstellen. **Ohne Kategorie** hebt die Zuordnung auf.

Tippe auf eine Kategorie, um die zugehörigen Gegenstände zu sehen. Legst du hier einen Gegenstand an, ist die Kategorie vorausgewählt.

Sortlist übernimmt vorhandene Kategorien beim Update automatisch. Groß- und Kleinschreibung, Leerzeichen, Bindestriche und übliche Schreibweisen wie „Lüfter“ und „Luefter“ werden beim Vergleich berücksichtigt. Auch „Fotozubehör“ und „Photozubehör“ sowie bekannte Begriffe wie „PC-Zubehör“ und „Computerzubehör“ bekommen einen gemeinsamen Eintrag. Bei der Übernahme gewinnt die häufigste Schreibweise, bei Gleichstand die zuerst erfasste. „USB-A“ und „USB-C“ bleiben getrennt. Leere Felder bleiben leer.

In **Sortlist Test** siehst du die Zuordnungen auch dann, wenn die Haupt-App noch Version 0.6.1 verwendet. Änderungen im Test bleiben dort.

### Duplikate erkennen

Wenn du einen neuen Gegenstand anlegst, prüft Sortlist die vollständige Bezeichnung in allen Kisten. „LAN-Kabel“ und „Netzwerkkabel“ gelten zum Beispiel als Treffer. Gelöschte Einträge bleiben außen vor.

- Mit **Bestand erhöhen** wählst du einen Treffer und bestätigst die zusätzliche Menge. Die vorhandenen Angaben und das Foto bleiben erhalten. Bei Einträgen ohne Stückzahl oder mit 99.999 Stück entfällt diese Option.
- Mit **Trotzdem neu anlegen** speicherst du einen eigenen Eintrag, etwa für ein gleichnamiges Kabel mit anderer Länge.

## Papierkorb

Ab fünf Einträgen erscheint ein Suchfeld. Du kannst zum Beispiel nach einem Namen oder einer Kategorie suchen.

Nach dem Löschen kannst du den letzten Eintrag **zehn Sekunden** lang über **Rückgängig** zurückholen. Später öffnest du oben neben dem Zahnrad den **Papierkorb**. Er ist auf allen Geräten mit demselben Bestand verfügbar.

- **Wiederherstellen** bringt den Gegenstand mit Stückzahl, Foto und allen Details in seine Kiste zurück. Du kannst auch leere Kisten und leere Lagerorte wiederherstellen. Der QR-Code einer wiederhergestellten Kiste bleibt gültig. Ist ihre bisherige Nummer schon wieder vergeben, erhält sie die kleinste freie Nummer am Lagerort.
- Fehlt die ursprüngliche Kiste oder der Lagerort, stelle zuerst das fehlende Ziel wieder her oder wähle ein anderes aus.
- Das rote Papierkorbsymbol beim Eintrag löscht ihn nach Bestätigung sofort endgültig. Das kannst du nicht rückgängig machen.

Sortlist löscht jeden Eintrag **30 Tage nach dem Verschieben** samt Foto und Vorschau aus der App. Den Termin siehst du beim Eintrag. Ist die App dann ausgeschaltet, bereinigt sie den Papierkorb beim nächsten Start. Frühere Home-Assistant-Sicherungen bleiben unverändert. Einzeln entfernte oder ersetzte Fotos gelangen nicht in den Papierkorb.

## Kabelfinder

1. Öffne beim Gegenstand **Anschlüsse und Kabellänge**. Trage beispielsweise USB-C, HDMI und 2,5 Meter ein. Auch eigene Anschlussnamen sind möglich.
2. Tippe unter **Inhalte** auf **Kabelfinder** und wähle einen oder beide Anschlüsse. Die Reihenfolge spielt keine Rolle. Du kannst auch nur die Mindestlänge eingeben.
3. Tippe auf **Kabel finden**. Bei einer Mindestlänge von 2 Metern erscheint das 2,5 Meter lange Kabel auch dann, wenn du HDMI zuerst gewählt hast. Über das × am Filter entfernst du nur den Kabelfilter.

Der Kabelfinder nutzt die eingetragenen Anschlüsse und Längen. Bei einer Mindestlänge bleiben Kabel ohne Längenangabe ausgeblendet. Alte Notizen bleiben erhalten und über die Textsuche auffindbar.

## Kistennummern

Sortlist nimmt die Anfangsbuchstaben des ersten und letzten Wortes im Lagerort. „Dominik Keller“ ergibt **DK01**, **DK02** und so weiter. Bei „Keller“ reicht **K**. Ist das Kürzel vergeben, ergänzt Sortlist einen Buchstaben, etwa **DKA**. Unter **Lagerorte** siehst du die Kürzel.

Unter **Neue Kiste → Einzeln** kannst du eine freie Zahl von 1 bis 99999 wählen. Das Kürzel gehört zum Lagerort. Beim Löschen oder Verschieben wird die bisherige Nummer sofort frei, auch solange die Kiste im Papierkorb liegt. Die übrigen Kisten behalten ihre Nummern.

Beim Verschieben erhält die Kiste die kleinste freie Nummer am Zielort. Wenn du einen Lagerort umbenennst und sich sein Kürzel ändert, bekommen die zugehörigen Kisten neue Nummern.

**Neue Kiste, neues Etikett.** Der QR-Code gehört dauerhaft zu einer bestimmten Kiste. Er öffnet auch nach einem Umzug dieselbe Kiste. Löschst du DK01 und legst eine neue DK01 an, drucke für sie einen neuen QR-Code. Bei manueller Eingabe öffnet DK01 die Kiste, die diese Nummer gerade trägt.

## Kiste mit dem Handy öffnen

1. Öffne in Home Assistant das QR-Symbol einer Kiste am Computer. So kannst du den Code vor dem Drucken ausprobieren.
2. Scanne den Code mit der Handykamera und tippe auf den Hinweis für Home Assistant. Die eingerichtete Home-Assistant-App öffnet die Kiste. Bei mehreren Servern wähle den mit deinem Bestand.
3. Erscheint kein App-Link, nutze in Sortlist **Scannen**. Manche Kameras erkennen nur Webadressen. Auch ältere Etiketten und Codes aus der lokalen Vorschau ohne Home Assistant brauchen den Sortlist-Scanner. Für den Direktaufruf druckst du diese Etiketten einmal neu.

**Testetiketten öffnen die Test-App.** Nutze dabei dieselbe Ansicht wie beim Drucken. Die Test-App unterscheidet den eigenen Testbestand und den Hauptbestand mit Teständerungen. Drucke dauerhafte Etiketten für den Hauptbestand in der Haupt-App, sobald sie den Direktaufruf unterstützt. Du brauchst Zugriff auf die jeweilige App. Im QR-Code stehen nur die App-Kennung und die feste Kisten-ID. Name, Inhalt, Serveradresse und Zugangsdaten bleiben außen vor.

## Etiketten drucken

Unter **Startfeld wählen** zeigt der Balken für den ersten Bogen die ausgelassenen, zum Druck vorgesehenen und freien Felder. Tippe auf ein Feld oder nutze am Computer die Pfeiltasten. **Ab Feld 1** setzt die Startposition zurück. Über die Überschrift kannst du das Raster einklappen. Oben siehst du die Zahl der ausgewählten Etiketten und erreichst die Druckvorschau auch beim Scrollen.

Unter der Kistennummer steht der Name, den du der Kiste gegeben hast. Lässt du das Namensfeld leer, bekommst du eine Linie zum Beschriften mit dem Stift. Das gilt auch für Kisten mit Inhalt.

1. Wähle unter **Druckformat** deine Vorlage oder Normalpapier. Avery Zweckform 3490 ist voreingestellt. Für eine einzelne Kiste kannst du über deren QR-Code **Einzeletikett vorbereiten** wählen.
2. Tippe im Raster auf das erste freie Feld oder trage die Anzahl unter **Felder freilassen** ein. Sind die ersten fünf Felder belegt, gib **5** ein. Der Druck beginnt bei Feld **6** und läuft zeilenweise von links nach rechts. Weitere Seiten beginnen bei Feld 1.
3. Öffne die **Druckvorschau**. Mit **Zurück** kannst du die Auswahl und das Startfeld ändern.
4. Über **Drucken** wählst du den Drucker im Systemdialog. Wähle das passende Papier und **100 %** ohne Seitenanpassung. Für einen Probedruck auf Normalpapier kannst du Ausdruck und Etikettenbogen übereinanderlegen.
5. Nur wenn du eine Datei brauchst, wähle **PDF speichern**. In der Vorschau wird nichts automatisch heruntergeladen.

**Favoriten** – Die Etikettenbögen sind nach Artikelnummer sortiert. Wähle ein Druckformat und tippe rechts daneben auf den Stern. Das Format steht jetzt oben unter **Favoriten**. Ein erneuter Tipp auf den Stern verschiebt es zurück. Die Favoriten werden in diesem Browser gespeichert.

**Zum Ausschneiden** – Unter **Normalpapier** passen 27 Etiketten auf A4, 12 auf A5 und 4 auf A6. Jedes Etikett ist 60 × 30 mm groß. Nur die belegten Felder erhalten Schnittlinien. Du kannst die Linien unter **Maße anpassen** abschalten.

**Andere Bögen** – Wähle **Eigenes Format** oder **Maße anpassen**. Gib Papierformat, Spalten, Zeilen und die Maße eines Etiketts an. Miss den Rand links und oben bis zum ersten Etikett. Trage bei den Abständen nur den Zwischenraum zwischen zwei Etiketten ein. Die App unterstützt rechteckige Raster mit bis zu 240 Feldern, Etiketten ab 16 × 16 mm und Papier bis 500 × 500 mm.

Der Browser merkt sich die Vorlage und die zuletzt übernommenen eigenen Maße auf diesem Gerät. Bei einem Formatwechsel oder nach dem Neuladen beginnt der Druck wieder bei Feld 1.

**Druckhinweis** – [Avery Zweckform](https://www.avery-zweckform.com/faq/produktservice-etiketten-auf-a4-bogen) und [HERMA](https://www.herma.de/buero-zuhause/service/lager-und-verarbeitungshinweise/) empfehlen nur einen Durchlauf pro Bogen. Beachte die Hinweise für deinen Drucker und dein Papier.

## Fotos für Gegenstände

Öffne eine Kiste. Tippe auf den Namen eines Gegenstands oder auf **Gegenstand hinzufügen**. Wähle am Handy **Kamera** oder **Galerie**. Am Computer öffnet **Foto hinzufügen** die Dateiauswahl. Bestätige mit **Speichern** oder **Hinzufügen**. Fotos sind freiwillig.

Tippe auf das Vorschaubild, um das Foto zu vergrößern. Zum Ersetzen wählst du beim Bearbeiten ein anderes Bild. Um nur das Foto zu entfernen, tippe auf den Papierkorb neben dem Bild und dann auf **Speichern**.

Sortlist verkleinert neue Fotos auf höchstens 1024 Pixel pro Seite und entfernt Metadaten wie GPS-Koordinaten. Alle mit Zugriff auf das Inventar können die gespeicherten Fotos sehen.

## Gemeinsam arbeiten

Öffne auf allen Geräten dieselbe Sortlist-Installation. Die Ansicht aktualisiert sich alle fünf Sekunden und beim Zurückkehren zur App. Offene Eingabeformulare bleiben unverändert. Hat jemand denselben Eintrag bereits geändert, weist Sortlist dich beim Speichern darauf hin. Lade den aktuellen Stand, bevor du deine Änderung erneut eingibst.

Bei unterbrochener Verbindung kann eine Bestätigung fehlen, obwohl die Änderung gespeichert wurde. Prüfe den Bestand, bevor du den Vorgang wiederholst.

## Daten und Betrieb

Die App speichert Orte, Kisten, Gegenstände und Fotos in `/data/sortlist/inventory.sqlite3`. Sichere die App samt Daten über Home Assistant. Die separate Browser-Vorschau behält ihren eigenen Stand. Sortlist übernimmt daraus keine Beispieldaten oder lokalen Änderungen.

Beim ersten Start mit 0.7.0 erweitert Sortlist die Datenbank automatisch und übernimmt Kisten, Inhalte und Fotos. Sichere die App einschließlich der Daten vor dem Update. Zum Zurückwechseln auf die alte Version brauchst du diese Sicherung.

Für einen lokalen Test unter Home Assistant OS gehört der Ordner `sortlist` mit der `config.yaml` in `/addons/`. Die App startet manuell. Der Seitenleisteneintrag ist zunächst auf Administratoren beschränkt. Es gibt keinen freigegebenen Netzwerkport.
