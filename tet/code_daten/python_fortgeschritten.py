from dataclasses import dataclass
from typing import Callable, Iterable, TypeVar
import asyncio

T = TypeVar("T")

@dataclass(frozen=True)
class Aufgabe:
    titel: str
    erledigt: bool = False

class Speicher:
    def __init__(self):
        self._aufgaben: dict[int, Aufgabe] = {}
        self._naechste_id = 1

    def speichern(self, aufgabe: Aufgabe) -> int:
        ident = self._naechste_id
        self._aufgaben[ident] = aufgabe
        self._naechste_id += 1
        return ident

    def finden(self, ident: int) -> Aufgabe | None:
        return self._aufgaben.get(ident)

async def verarbeite(items: Iterable[T], funktion: Callable[[T], T]) -> list[T]:
    await asyncio.sleep(0)
    return [funktion(item) for item in items]

async def main():
    speicher = Speicher()
    ident = speicher.speichern(Aufgabe("Dokumentation schreiben"))
    ergebnis = await verarbeite([1, 2, 3], lambda wert: wert * 2)
    print(ident, ergebnis)

if __name__ == "__main__":
    asyncio.run(main())
