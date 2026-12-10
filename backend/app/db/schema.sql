-- =============================================================================
-- Schéma de la base SQLite de l'application
-- =============================================================================
-- Dates : texte ISO 8601 en heure locale, au format 'YYYY-MM-DDTHH:MM:SS'.
-- Ce format à largeur fixe garantit que l'ordre alphabétique est l'ordre
-- chronologique : les comparaisons de dates se font directement en SQL.
--
-- Les tables postes, lignes et transformateurs sont une copie de config/reseau.yaml
-- (référence de la topologie), resynchronisée à chaque démarrage. Elles garantissent
-- par clé étrangère que les états et transits importés concernent des ouvrages connus.

CREATE TABLE IF NOT EXISTS postes (
    id          TEXT PRIMARY KEY,
    nom         TEXT NOT NULL,
    type        TEXT NOT NULL,
    tension_kv  INTEGER NOT NULL,
    x           REAL,
    y           REAL
);

CREATE TABLE IF NOT EXISTS lignes (
    id          TEXT PRIMARY KEY,
    nom         TEXT NOT NULL,
    poste_a     TEXT NOT NULL REFERENCES postes (id),
    poste_b     TEXT NOT NULL REFERENCES postes (id),
    tension_kv  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS transformateurs (
    id             TEXT PRIMARY KEY,
    poste_id       TEXT NOT NULL REFERENCES postes (id),
    nom            TEXT NOT NULL,
    primaire_kv    INTEGER NOT NULL,
    secondaire_kv  INTEGER NOT NULL,
    puissance_mva  REAL NOT NULL
);

-- Historique ET prévisionnel dans la même table, distingués par la colonne source.
CREATE TABLE IF NOT EXISTS etats_lignes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ligne_id    TEXT NOT NULL REFERENCES lignes (id),
    debut       TEXT NOT NULL,
    fin         TEXT,               -- NULL : période en cours, fin inconnue
    etat        TEXT NOT NULL,      -- clé d'un état de config/etats.yaml
    annotation  TEXT,
    reference   TEXT,               -- référence du chantier (programme de travaux)
    source      TEXT NOT NULL CHECK (source IN ('historique', 'previsionnel')),
    importe_le  TEXT NOT NULL,
    CHECK (fin IS NULL OR fin > debut),
    UNIQUE (ligne_id, debut, source)
);

CREATE INDEX IF NOT EXISTS idx_etats_lignes_debut ON etats_lignes (debut);
CREATE INDEX IF NOT EXISTS idx_etats_lignes_ligne ON etats_lignes (ligne_id, debut);

-- Transits : mesures issues d'une autre base, importées séparément.
CREATE TABLE IF NOT EXISTS transits (
    ligne_id    TEXT NOT NULL REFERENCES lignes (id),
    horodatage  TEXT NOT NULL,
    valeur_mw   REAL NOT NULL,      -- positif : de poste_a vers poste_b
    PRIMARY KEY (ligne_id, horodatage)
);

CREATE INDEX IF NOT EXISTS idx_transits_horodatage ON transits (horodatage);

-- Textes de contraintes associés à une ligne (affichés quand elle est hors service).
CREATE TABLE IF NOT EXISTS contraintes_lignes (
    ligne_id    TEXT NOT NULL REFERENCES lignes (id),
    numero      INTEGER NOT NULL,
    texte       TEXT NOT NULL,
    PRIMARY KEY (ligne_id, numero)
);

-- Consommation de référence de chaque poste par semaine de l'année (analyse du secours).
CREATE TABLE IF NOT EXISTS consommations_postes (
    poste_id    TEXT NOT NULL REFERENCES postes (id),
    semaine     INTEGER NOT NULL CHECK (semaine BETWEEN 1 AND 53),
    valeur_mw   REAL NOT NULL,
    PRIMARY KEY (poste_id, semaine)
);

-- Journal des imports, pour la traçabilité.
CREATE TABLE IF NOT EXISTS journal_imports (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    type_import         TEXT NOT NULL,   -- historique | travaux | transits
    fichier             TEXT NOT NULL,
    format              TEXT NOT NULL,
    nb_enregistrements  INTEGER NOT NULL,
    importe_le          TEXT NOT NULL
);

-- Scénarios de simulation sauvegardés (pour les comparer ensuite à la situation réelle).
-- contenu : JSON des actions (lignes coupées ou remises en service, ouvrages ajoutés).
CREATE TABLE IF NOT EXISTS scenarios (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nom         TEXT NOT NULL,
    instant     TEXT NOT NULL,
    contenu     TEXT NOT NULL,
    cree_le     TEXT NOT NULL
);
