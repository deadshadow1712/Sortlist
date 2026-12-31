# Änderungen an Sortlist prüfen

1. Wähle auf GitHub den Branch **test** aus und lege von dort einen neuen Branch an, zum Beispiel `feature/suche`. In VS Code kannst du dafür **Git: Branch erstellen aus…** und `origin/test` verwenden.
2. Speichere deine Änderung als Commit und veröffentliche den Branch. GitHub Actions öffnet nach der ersten Änderung einen Pull Request als Entwurf mit Ziel **test**. Falls bereits ein Pull Request dafür existiert, wird er weiterverwendet.
3. Prüfe den Entwurf. Nach dem Merge in **test** laufen die Tests. Bei Erfolg liefert der Branch **ha-test** eine neue Version an Home Assistant. Auf der App-Seite **Sortlist Test** kannst du das Update installieren.
4. Prüfe die Änderung in der orange markierten Test-App. Öffne erst dann [den Vergleich von test mit main](https://github.com/deadshadow1712/Sortlist/compare/main...test). Die Freigabe für **main** erfolgt separat. Nutze dafür **Create a merge commit**, damit die Historie des dauerhaften Test-Branches erhalten bleibt. Lass `test` nach dem Merge bestehen.

## Einmalige Einrichtung

Für automatische Entwürfe muss unter **Settings → Actions → General → Workflow permissions** die Option **Allow GitHub Actions to create and approve pull requests** aktiv sein. Die Automation erstellt ausschließlich Entwürfe und erteilt keine Freigaben. Ohne diese Berechtigung wählst du beim Erstellen des Pull Requests manuell **base: test**.

### Hauptbranch schützen

1. Gehe in [Settings → Rules → Rulesets](https://github.com/deadshadow1712/Sortlist/settings/rules) auf **New ruleset → New branch ruleset**.
2. Trage unter **Ruleset Name** den Namen `main schützen` ein. Stelle **Enforcement status** auf **Active**.
3. Wähle **Add target → Include default branch**. Prüfe, dass `main` der Standardbranch ist.
4. Wähle unter **Bypass list → Add bypass** ausschließlich **Repository admin** und stelle **For pull requests only** ein.
5. Aktiviere **Restrict updates**, **Restrict deletions**, **Block force pushes** und **Require a pull request before merging**. Lass **Required approvals** auf **0** und speichere die Regel. So können ausschließlich Repository-Admins über einen Pull Request mergen. Auch sie können nicht direkt auf `main` pushen.

Der Check **Sortlist prüfen** meldet einen Fehler, wenn ein Pull Request nach `main` nicht aus dem eigenen Branch `test` kommt. Prüfe deshalb vor dem Merge den Quellbranch und das Ergebnis. Um den Check auch für Admins verbindlich zu machen, verwende eine separate Regel für `main` mit **Require status checks to pass → Sortlist prüfen** und leerer **Bypass list**.

## Test-App

[Sortlist Test zu Home Assistant hinzufügen](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fdeadshadow1712%2FSortlist%23ha-test). Ist die App bereits installiert, kannst du [Sortlist Test direkt öffnen](https://my.home-assistant.io/redirect/supervisor_ingress/?addon=5ce245ea_sortlist). Achte auf den orangefarbenen Streifen oben. Die Ansicht liest den Hauptbestand. Teständerungen und der bisherige eigene Testbestand bleiben getrennt. Ein Merge überträgt ausschließlich Code.

Der Branch `ha-test` enthält das generierte Paket. Ändere ihn nicht von Hand. Der Workflow übernimmt die App aus `test`, ergänzt die orange Kennzeichnung und setzt eine eigene Version. Für ein Update der Hauptanwendung muss auch die reguläre Versionsnummer in `sortlist/config.yaml` erhöht werden.

## CSV-Kompatibilität

[Sortlist CSV v1](CSV.md) ist ein dauerhaftes Austauschformat. Erhalte bei jedem Update den v1-Import, die Bedeutung und Reihenfolge der Spalten und die feste Beispieldatei in `tests/test_csv_backup.py`. Prüfe vor dem Merge den vollständigen Import in eine leere Installation, einschließlich Kistenzuordnung, doppelten Einträgen, Menge 0 und leeren Mengen. Eine inkompatible Erweiterung erhält eine eigene Formatversion und einen zusätzlichen Leser.
