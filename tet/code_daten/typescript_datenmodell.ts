type Ident = string | number;

type Ergebnis<T> =
  | { ok: true; wert: T }
  | { ok: false; fehler: string };

interface Benutzer {
  readonly id: Ident;
  name: string;
  rollen: string[];
  zuletztAktiv?: Date;
}

class Speicher<T extends { id: Ident }> {
  private daten = new Map<Ident, T>();

  setze(wert: T): Ergebnis<T> {
    if (this.daten.has(wert.id)) {
      return { ok: false, fehler: "ID existiert bereits" };
    }
    this.daten.set(wert.id, wert);
    return { ok: true, wert };
  }

  finde(id: Ident): T | undefined {
    return this.daten.get(id);
  }

  alle(): T[] {
    return [...this.daten.values()];
  }
}

function istAdministrator(benutzer: Benutzer): boolean {
  return benutzer.rollen.includes("admin");
}

export { Benutzer, Ergebnis, Speicher, istAdministrator };
