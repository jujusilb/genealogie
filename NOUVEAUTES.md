# Nouveautés

Numéro de version : **gros changement . nouveauté . correction** (exemple : 1.3.1 corrige la 1.3.0).
La version de l'appli est écrite dans le titre de sa fenêtre.

## 1.9.0 — 29/12/2026

- Nouvel export « Exporter vers Heredis (.hmwz, ordinateur et mobile)… » (menu Exporter) : un vrai fichier Heredis,
  que Heredis pour Android, iOS et ordinateur ouvre directement (il n'accepte pas les GEDCOM ni les GEDZIP).
  Personnes (noms, prénoms, sexe, surnom, métiers), unions avec les enfants (divorces compris), événements avec date,
  heure, lieu, subdivision, âge et détail en note, sépultures en inhumations, sources avec la transcription de l'acte,
  témoins et déclarants reliés à leurs actes, commentaires en notes, numéros sosa. Au choix : seulement l'arbre
  (conseillé) ou aussi les personnes hors arbre. Le fichier part d'un modèle Heredis vide
  (`extensions/heredis/modele_vide.heredis`).
- Photos dans l'export Heredis : celles du dossier « photos / Photos nommées » vont sur la fiche de la personne, celles
  de « photos / UNION » sur le couple, avec leur miniature ; la photo du médaillon passe en premier. Les photos dont
  le nom de fichier ne désigne personne (ou deux personnes possibles) sont listées à la fin de l'export.
- GEDZIP : les photos nommées et les photos d'unions sont rattachées à leur fiche (personne ou couple) et restent
  aussi dans la liste des documents.
- GEDCOM : fichier sans BOM (Heredis ne lisait pas l'en-tête), lieux en 6 champs comme Heredis (ville, code,
  département, région, pays, subdivision) avec les coordonnées GPS.
- Médaillon : la photo du dossier « Photos nommées » est prise d'abord (sauf médaillon choisi à la main).

## 1.8.0 — 29/12/2026

- Base : les conjoints ne sont plus dans la table `unions` mais dans une table N-N `personnes_unions` (personne, union,
  `ordre` = n° de noce de cette personne pour cette union). Une union peut réunir plusieurs personnes, une personne
  avoir autant d'unions qu'il faut. La base est migrée toute seule à l'ouverture, après une copie de sécurité posée à
  côté d'elle. Une vue `v_unions` redonne les deux premiers conjoints pour les requêtes ; l'ancienne écriture
  (`conjoint1_id`, `conjoint2_id`) reste acceptée par les lots et les extensions.
- N° de noce : case « n° de noce » dans chaque bloc mariage de la fiche ; la fiche écrit « MARIAGE (2e noce) avec… »,
  le récit de vie suit l'ordre des noces, et le mini-arbre relie chaque conjoint par son propre trait (« 1re noce × »,
  « 2e noce × 1861 ») avec les enfants qui descendent du bon couple.
- Rôles : la table `roles` a des groupes (témoins, mairie, religion, santé, foyer…), et une table N-N `personnes_roles`
  note les rôles qui ne dépendent d'aucun acte : « arbre » (de la famille) et « écarté ».
- Nouvelle extension « Foyers » (page « 👪 Foyers », rubrique RÉFÉRENCES) : recherche par couple (« dupont martin »)
  et mini-arbre du foyer : les enfants du couple par un trait venant des deux parents, les demi-frères et demi-sœurs
  par un trait venant de leur seul parent (seulement ceux qui ont pu vivre sous ce toit : pas d'enfant né après un
  divorce ou un décès, ni venu d'une union plus tardive), et les « autres personnes du foyer » (grand-parent,
  domestique…), qu'on ajoute ou retire d'un clic.
