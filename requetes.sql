-- =====================================================================
--  BIBLIOTHÈQUE DE REQUÊTES — Généalogie
--  Chaque requête commence par un bloc d'en-tête :
--     -- @nom : le nom affiché dans l'Explorateur de la base (onglet « Requêtes enregistrées »)
--     -- @rubrique : le groupe où la ranger (Personnes, Famille, Couples, Ascendance…)
--     -- @description : ce qu'elle fait, en une ou deux phrases
--     -- @parametres : nom = valeur par défaut ; autre = valeur…   (facultatif)
--  puis le SQL, terminé par un point-virgule. Dans le SQL, un paramètre s'écrit :nom.
--  Pour les noms, prénoms, lieux (comparés avec LIKE) : case vide = n'importe quoi, un bout de mot suffit,
--  et ni les accents ni les majuscules ne comptent (« lefevre » trouve LEFÈVRE, « hél » trouve Hélène).
--  Les requêtes d'ici ne font que LIRE la base (SELECT / WITH) : l'Explorateur refuse les autres.
--  Ce fichier fait partie du code de l'appli (partagé) : exemples avec des noms inventés seulement.
--  Les requêtes que tu enregistres depuis l'Explorateur vont dans donnees\requetes_perso.sql (jamais partagé).
--  Le patronyme est toujours donné avant les prénoms.
-- =====================================================================


-- @nom : Retrouver une personne
-- @rubrique : Personnes
-- @description : Toutes les personnes qui portent ce nom et ce prénom, avec leurs dates et leurs parents.
-- @parametres : nom = DUPONT ; prenom = Jean%
SELECT p.id, p.nom, p.prenoms, p.sosa,
       (SELECT date_tri FROM v_faits f WHERE f.personne_id = p.id AND f.type IN ('Naissance','Baptême') ORDER BY f.type DESC LIMIT 1) AS naissance,
       (SELECT date_tri FROM v_faits f WHERE f.personne_id = p.id AND f.type IN ('Décès','Inhumation') ORDER BY f.type LIMIT 1) AS deces,
       pe.nom || ' ' || pe.prenoms AS pere, me.nom || ' ' || me.prenoms AS mere
FROM v_personnes p
LEFT JOIN v_personnes pe ON pe.id = p.pere_id
LEFT JOIN v_personnes me ON me.id = p.mere_id
WHERE p.nom LIKE :nom AND p.prenoms LIKE :prenom
ORDER BY p.nom, p.prenoms;


-- @nom : Une personne et sa mère (vérifiée par la filiation)
-- @rubrique : Famille
-- @description : La personne nommée et sa mère nommée, seulement si la base les relie vraiment (filiation « mère »).
--   Exemple : « je m'appelle Jean DUPONT et ma mère s'appelle Marie MARTIN ».
-- @parametres : nom = DUPONT ; prenom = Jean% ; nom_mere = MARTIN ; prenom_mere = Marie%
SELECT e.id, e.nom, e.prenoms, m.id AS mere_id, m.nom AS nom_mere, m.prenoms AS prenoms_mere
FROM v_personnes e
JOIN v_personnes m ON m.id = e.mere_id
WHERE e.nom LIKE :nom AND e.prenoms LIKE :prenom
  AND m.nom LIKE :nom_mere AND m.prenoms LIKE :prenom_mere;


-- @nom : Une personne et son père (vérifié par la filiation)
-- @rubrique : Famille
-- @description : La personne nommée et son père nommé, seulement si la base les relie vraiment (filiation « père »).
-- @parametres : nom = DUPONT ; prenom = Jean% ; nom_pere = DUPONT ; prenom_pere = Pierre%
SELECT e.id, e.nom, e.prenoms, p.id AS pere_id, p.nom AS nom_pere, p.prenoms AS prenoms_pere
FROM v_personnes e
JOIN v_personnes p ON p.id = e.pere_id
WHERE e.nom LIKE :nom AND e.prenoms LIKE :prenom
  AND p.nom LIKE :nom_pere AND p.prenoms LIKE :prenom_pere;


