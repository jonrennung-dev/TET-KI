"""Lädt deutschen Fließtext für das Training (Wikipedia-Zufallsartikel, Project Gutenberg).

  python korpus_laden.py wiki 5          # ca. 5 MB Wikipedia nach korpus/wikipedia_de.txt
  python korpus_laden.py gutenberg 2229 2407   # Gutenberg-Bücher per ID (z. B. Faust I = 2229)
Danach trainieren:  python train_torch.py --data korpus --size small
"""
import json, re, sys, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

OUT = Path("korpus"); UA = {"User-Agent": "Lokal-KI/1.0 (Lernprojekt)"}


def hole(url):
    with urlopen(Request(url, headers=UA), timeout=20) as r:
        return r.read().decode("utf-8", errors="replace")


def wiki(mb):
    OUT.mkdir(exist_ok=True)
    ziel, groesse, ziel_bytes = OUT / "wikipedia_de.txt", 0, int(mb * 1_000_000)
    if ziel.exists():
        groesse = ziel.stat().st_size
    with ziel.open("a", encoding="utf-8") as f:
        while groesse < ziel_bytes:
            q = urlencode({"action": "query", "format": "json", "generator": "random", "grnnamespace": 0,
                           "grnlimit": 20, "prop": "extracts", "explaintext": 1, "exlimit": 20, "exintro": 0})
            try:
                seiten = json.loads(hole("https://de.wikipedia.org/w/api.php?" + q))["query"]["pages"]
            except Exception as e:
                print("Fehler:", e); time.sleep(5); continue
            for s in seiten.values():
                t = re.sub(r"==+[^=]+==+", "", s.get("extract", "")).strip()
                if len(t) > 800:
                    block = f"{s['title']}\n{t}\n\n"; f.write(block); groesse += len(block.encode())
            print(f"{groesse/1e6:.2f} MB", end="\r"); time.sleep(1)  # höflich bleiben
    print("\nFertig:", ziel)


def gutenberg(ids):
    OUT.mkdir(exist_ok=True)
    for i in ids:
        try:
            t = hole(f"https://www.gutenberg.org/cache/epub/{i}/pg{i}.txt")
        except Exception as e:
            print(i, "Fehler:", e); continue
        a = re.search(r"\*\*\* ?START OF.*?\*\*\*", t, re.S); e = re.search(r"\*\*\* ?END OF", t)
        t = t[a.end():e.start()] if a and e else t
        (OUT / f"gutenberg_{i}.txt").write_text(t.strip(), encoding="utf-8")
        print(i, "ok", len(t) // 1000, "KB"); time.sleep(2)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "wiki":
        wiki(float(sys.argv[2]))
    elif len(sys.argv) >= 3 and sys.argv[1] == "gutenberg":
        gutenberg(sys.argv[2:])
    else:
        print(__doc__)
