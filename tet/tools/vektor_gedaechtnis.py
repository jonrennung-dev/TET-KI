"""Reines Python Vektor-Gedächtnis ohne externe Datenbanken (kein SQLite, kein Chroma, kein FAISS).

Berechnet semantische TF-IDF- und Subwort-Vektoren für alle bekannten Sätze
aus wissen.txt, gelernt.txt und gedaechtnis.json und findet per Kosinus-Ähnlichkeit
die treffendsten Fakten und Antworten – auch bei abweichenden Wortformen und Synonymen.
"""

import gzip
import json
import math
import re
from collections import Counter
from pathlib import Path
import random

from core import daten_engine
from runtime_paths import user_data_path

WISSEN_DATEI = user_data_path("wissen.txt")
GELERNT_DATEI = user_data_path("gelernt.txt")
GEDAECHTNIS_DATEI = user_data_path("gedaechtnis.json")
GESAMMELT_DATEI = user_data_path("daten", "gesammelt", "wissen_gesammelt.jsonl")
MAX_INDEX_WISSEN_BYTES = 32 * 1024 * 1024


def normalisiere_text(text: str) -> str:
    """Bereinigt Sonderzeichen und wandelt in Kleinbuchstaben um."""
    return re.sub(r"[^\w\säöüÄÖÜß-]", " ", text).lower()


def extrahiere_woerter(text: str) -> list[str]:
    """Teilt einen Text in bereinigte Wörter auf."""
    woerter = normalisiere_text(text).split()
    return [w.strip("-") for w in woerter if len(w.strip("-")) > 1]


def n_gramme(wort: str, n: int = 3) -> list[str]:
    """Erzeugt Teilwort-N-Gramme (z.B. 'flugzeug' -> ['flu', 'lug', 'ugz', ...])."""
    wort = f"#{wort}#"
    return [wort[i : i + n] for i in range(len(wort) - n + 1)]


