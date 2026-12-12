import csv
import json
from pathlib import Path
from typing import Iterator


class JsonSpeicher:
    def __init__(self, pfad: str | Path):
        self.pfad = Path(pfad)

    def laden(self) -> list[dict]:
        if not self.pfad.exists():
            return []
        return json.loads(self.pfad.read_text(encoding="utf-8"))

    def speichern(self, eintraege: list[dict]) -> None:
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        inhalt = json.dumps(eintraege, ensure_ascii=False, indent=2)
        self.pfad.write_text(inhalt, encoding="utf-8")


def lese_csv(pfad: str | Path) -> Iterator[dict[str, str]]:
    with Path(pfad).open(newline="", encoding="utf-8") as datei:
        yield from csv.DictReader(datei)


def finde_grosse_dateien(ordner: Path, minimum: int = 1_000_000) -> list[Path]:
    return sorted(
        (pfad for pfad in ordner.rglob("*") if pfad.is_file() and pfad.stat().st_size >= minimum),
        key=lambda pfad: pfad.stat().st_size,
        reverse=True,
    )


if __name__ == "__main__":
    speicher = JsonSpeicher(Path("daten") / "beispiele.json")
    speicher.speichern([{"name": "Ada", "aktiv": True}])
    print(speicher.laden())
