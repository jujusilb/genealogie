# Généalogie

Application de bureau (Windows, Python + Tkinter) pour tenir son arbre généalogique : fiches, événements, lieux,
arbres, récit de vie, visionneuse d'actes avec transcriptions, statistiques, exports (GEDCOM, GEDZIP, Excel, PDF).

**Ce dépôt ne contient que l'application, aucune donnée.** La base (`donnees/genealogie.sqlite`), les sauvegardes et
les documents restent sur l'ordinateur.

La version est écrite dans le titre de la fenêtre ; ce qui change à chaque version : [NOUVEAUTES.md](NOUVEAUTES.md).

## Installer

1. Installer Python 3.12 ou plus récent : <https://www.python.org/downloads/> (cocher « Add Python to PATH »).
2. Télécharger ce dépôt (bouton **Code > Download ZIP**, puis décompresser), ou `git clone`.
3. Double-cliquer sur **`Lancer Genealogie.bat`**.
   Au premier lancement, il installe tout seul les modules Python nécessaires (`requirements.txt`, avec `pip`,
   connexion internet nécessaire, quelques minutes), puis ouvre l'appli. Les fois suivantes, il ouvre l'appli
   directement. Avec `git clone`, il prend aussi la dernière version de l'appli à chaque lancement (avec un ZIP, il
   faut retélécharger). (À la main, si besoin : `pip install -r requirements.txt` dans le dossier.)

## Premier lancement

La base est vide : une fenêtre d'accueil demande

1. **ton arbre** : un fichier **GEDCOM** (`.ged`, exporté de Heredis, Geneanet…) ou **GEDZIP** (`.gdz`) ;
2. le **dossier de tes sources** (images des actes) — facultatif ;
3. le **dossier de tes transcriptions** (`.txt`) — facultatif.

Sans dossier de sources, tout marche sauf la visionneuse d'actes (pas d'images).

## GEDZIP : l'arbre + les images dans un seul fichier

Comme un `.kmz` est un `.kml` zippé avec ses images, un **GEDZIP** (`.gdz`, format prévu par GEDCOM 7) est un zip qui
contient le GEDCOM et les fichiers qu'il cite. Menu **Exporter > Exporter en GEDZIP** crée un fichier avec :

- `gedcom.ged` : l'arbre, lisible par les autres logiciels ;
- `ACTES/…` : les images **des actes seulement** (celles rattachées à un acte, celles qui ont une transcription, les photos
  de sépultures) — pas tout le dossier des sources ;
- les **photos des personnes et des couples** (celles des médaillons et de l'onglet Photos, les photos de mariage) ;
- `TRANSCRIPTIONS/…` : les transcriptions ;
- `base/genealogie.sql` : la base complète. À l'import, l'appli la reprend telle quelle (témoins, détails, sépultures,
  sosa…) ; les autres logiciels l'ignorent.

À l'import, les images et transcriptions sont copiées dans le dossier `DOCUMENTS` de l'appli (`DOCUMENTS\ACTES` et
`DOCUMENTS\TRANSCRIPTIONS`) ; la visionneuse et l'inventaire des actes les trouvent tout seuls. Si le dossier des actes
ou des transcriptions noté dans les réglages n'existe pas sur l'ordinateur, l'appli cherche aussi dans `DOCUMENTS`.

## Carte

Page **🗺 Carte** (barre de gauche) : les lieux de vie sur une carte OpenStreetMap, filtrés par branche, années, zone
géographique et type d'événement ; clic sur un point : une bulle
liste ce qui s'y est passé, et chaque nom ouvre la fiche. Le même choix s'exporte en **KML**
(Google Earth, Google My Maps) : menu **Exporter > Carte des lieux**. Bouton « Localiser les adresses » : positions GPS
des rues françaises (service public adresse.data.gouv.fr).

## Voix du récit

La première fois que tu lis un récit à voix haute, l'appli propose de télécharger des voix françaises plus naturelles
([Piper](https://github.com/rhasspy/piper) : Siwis, femme, et Tom, homme ; environ 150 Mo, une seule fois). Si tu
refuses, c'est la voix de Windows qui lit. Pour les télécharger plus tard : menu **Outils > Récit : télécharger les voix**.

## Fiche Famille et noms de fichiers

- Onglet **👪 Famille** sur la fiche d'une personne : on choisit le couple (une de ses unions, ou ses parents).
  On y voit la photo du couple (ou, à défaut, les portraits des deux parents), les événements du couple,
  le père, la mère et les enfants ; un clic sur un nom ouvre sa fiche.
- Photo du couple trouvée toute seule si le nom du fichier nomme les deux conjoints, ou si elle est rangée dans un
  dossier « UNION » ; sinon bouton « ➕ Ajouter une photo du couple… ». Clic sur la photo : choisir la principale ⭐
  ou en écarter une ✘.
- **Le premier mot du nom de fichier décide** si c'est un document ou une photo : la liste des mots est dans
  `noms_de_fichiers.csv` (naissance, mariage, décès, recensement, matricule, livret, table…). Tout le reste est une photo.

## Extensions

Tout ce qui n'est pas le moteur (`genealogie.py`, `donnees.py`, `schema.sql`) est une extension retirable dans
`extensions/` : voir `extensions/LISEZMOI_EXTENSIONS.txt`.