-- @nom : Les parents d'une personne
-- @rubrique : Famille
-- @description : Le père et la mère (filiation biologique) de chaque personne qui porte ce nom et ce prénom.
-- @parametres : nom = DUPONT ; prenom = Jean%
SELECT e.id, e.nom, e.prenoms,
       pe.id AS pere_id, pe.nom AS nom_pere, pe.prenoms AS prenoms_pere,
       me.id AS mere_id, me.nom AS nom_mere, me.prenoms AS prenoms_mere
FROM v_personnes e
LEFT JOIN v_personnes pe ON pe.id = e.pere_id
LEFT JOIN v_personnes me ON me.id = e.mere_id
WHERE e.nom LIKE :nom AND e.prenoms LIKE :prenom;


-- @nom : Les enfants d'une personne
-- @rubrique : Famille
-- @description : Tous les enfants (comme père ou comme mère), avec l'autre parent et la naissance.
-- @parametres : nom = MARTIN ; prenom = Marie%
SELECT par.nom || ' ' || par.prenoms AS parent, c.id, c.nom, c.prenoms,
       (SELECT date_tri FROM v_faits f WHERE f.personne_id = c.id AND f.type IN ('Naissance','Baptême') ORDER BY f.type DESC LIMIT 1) AS naissance,
       autre.nom || ' ' || autre.prenoms AS autre_parent
FROM v_personnes par
JOIN v_personnes c ON par.id IN (c.pere_id, c.mere_id)
LEFT JOIN v_personnes autre ON autre.id = CASE WHEN c.pere_id = par.id THEN c.mere_id ELSE c.pere_id END
WHERE par.nom LIKE :nom AND par.prenoms LIKE :prenom
ORDER BY parent, naissance;


-- @nom : Frères, sœurs, demi-frères et demi-sœurs
-- @rubrique : Famille
-- @description : Les enfants qui ont au moins un parent en commun avec la personne ; « plein » = les deux parents.
-- @parametres : nom = DUPONT ; prenom = Jean%
SELECT moi.nom || ' ' || moi.prenoms AS personne, f.id, f.nom, f.prenoms,
       CASE WHEN f.pere_id = moi.pere_id AND f.mere_id = moi.mere_id THEN 'plein'
            WHEN f.pere_id = moi.pere_id THEN 'demi (même père)' ELSE 'demi (même mère)' END AS lien,
       (SELECT date_tri FROM v_faits x WHERE x.personne_id = f.id AND x.type IN ('Naissance','Baptême') ORDER BY x.type DESC LIMIT 1) AS naissance
FROM v_personnes moi
JOIN v_personnes f ON f.id <> moi.id
 AND ((moi.pere_id IS NOT NULL AND f.pere_id = moi.pere_id) OR (moi.mere_id IS NOT NULL AND f.mere_id = moi.mere_id))
WHERE moi.nom LIKE :nom AND moi.prenoms LIKE :prenom
ORDER BY personne, naissance;


-- @nom : Les conjoints d'une personne (dans l'ordre des noces)
-- @rubrique : Couples
-- @description : Chaque union de la personne, avec son n° de noce, la date et le lieu du mariage, et un divorce s'il est noté.
-- @parametres : nom = DUPONT ; prenom = Jean%
SELECT moi.nom || ' ' || moi.prenoms AS personne, pu.union_id, pu.ordre AS no_de_noce,
       c.nom || ' ' || c.prenoms AS conjoint, autre.ordre AS no_de_noce_du_conjoint,
       (SELECT date_tri FROM v_faits f WHERE f.union_id = pu.union_id AND f.type = 'Mariage' LIMIT 1) AS mariage,
       (SELECT lieu FROM v_faits f WHERE f.union_id = pu.union_id AND f.type = 'Mariage' LIMIT 1) AS lieu_mariage,
       (SELECT date_tri FROM v_faits f WHERE f.union_id = pu.union_id AND f.type = 'Divorce' LIMIT 1) AS divorce
FROM v_personnes moi
JOIN personnes_unions pu ON pu.personne_id = moi.id
LEFT JOIN personnes_unions autre ON autre.union_id = pu.union_id AND autre.personne_id <> moi.id
LEFT JOIN v_personnes c ON c.id = autre.personne_id
WHERE moi.nom LIKE :nom AND moi.prenoms LIKE :prenom
ORDER BY personne, coalesce(no_de_noce, 99), mariage;


