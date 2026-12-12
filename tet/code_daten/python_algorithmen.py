from collections import Counter, deque
from functools import lru_cache
from heapq import heappop, heappush


def gruppiere_woerter(text: str) -> dict[str, int]:
    woerter = text.lower().split()
    return dict(Counter(woerter))


def kuerzester_weg(graph: dict[str, dict[str, int]], start: str) -> dict[str, int]:
    distanzen = {knoten: float("inf") for knoten in graph}
    distanzen[start] = 0
    warteschlange = [(0, start)]
    while warteschlange:
        entfernung, knoten = heappop(warteschlange)
        if entfernung != distanzen[knoten]:
            continue
        for nachbar, gewicht in graph[knoten].items():
            neu = entfernung + gewicht
            if neu < distanzen[nachbar]:
                distanzen[nachbar] = neu
                heappush(warteschlange, (neu, nachbar))
    return distanzen


def breitensuche(graph: dict[str, list[str]], start: str) -> list[str]:
    besucht = {start}
    ergebnis = []
    queue = deque([start])
    while queue:
        knoten = queue.popleft()
        ergebnis.append(knoten)
        for nachbar in graph.get(knoten, []):
            if nachbar not in besucht:
                besucht.add(nachbar)
                queue.append(nachbar)
    return ergebnis


@lru_cache(maxsize=None)
def fibonacci(n: int) -> int:
    if n < 2:
        return n
    return fibonacci(n - 1) + fibonacci(n - 2)


def merge_sort(werte: list[int]) -> list[int]:
    if len(werte) <= 1:
        return werte[:]
    mitte = len(werte) // 2
    links = merge_sort(werte[:mitte])
    rechts = merge_sort(werte[mitte:])
    sortiert = []
    while links and rechts:
        sortiert.append((links if links[0] <= rechts[0] else rechts).pop(0))
    return sortiert + links + rechts
