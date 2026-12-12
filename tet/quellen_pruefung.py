"""Echte Zwei-Quellen-Prüfung für learn_topic(): Sprache, Thema und Übereinstimmung."""
import re

STOP_DE = {"der","die","das","und","ist","ein","eine","einer","einem","den","dem","des","von","mit","für",
           "auf","im","in","zu","nicht","auch","als","wird","werden","sich","oder","bei","aus","an","es","sie","er"}
STOP_EN = {"the","and","is","are","of","to","in","a","an","for","with","from","that","this","by","on","as","was","which"}
# Wikipedia-Begriffsklärungen ("KI steht für: ...") taugen nicht als Wissen
BEGRIFFSKLAERUNG = re.compile(r"\b(steht für|bezeichnet mehrere|ist der Name von|refers to|may refer to)\b", re.I)


def _woerter(text):
    return re.findall(r"[a-zäöüß]{2,}", text.lower())


def ist_deutsch(text, min_anteil=0.12):
    w = _woerter(text)
    if len(w) < 3:
        return False
    de = sum(x in STOP_DE for x in w)
    en = sum(x in STOP_EN for x in w)
    return de / len(w) >= min_anteil and de > en


def _inhaltswoerter(text):
    # Präfix 5 Zeichen als billiger Stemmer ("Flugzeug"/"Flugzeuge"/"Flugzeugs")
    return {w[:5] for w in _woerter(text) if w not in STOP_DE and len(w) > 3}


def aehnlichkeit(a, b):
    """Overlap-Koeffizient der Inhaltswörter (0..1)."""
    sa, sb = _inhaltswoerter(a), _inhaltswoerter(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / min(len(sa), len(sb))


def pruefe_quellen(thema, text1, text2, min_aehnlichkeit=0.25):
    """Gibt (ok, grund) zurück. Beide Quellen müssen deutsch sein, das Thema nennen und zueinander passen."""
    for nr, t in ((1, text1), (2, text2)):
        if not t or len(t) < 30:
            return False, f"Quelle {nr} ist leer oder zu kurz."
        if BEGRIFFSKLAERUNG.search(t[:200]):
            return False, f"Quelle {nr} ist eine Begriffsklärung."
        if not ist_deutsch(t):
            return False, f"Quelle {nr} ist nicht deutsch."
        if thema.lower()[:5] not in t.lower():
            return False, f"Quelle {nr} nennt das Thema nicht."
    score = aehnlichkeit(text1, text2)
    if score < min_aehnlichkeit:
        return False, f"Quellen widersprechen sich oder passen nicht zusammen (Ähnlichkeit {score:.2f})."
    return True, f"Ähnlichkeit {score:.2f}"