class VektorGedaechtnis:
    def __init__(self):
        self.dokumente = []  # Liste von dict: {"text": str, "quelle": str, "woerter": Counter, "ngrams": Counter, "vektor": dict}
        self.wort_idf = {}
        self.ngram_idf = {}
        self.ist_indiziert = False
        self._datei_signatur = None

    def datei_signatur(self):
        return tuple(
            (str(datei), datei.stat().st_mtime_ns if datei.is_file() else None)
            for datei in (WISSEN_DATEI, GELERNT_DATEI, GEDAECHTNIS_DATEI, GESAMMELT_DATEI)
        )

    def lade_wissenskorpus(self) -> list[tuple[str, str]]:
        """Liest alle Sätze aus wissen.txt, gelernt.txt und gedaechtnis.json.

        Das Ergebnis wird im lokalen Cache abgelegt (Schlüssel: Änderungszeit und
        Größe aller Quellen), damit ein erneuter Indexaufbau nach einer
        Datenänderung nicht alles neu lesen muss.
        """
        cache = daten_engine.globaler_cache()
        signatur = "|".join(cache.signatur(datei) for datei in (WISSEN_DATEI, GELERNT_DATEI, GEDAECHTNIS_DATEI, GESAMMELT_DATEI))
        zwischenspeicher = cache.hole("vektor_gedaechtnis.korpus.v2", signatur)
        if isinstance(zwischenspeicher, list):
            return [(str(eintrag[0]), str(eintrag[1])) for eintrag in zwischenspeicher if isinstance(eintrag, (list, tuple)) and len(eintrag) == 2]

        eintraege = []
        gesehen = set()

        def fuege_hinzu(text, quelle):
            text = text.strip()
            schluessel = (text.casefold(), quelle)
            if text and schluessel not in gesehen:
                gesehen.add(schluessel)
                eintraege.append((text, quelle))

        # 1. wissen.txt (auch gzip-komprimiert lesbar)
        if WISSEN_DATEI.is_file() and WISSEN_DATEI.stat().st_size <= MAX_INDEX_WISSEN_BYTES:
            inhalt = daten_engine.lies_text(WISSEN_DATEI)
            zeilen = [z.strip() for z in inhalt.splitlines() if z.strip() and not z.strip().startswith("#")]
            i = 0
            while i < len(zeilen):
                if zeilen[i].startswith("Frage:") and i + 1 < len(zeilen) and zeilen[i + 1].startswith("Antwort:"):
                    fuege_hinzu(f"{zeilen[i]} {zeilen[i + 1]}", "wissen.txt")
                    i += 2
                else:
                    fuege_hinzu(zeilen[i], "wissen.txt")
                    i += 1

        # 2. gelernt.txt
        if GELERNT_DATEI.is_file():
            inhalt = daten_engine.lies_text(GELERNT_DATEI)
            bloecke = re.split(r"(?=^---\s*(?:GELERNT|GEPRÜFT)[^\n]*---\s*$)", inhalt, flags=re.MULTILINE)
            for block in bloecke:
                block = block.strip()
                if block and not block.startswith("#"):
                    fuege_hinzu(block, "gelernt.txt")

        # 3. gedaechtnis.json (Persönliche Nutzerfakten)
        if GEDAECHTNIS_DATEI.is_file():
            try:
                daten = json.loads(GEDAECHTNIS_DATEI.read_text(encoding="utf-8"))
                profil = daten.get("profil", {})
                if isinstance(profil, dict):
                    for feld in ("name", "wohnort"):
                        wert = profil.get(feld)
                        if wert:
                            fuege_hinzu(f"Der Benutzer {feld} ist {wert}.", "gedaechtnis.json")
                    for interesse in profil.get("interessen", []):
                        fuege_hinzu(f"Der Benutzer interessiert sich für {interesse}.", "gedaechtnis.json")
                for kategorie in ("fakten", "vorlieben", "notizen"):
                    for item in daten.get(kategorie, []):
                        fakt = item.get("fakt") or item.get("text", "") if isinstance(item, dict) else str(item)
                        fuege_hinzu(fakt, "gedaechtnis.json")
            except Exception:
                pass

        if GESAMMELT_DATEI.is_file():
            try:
                with GESAMMELT_DATEI.open("r", encoding="utf-8") as collected_file:
                    for line in collected_file:
                        try:
                            record = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        fuege_hinzu(record.get("text", ""), record.get("quelle", "gesammelt"))
            except OSError:
                pass

        cache.setze("vektor_gedaechtnis.korpus.v2", signatur, [list(eintrag) for eintrag in eintraege])
        return eintraege

    def indizieren(self):
        """Erstellt die Vektordarstellungen aller Sätze."""
        rohe_saetze = self.lade_wissenskorpus()
        if not rohe_saetze:
            self.ist_indiziert = True
            return

        self.dokumente.clear()
        wort_df = Counter()
        ngram_df = Counter()

        for satz, quelle in rohe_saetze:
            woerter = extrahiere_woerter(satz)
            if not woerter:
                continue

            wort_counts = Counter(woerter)
            for w in wort_counts:
                wort_df[w] += 1

            all_ngrams = []
            for w in woerter:
                all_ngrams.extend(n_gramme(w, 3))
            ngram_counts = Counter(all_ngrams)
            for ng in ngram_counts:
                ngram_df[ng] += 1

            self.dokumente.append({
                "text": satz,
                "quelle": quelle,
                "woerter": wort_counts,
                "ngrams": ngram_counts,
                "laenge": len(woerter),
            })

        n_docs = len(self.dokumente)
        self.wort_idf = {
            w: math.log((1.0 + n_docs) / (1.0 + df)) + 1.0
            for w, df in wort_df.items()
        }
        self.ngram_idf = {
            ng: math.log((1.0 + n_docs) / (1.0 + df)) + 1.0
            for ng, df in ngram_df.items()
        }

        # Vektoren mit L2-Normierung berechnen
        for dok in self.dokumente:
            vektor = {}
            for w, count in dok["woerter"].items():
                vektor[w] = (count / dok["laenge"]) * self.wort_idf.get(w, 1.0)

            sum_sq = sum(v * v for v in vektor.values())
            laenge_l2 = math.sqrt(sum_sq) if sum_sq > 0 else 1.0
            dok["vektor"] = {k: v / laenge_l2 for k, v in vektor.items()}

        self.ist_indiziert = True
        self._datei_signatur = self.datei_signatur()

    def _vektorisiere_anfrage(self, anfrage_woerter: list[str]) -> dict[str, float]:
        """Erzeugt einen L2-normierten Vektor für eine Suchanfrage."""
        counts = Counter(anfrage_woerter)
        laenge = len(anfrage_woerter)
        vektor = {}
        for w, c in counts.items():
            vektor[w] = (c / laenge) * self.wort_idf.get(w, 1.0)
        sum_sq = sum(v * v for v in vektor.values())
        laenge_l2 = math.sqrt(sum_sq) if sum_sq > 0 else 1.0
        return {k: v / laenge_l2 for k, v in vektor.items()}

    @staticmethod
    def _bereinige_antwort(text: str) -> str:
        zeilen = []
        for zeile in text.splitlines():
            zeile = zeile.strip()
            if not zeile or zeile.startswith("---"):
                continue
            quelle = re.match(r"^Quelle(?:\s+\d+)?\s*\([^)]*\):\s*(.*)$", zeile, re.IGNORECASE)
            if quelle:
                zeile = quelle.group(1).strip()
            if zeile:
                zeilen.append(zeile)
        return " ".join(zeilen)

    def suchen(self, anfrage: str, top_k: int = 3, min_score: float = 0.20) -> list[dict]:
        """Findet die ähnlichsten Sätze mittels Kosinus-Ähnlichkeit & Subwort-Matching."""
        if not self.ist_indiziert:
            self.indizieren()

        woerter = extrahiere_woerter(anfrage)
        if not woerter:
            return []

        anfrage_vektor = self._vektorisiere_anfrage(woerter)
        anfrage_ngrams = set()
        for w in woerter:
            anfrage_ngrams.update(n_gramme(w, 3))

        ergebnisse = []
        for dok in self.dokumente:
            # 1. Exakte Wort-Kosinus-Ähnlichkeit
            dot_product = sum(
                anfrage_vektor[w] * dok["vektor"][w]
                for w in anfrage_vektor
                if w in dok["vektor"]
            )

            # 2. Subwort / N-Gramm Überlappung (fängt Wortformen & Tippfehler ab)
            dok_ngrams = dok["ngrams"]
            if anfrage_ngrams and dok_ngrams:
                ngram_match = sum(
                    self.ngram_idf.get(ng, 1.0)
                    for ng in anfrage_ngrams
                    if ng in dok_ngrams
                )
                max_ngram = max(len(anfrage_ngrams), 1)
                ngram_score = min(1.0, ngram_match / (max_ngram * 2.0))
            else:
                ngram_score = 0.0

            # Kombinierter Gesamt-Score (70% Wort-Vektor + 30% Subwort)
            gesamt_score = (0.70 * dot_product) + (0.30 * ngram_score)

            # Bonus, wenn eine direkte Frage-Antwort-Zeile vorliegt
            lower_text = dok["text"].lower()
            if any(w in lower_text for w in woerter):
                gesamt_score += 0.05

            if gesamt_score >= min_score:
                ergebnisse.append({
                    "text": dok["text"],
                    "quelle": dok["quelle"],
                    "score": round(gesamt_score, 4),
                })

        ergebnisse.sort(key=lambda x: x["score"], reverse=True)
        if not ergebnisse and self._wissen_ist_gross():
            return self._suche_grosses_wissen(woerter, top_k, min_score)
        return ergebnisse[:top_k]

    @staticmethod
    def _wissen_ist_gross() -> bool:
        try:
            return WISSEN_DATEI.is_file() and WISSEN_DATEI.stat().st_size > MAX_INDEX_WISSEN_BYTES
        except OSError:
            return False

    @staticmethod
    def _suche_grosses_wissen(woerter: list[str], top_k: int, min_score: float) -> list[dict]:
        """Durchsucht große PROMPT/COMPLETION-Dateien mit begrenztem Speicher."""
        stopwoerter = {"aber", "auch", "auf", "aus", "bei", "das", "dem", "den", "der", "des", "die", "ein", "eine", "für", "hat", "ich", "im", "ist", "mit", "nicht", "oder", "sind", "und", "von", "war", "was", "wie", "wer", "wo", "zu"}
        suchwoerter = {wort for wort in woerter if len(wort) >= 3 and wort not in stopwoerter}
        if not suchwoerter:
            return []

        open_text = gzip.open if WISSEN_DATEI.suffix == ".gz" else open
        treffer: list[dict] = []
        prompt_zeilen: list[str] = []
        antwort_zeilen: list[str] = []
        abschnitt = ""

        def begrenzt_anhaengen(ziel: list[str], text: str) -> None:
            if len(ziel) < 256:
                ziel.append(text[:1_024])

        def abschliessen() -> None:
            if not prompt_zeilen:
                return
            prompt = " ".join(prompt_zeilen).strip()
            antwort = " ".join(antwort_zeilen).strip()
            dokument = f"Frage: {prompt} Antwort: {antwort}"
            dokumentwoerter = set(extrahiere_woerter(dokument))
            score = len(suchwoerter & dokumentwoerter) / len(suchwoerter)
            if score >= min_score:
                treffer.append({"text": dokument, "quelle": "wissen.txt", "score": round(score, 4)})
                treffer.sort(key=lambda eintrag: eintrag["score"], reverse=True)
                del treffer[top_k:]

        try:
            with open_text(WISSEN_DATEI, "rt", encoding="utf-8", errors="replace") as quelle:
                for zeile in quelle:
                    zeile = zeile.rstrip("\r\n")
                    if zeile.startswith("PROMPT:"):
                        abschliessen()
                        prompt_zeilen = []
                        antwort_zeilen = []
                        abschnitt = "prompt"
                        begrenzt_anhaengen(prompt_zeilen, zeile.partition(":")[2].strip())
                    elif zeile.startswith("COMPLETION:") and abschnitt == "prompt":
                        abschnitt = "antwort"
                        begrenzt_anhaengen(antwort_zeilen, zeile.partition(":")[2].strip())
                    elif abschnitt == "prompt":
                        begrenzt_anhaengen(prompt_zeilen, zeile)
                    elif abschnitt == "antwort":
                        begrenzt_anhaengen(antwort_zeilen, zeile)
                abschliessen()
        except OSError:
            return []
        return treffer

    @staticmethod
    def _mit_quellenangabe(text: str, quellen: list[str]) -> str:
        """Hängt die verwendeten Quellen als nachvollziehbaren Tag an die Antwort an."""
        eindeutig: list[str] = []
        for quelle in quellen:
            if quelle and quelle not in eindeutig:
                eindeutig.append(quelle)
        if not eindeutig or "[Quelle:" in text:
            return text
        return f"{text}\n\n[Quelle: {'; '.join(eindeutig)}]"

    def beste_antwort(self, frage: str, schwelle: float = 0.40) -> str | None:
        """Liefert eine fundierte Antwort inklusive Quellenangabe, wenn ein passender Satz gefunden wurde."""
        treffer = self.suchen(frage, top_k=2, min_score=schwelle)
        if not treffer:
            return None

        bester = treffer[0]
        stopwoerter = {
            "aber", "auch", "auf", "aus", "bei", "das", "dem", "den", "der", "des", "die", "ein", "eine",
            "für", "hat", "ich", "im", "ist", "mit", "nicht", "oder", "sind", "und", "von", "war", "was", "wie",
            "wer", "welche", "welcher", "welches", "wo", "zu",
        }
        fragewoerter = {
            wort for wort in extrahiere_woerter(frage)
            if len(wort) >= 4 and wort not in stopwoerter
        }
        eintragswoerter = set(extrahiere_woerter(bester["text"]))
        if bester["score"] < 0.50 and not fragewoerter.intersection(eintragswoerter):
            return None
        verwendete_quellen = [bester.get("quelle")]
        text = self._bereinige_antwort(bester["text"])

        # Falls der Eintrag das Format "Frage: ... Antwort: ..." hat:
        if "Antwort:" in text:
            text = text.split("Antwort:", 1)[1].strip()

        # Nur ergänzen, wenn der zweite Treffer fast genauso relevant ist (>= 88% vom besten Score)
        if len(treffer) > 1 and treffer[1]["score"] >= bester["score"] * 0.88:
            zweiter = self._bereinige_antwort(treffer[1]["text"])
            if "Antwort:" in zweiter:
                zweiter = zweiter.split("Antwort:", 1)[1].strip()
            if zweiter not in text and text not in zweiter:
                verwendete_quellen.append(treffer[1].get("quelle"))
                return self._mit_quellenangabe(f"{text}\n\nErgänzend: {zweiter}", verwendete_quellen)

        return self._mit_quellenangabe(text, verwendete_quellen)


