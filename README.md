<div align="center">
  <img src="tet/assets/tet_logo.png" alt="TET Logo" width="120" />
  <h1>TET</h1>
  <p>
    <strong>Lokaler Desktop-Assistent fÃ¼r Windows</strong><br>
    Privates Wissen, lokaler Chat und kontrollierte PC-Aktionen ohne Cloud-KI.
  </p>
</div>

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Platform-Windows-0078D6?logo=microsoft&logoColor=white)
![Offline](https://img.shields.io/badge/Mode-Offline%20First-0F766E)
![License](https://img.shields.io/badge/License-Private%20Use%20Only-red)

---

> **Lizenzhinweis:** TET ist ausschlieÃŸlich fÃ¼r privaten, nicht kommerziellen Gebrauch freigegeben. Einzelpersonen dÃ¼rfen die Software privat ausfÃ¼hren und verÃ¤ndern. Weitergabe, VerÃ¶ffentlichung, Verkauf und kommerzielle Nutzung erfordern die vorherige schriftliche Zustimmung von TET-Projekt. Weitere Informationen: [`LICENSE`](LICENSE).

## Ãœberblick

TET ist ein lokaler Desktop-Assistent fÃ¼r Windows mit transparenten Text- und JSON-Daten. Die Anwendung speichert Wissen, Chats und Einstellungen auf dem lokalen Rechner und arbeitet ohne Cloud-KI oder externe Sprachmodelle. FÃ¼r bestimmte Funktionen, etwa Websuche, Updates oder externe Datenquellen, kann eine Internetverbindung erforderlich sein.

Das Projekt verbindet mehrere Kernideen:

- lokaler KI-Chat und Wissensbasis
- lokale Text- und Code-Analyse
- gestenbasierte OberflÃ¤che mit Maus-Fallback
- kontrollierte PC-Aktionen mit ausdrÃ¼cklicher Freigabe
- vollstÃ¤ndige lokale Speicherung von GesprÃ¤chsverlÃ¤ufen und Einstellungen

## Kernfunktionen

- **Lokaler Chat:** Wissensbasis, lokale Analyse und Textverarbeitung ohne externe Dienste
- **Eigenes Wissen und Code:** eigener Text, Code oder Projektstruktur als Trainingsbasis nutzen
- **Gesten- und Deck-UI:** interaktive KartenflÃ¤che mit optionaler Kamera und robustem Maus-Fallback
- **Sichere PC-Steuerung:** kontrollierte Aktionen mit BestÃ¤tigung, Pfad- und App-Allowlist
- **Lokal gespeicherte Daten:** Chats, Wissen, Trainingsdaten und Konfiguration bleiben auf dem Rechner
- **Windows-Builds:** Projekt-Skripte fÃ¼r Builds, Installer und Release-Prozesse

## Schnellstart

Voraussetzung: **Python 3.10 oder neuer**.

```powershell
cd tet
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python start_tet.py
```

Alternativ die Desktop-OberflÃ¤che direkt starten:

```powershell
python -m ui
```

## Projektstruktur

```text
TET/
â”œâ”€â”€ LICENSE
â”œâ”€â”€ README.md
â”œâ”€â”€ COPYRIGHT.md
â”œâ”€â”€ tet/
â”‚   â”œâ”€â”€ README.md
â”‚   â”œâ”€â”€ start_tet.py
â”‚   â”œâ”€â”€ ui/
â”‚   â”œâ”€â”€ core/
â”‚   â”œâ”€â”€ tools/
â”‚   â”œâ”€â”€ docs/
â”‚   â”œâ”€â”€ tests/
â”‚   â””â”€â”€ ...
â”œâ”€â”€ requirements.txt
â”œâ”€â”€ requirements-dev.txt
â”œâ”€â”€ pyproject.toml
â””â”€â”€ ...
```

## Tests

```powershell
cd tet
python -m pip install -r requirements-dev.txt
python -m pytest tests/ -q
```

## Datenschutz und Sicherheit

TET ist bewusst auf lokale Verarbeitung ausgelegt:

- GesprÃ¤che, Wissen und Einstellungen bleiben lokal gespeichert
- Kamera fÃ¼r Gesten ist standardmÃ¤ÃŸig deaktiviert
- kontrollierte PC-Aktionen laufen nur auf freigegebenen Funktionen
- riskante Aktionen erfordern eine ausdrÃ¼ckliche BestÃ¤tigung

FÃ¼r detaillierte Hinweise zu Datenschutz, Gesten und PC-Steuerung siehe die [ausfÃ¼hrliche Dokumentation](tet/README.md).

## Dokumentation

Die vollstÃ¤ndige Produkt- und Entwicklerdokumentation liegt in:

- [tet/README.md](tet/README.md)
- [COPYRIGHT.md](COPYRIGHT.md)
- [LICENSE](LICENSE)

## Copyright und Lizenz

Copyright (c) 2026 TET-Projekt. TET wurde von TET-Projekt mit UnterstÃ¼tzung von GitHub Copilot entwickelt.

Drittanbieter-Komponenten und AbhÃ¤ngigkeiten unterliegen ihren jeweiligen Lizenzen. Der vollstÃ¤ndige Nutzungshinweis findet sich in [`LICENSE`](LICENSE) und [`COPYRIGHT.md`](COPYRIGHT.md).

## Status

Das Projekt ist derzeit als lokales, nicht kommerzielles Produkt fokussiert und fÃ¼r den privaten Einsatz vorgesehen.
