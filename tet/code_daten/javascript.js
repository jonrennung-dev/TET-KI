function begruessung(name) {
  return `Hallo, ${name}!`;
}

class Zaehler {
  constructor(start = 0) { this.wert = start; }
  erhoehen(schritt = 1) { this.wert += schritt; return this.wert; }
}

const geradeZahlen = werte => werte.filter(wert => wert % 2 === 0);
console.log(begruessung("Welt"));
