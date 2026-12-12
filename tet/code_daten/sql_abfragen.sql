CREATE TABLE kunden (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    erstellt_am TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE bestellungen (
    id INTEGER PRIMARY KEY,
    kunde_id INTEGER NOT NULL REFERENCES kunden(id),
    status TEXT NOT NULL CHECK (status IN ('offen', 'bezahlt', 'versendet')),
    betrag DECIMAL(10, 2) NOT NULL
);

CREATE INDEX idx_bestellungen_kunde ON bestellungen(kunde_id);

SELECT k.name, COUNT(b.id) AS anzahl, COALESCE(SUM(b.betrag), 0) AS umsatz
FROM kunden AS k
LEFT JOIN bestellungen AS b ON b.kunde_id = k.id
GROUP BY k.id, k.name
HAVING COALESCE(SUM(b.betrag), 0) > 100
ORDER BY umsatz DESC;

WITH monatsumsatz AS (
    SELECT DATE_TRUNC('month', erstellt_am) AS monat, SUM(betrag) AS umsatz
    FROM bestellungen
    WHERE status <> 'offen'
    GROUP BY DATE_TRUNC('month', erstellt_am)
)
SELECT monat, umsatz, LAG(umsatz) OVER (ORDER BY monat) AS vorheriger_umsatz
FROM monatsumsatz;
