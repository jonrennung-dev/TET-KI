-- Fortgeschrittenes SQL: Fensterfunktionen, CTE, Trigger, Views

-- ── Tabellen ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS kunden (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT    NOT NULL,
    email      TEXT    NOT NULL UNIQUE,
    erstellt   TEXT    NOT NULL DEFAULT (date('now'))
);

CREATE TABLE IF NOT EXISTS bestellungen (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kunden_id   INTEGER NOT NULL REFERENCES kunden(id) ON DELETE CASCADE,
    betrag      REAL    NOT NULL CHECK (betrag > 0),
    status      TEXT    NOT NULL DEFAULT 'offen'
                        CHECK (status IN ('offen','bezahlt','storniert')),
    erstellt    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS produkte (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT    NOT NULL,
    preis      REAL    NOT NULL CHECK (preis >= 0),
    lager      INTEGER NOT NULL DEFAULT 0 CHECK (lager >= 0)
);

CREATE TABLE IF NOT EXISTS bestellpositionen (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    bestellung_id INTEGER NOT NULL REFERENCES bestellungen(id) ON DELETE CASCADE,
    produkt_id    INTEGER NOT NULL REFERENCES produkte(id),
    menge         INTEGER NOT NULL CHECK (menge > 0),
    einzelpreis   REAL    NOT NULL
);

-- ── Index ────────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_bestellungen_kunden ON bestellungen(kunden_id);
CREATE INDEX IF NOT EXISTS idx_bestellungen_status ON bestellungen(status);

-- ── View: Kundenumsatz ───────────────────────────────────────────────────
CREATE VIEW IF NOT EXISTS kunden_umsatz AS
SELECT
    k.id,
    k.name,
    COUNT(b.id)        AS anzahl_bestellungen,
    SUM(b.betrag)      AS gesamtumsatz,
    AVG(b.betrag)      AS durchschnitt,
    MAX(b.erstellt)    AS letzte_bestellung
FROM kunden k
LEFT JOIN bestellungen b ON b.kunden_id = k.id
    AND b.status = 'bezahlt'
GROUP BY k.id, k.name;

-- ── CTE + Fensterfunktion: Rang nach Umsatz ──────────────────────────────
WITH umsatz AS (
    SELECT
        k.name AS kunde,
        SUM(b.betrag) AS gesamt
    FROM kunden k
    JOIN bestellungen b ON b.kunden_id = k.id
    WHERE b.status = 'bezahlt'
    GROUP BY k.id, k.name
),
rang AS (
    SELECT
        kunde,
        gesamt,
        RANK()       OVER (ORDER BY gesamt DESC) AS rang,
        DENSE_RANK() OVER (ORDER BY gesamt DESC) AS dichter_rang,
        PERCENT_RANK() OVER (ORDER BY gesamt)    AS perzentil
    FROM umsatz
)
SELECT * FROM rang WHERE rang <= 10;

-- ── Laufende Summe pro Monat ─────────────────────────────────────────────
SELECT
    strftime('%Y-%m', erstellt) AS monat,
    SUM(betrag) AS monats_umsatz,
    SUM(SUM(betrag)) OVER (ORDER BY strftime('%Y-%m', erstellt)) AS kumuliert
FROM bestellungen
WHERE status = 'bezahlt'
GROUP BY monat;

-- ── Trigger: Lager bei Bestellung aktualisieren ──────────────────────────
CREATE TRIGGER IF NOT EXISTS lager_reduzieren
AFTER INSERT ON bestellpositionen
BEGIN
    UPDATE produkte
    SET lager = lager - NEW.menge
    WHERE id = NEW.produkt_id;
END;

-- ── Stored Procedure als CTE-Ersatz: Top-Produkte ────────────────────────
WITH top_produkte AS (
    SELECT
        p.name,
        SUM(bp.menge) AS verkauft,
        SUM(bp.menge * bp.einzelpreis) AS umsatz
    FROM produkte p
    JOIN bestellpositionen bp ON bp.produkt_id = p.id
    JOIN bestellungen b ON b.id = bp.bestellung_id
    WHERE b.status = 'bezahlt'
    GROUP BY p.id, p.name
)
SELECT
    name,
    verkauft,
    umsatz,
    ROUND(umsatz / SUM(umsatz) OVER () * 100, 2) AS umsatz_anteil_prozent
FROM top_produkte
ORDER BY umsatz DESC;

-- ── Rekursive CTE: Kategorie-Baum ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS kategorien (
    id        INTEGER PRIMARY KEY,
    name      TEXT    NOT NULL,
    eltern_id INTEGER REFERENCES kategorien(id)
);

WITH RECURSIVE baum AS (
    SELECT id, name, eltern_id, 0 AS tiefe, name AS pfad
    FROM kategorien WHERE eltern_id IS NULL
    UNION ALL
    SELECT k.id, k.name, k.eltern_id, b.tiefe + 1,
           b.pfad || ' > ' || k.name
    FROM kategorien k
    JOIN baum b ON b.id = k.eltern_id
)
SELECT pfad, tiefe FROM baum ORDER BY pfad;
