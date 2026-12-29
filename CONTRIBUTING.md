# Änderungen an Sortlist prüfen

1. Wähle auf GitHub den Branch **test** aus und lege von dort einen neuen Branch an, zum Beispiel `feature/suche`. In VS Code kannst du dafür **Git: Branch erstellen aus…** und `origin/test` verwenden.
2. Speichere deine Änderung als Commit und veröffentliche den Branch. GitHub Actions öffnet nach der ersten Änderung einen Pull Request als Entwurf mit Ziel **test**. Falls bereits ein Pull Request dafür existiert, wird er weiterverwendet.
3. Prüfe den Entwurf. Nach dem Merge in **test** laufen die Tests. Bei Erfolg liefert der Branch **ha-test** eine neue Version an Home Assistant. Auf der App-Seite **Sortlist Test** kannst du das Update installieren.
4. Prüfe die Änderung in der orange markierten Test-App. Öffne erst dann [den Vergleich von test mit main](https://github.com/deadshadow1712/Sortlist/compare/main...test). Die Freigabe für **main** erfolgt separat. Nutze dafür **Create a merge commit**, damit die Historie des dauerhaften Test-Branches erhalten bleibt. Lass `test` nach dem Merge bestehen.

## Einmalige Einrichtung

Für automatische Entwürfe muss unter **Settings → Actions → General → Workflow permissions** die Option **Allow GitHub Actions to create and approve pull requests** aktiv sein. Die Automation erstellt ausschließlich Entwürfe und erteilt keine Freigaben. Ohne diese Berechtigung wählst du beim Erstellen des Pull Requests manuell **base: test**.

Die Regeln für `main` sollten Pull Requests verlangen, direkte Pushes ausschließen und den Statuscheck **Sortlist prüfen** erfordern, sobald er erstmals gelaufen ist.

## Test-App

[Sortlist Test zu Home Assistant hinzufügen](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fdeadshadow1712%2FSortlist%23ha-test). Das Inventar ist unabhängig von der normalen Sortlist-App. Beim Aktualisieren bleibt es erhalten. Ein Merge überträgt ausschließlich Code.

Der Branch `ha-test` enthält das generierte Paket. Ändere ihn nicht von Hand. Der Workflow übernimmt die App aus `test`, ergänzt die orange Kennzeichnung und setzt eine eigene Version. Für ein Update der Hauptanwendung muss auch die reguläre Versionsnummer in `sortlist/config.yaml` erhöht werden.
