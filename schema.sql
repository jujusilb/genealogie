-- =====================================================================
--  GÉNÉALOGIE — schéma SQLite
--  Règles :
--   * chaque table a un id INTEGER PRIMARY KEY ;
--   * chaque lien est une vraie clé étrangère (REFERENCES) ;
--   * une information n'est écrite qu'à UN endroit (pas de copie en texte) ;
--   * l'identifiant d'une ligne est son id entier, et rien d'autre
--     (plus d'identifiant texte H96, HE135… depuis le 20/12/2026).
--  À exécuter avec : PRAGMA foreign_keys = ON;
-- =====================================================================
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------
-- 1. DICTIONNAIRES (listes de valeurs : on choisit dedans, on ne tape plus)
-- ---------------------------------------------------------------------
CREATE TABLE noms (                      -- patronymes : DUPONT, MARTIN…
    id       INTEGER PRIMARY KEY,
    libelle  TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE prenoms (                   -- Jean, Marie, Pierre…
    id       INTEGER PRIMARY KEY,
    libelle  TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE metiers (                   -- tailleur, brossier, plombier…
    id       INTEGER PRIMARY KEY,
    libelle  TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE types_lieux (               -- pays, région, département, commune, arrondissement,
    id       INTEGER PRIMARY KEY,        -- voie, numéro, hameau, cimetière, hôpital, camp…
    libelle  TEXT NOT NULL UNIQUE,
    ordre    INTEGER
);

CREATE TABLE categories_faits (          -- vie, religion, armée, travail…
    id       INTEGER PRIMARY KEY,
    libelle  TEXT NOT NULL UNIQUE,
    ordre    INTEGER
);

CREATE TABLE types_faits (               -- Naissance, Mariage, Décès, Domicile, Métier, Déportation…
    id           INTEGER PRIMARY KEY,
    libelle      TEXT NOT NULL UNIQUE,
    categorie_id INTEGER REFERENCES categories_faits(id) ON DELETE RESTRICT,
    concerne     TEXT NOT NULL DEFAULT 'personne' CHECK (concerne IN ('personne','union')),
    ordre        INTEGER
);

CREATE TABLE types_faits_champs (        -- les cases propres à chaque type d'événement
    id            INTEGER PRIMARY KEY,   -- (heure, convoi, décret, fin…) : remplace types_faits.champs (JSON)
    type_fait_id  INTEGER NOT NULL REFERENCES types_faits(id) ON DELETE CASCADE,
    cle           TEXT NOT NULL,
    libelle       TEXT NOT NULL,
    genre         TEXT NOT NULL DEFAULT 'texte' CHECK (genre IN ('texte','date','oui/non','nombre')),
    ordre         INTEGER,
    UNIQUE (type_fait_id, cle)
);

CREATE TABLE roles (                     -- témoin, déclarant, parrain, officier de l'état civil, maire… et « arbre », « écarté »
    id       INTEGER PRIMARY KEY,
    libelle  TEXT NOT NULL UNIQUE,
    groupe   TEXT                    -- arbre, écartés, témoins, mairie, religion, santé, foyer… (pour les listes)
);

-- ---------------------------------------------------------------------
-- 1 bis. DATES (décidé le 20/12/2026)
--   * jour / mois / année séparés, chacun peut rester vide sauf l'année ;
--   * la date est écrite dans SON calendrier (grégorien, julien, républicain) ;
--   * « precision » est un code court contrôlé par CHECK (pas une table : un CHECK
--     ne peut pas lire une autre table) ;
--   * « entre » et « période » remplissent les colonnes *_fin, les autres les laissent vides.
-- ---------------------------------------------------------------------
CREATE TABLE types_calendrier (          -- grégorien, julien, républicain
    id       INTEGER PRIMARY KEY,
    libelle  TEXT NOT NULL UNIQUE
);

CREATE TABLE dates (
    id                  INTEGER PRIMARY KEY,
    precision           TEXT NOT NULL DEFAULT 'exact'
                        CHECK (precision IN ('exact','vers','avant','après','entre','période','calculée')),
                        -- entre   = on ne sait pas quel jour entre début et fin
                        -- période = ça a duré du début à la fin (ex. internement du 11 au 26/08/1942)
                        -- calculée = déduite d'un âge (« âgé de 56 ans » -> vers 1886)
    type_calendrier_id  INTEGER NOT NULL REFERENCES types_calendrier(id) ON DELETE RESTRICT,
    jour       INTEGER CHECK (jour BETWEEN 1 AND 31),
    mois       INTEGER CHECK (mois BETWEEN 1 AND 13),     -- 13 = jours complémentaires (républicain)
    annee      INTEGER NOT NULL,
    heure      INTEGER CHECK (heure BETWEEN 0 AND 23),
    minute     INTEGER CHECK (minute BETWEEN 0 AND 59),
    jour_fin   INTEGER CHECK (jour_fin BETWEEN 1 AND 31),
    mois_fin   INTEGER CHECK (mois_fin BETWEEN 1 AND 13),
    annee_fin  INTEGER,
    tri        TEXT,   -- équivalent grégorien du début AAAA-MM-JJ, calculé par l'appli (pour trier)
    tri_fin    TEXT,   -- idem pour la fin
    -- « entre » / « période » => fin obligatoire ; sinon => aucune fin
    CHECK ( (precision IN ('entre','période') AND annee_fin IS NOT NULL)
         OR (precision NOT IN ('entre','période') AND jour_fin IS NULL AND mois_fin IS NULL AND annee_fin IS NULL) ),
    CHECK (jour IS NULL OR mois IS NOT NULL),
    CHECK (jour_fin IS NULL OR mois_fin IS NOT NULL),
    CHECK (minute IS NULL OR heure IS NOT NULL)
);

-- ---------------------------------------------------------------------
-- 2. LIEUX (arbre : pays > région > département > commune > voie > numéro)
-- ---------------------------------------------------------------------
CREATE TABLE lieux (
    id            INTEGER PRIMARY KEY,
    nom           TEXT NOT NULL,
    type_lieu_id  INTEGER NOT NULL REFERENCES types_lieux(id) ON DELETE RESTRICT,
    parent_id     INTEGER REFERENCES lieux(id) ON DELETE RESTRICT,   -- on ne supprime pas un lieu qui contient des lieux
    code_insee    TEXT,
    latitude      REAL,
    longitude     REAL,
    note          TEXT,
    CHECK (parent_id IS NULL OR parent_id <> id)
);
CREATE INDEX ix_lieux_parent ON lieux(parent_id);

CREATE TABLE lieux_noms (                -- anciens noms, autres écritures
    id       INTEGER PRIMARY KEY,
    lieu_id  INTEGER NOT NULL REFERENCES lieux(id) ON DELETE CASCADE,
    nom      TEXT NOT NULL,
    note     TEXT
);

-- ---------------------------------------------------------------------
-- 3. SOURCES ET ACTES
-- ---------------------------------------------------------------------
CREATE TABLE sources (                   -- d'où vient l'information : acte, registre, carnet d'adresses, site web…
    id      INTEGER PRIMARY KEY,
    titre   TEXT NOT NULL,
    cote    TEXT,                        -- ex. AD Landes 283W73, D4R1 2753
    note    TEXT
);

CREATE TABLE actes (                     -- un document transcrit (acte, fiche matricule, lettre…)
    id         INTEGER PRIMARY KEY,
    type       TEXT,
    titre      TEXT,
    source_id  INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    texte      TEXT,                     -- la transcription
    note       TEXT
);

CREATE TABLE actes_fichiers (            -- les images / fichiers de l'acte, dans l'ordre
    id               INTEGER PRIMARY KEY,
    acte_id          INTEGER NOT NULL REFERENCES actes(id) ON DELETE CASCADE,
    fichier          TEXT,               -- chemin de l'image (vide pour une transcription seule)
    fichier_texte    TEXT,               -- chemin du .txt
    ordre            INTEGER NOT NULL DEFAULT 1,
    UNIQUE (acte_id, ordre),
    CHECK (fichier IS NOT NULL OR fichier_texte IS NOT NULL)
);

-- ---------------------------------------------------------------------
-- 4. PERSONNES (aucun nom ni prénom écrit en texte ici)
-- ---------------------------------------------------------------------
CREATE TABLE personnes (
    id       INTEGER PRIMARY KEY,
    sexe     TEXT CHECK (sexe IN ('H','F')),
    sosa     INTEGER UNIQUE,
    surnom   TEXT
);

CREATE TABLE personnes_noms (
    id           INTEGER PRIMARY KEY,
    personne_id  INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    nom_id       INTEGER NOT NULL REFERENCES noms(id) ON DELETE RESTRICT,
    type         TEXT NOT NULL DEFAULT 'naissance' CHECK (type IN ('naissance','usage','épouse','variante')),
    ordre        INTEGER NOT NULL DEFAULT 1,
    UNIQUE (personne_id, type, ordre)
);

CREATE TABLE personnes_prenoms (
    id           INTEGER PRIMARY KEY,
    personne_id  INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    prenom_id    INTEGER NOT NULL REFERENCES prenoms(id) ON DELETE RESTRICT,
    ordre        INTEGER NOT NULL,
    usuel        INTEGER NOT NULL DEFAULT 0 CHECK (usuel IN (0,1)),
    UNIQUE (personne_id, ordre)
);

CREATE TABLE filiations (                -- remplace personnes.pere_id / mere_id
    id          INTEGER PRIMARY KEY,
    enfant_id   INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    parent_id   INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK (role IN ('père','mère')),
    type        TEXT NOT NULL DEFAULT 'biologique' CHECK (type IN ('biologique','adoptif','reconnaissance','légitimation')),
    certitude   TEXT,
    source_id   INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    note        TEXT,
    CHECK (enfant_id <> parent_id),
    UNIQUE (enfant_id, role, type)
);

CREATE TABLE unions (                    -- un couple (ou une union) ; qui en fait partie : table personnes_unions
    id            INTEGER PRIMARY KEY,
    note          TEXT
);

CREATE TABLE personnes_unions (          -- N-N : une union réunit plusieurs personnes, une personne a plusieurs unions
    id            INTEGER PRIMARY KEY,   -- l'ordre des lignes d'une union donne « conjoint 1 », « conjoint 2 »
    personne_id   INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    union_id      INTEGER NOT NULL REFERENCES unions(id)    ON DELETE CASCADE,
    ordre         INTEGER,               -- n° de noce de cette personne pour cette union (1 = premier mariage, 2 = deuxième…)
    UNIQUE (personne_id, union_id)
);
CREATE INDEX ix_personnes_unions_union ON personnes_unions(union_id);

CREATE TRIGGER tr_union_sans_personne AFTER DELETE ON personnes_unions   -- union qui n'a plus personne : supprimée
WHEN NOT EXISTS (SELECT 1 FROM personnes_unions WHERE union_id = OLD.union_id)
BEGIN
    DELETE FROM unions WHERE id = OLD.union_id;
END;

CREATE TABLE personnes_roles (           -- N-N : les rôles d'une personne qui ne dépendent d'aucun acte
    id            INTEGER PRIMARY KEY,   -- « arbre » (de la famille), « écarté »… ; les rôles d'acte sont dans participations
    personne_id   INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    role_id       INTEGER NOT NULL REFERENCES roles(id)     ON DELETE RESTRICT,
    note          TEXT,
    UNIQUE (personne_id, role_id)
);

CREATE TABLE notes (                     -- remplace personnes.note + commentaires
    id           INTEGER PRIMARY KEY,
    personne_id  INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    genre        TEXT NOT NULL DEFAULT 'commentaire' CHECK (genre IN ('fiche','commentaire','récit')),
    texte        TEXT NOT NULL,
    horodatage   TEXT                     -- quand le commentaire a été écrit
);

-- ---------------------------------------------------------------------
-- 5. FAITS (événements) : un fait concerne une personne OU une union
-- ---------------------------------------------------------------------
CREATE TABLE faits (
    id             INTEGER PRIMARY KEY,
    type_fait_id   INTEGER NOT NULL REFERENCES types_faits(id) ON DELETE RESTRICT,
    personne_id    INTEGER REFERENCES personnes(id) ON DELETE CASCADE,
    union_id       INTEGER REFERENCES unions(id)    ON DELETE CASCADE,
    date_id        INTEGER UNIQUE REFERENCES dates(id) ON DELETE SET NULL,  -- une date n'appartient qu'à un fait
    lieu_id        INTEGER REFERENCES lieux(id) ON DELETE RESTRICT,
    lieu_precision TEXT,                 -- « chez ses parents », « à son domicile »
    metier_id      INTEGER REFERENCES metiers(id) ON DELETE RESTRICT,  -- pour les faits « Métier »
    age            TEXT,                 -- âge déclaré dans l'acte
    description    TEXT,                 -- texte libre (ex-« detail »)
    CHECK ((personne_id IS NOT NULL) + (union_id IS NOT NULL) = 1)
);
CREATE INDEX ix_faits_personne ON faits(personne_id);
CREATE INDEX ix_faits_union    ON faits(union_id);
CREATE INDEX ix_faits_lieu     ON faits(lieu_id);

-- supprimer un fait supprime sa date (sinon elle resterait orpheline)
CREATE TRIGGER tr_faits_suppr_date AFTER DELETE ON faits
WHEN OLD.date_id IS NOT NULL
BEGIN
    DELETE FROM dates WHERE id = OLD.date_id;
END;
-- changer la date d'un fait supprime l'ancienne
CREATE TRIGGER tr_faits_change_date AFTER UPDATE OF date_id ON faits
WHEN OLD.date_id IS NOT NULL AND OLD.date_id IS NOT NEW.date_id
BEGIN
    DELETE FROM dates WHERE id = OLD.date_id;
END;

CREATE TABLE faits_details (             -- valeurs des cases propres au type (convoi, décret…)
    id         INTEGER PRIMARY KEY,
    fait_id    INTEGER NOT NULL REFERENCES faits(id) ON DELETE CASCADE,
    champ_id   INTEGER NOT NULL REFERENCES types_faits_champs(id) ON DELETE RESTRICT,
    valeur     TEXT NOT NULL,
    UNIQUE (fait_id, champ_id)
);

CREATE TABLE faits_liens (               -- un fait qui renvoie à une union ou à un autre fait
    id              INTEGER PRIMARY KEY, -- ex. une légitimation -> le mariage des parents
    fait_id         INTEGER NOT NULL REFERENCES faits(id) ON DELETE CASCADE,
    union_id        INTEGER REFERENCES unions(id) ON DELETE CASCADE,
    autre_fait_id   INTEGER REFERENCES faits(id)  ON DELETE CASCADE,
    nature          TEXT NOT NULL,       -- « mariage des parents », « suite de »…
    CHECK ((union_id IS NOT NULL) + (autre_fait_id IS NOT NULL) = 1)
);

CREATE TABLE faits_sources (
    id         INTEGER PRIMARY KEY,
    fait_id    INTEGER NOT NULL REFERENCES faits(id)   ON DELETE CASCADE,
    source_id  INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    acte_id    INTEGER REFERENCES actes(id) ON DELETE SET NULL,
    note       TEXT,                     -- ex. « page 60, ligne 12 »
    UNIQUE (fait_id, source_id)
);

CREATE TABLE participations (            -- témoins, déclarants, officiers… présents à un fait
    id                 INTEGER PRIMARY KEY,
    fait_id            INTEGER NOT NULL REFERENCES faits(id)     ON DELETE CASCADE,
    personne_id        INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    role_id            INTEGER NOT NULL REFERENCES roles(id)     ON DELETE RESTRICT,
    -- ce que l'acte dit de la personne CE JOUR-LÀ (pas une copie : une lecture d'acte)
    age_declare        TEXT,
    metier_id          INTEGER REFERENCES metiers(id) ON DELETE RESTRICT,
    domicile           TEXT,             -- domicile tel qu'écrit dans l'acte (« 5 rue Feutrier, Paris 18e »)
    domicile_lieu_id   INTEGER REFERENCES lieux(id)   ON DELETE RESTRICT,   -- le même, rangé dans les lieux (si fait)
    lien               TEXT,             -- « frère de la mariée »
    signe              INTEGER CHECK (signe IN (0,1)),
    source_id          INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    note               TEXT,
    UNIQUE (fait_id, personne_id, role_id)
);

-- ---------------------------------------------------------------------
-- 6. SÉPULTURES
-- ---------------------------------------------------------------------
CREATE TABLE sepultures (                -- une tombe (le cimetière est un lieu de type « cimetière »)
    id            INTEGER PRIMARY KEY,
    lieu_id       INTEGER NOT NULL REFERENCES lieux(id) ON DELETE RESTRICT,
    division      TEXT, allee TEXT, ligne TEXT, colonne TEXT, numero TEXT, case_urne TEXT,
    concession    TEXT,
    etat          TEXT,
    latitude      REAL, longitude REAL,
    reperes       TEXT,
    note          TEXT
);

CREATE TABLE sepultures_personnes (      -- qui repose dans la tombe (remplace la colonne texte « avec »)
    id             INTEGER PRIMARY KEY,
    sepulture_id   INTEGER NOT NULL REFERENCES sepultures(id) ON DELETE CASCADE,
    personne_id    INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    inhumation_fait_id INTEGER REFERENCES faits(id) ON DELETE SET NULL,
    UNIQUE (sepulture_id, personne_id)
);

CREATE TABLE sepultures_fichiers (       -- photos de la tombe (remplace la colonne texte « fichiers »)
    id            INTEGER PRIMARY KEY,
    sepulture_id  INTEGER NOT NULL REFERENCES sepultures(id) ON DELETE CASCADE,
    fichier       TEXT NOT NULL,
    ordre         INTEGER
);

-- ---------------------------------------------------------------------
-- 7. TECHNIQUE
-- ---------------------------------------------------------------------
CREATE TABLE ecartes (                   -- ce qu'on a lu dans un document et choisi de NE PAS mettre en base, avec la raison
    id          INTEGER PRIMARY KEY,
    quoi        TEXT NOT NULL,           -- ce qui est écarté (« Auguste MÜNCH, sellier, 270 faubourg Saint-Martin »)
    genre       TEXT,                    -- adresse, personne, événement, document…
    raison      TEXT NOT NULL,           -- pourquoi (« témoin hors famille », « homonyme », « bureau, pas un domicile »…)
    date_doc    TEXT,                    -- date du document, telle qu'écrite
    personne_id INTEGER REFERENCES personnes(id) ON DELETE SET NULL,   -- personne de la famille concernée, s'il y en a une
    source_id   INTEGER REFERENCES sources(id)   ON DELETE SET NULL,
    acte_id     INTEGER REFERENCES actes(id)     ON DELETE SET NULL,
    fichier     TEXT,                    -- transcription ou image d'où vient l'information
    ecarte_le   TEXT,                    -- date de la décision
    note        TEXT
);

CREATE TABLE reglages (cle TEXT PRIMARY KEY, valeur TEXT);

CREATE TABLE journal (                   -- historique des modifications et synchro entre machines
    id          INTEGER PRIMARY KEY,
    uuid        TEXT NOT NULL UNIQUE,
    horodatage  TEXT NOT NULL,
    machine     TEXT,
    table_nom   TEXT NOT NULL,
    operation   TEXT NOT NULL CHECK (operation IN ('ajout','modification','suppression')),
    ligne_code  TEXT,                    -- id de la ligne touchée
    donnees     TEXT                     -- la ligne en JSON
);

-- ---------------------------------------------------------------------
-- 8. VUES : ce que l'appli lit pour afficher (rien n'est recopié)
-- ---------------------------------------------------------------------
CREATE VIEW v_personnes AS
SELECT p.id, p.sexe, p.sosa, p.surnom,
       (SELECT group_concat(n.libelle, ' ') FROM
          (SELECT n.libelle FROM personnes_noms pn JOIN noms n ON n.id = pn.nom_id
            WHERE pn.personne_id = p.id AND pn.type = 'naissance' ORDER BY pn.ordre) n)      AS nom,
       (SELECT group_concat(pr.libelle, ' ') FROM
          (SELECT pr.libelle FROM personnes_prenoms pp JOIN prenoms pr ON pr.id = pp.prenom_id
            WHERE pp.personne_id = p.id ORDER BY pp.ordre) pr)                               AS prenoms,
       (SELECT f.parent_id FROM filiations f WHERE f.enfant_id = p.id AND f.role = 'père' AND f.type = 'biologique') AS pere_id,
       (SELECT f.parent_id FROM filiations f WHERE f.enfant_id = p.id AND f.role = 'mère' AND f.type = 'biologique') AS mere_id
FROM personnes p;

CREATE VIEW v_lieux AS                   -- nom complet : « 9, Rue Bachelet, Paris 18…, Paris, France »
-- (« Paris 18 … » est déjà dans la commune Paris : on ne répète pas la commune au-dessus d'un arrondissement)
WITH RECURSIVE chaine(depart, id, nom, type_lieu_id, profondeur, montrer) AS (
    SELECT l.id, l.id, l.nom, l.type_lieu_id, 0, 1 FROM lieux l
    UNION ALL
    SELECT c.depart, p.id, p.nom, p.type_lieu_id, c.profondeur + 1,
           NOT (c.type_lieu_id = (SELECT id FROM types_lieux WHERE libelle = 'arrondissement')
                AND p.type_lieu_id = (SELECT id FROM types_lieux WHERE libelle = 'commune'))
    FROM chaine c JOIN lieux l ON l.id = c.id JOIN lieux p ON p.id = l.parent_id
    WHERE c.profondeur < 20
)
SELECT depart AS id, group_concat(nom, ', ') AS nom_complet
FROM (SELECT * FROM chaine WHERE montrer ORDER BY depart, profondeur)
GROUP BY depart;

CREATE VIEW v_unions AS                  -- l'union avec ses deux premiers conjoints, à l'ancienne (pour les requêtes)
SELECT u.id, u.note,
       (SELECT personne_id FROM personnes_unions WHERE union_id = u.id ORDER BY id LIMIT 1)          AS conjoint1_id,
       (SELECT personne_id FROM personnes_unions WHERE union_id = u.id ORDER BY id LIMIT 1 OFFSET 1) AS conjoint2_id,
       (SELECT ordre       FROM personnes_unions WHERE union_id = u.id ORDER BY id LIMIT 1)          AS rang1,
       (SELECT ordre       FROM personnes_unions WHERE union_id = u.id ORDER BY id LIMIT 1 OFFSET 1) AS rang2
FROM unions u;

CREATE VIEW v_faits AS
SELECT f.*, t.libelle AS type, vl.nom_complet AS lieu, m.libelle AS metier,
       d.precision AS date_precision, d.tri AS date_tri, d.tri_fin AS date_tri_fin
FROM faits f
LEFT JOIN dates d       ON d.id = f.date_id
JOIN types_faits t      ON t.id = f.type_fait_id
LEFT JOIN v_lieux vl    ON vl.id = f.lieu_id
LEFT JOIN metiers m     ON m.id = f.metier_id;
