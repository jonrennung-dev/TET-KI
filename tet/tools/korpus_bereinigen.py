"""Entfernt Floskel- und Duplikat-Antworten aus wissen.txt (Original bleibt als wissen.txt.bak)."""
import re, shutil, sys
from pathlib import Path

# Wortanfänge (5 Zeichen), die in den generischen "Meta"-Antworten über Training/Wissen/Lernen ständig vorkommen
FLOSKELN = {"quali","wisse","train","muste","verst","klar","klare","konsi","model","lerne","lernf","lernz","wied","daten",
            "antwo","beisp","verbe","sauber","saube","nachv","vielf","kontex","gute","guter","gutes","bedeu"}


def toks(t):
    return set(re.findall(r"[a-zäöüß]{3,}", t.lower()))


def floskelquote(t):
    w = re.findall(r"[a-zäöüß]{3,}", t.lower())
    return sum(x[:5] in FLOSKELN for x in w) / max(len(w), 1)


def bloecke(text):
    """Frage/Antwort-Paare bleiben zusammen, alles andere sind Einzelzeilen."""
    zeilen = text.splitlines()
    out, i = [], 0
    while i < len(zeilen):
        z = zeilen[i]
        if z.startswith("Frage:") and i + 1 < len(zeilen) and zeilen[i + 1].startswith("Antwort:"):
            out.append(("qa", z + "\n" + zeilen[i + 1])); i += 2
        elif z.strip():
            out.append(("satz", z)); i += 1
        else:
            i += 1
    return out


def main(pfad="wissen.txt", schwelle_floskel=0.18, schwelle_frage=0.18, schwelle_dup=0.6):
    p = Path(pfad)
    text = p.read_text(encoding="utf-8")
    behalten, gesehen_fragen, gesehene_antworten, entfernt = [], set(), [], []
    for art, b in bloecke(text):
        if art == "qa":
            frage, antwort = (x.split(":", 1)[1].strip() for x in b.split("\n"))
            if frage.casefold() in gesehen_fragen:
                entfernt.append(("doppelte Frage", frage)); continue
            if floskelquote(antwort) >= schwelle_floskel and floskelquote(frage) >= schwelle_frage:
                entfernt.append(("Floskel", frage)); continue
            ta = toks(antwort)
            if any(len(ta & o) / max(len(ta | o), 1) >= schwelle_dup for o in gesehene_antworten):
                entfernt.append(("fast gleiche Antwort", frage)); continue
            gesehen_fragen.add(frage.casefold()); gesehene_antworten.append(ta)
        behalten.append((art, b))
    shutil.copy(p, p.with_suffix(".txt.bak"))
    ziel = p.with_name("wissen_bereinigt.txt")
    ziel.write_text("\n\n".join(b for _, b in behalten) + "\n", encoding="utf-8")
    print(f"{len(entfernt)} Einträge entfernt, {len(behalten)} behalten -> {ziel}")
    for grund, f in entfernt[:40]:
        print(f"  [{grund}] {f}")


if __name__ == "__main__":
    main(*(sys.argv[1:2] or ["wissen.txt"]))