# Globales Singleton für schnellen Zugriff
_gedaechtnis_instanz = None


def invalidate_vektor_gedaechtnis() -> None:
    """Markiert den lokalen Index als veraltet, ohne ihn sofort neu zu bauen.

    Beim Speichern kleiner lokaler Änderungen (z. B. persönlicher Fakten) darf
    der komplette Vektorindex nicht synchron im selben Aufruf neu indiziert
    werden. Der nächste Suchlauf kann dann gezielt und effizient neu indexieren.
    """
    global _gedaechtnis_instanz
    if _gedaechtnis_instanz is not None:
        _gedaechtnis_instanz.ist_indiziert = False
        _gedaechtnis_instanz._datei_signatur = None


def get_vektor_gedaechtnis() -> VektorGedaechtnis:
    global _gedaechtnis_instanz
    if _gedaechtnis_instanz is None:
        _gedaechtnis_instanz = VektorGedaechtnis()
        _gedaechtnis_instanz.indizieren()
    elif _gedaechtnis_instanz._datei_signatur != _gedaechtnis_instanz.datei_signatur():
        _gedaechtnis_instanz.indizieren()
    return _gedaechtnis_instanz


def semantische_suche(frage: str, top_k: int = 3) -> list[dict]:
    return get_vektor_gedaechtnis().suchen(frage, top_k=top_k)


def finde_semantische_antwort(frage: str) -> str | None:
    return get_vektor_gedaechtnis().beste_antwort(frage)


if __name__ == "__main__":
    vg = get_vektor_gedaechtnis()
    print(f"Indiziert: {len(vg.dokumente)} Sätze.")
    for test in ["Wie fliegen Flugzeuge?", "Was ist ein Transformer?", "Woraus besteht Wasser?", "Wer bist du?"]:
        print(f"\nFrage: {test}")
        antwort = vg.beste_antwort(test)
        print(f"Antwort: {antwort}")
