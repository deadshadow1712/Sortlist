# Arbeitsweise für Sortlist

- Erstelle für jede Änderung einen eigenen Branch auf Basis von `test`. Keine direkten Pushes auf `main` oder `test`. Der Branch `ha-test` ist für die automatisch erzeugte Test-App reserviert.
- Teste die Änderungen. Nutze den von GitHub erstellten Pull Request nach `test` oder öffne ihn selbst, falls er fehlt.
- Für eigene Änderungen im direkten Auftrag des Repository-Inhabers übernimmst du den gesamten Pull Request bis zum Merge in `test` ohne weitere Rückfrage. Prüfe dafür den vollständigen Diff und warte auf erfolgreiche Tests für den aktuellen Commit. Merge nur den geprüften Stand.
- Fremde oder gemischte Beiträge brauchen vor dem Merge in `test` die ausdrückliche Freigabe des Inhabers. Bei unklarer Herkunft ebenfalls nachfragen. Der Benutzername des PR-Erstellers allein reicht als Nachweis nicht aus.
- Prüfe nach dem Merge den Build für **Sortlist Test**. Bei Änderungen an der App aktualisiere nur die Test-App in Home Assistant, sofern du Zugriff hast. Melde die Version und einen kurzen Prüfschritt.
- Für die Hauptanwendung immer einen separaten Pull Request von `test` nach `main` öffnen. Erst nach Prüfung in der Test-App und ausdrücklicher Freigabe für `main` mergen. Kein Auto-Merge. Den dauerhaften Branch `test` behalten.
