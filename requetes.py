# -*- coding: utf-8 -*-
"""
Bibliothèque de requêtes nommées :
- requetes.sql, à côté de ce module : les requêtes fournies avec l'appli (code partagé, exemples inventés) ;
- donnees\requetes_perso.sql : celles que l'on enregistre soi-même (rangées avec la base, jamais partagées).

    import requetes
    for r in requetes.charger():          # [{"nom", "rubrique", "description", "parametres": [(nom, défaut)], "sql"}]
        print(r["rubrique"], r["nom"])
    cols, lignes = requetes.lancer(con, "Une personne et sa mère (vérifiée par la filiation)",
                                   {"nom": "DUPONT", "prenom": "Jean%", "nom_mere": "MARTIN", "prenom_mere": "Marie%"})
    requetes.ajouter("Mon nom", "Ma rubrique", "Ce qu'elle fait", "SELECT … WHERE nom LIKE :nom", {"nom": "DUPONT"})

Les requêtes de la bibliothèque ne font que lire la base : lancer() refuse tout ce qui n'est pas SELECT / WITH.
"""
import os
import re
import sqlite3

FICHIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "requetes.sql")
PERSO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees", "requetes_perso.sql")
_PARAM = re.compile(r"(?<!:):([A-Za-z_][A-Za-z0-9_]*)")


def charger(fichier=None):
    """Les requêtes, dans l'ordre où elles sont écrites : celles de l'appli, puis les tiennes (donnees\requetes_perso.sql)."""
    if fichier is None:
        perso = _charger_un(PERSO)
        for r in perso:
            r["perso"] = True
        return _charger_un(FICHIER) + perso
    return _charger_un(fichier)


def _charger_un(fichier):
    if not os.path.exists(fichier):
        return []
    res, cur, cle, sql = [], None, None, []
    for ligne in open(fichier, encoding="utf-8").read().splitlines():
        m = re.match(r"\s*--\s*@(\w+)\s*:\s*(.*)$", ligne)
        if m:
            k, v = m.group(1).lower(), m.group(2).strip()
            if k == "nom":
                if cur and "".join(sql).strip():
                    cur["sql"] = "\n".join(sql).strip()
                    res.append(cur)
                cur, sql = {"nom": v, "rubrique": "Autres", "description": "", "parametres": [], "sql": ""}, []
            elif cur is not None:
                cur[k] = v
            cle = k
            continue
        if cur is None:
            continue
        if ligne.strip().startswith("--") and not "".join(sql).strip():
            suite = ligne.strip()[2:].strip()
            if cle == "description" and suite:   # description sur plusieurs lignes
                cur["description"] += " " + suite
            continue
        sql.append(ligne)
        if sqlite3.complete_statement("\n".join(sql)):
            cur["sql"] = "\n".join(sql).strip()
            res.append(cur)
            cur, sql, cle = None, [], None
    if cur and "".join(sql).strip():
        cur["sql"] = "\n".join(sql).strip()
        res.append(cur)
    for r in res:   # « nom = défaut ; prenom = … » -> [(nom, défaut)], complété par les :params du SQL
        p = r.get("parametres") or ""
        liste = []
        if isinstance(p, str):
            for morceau in p.split(";"):
                if morceau.strip():
                    n, _, d = morceau.partition("=")
                    liste.append((n.strip(), d.strip()))
        noms = [n for n, _ in liste]
        for n in _PARAM.findall(r["sql"]):
            if n not in noms:
                liste.append((n, ""))
                noms.append(n)
        r["parametres"] = liste
    return res


def trouver(nom, fichier=None):
    return next((r for r in charger(fichier) if r["nom"] == nom), None)


def lecture_seule(sql):
    s = re.sub(r"--[^\n]*", "", sql).strip().lstrip("(").strip().lower()
    return s.startswith(("select", "with"))


def lancer(con, requete, valeurs=None):
    """requete : un dict de charger() ou son nom. Renvoie (colonnes, lignes)."""
    r = trouver(requete) if isinstance(requete, str) else requete
    if not r:
        raise ValueError(f"Requête inconnue : {requete}")
    if not lecture_seule(r["sql"]):
        raise ValueError("Les requêtes de la bibliothèque ne doivent que lire la base (SELECT ou WITH).")
    vals = {n: d for n, d in r["parametres"]}
    vals.update(valeurs or {})
    sql = r["sql"].rstrip().rstrip(";")
    # Recherche « humaine » pour les paramètres comparés avec LIKE :
    # - case vide = n'importe quoi ; un bout de mot suffit (« dupon » trouve DUPONT, « hél » trouve Hélène) ;
    # - sans tenir compte des accents ni des majuscules (« lefevre » trouve LEFÈVRE).
    avec_like = set(re.findall(r"\bLIKE\s+:([A-Za-z_]\w*)", sql, flags=re.I))
    for n in avec_like:
        v = str(vals.get(n) or "").strip()
        vals[n] = "%" if not v else (v if "%" in v or "_" in v else f"%{v}%")
    sql = re.sub(r"([\w.]+(?:\s*\|\|\s*'[^']*'\s*\|\|\s*[\w.]+)?)\s+LIKE\s+:([A-Za-z_]\w*)",
                 r"sans_accent(\1) LIKE sans_accent(:\2)", sql, flags=re.I)
    con.create_function("sans_accent", 1, _sans_accent, deterministic=True)
    cur = con.execute(sql, vals)
    return [c[0] for c in (cur.description or [])], cur.fetchall()


def _sans_accent(s):
    if s is None:
        return None
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(s)) if unicodedata.category(c) != "Mn").lower()


def ajouter(nom, rubrique, description, sql, defauts=None, fichier=None):
    """Ajoute une requête à la fin de donnees\requetes_perso.sql (jamais de remplacement : un nom déjà pris est refusé)."""
    fichier = fichier or PERSO
    nom = (nom or "").strip()
    if not nom:
        raise ValueError("Il faut un nom.")
    if any(r["nom"] == nom for r in charger() + charger(fichier)):
        raise ValueError(f"Une requête s'appelle déjà « {nom} ».")
    if not lecture_seule(sql):
        raise ValueError("Seules les requêtes qui lisent la base (SELECT ou WITH) peuvent être enregistrées.")
    defauts = dict(defauts or {})
    for n in _PARAM.findall(sql):
        defauts.setdefault(n, "")
    bloc = ["", "", f"-- @nom : {nom}", f"-- @rubrique : {(rubrique or 'Autres').strip()}",
            f"-- @description : {(description or '').strip()}"]
    if defauts:
        bloc.append("-- @parametres : " + " ; ".join(f"{k} = {v}" for k, v in defauts.items()))
    s = sql.strip()
    bloc.append(s if s.endswith(";") else s + ";")
    if not os.path.exists(fichier):
        bloc = ["-- Mes requêtes (enregistrées depuis l'Explorateur de la base). Même format que APPLI\\requetes.sql."] + bloc
    with open(fichier, "a", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(bloc) + "\n")
