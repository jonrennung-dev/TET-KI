// Fortgeschrittenes TypeScript: Generics, Decorators, async/await, Utility Types

// ── Hilfs-Typen ───────────────────────────────────────────────────────────────

type Ergebnis<T, E = string> = { ok: true; wert: T } | { ok: false; fehler: E };

function ok<T>(wert: T): Ergebnis<T> { return { ok: true, wert }; }
function fehler<E = string>(e: E): Ergebnis<never, E> { return { ok: false, fehler: e }; }

type NullSicher<T> = { [K in keyof T]-?: NonNullable<T[K]> };
type TiefReadonly<T> = { readonly [K in keyof T]: T[K] extends object ? TiefReadonly<T[K]> : T[K] };

// ── Modell ────────────────────────────────────────────────────────────────────

interface Aufgabe {
    readonly id: number;
    titel: string;
    erledigt: boolean;
    priorität: 1 | 2 | 3;
    erstellt: Date;
}

type NeueAufgabe = Omit<Aufgabe, "id" | "erstellt">;
type AufgabenUpdate = Partial<Pick<Aufgabe, "titel" | "erledigt" | "priorität">>;

// ── Generischer Repository ────────────────────────────────────────────────────

class Repository<T extends { id: number }> {
    protected readonly daten = new Map<number, T>();
    private naechsteId = 1;

    speichern(element: Omit<T, "id">): T {
        const neu = { ...element, id: this.naechsteId++ } as T;
        this.daten.set(neu.id, neu);
        return neu;
    }

    finden(id: number): Ergebnis<T> {
        const element = this.daten.get(id);
        return element ? ok(element) : fehler(`ID ${id} nicht gefunden`);
    }

    aktualisieren(id: number, änderungen: Partial<T>): Ergebnis<T> {
        const gefunden = this.daten.get(id);
        if (!gefunden) return fehler(`ID ${id} nicht gefunden`);
        const aktualisiert = { ...gefunden, ...änderungen };
        this.daten.set(id, aktualisiert);
        return ok(aktualisiert);
    }

    alle(): T[] {
        return [...this.daten.values()];
    }
}

class AufgabenRepository extends Repository<Aufgabe> {
    erstellen(eingabe: NeueAufgabe): Ergebnis<Aufgabe> {
        if (!eingabe.titel.trim()) return fehler("Titel darf nicht leer sein");
        const aufgabe = this.speichern({ ...eingabe, erstellt: new Date() });
        return ok(aufgabe);
    }

    erledigen(id: number): Ergebnis<Aufgabe> {
        return this.aktualisieren(id, { erledigt: true });
    }

    nachPriorität(): Map<number, Aufgabe[]> {
        return this.alle().reduce((map, a) => {
            const liste = map.get(a.priorität) ?? [];
            map.set(a.priorität, [...liste, a]);
            return map;
        }, new Map<number, Aufgabe[]>());
    }
}

// ── Event-System ──────────────────────────────────────────────────────────────

type Ereignis<T> = { typ: string; daten: T; zeitpunkt: Date };
type Handler<T> = (ereignis: Ereignis<T>) => void;

class Ereignisbus<Ereignisse extends Record<string, unknown>> {
    private readonly handler = new Map<keyof Ereignisse, Set<Handler<unknown>>>();

    auf<K extends keyof Ereignisse>(typ: K, fn: Handler<Ereignisse[K]>): () => void {
        if (!this.handler.has(typ)) this.handler.set(typ, new Set());
        this.handler.get(typ)!.add(fn as Handler<unknown>);
        return () => this.handler.get(typ)?.delete(fn as Handler<unknown>);
    }

    senden<K extends keyof Ereignisse>(typ: K, daten: Ereignisse[K]): void {
        const ereignis: Ereignis<Ereignisse[K]> = { typ: String(typ), daten, zeitpunkt: new Date() };
        this.handler.get(typ)?.forEach(fn => fn(ereignis as Ereignis<unknown>));
    }
}

// ── Async Pipeline ────────────────────────────────────────────────────────────

async function pipeline<T>(
    wert: T,
    ...schritte: Array<(v: T) => Promise<T> | T>
): Promise<T> {
    let aktuell = wert;
    for (const schritt of schritte) {
        aktuell = await schritt(aktuell);
    }
    return aktuell;
}

// ── Hauptprogramm ─────────────────────────────────────────────────────────────

async function main(): Promise<void> {
    const repo = new AufgabenRepository();

    const bus = new Ereignisbus<{ aufgabeErstellt: Aufgabe; aufgabeErledigt: Aufgabe }>();
    bus.auf("aufgabeErstellt", ({ daten }) => console.log("✚ Neu:", daten.titel));
    bus.auf("aufgabeErledigt", ({ daten }) => console.log("✓ Erledigt:", daten.titel));

    function erstelle(titel: string, priorität: 1|2|3): void {
        const res = repo.erstellen({ titel, erledigt: false, priorität });
        if (res.ok) bus.senden("aufgabeErstellt", res.wert);
        else console.error(res.fehler);
    }

    erstelle("Dokumentation schreiben", 3);
    erstelle("Tests ergänzen", 2);
    erstelle("Refactoring", 1);

    const erlRes = repo.erledigen(1);
    if (erlRes.ok) bus.senden("aufgabeErledigt", erlRes.wert);

    console.log("\n=== Alle Aufgaben ===");
    repo.alle()
        .sort((a, b) => b.priorität - a.priorität)
        .forEach(a => console.log(`[${a.erledigt ? "✓" : "○"}] #${a.id} – ${a.titel} (P${a.priorität})`));

    console.log("\n=== Pipeline ===");
    const ergebnis = await pipeline(
        "  hallo welt  ",
        async s => s.trim(),
        s => s.toUpperCase(),
        async s => `[${s}]`,
    );
    console.log(ergebnis);
}

main().catch(console.error);
