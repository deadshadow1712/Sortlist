# Arbeitsweise für Sortlist

- Erstelle für jede Änderung einen eigenen Branch auf Basis von `test`. Keine direkten Pushes auf `main` oder `test`. Der Branch `ha-test` ist für die automatisch erzeugte Test-App reserviert.
- Teste die Änderungen und prüfe, ob GitHub bereits einen Entwurfs-PR nach `test` erstellt hat. Fehlt er, öffne ihn selbst. Teile den Link und eine kurze Anleitung zum Prüfen.
- Warte vor dem Merge in `test` auf Freigabe. Prüfe danach, ob der Build für **Sortlist Test** bereitsteht.
- Für die Hauptanwendung immer einen separaten Pull Request von `test` nach `main` öffnen. Erst nach Prüfung in der Test-App und ausdrücklicher Freigabe für `main` mergen. Kein Auto-Merge. Den dauerhaften Branch `test` behalten.
