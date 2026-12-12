const warte = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function ladeDatensatz(url, optionen = {}) {
  const antwort = await fetch(url, {
    headers: { Accept: "application/json", ...optionen.headers },
    ...optionen,
  });
  if (!antwort.ok) {
    throw new Error(`HTTP-Fehler ${antwort.status}`);
  }
  return antwort.json();
}

async function mitWiederholung(aktion, versuche = 3) {
  let letzterFehler;
  for (let nummer = 1; nummer <= versuche; nummer += 1) {
    try {
      return await aktion();
    } catch (fehler) {
      letzterFehler = fehler;
      if (nummer < versuche) await warte(nummer * 100);
    }
  }
  throw letzterFehler;
}

function gruppiereNach(items, schluessel) {
  return items.reduce((gruppen, item) => {
    const wert = item[schluessel];
    (gruppen[wert] ??= []).push(item);
    return gruppen;
  }, {});
}

export { ladeDatensatz, mitWiederholung, gruppiereNach };
