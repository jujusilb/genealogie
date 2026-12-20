# -*- coding: utf-8 -*-
"""
EXEMPLE de questions statistiques écrites en Python.
Ce fichier commence par « _ » : il est IGNORÉ. Pour t'en servir, copie-le sous un autre nom
(par exemple mes_questions.py) dans ce même dossier, modifie-le, puis F5 dans l'appli.

Chaque question est une fonction qui reçoit D (toutes les données) et renvoie un dictionnaire qui décrit le graphique.

Ce qu'il y a dans D :
  D.R        : {id: fiche} pour chaque personne. Une fiche contient :
               nom, sexe ('H'/'F'), sosa, gen (génération), branche, prenoms (liste),
               n (date de naissance), d (date de décès), age (âge au décès), n_lieu / d_lieu (id de lieu),
               pere, mere, enfants (liste d'id), metiers (liste), faits (liste des renseignements)
               Une date a .y (année), .m (mois ou None), .d (jour ou None), .num() (année décimale)
  D.famille  : les fiches de la famille (sans les témoins hors arbre)
  D.ancetres : les fiches des ancêtres directs (avec un sosa)
  D.C        : les couples : {mari, femme (fiches), mariage (date), divorce, enfants (fiches)}
  D.commune(lieu_id), D.region(lieu_id), D.pays(lieu_id), D.nom_lieu(lieu_id)
  D.con      : la connexion à la base (pour du SQL : D.con.execute("select …").fetchall())

Types de graphiques possibles (clé "type") :
  "barres"  : labels=[...], series={"nom": [valeurs]}, horizontal=True/False, textes=[...] (étiquettes des barres)
  "empile"  : labels=[...], series={"a": [...], "b": [...]}, pourcent=True/False
  "anneau"  : labels=[...], valeurs=[...]
  "histo"   : series={"nom": [valeurs]}, bins=[0, 10, 20, ...]
  "boites"  : labels=[...], valeurs=[[...], [...]]
  "nuage"   : series={"nom": [(x, y, id_personne, "texte au survol"), ...]}, tendance=True, diagonale=True, jitter=0.1
  "chaleur" : lignes_lab=[...], colonnes=[...], matrice=[[...]], textes=[[...]]
  "frise"   : items=[("étiquette", début, fin, id_personne), ...], fenetre=(1914, 1918)
  "courbe"  : x=[...], series={"nom": [...]}
  "aires"   : x=[...], series={...}  (en %)
  "multi"   : sous=[("titre", [labels], [valeurs]), ...]  (petits graphiques côte à côte)
Toujours ajouter : n=<nombre de personnes comptées>, unite="personnes", et si tu veux :
  note="phrase sous le graphique", lignes=[("texte", id_personne ou None), ...] (tableau de détail).
"""


@question("K. Mes questions", "Exemple : combien de personnes par lettre initiale du nom ?",
          "Juste un exemple pour montrer comment on écrit une question.")
def initiales(D):
    c = Counter((D.P[r["id"]]["nom"] or "?")[:1].upper() for r in D.famille)
    lettres = sorted(c)
    return {"type": "barres", "labels": lettres, "series": {"personnes": [c[x] for x in lettres]},
            "n": sum(c.values()), "unite": "personnes de la famille"}


@question("K. Mes questions", "Exemple de nuage : année de naissance et nombre d'enfants")
def exemple_nuage(D):
    pts = [(r["n"].num(), len(r["enfants"]), r["id"], r["nom"]) for r in D.famille if r["n"] and r["enfants"]]
    return {"type": "nuage", "series": {"parents": pts}, "xlabel": "année de naissance", "ylabel": "enfants",
            "tendance": True, "jitter": 0.1, "n": len(pts), "unite": "parents"}
