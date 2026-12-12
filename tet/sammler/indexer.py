"""TET Sammler Indexer: Macht gesammelte Daten für Retrieval und Training nutzbar.

Stellt zwei Schnittstellen bereit:
1. Retrieval: Aktualisiert das semantische Vektor-Gedächtnis mit den gesammelten Fakten.
2. Training: Bereitet die gesammelten Daten als kontinuierlichen Textkorpus für
   build_model() und train_torch.py vor.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from tools.vektor_gedaechtnis import VektorGedaechtnis, get_vektor_gedaechtnis
from runtime_paths import user_data_path

logger = logging.getLogger("tet.sammler.indexer")

COLLECTED_DATA_FILE = user_data_path("daten", "gesammelt", "wissen_gesammelt.jsonl")
SOUP_TRAINING_CORPUS = user_data_path("soup_training_corpus.txt")
COLLECTED_TRAINING_CORPUS = user_data_path("daten", "gesammelt", "korpus.txt")


def load_collected_records() -> list[dict[str, Any]]:
    """Liest alle gesammelten Datensätze aus der JSONL-Datei."""
    if not COLLECTED_DATA_FILE.is_file():
        return []
    records = []
    try:
        with COLLECTED_DATA_FILE.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    except OSError as exc:
        logger.error("Fehler beim Lesen von %s: %s", COLLECTED_DATA_FILE, exc)
    return records


def index_into_vektor_gedaechtnis(vg: VektorGedaechtnis | None = None) -> int:
    """Indiziert alle gesammelten Fakten in das Vektor-Gedächtnis.
    
    Gibt die Anzahl der erfolgreich indizierten Absätze zurück.
    """
    records = load_collected_records()
    if not records:
        return 0

    target_vg = vg or get_vektor_gedaechtnis()
    target_vg.indizieren()
    logger.info("%d gesammelte Einträge im Vektor-Gedächtnis aktualisiert.", len(records))
    return len(records)


def export_to_training_corpus(output_path: Path | None = None, enabled: bool = False) -> int:
    """Exportiert gesammelte Absätze nach ausdrücklicher Aktivierung.
    
    Gibt die Anzahl der hinzugefügten Zeichen zurück.
    """
    if not enabled:
        return 0
    records = load_collected_records()
    if not records:
        return 0

    target_file = output_path or COLLECTED_TRAINING_CORPUS
    target_file.parent.mkdir(parents=True, exist_ok=True)

    existing_text = target_file.read_text(encoding="utf-8") if target_file.is_file() else ""
    existing_lines = {l.strip() for l in existing_text.splitlines() if l.strip()}

    new_paragraphs = []
    added_chars = 0

    for rec in records:
        text = rec.get("text", "").strip()
        if text and text not in existing_lines:
            new_paragraphs.append(text)
            existing_lines.add(text)
            added_chars += len(text)

    if new_paragraphs:
        append_data = "\n\n" + "\n\n".join(new_paragraphs) + "\n"
        with target_file.open("a", encoding="utf-8") as f:
            f.write(append_data)
        logger.info("%d Zeichen aus gesammelten Daten an %s angehängt.", added_chars, target_file)

    return added_chars