- Nouvelle extension « Bibliothèque de requêtes » (page « 📚 Requêtes », rubrique ANALYSE) : 23 requêtes nommées
  (personnes, famille, couples, ascendance, descendance, actes, écartés, contrôles), avec leurs cases à remplir
  (case vide = n'importe quoi, un bout de mot suffit, sans souci des accents). Fichiers `requetes.sql` (fournies avec
  l'appli) et `donnees\requetes_perso.sql` (les siennes, jamais partagées) ; bouton « 💾 Enregistrer dans la
  bibliothèque… » dans l'Explorateur de la base.
- Nouvelle extension « À propos de la base » (page « ℹ À propos de la base », rubrique ANALYSE) : la base en chiffres,
  en tableau de bord : grands chiffres, cartes par thème, barres et jauges.

## 1.7.1 — 28/12/2026

- Onglet « Écartés » plus lisible : boutons de catégorie au-dessus de la liste (Tout, Personnes, Adresses, Documents,
  Orthographe, avec leur nombre), une ligne sur deux sur fond bleu clair, et une fiche en blocs séparés par un bandeau
  (Ce qu'on sait, Pourquoi il est écarté, Note, Repères, Dans la base, Le document, Transcription), chaque bouton dans
  le bloc qu'il concerne. La transcription a son propre fond.

## 1.7.0 — 28/12/2026

- Nouvelle extension « Écartés » (grand onglet « 🚫 Écartés », rubrique RECHERCHES) : la liste de tout ce qui a été écarté
  de l'arbre, triable, avec recherche et filtre par genre (homonyme, personne citée, naissance hors base…). À droite, une
  fiche de ce qu'on sait : ce que dit le document, pourquoi c'est écarté, date, note, la personne de la base concernée
  (bouton pour y aller), l'acte (bouton pour voir l'image) et sa transcription. En dessous, les écartés liés : cités dans
  la fiche (« voir écarté 68 »), du même acte, ou portant le même nom. L'extension ne modifie rien dans la base.

## 1.6.4 — 27/12/2026

- « À faire » : un fichier « … HD … » posé dans le même dossier qu'une capture compte comme sa version haute résolution,
  si son nom commence pareil (même type d'acte, même nom, même prénom). Exemple : « deces DUPOND Jean HD » pour
  « deces DUPOND Jean 1 », mais pas pour « deces DUPUIS Marc » ni pour « naissance DUPOND Jean ».

## 1.6.3 — 26/12/2026

- Inventaire des actes : les nombres d'une cote d'archives dans le nom d'un fichier (« 0005 », « 35292 »…) ne sont plus pris
  pour des années. Un fichier HD n'est plus rattaché par erreur à un homonyme (père et fils du même prénom, par exemple).

## 1.6.2 — 24/12/2026

- « À faire » et onglet « Actes (fichiers) » : un fichier qui a « HD » dans son nom compte comme haute résolution, quelle que
  soit sa taille (les originaux de certaines archives départementales font moins de 2500 pixels). Il sort de la liste
  « à re-télécharger ».

## 1.6.1 — 23/12/2026

- Visionneuse, liste « tous les actes » : toutes les colonnes se trient d'un clic sur leur en-tête (re-clic : ordre inverse),
  avec une flèche ▲ ▼ sur la colonne triée. Un clic sur « Transcrit » met les actes transcrits en premier.

## 1.6.0 — 23/12/2026

- Visionneuse : « Outils > Visionneuse d'actes > Ouvrir la visionneuse (tous les actes)… » liste tous les actes disponibles,
  tous types confondus. On cherche par mots, on filtre par type ou « pas encore transcrits », on ouvre d'un double-clic.
- Visionneuse : les transcriptions des documents rangés à côté du dossier des actes (ex. Archives de Paris) sont retrouvées.
- Fiche Famille (nouvel onglet « 👪 Famille ») : les parents, les enfants et la photo du couple (ou des deux parents).
- Nouveau type d'événement « Signalement » (taille, cheveux, yeux, nez…), relevé sur une fiche matricule, un passeport…
- Noms de fichiers : le premier mot dit le type de document (naissance, mariage, matricule, recensement…) ; tout le reste
  est une photo. La liste des mots est dans `noms_de_fichiers.csv`.
- Nouvelle table « écartés » : ce qu'on a lu dans un document et choisi de ne pas mettre en base, avec la raison.

## 1.5.0 — 22/12/2026

- Carte : un clic sur un point ouvre une bulle au-dessus du point, avec tous les événements du lieu (naissances, mariages,
  domiciles…). Chaque nom est un lien vers la fiche de la personne.

## 1.4.0 — 22/12/2026

- `Lancer Genealogie.bat` met l'appli à jour tout seul avant de l'ouvrir, si elle a été installée avec `git clone`.
  Sans internet, elle s'ouvre avec la version déjà là. La base et les documents ne sont jamais touchés.

## 1.3.0 — 22/12/2026

- Lieux saisis par niveaux : numéro, voie, hameau ou lieu-dit, arrondissement, commune, département, pays, continent.
  Dès qu'un niveau est reconnu, tout ce qui est à droite se remplit tout seul.
- Un lieu inconnu n'est plus créé sans rien demander : l'appli demande où il se trouve.
- Onglet Lieux : boutons « Ajouter un lieu… » et « Situer… » (pour les lieux non situés).
- À faire et arbres : la commune est affichée, jamais la rue ni le numéro seuls.
- Explorateur de la base : la liste des tables ne devrait plus disparaître quand Windows agrandit l'affichage.
- Le numéro de version est affiché dans le titre, et cette page s'ouvre par Aide > Nouveautés.

## Avant la 1.3.0 (versions non numérotées)

- 21/12/2026 : actes et transcriptions cherchés aussi dans `DOCUMENTS` ; le lanceur installe les modules Python.
- 21/12/2026 : GEDZIP avec les actes recollés et les versions HD ; icône de l'appli.
- 20/12/2026 : carte OpenStreetMap et export KML ; transcriptions rattachées aux événements ; photos dans le GEDZIP.
- 20/12/2026 : première mise en ligne.
