# Befehlsparität: aktuelle Core-Dispatcher

Diese Datei dokumentiert die aktuelle Befehlsparität der lokal laufenden Core-Dispatcher. Veraltete GUI-Referenzen wurden entfernt.

## Überblick

- Alle Text- und Systembefehle laufen über `tet_core.handle_command`.
- Lokale Sicherheits- und PC-Checks erfolgen zentral über `core/security`.
- Keine externen KI- oder Web-APIs sind im normalen Pfad erforderlich.
- Tests validieren die lokale Befehlslogik mit gemockten Nebenwirkungen, aber ohne echte Remote-Calls.

## Grenzen

- Die eigentliche UI-Integration ist in der aktuellen PySide6-App zu prüfen.
- Live-Web- oder Remote-Interaktionen bleiben nur als explizite, kontrollierte und gemockte Tests vorgesehen.
