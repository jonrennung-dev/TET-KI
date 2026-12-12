CREATE TABLE benutzer (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    aktiv BOOLEAN NOT NULL DEFAULT TRUE
);

INSERT INTO benutzer (name, aktiv) VALUES ('Ada', TRUE);

SELECT id, name
FROM benutzer
WHERE aktiv = TRUE
ORDER BY name ASC;