-- @nom : Les enfants d'un couple
-- @rubrique : Couples
-- @description : Les enfants dont les deux parents sont les deux personnes nommées (un mot de leur nom suffit).
-- @parametres : nom_1 = DUPONT ; prenom_1 = Pierre% ; nom_2 = MARTIN ; prenom_2 = Marie%
SELECT a.nom || ' ' || a.prenoms AS parent_1, b.nom || ' ' || b.prenoms AS parent_2, c.id, c.nom, c.prenoms,
       (SELECT date_tri FROM v_faits f WHERE f.personne_id = c.id AND f.type IN ('Naissance','Baptême') ORDER BY f.type DESC LIMIT 1) AS naissance
FROM v_personnes a
JOIN v_personnes b ON b.id <> a.id
JOIN v_personnes c ON (c.pere_id = a.id AND c.mere_id = b.id) OR (c.pere_id = b.id AND c.mere_id = a.id)
WHERE a.nom LIKE :nom_1 AND a.prenoms LIKE :prenom_1 AND b.nom LIKE :nom_2 AND b.prenoms LIKE :prenom_2
ORDER BY naissance;


-- @nom : Tous les ancêtres d'une personne
-- @rubrique : Ascendance
-- @description : Les ancêtres connus, génération par génération (1 = parents, 2 = grands-parents…), avec leur n° sosa.
-- @parametres : nom = DUPONT ; prenom = Jean%
WITH RECURSIVE asc(id, generation, par) AS (
    SELECT p.id, 0, 'la personne' FROM v_personnes p WHERE p.nom LIKE :nom AND p.prenoms LIKE :prenom
    UNION
    SELECT x.parent_id, a.generation + 1, x.role
    FROM asc a JOIN filiations x ON x.enfant_id = a.id AND x.type = 'biologique'
    WHERE a.generation < 30
)
SELECT a.generation, a.par AS role, p.id, p.nom, p.prenoms, p.sosa,
       (SELECT date_tri FROM v_faits f WHERE f.personne_id = p.id AND f.type IN ('Naissance','Baptême') ORDER BY f.type DESC LIMIT 1) AS naissance,
       (SELECT date_tri FROM v_faits f WHERE f.personne_id = p.id AND f.type IN ('Décès','Inhumation') ORDER BY f.type LIMIT 1) AS deces
FROM asc a JOIN v_personnes p ON p.id = a.id
ORDER BY a.generation, p.sosa;


-- @nom : Tous les descendants d'une personne
-- @rubrique : Descendance
-- @description : Les descendants connus, génération par génération (1 = enfants, 2 = petits-enfants…).
-- @parametres : nom = DUPONT ; prenom = Jean%
WITH RECURSIVE des(id, generation) AS (
    SELECT p.id, 0 FROM v_personnes p WHERE p.nom LIKE :nom AND p.prenoms LIKE :prenom
    UNION
    SELECT x.enfant_id, d.generation + 1
    FROM des d JOIN filiations x ON x.parent_id = d.id AND x.type = 'biologique'
    WHERE d.generation < 30
)
SELECT d.generation, p.id, p.nom, p.prenoms, p.sosa,
       (SELECT date_tri FROM v_faits f WHERE f.personne_id = p.id AND f.type IN ('Naissance','Baptême') ORDER BY f.type DESC LIMIT 1) AS naissance
FROM des d JOIN v_personnes p ON p.id = d.id
ORDER BY d.generation, naissance;


-- @nom : Les sosa (ancêtres directs numérotés)
-- @rubrique : Ascendance
-- @description : Toutes les personnes qui ont un n° sosa, avec leurs dates, dans l'ordre des numéros.
SELECT p.sosa, p.id, p.nom, p.prenoms,
       (SELECT date_tri FROM v_faits f WHERE f.personne_id = p.id AND f.type IN ('Naissance','Baptême') ORDER BY f.type DESC LIMIT 1) AS naissance,
       (SELECT date_tri FROM v_faits f WHERE f.personne_id = p.id AND f.type IN ('Décès','Inhumation') ORDER BY f.type LIMIT 1) AS deces
FROM v_personnes p WHERE p.sosa IS NOT NULL ORDER BY p.sosa;


