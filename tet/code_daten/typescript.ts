type Benutzer = { name: string; aktiv: boolean };

export function einfacheBegruessung(name: string): string {
  return `Hallo, ${name}!`;
}

async function ladeBenutzer(url: string): Promise<Benutzer[]> {
  const antwort = await fetch(url);
  return antwort.json() as Promise<Benutzer[]>;
}

const aktiv = (benutzer: Benutzer): boolean => benutzer.aktiv;