-- @nom : Sosa dont on ne connaît pas la naissance
-- @rubrique : À chercher
-- @description : Les ancêtres directs sans naissance ni baptême datés : les actes à trouver en priorité.
SELECT p.sosa, p.id, p.nom, p.prenoms
FROM v_personnes p
WHERE p.sosa IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM v_faits f WHERE f.personne_id = p.id AND f.type IN ('Naissance','Baptême') AND f.date_tri IS NOT NULL)
ORDER BY p.sosa;


-- @nom : Sosa dont on ne connaît pas les parents
-- @rubrique : À chercher
-- @description : Les ancêtres directs dont le père ou la mère manque : là où l'arbre s'arrête.
SELECT p.sosa, p.id, p.nom, p.prenoms,
       CASE WHEN p.pere_id IS NULL AND p.mere_id IS NULL THEN 'père et mère'
            WHEN p.pere_id IS NULL THEN 'père' ELSE 'mère' END AS manque
FROM v_personnes p
WHERE p.sosa IS NOT NULL AND (p.pere_id IS NULL OR p.mere_id IS NULL)
ORDER BY p.sosa;


-- @nom : Tous les renseignements d'une personne
-- @rubrique : Événements
-- @description : Naissance, mariages, domiciles, métiers, décès… de la personne et de ses couples, dans l'ordre des dates.
-- @parametres : nom = DUPONT ; prenom = Jean%
SELECT p.nom || ' ' || p.prenoms AS personne, f.id AS fait_id, f.type, f.date_tri AS date, f.lieu, f.lieu_precision AS adresse,
       f.age, f.description AS detail
FROM v_personnes p
JOIN v_faits f ON f.personne_id = p.id
   OR f.union_id IN (SELECT union_id FROM personnes_unions WHERE personne_id = p.id)
WHERE p.nom LIKE :nom AND p.prenoms LIKE :prenom
ORDER BY personne, f.date_tri;


-- @nom : Les naissances dans une commune
-- @rubrique : Événements
-- @description : Toutes les naissances et tous les baptêmes dont le lieu contient ce mot (commune, hameau…).
-- @parametres : lieu = %Paris%
SELECT f.date_tri AS date, f.type, p.id, p.nom, p.prenoms, f.lieu
FROM v_faits f JOIN v_personnes p ON p.id = f.personne_id
WHERE f.type IN ('Naissance','Baptême') AND f.lieu LIKE :lieu
ORDER BY f.date_tri;


-- @nom : Les mariages d'une année
-- @rubrique : Événements
-- @description : Tous les mariages de l'année donnée, avec les deux époux et le lieu.
-- @parametres : annee = 1900
SELECT f.date_tri AS date, a.nom || ' ' || a.prenoms AS epoux_1, b.nom || ' ' || b.prenoms AS epoux_2, f.lieu
FROM v_faits f
JOIN v_unions u ON u.id = f.union_id
LEFT JOIN v_personnes a ON a.id = u.conjoint1_id
LEFT JOIN v_personnes b ON b.id = u.conjoint2_id
WHERE f.type = 'Mariage' AND substr(f.date_tri, 1, 4) = :annee
ORDER BY f.date_tri;


-- @nom : Les actes d'une personne
-- @rubrique : Actes et sources
-- @description : Les actes (et leurs images) qui prouvent un renseignement de la personne ou de ses couples.
-- @parametres : nom = DUPONT ; prenom = Jean%
SELECT DISTINCT p.nom || ' ' || p.prenoms AS personne, f.type AS renseignement, f.date_tri AS date,
       a.id AS acte_id, a.titre AS acte, af.fichier
FROM v_personnes p
JOIN v_faits f ON f.personne_id = p.id
   OR f.union_id IN (SELECT union_id FROM personnes_unions WHERE personne_id = p.id)
JOIN faits_sources fs ON fs.fait_id = f.id
JOIN actes a ON a.id = fs.acte_id
LEFT JOIN actes_fichiers af ON af.acte_id = a.id
WHERE p.nom LIKE :nom AND p.prenoms LIKE :prenom
ORDER BY personne, f.date_tri;


-- @nom : Où une personne apparaît comme témoin, parrain, déclarant…
-- @rubrique : Actes et sources
-- @description : Les actes où la personne joue un rôle (témoin, déclarant, parrain, maire…), et pour qui.
-- @parametres : nom = DUPONT ; prenom = Jean%
SELECT p.nom || ' ' || p.prenoms AS personne, r.libelle AS role, pa.lien, f.type AS acte_de, f.date_tri AS date,
       coalesce(s.nom || ' ' || s.prenoms, (SELECT a.nom || ' ' || a.prenoms || ' × ' || b.nom || ' ' || b.prenoms
                                             FROM v_unions u LEFT JOIN v_personnes a ON a.id = u.conjoint1_id
                                             LEFT JOIN v_personnes b ON b.id = u.conjoint2_id WHERE u.id = f.union_id)) AS pour_qui
FROM v_personnes p
JOIN participations pa ON pa.personne_id = p.id
JOIN roles r ON r.id = pa.role_id
JOIN v_faits f ON f.id = pa.fait_id
LEFT JOIN v_personnes s ON s.id = f.personne_id
WHERE p.nom LIKE :nom AND p.prenoms LIKE :prenom
ORDER BY personne, f.date_tri;


-- @nom : Les écartés qui citent un nom
-- @rubrique : Écartés
-- @description : Les écartés dont la description, la raison ou la note contient ce mot (un nom de famille, un lieu…).
-- @parametres : mot = %DUPONT%
SELECT e.id, e.genre, e.date_doc, e.quoi, e.raison, e.ecarte_le
FROM ecartes e
WHERE e.quoi LIKE :mot OR e.raison LIKE :mot OR e.note LIKE :mot
ORDER BY e.id;


-- @nom : Les écartés par genre
-- @rubrique : Écartés
-- @description : Combien d'écartés de chaque genre (homonyme, naissance hors base, belle-famille…).
SELECT coalesce(genre, '(sans genre)') AS genre, count(*) AS nombre
FROM ecartes GROUP BY genre ORDER BY nombre DESC;


-- @nom : Enfant né après la mort de sa mère
-- @rubrique : Contrôles
-- @description : Incohérences à vérifier : la naissance de l'enfant est datée après le décès de sa mère.
SELECT c.id, c.nom, c.prenoms, n.date_tri AS naissance, m.nom || ' ' || m.prenoms AS mere, d.date_tri AS deces_mere
FROM v_personnes c
JOIN v_personnes m ON m.id = c.mere_id
JOIN v_faits n ON n.personne_id = c.id AND n.type = 'Naissance'
JOIN v_faits d ON d.personne_id = m.id AND d.type = 'Décès'
WHERE n.date_tri > d.date_tri
ORDER BY c.nom, c.prenoms;


-- @nom : Mère de moins de 15 ans ou de plus de 50 ans
-- @rubrique : Contrôles
-- @description : Incohérences à vérifier : l'âge de la mère à la naissance de l'enfant sort de l'ordinaire.
SELECT c.id, c.nom, c.prenoms, n.date_tri AS naissance, m.nom || ' ' || m.prenoms AS mere, nm.date_tri AS naissance_mere,
       CAST(substr(n.date_tri, 1, 4) AS INTEGER) - CAST(substr(nm.date_tri, 1, 4) AS INTEGER) AS age_mere
FROM v_personnes c
JOIN v_personnes m ON m.id = c.mere_id
JOIN v_faits n  ON n.personne_id = c.id AND n.type = 'Naissance' AND n.date_tri IS NOT NULL
JOIN v_faits nm ON nm.personne_id = m.id AND nm.type = 'Naissance' AND nm.date_tri IS NOT NULL
WHERE age_mere < 15 OR age_mere > 50
ORDER BY age_mere;


-- @nom : Doublons possibles
-- @rubrique : Contrôles
-- @description : Personnes qui ont le même nom, les mêmes prénoms et la même année de naissance (ou pas de naissance).
SELECT p.nom, p.prenoms, substr(coalesce(f.date_tri, ''), 1, 4) AS annee, count(*) AS nombre, group_concat(p.id, ', ') AS ids
FROM v_personnes p
LEFT JOIN v_faits f ON f.personne_id = p.id AND f.type = 'Naissance'
GROUP BY p.nom, p.prenoms, annee
HAVING count(*) > 1
ORDER BY p.nom, p.prenoms;
