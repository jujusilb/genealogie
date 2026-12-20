# -*- coding: utf-8 -*-
"""
Extension : Statistiques.
Grand onglet « 📊 Statistiques » : une liste de questions (rangées par thème) ; on clique sur une question,
le graphique qui y répond s'affiche, avec « sur N personnes connues » et, en dessous, la liste des personnes
ou des chiffres qui sont derrière (double-clic : aller sur la personne).
Sur les nuages de points et les frises : survoler un point montre qui c'est, cliquer dessus va sur la personne.

AJOUTER DES QUESTIONS PLUS TARD — deux façons :
1) Sans programmer : bouton « ➕ Nouvelle question (SQL)… ». On écrit une requête SELECT et on choisit le type
   de graphique. Les questions sont gardées dans la base (réglage « stats_questions_perso »).
   Deux tables toutes prêtes sont fournies : stat_personnes et stat_couples (voir le bouton « Aide »).
2) En Python : déposer un fichier .py dans le dossier extensions/statistiques/ (voir _exemple.py qui s'y trouve).
Rien n'est jamais écrit dans la base par cet onglet (sauf les questions SQL que tu enregistres).
"""
import os
import re
import sys
import json
import math
import glob
import uuid
import datetime
import traceback
import unicodedata
from collections import Counter, defaultdict
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

EXTENSION = {
    "nom": "Statistiques",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Des dizaines de questions sur l'arbre, chacune avec son graphique ; on peut en ajouter (SQL ou Python).",
}
NOIR = "#000000"
# palette catégorielle (ordre fixe, jamais recyclé)
COUL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
HOMME, FEMME = COUL[0], COUL[1]
ICI = os.path.dirname(os.path.abspath(__file__))
DOSSIER_PERSO = os.path.join(ICI, "statistiques")
REGLAGE = "stats_questions_perso"

# ===================================================================== dates
MOIS = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
MOIS_FR = {"janvier": 1, "janv": 1, "février": 2, "fevrier": 2, "févr": 2, "mars": 3, "avril": 4, "avr": 4, "mai": 5, "juin": 6,
           "juillet": 7, "juil": 7, "août": 8, "aout": 8, "septembre": 9, "sept": 9, "octobre": 10, "oct": 10,
           "novembre": 11, "nov": 11, "décembre": 12, "decembre": 12, "déc": 12, "dec": 12}
REP_MOIS = {"VEND": 1, "BRUM": 2, "FRIM": 3, "NIVO": 4, "PLUV": 5, "VENT": 6, "GERM": 7, "FLOR": 8, "PRAI": 9,
            "MESS": 10, "THER": 11, "FRUC": 12, "COMP": 13}
# 1er vendémiaire de chaque année républicaine (calendrier réellement appliqué)
REP_DEBUT = {1: (1792, 9, 22), 2: (1793, 9, 22), 3: (1794, 9, 22), 4: (1795, 9, 23), 5: (1796, 9, 22), 6: (1797, 9, 22),
             7: (1798, 9, 22), 8: (1799, 9, 23), 9: (1800, 9, 23), 10: (1801, 9, 23), 11: (1802, 9, 23), 12: (1803, 9, 24),
             13: (1804, 9, 23), 14: (1805, 9, 23)}
ROM = {"I": 1, "V": 5, "X": 10}
NOMS_MOIS = ["janv.", "févr.", "mars", "avril", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def romain(s):
    t = 0
    for i, c in enumerate(s):
        v = ROM.get(c, 0)
        t += -v if i + 1 < len(s) and ROM.get(s[i + 1], 0) > v else v
    return t


class Dt(tuple):
    """(année, mois|None, jour|None) + .approx (vers, avant, après…)."""
    approx = False

    @property
    def y(self):
        return self[0]

    @property
    def m(self):
        return self[1]

    @property
    def d(self):
        return self[2]

    @property
    def complete(self):
        return bool(self[1] and self[2])

    def date(self):
        try:
            return datetime.date(self[0], self[1], self[2]) if self.complete else None
        except ValueError:
            return None

    def num(self):
        """Année décimale (pour les axes)."""
        return self[0] + ((self[1] or 7) - 1) / 12 + ((self[2] or 15) - 1) / 365


def dt(y, m=None, d=None, approx=False):
    x = Dt((y, m, d))
    x.approx = approx
    return x


def lire_date(s):
    """Lit les dates Heredis/GEDCOM (« 3 SEP 1780 », « ABT 1750 », « @#DFRENCH R@ 2 PLUV an VII »…) et françaises."""
    s = (s or "").strip()
    if not s:
        return None
    approx = bool(re.match(r"(?i)(ABT|CAL|EST|BEF|AFT|BET|FROM|TO|vers|avant|après|apres|entre|environ)\b", s))
    if "@#DFRENCH R@" in s:
        m = re.search(r"(?:(\d{1,2})\s+)?(?:([A-Z]{4})\s+)?an\s+([IVX]+|\d+)", s)
        if m:
            an = int(m.group(3)) if m.group(3).isdigit() else romain(m.group(3))
            if an in REP_DEBUT:
                if m.group(2) in REP_MOIS and m.group(1):
                    j = datetime.date(*REP_DEBUT[an]) + datetime.timedelta((REP_MOIS[m.group(2)] - 1) * 30 + int(m.group(1)) - 1)
                    return dt(j.year, j.month, j.day, approx)
                return dt(REP_DEBUT[an][0] + 1, None, None, True)
        return None
    s = re.sub(r"@#D[^@]*@", "", s).strip()
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", s)
    if m:
        return dt(int(m.group(3)), int(m.group(2)), int(m.group(1)), approx)
    m = re.search(r"(?i)\b(\d{1,2})(?:er)?\s+([a-zéèûô]+)\.?\s+(\d{4})\b", s)
    if m and m.group(2).lower() in MOIS_FR:
        return dt(int(m.group(3)), MOIS_FR[m.group(2).lower()], int(m.group(1)), approx)
    m = re.search(r"\b(?:(\d{1,2})\s+)?(?:([A-Z]{3})\s+)?(\d{4})\b", s)
    if m:
        mo = MOIS.get(m.group(2)) if m.group(2) else None
        return dt(int(m.group(3)), mo, int(m.group(1)) if (m.group(1) and mo) else None, approx)
    m = re.search(r"\b(\d{1,2})/(\d{4})\b", s)
    if m:
        return dt(int(m.group(2)), int(m.group(1)), None, approx)
    return None


def annees(a, b):
    """Durée en années (décimale si les deux dates sont complètes)."""
    if not a or not b:
        return None
    da, db = a.date(), b.date()
    if da and db:
        return (db - da).days / 365.25
    v = b.y - a.y
    if a.m and b.m and (b.m, b.d or 0) < (a.m, a.d or 0):
        v -= 1
    return float(v)


def mois_entre(a, b):
    if not a or not b or not a.m or not b.m:
        return None
    return (b.y - a.y) * 12 + (b.m - a.m) + (((b.d or 15) - (a.d or 15)) / 30)


def siecle(y):
    if y is None:
        return None
    s = (y - 1) // 100 + 1
    return s


def nom_siecle(s):
    r = {16: "XVIe", 17: "XVIIe", 18: "XVIIIe", 19: "XIXe", 20: "XXe", 21: "XXIe", 15: "XVe"}
    return (r.get(s) or f"{s}e") + " s."


def cle(s):
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower()) if unicodedata.category(c) != "Mn").strip()


def cle_proche(s):
    k = cle(s).replace("ph", "f").replace("y", "i").replace("h", "").replace("-", "")
    return re.sub(r"(.)\1+", r"\1", k)


def km(a, b):
    (la1, lo1), (la2, lo2) = a, b
    p = math.pi / 180
    h = math.sin((la2 - la1) * p / 2) ** 2 + math.cos(la1 * p) * math.cos(la2 * p) * math.sin((lo2 - lo1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


# ===================================================================== métiers -> catégories
CATEGORIES_METIERS = [
    ("Terre, mer", ["cultiv", "laboure", "journalier", "vigner", "fermier", "agricult", "berger", "jardinier", "pêcheur", "pecheur",
                    "marin", "matelot", "meunier", "propriétaire cultivateur", "manouvrier", "bûcheron", "bucheron", "boureur"]),
    ("Artisanat", ["cordonnier", "tailleur", "couturi", "tisserand", "forgeron", "menuisier", "charpentier", "maçon", "macon",
                   "armurier", "tapissier", "boulanger", "boucher", "charron", "sabotier", "serrurier", "ébéniste", "ebeniste",
                   "lingère", "lingere", "modiste", "brasseur", "horloger", "peintre", "cloutier", "chapelier", "fourreur",
                   "brossier", "briq", "maroquin", "fileuse", "couvreur", "enduiseur", "photograph", "prothes"]),
    ("Commerce", ["march", "épici", "epici", "restaura", "commer", "négoc", "negoc", "aubergiste", "cabaretier", "poissonn",
                  "brocant", "boutiqu", "porteuse", "colporteur", "limonadier", "cafetier", "hôtel", "hotel", "crémi", "cremi",
                  "vendeu", "représentant", "representant", "banquier"]),
    ("Ouvrier, usine", ["ouvri", "manœuvre", "manoeuvre", "mécanicien", "mecanicien", "ajusteur", "tourneur", "chauffeur",
                        "garçon", "garcon", "employé au port", "docker", "mineur", "fondeur", "journalier au port", "camionneur",
                        "terrassier", "portefaix"]),
    ("Employé, fonctionnaire", ["employ", "secr", "comptable", "instituteur", "institutrice", "professeur", "fonctionn",
                                "commis", "facteur", "agent", "cheminot", "infirmi", "ingénieur", "ingenieur", "médecin",
                                "medecin", "avocat", "notaire", "greffier", "dessinat", "chimiste", "inspecteur", "cadre", "aide soignant",
                                "administrat", "ministère", "ministere", "justice"]),
    ("Militaire", ["soldat", "militaire", "gendarme", "sergent", "caporal", "officier", "légionnaire", "legionnaire", "marin de l'état"]),
    ("Foyer, service, rentier", ["ménagère", "menagere", "sans profession", "sans état", "sans etat", "rentier", "rentière",
                                 "domestique", "servante", "cuisinière", "cuisiniere", "femme de chambre", "blanchiss",
                                 "femme de ménage", "concierge", "propriétaire"]),
]


def categorie_metier(m):
    k = (m or "").lower()
    for nom, mots in CATEGORIES_METIERS:
        if any(w in k for w in mots):
            return nom
    return "Autre"


def propre_metier(m):
    m = re.sub(r"\[\?\]|\(.*?\)", "", (m or "")).strip(" .,;").lower()
    return m


# ===================================================================== les données (calculées une fois)
class Donnees:
    """Tout ce qu'il faut pour les questions, calculé depuis app.m (le modèle de l'appli) et la base."""

    def __init__(self, app):
        self.app = app
        self.m = m = app.m
        self.con = app.db.con
        self.P = m.P
        self.LN = getattr(m, "LN", {})
        self.L = {r["id"]: r for r in app.db.lire("lieux")}
        self.R = {}  # pid -> fiche statistique
        for pid, p in m.P.items():
            fn = self._premier(pid, "Naissance", "Baptême")
            fd = self._premier(pid, "Décès", "Inhumation")
            n = lire_date(fn["date"]) if fn else None
            d = lire_date(fd["date"]) if fd else None
            sosa = p.get("sosa")
            try:
                sosa = int(sosa) if sosa not in (None, "") else None
            except (TypeError, ValueError):
                sosa = None
            r = {
                "id": pid, "nom": m.nom(pid), "sexe": (p.get("sexe") or "").upper()[:1], "sosa": sosa,
                "gen": sosa.bit_length() if sosa else None, "branche": p.get("branche") or "Sans lien",
                "n": n, "n_fait": fn, "n_type": fn["type"] if fn else None, "n_lieu": fn.get("lieu_id") if fn else None,
                "d": d, "d_fait": fd, "d_lieu": fd.get("lieu_id") if fd else None,
                "prenoms": (p.get("prenoms") or "").split(), "pere": p.get("pere_id"), "mere": p.get("mere_id"),
                "enfants": [e for e in p.get("enfants", []) if e in m.P], "unions": p.get("unions", []),
                "metiers": [], "faits": p.get("faits", []),
            }
            r["age"] = annees(n, d) if (n and d) else None
            if r["age"] is not None and (r["age"] < 0 or r["age"] > 115):
                r["age"] = None
            b = lire_date((m.premier(pid, "Baptême") or {}).get("date"))
            r["b"] = b
            r["metiers"] = [propre_metier(f["detail"]) for f in r["faits"] if f["type"] == "Métier" and propre_metier(f["detail"])]
            self.R[pid] = r
        for x in getattr(m, "PA", {}).values():
            for pa in x:
                if pa.get("metier") and pa["personne_id"] in self.R:
                    self.R[pa["personne_id"]]["metiers"].append(propre_metier(pa["metier"]))
        self.famille = [r for r in self.R.values() if not r["branche"].startswith(("Témoins", "Sans lien"))]
        self.ancetres = [r for r in self.R.values() if r["sosa"]]
        # couples
        self.C = []
        for uid, u in m.U.items():
            a, b = u.get("conjoint1_id"), u.get("conjoint2_id")
            ra, rb = self.R.get(a), self.R.get(b)
            if ra and ra["sexe"] == "F" or (rb and rb["sexe"] == "H"):
                ra, rb = rb, ra
            fm = next((f for f in m.F if f.get("union_id") == uid and f["type"] == "Mariage" and f.get("date")), None)
            if not fm:
                fm = next((f for f in m.F if f.get("union_id") == uid and f["type"] == "Mariage"), None)
            fdv = next((f for f in m.F if f.get("union_id") == uid and f["type"] == "Divorce"), None)
            mari, femme = (ra or {}).get("id"), (rb or {}).get("id")
            enf = [e for e in self.R.values() if (mari is None or e["pere"] == mari) and (femme is None or e["mere"] == femme)
                   and (mari or femme)]
            enf.sort(key=lambda e: e["n"].num() if e["n"] else 9999)
            self.C.append({"id": uid, "mari": ra, "femme": rb, "mariage": lire_date(fm["date"]) if fm else None,
                           "m_lieu": fm.get("lieu_id") if fm else None, "divorce": lire_date(fdv["date"]) if fdv else None,
                           "enfants": enf})

    def _a_table(self, t):
        return bool(self.con.execute("select count(*) from sqlite_master where name=?", [t]).fetchone()[0])

    def _premier(self, pid, *types):
        l = [f for f in self.m.faits(pid, *types) if (f.get("date") or "").strip()]
        if not l:
            l = self.m.faits(pid, *types)
        if not l:
            return None
        return sorted(l, key=lambda f: (not (lire_date(f["date"]) or dt(0)).complete, types.index(f["type"])))[0]

    # ---- lieux
    def monter(self, lid, *types):
        vus = set()
        while lid and lid in self.L and lid not in vus:
            vus.add(lid)
            if self.L[lid]["type"] in types:
                return lid
            lid = self.L[lid]["parent_id"]
        return None

    def commune(self, lid):
        return self.monter(lid, "commune", "camp", "lieu non situé", "district") or None

    def dept(self, lid):
        return self.monter(lid, "département", "région")

    def pays(self, lid):
        return self.monter(lid, "pays")

    def nom_lieu(self, lid):
        return self.L[lid]["nom"] if lid in self.L else "?"

    def region(self, lid):
        """Département si France, sinon pays."""
        p = self.pays(lid)
        if p and self.L[p]["nom"].lower() != "france":
            return self.L[p]["nom"]
        d = self.dept(lid)
        return self.L[d]["nom"] if d else (self.L[p]["nom"] if p else None)

    def gps(self, lid):
        while lid and lid in self.L:
            l = self.L[lid]
            if l.get("latitude") is not None and l.get("longitude") is not None:
                return (l["latitude"], l["longitude"])
            lid = l["parent_id"]
        return None

    def gps_commune(self, lid):
        c = self.commune(lid) or lid
        l = self.L.get(c)
        return (l["latitude"], l["longitude"]) if l and l.get("latitude") is not None else None

    def est_paris(self, lid):
        c = self.commune(lid)
        return bool(c and cle(self.L[c]["nom"]).startswith("paris")) or ("paris" in cle(self.LN.get(lid, "")).split(",")[0])

    def proximite(self, l1, l2):
        if not l1 or not l2:
            return None
        if self.commune(l1) and self.commune(l1) == self.commune(l2):
            return "Même commune"
        if self.dept(l1) and self.dept(l1) == self.dept(l2):
            return "Même département"
        if self.pays(l1) and self.pays(l1) == self.pays(l2):
            return "Même pays"
        if self.pays(l1) and self.pays(l2):
            return "Autre pays"
        return None

    # ---- personnes
    def branche_sosa(self, sosa):
        """Branche de grand-parent (4..7) d'un sosa >= 4."""
        if not sosa or sosa < 4:
            return None
        g = sosa.bit_length()
        n = sosa >> (g - 3)
        p = next((r for r in self.ancetres if r["sosa"] == n), None)
        return p["branche"] if p else f"sosa {n}"

    def age_a(self, r, quand):
        return annees(r["n"], quand) if r and r["n"] and quand else None

    # ---- tables pour les questions SQL
    def tables_sql(self):
        con = self.con
        con.execute("drop table if exists temp.stat_personnes")
        con.execute("""create temp table stat_personnes(id varchar, nom varchar, prenoms varchar, sexe varchar,
            sosa integer, generation integer, branche varchar, annee_naissance integer, mois_naissance integer,
            jour_naissance integer, lieu_naissance varchar, departement_naissance varchar, annee_deces integer,
            mois_deces integer, lieu_deces varchar, age_deces double, nb_prenoms integer, nb_enfants integer,
            nb_unions integer, metiers varchar, pere_id varchar, mere_id varchar)""")
        rows = []
        for r in self.R.values():
            p = self.P[r["id"]]
            rows.append([r["id"], p.get("nom"), " ".join(r["prenoms"]), r["sexe"], r["sosa"], r["gen"], r["branche"],
                         r["n"].y if r["n"] else None, r["n"].m if r["n"] else None, r["n"].d if r["n"] else None,
                         self.nom_lieu(self.commune(r["n_lieu"]) or r["n_lieu"]) if r["n_lieu"] else None,
                         self.region(r["n_lieu"]) if r["n_lieu"] else None,
                         r["d"].y if r["d"] else None, r["d"].m if r["d"] else None,
                         self.nom_lieu(self.commune(r["d_lieu"]) or r["d_lieu"]) if r["d_lieu"] else None,
                         round(r["age"], 2) if r["age"] is not None else None, len(r["prenoms"]), len(r["enfants"]),
                         len(r["unions"]), ", ".join(sorted(set(r["metiers"]))), r["pere"], r["mere"]])
        if rows:
            con.executemany("insert into stat_personnes values (" + ",".join("?" * 22) + ")", rows)
        con.execute("drop table if exists temp.stat_couples")
        con.execute("""create temp table stat_couples(id varchar, mari_id varchar, femme_id varchar,
            mari varchar, femme varchar, annee_mariage integer, mois_mariage integer, age_mari double, age_femme double,
            nb_enfants integer, annee_divorce integer)""")
        rows = []
        for c in self.C:
            rows.append([c["id"], (c["mari"] or {}).get("id"), (c["femme"] or {}).get("id"), (c["mari"] or {}).get("nom"),
                         (c["femme"] or {}).get("nom"), c["mariage"].y if c["mariage"] else None,
                         c["mariage"].m if c["mariage"] else None,
                         round(self.age_a(c["mari"], c["mariage"]), 2) if self.age_a(c["mari"], c["mariage"]) is not None else None,
                         round(self.age_a(c["femme"], c["mariage"]), 2) if self.age_a(c["femme"], c["mariage"]) is not None else None,
                         len(c["enfants"]), c["divorce"].y if c["divorce"] else None])
        if rows:
            con.executemany("insert into stat_couples values (" + ",".join("?" * 11) + ")", rows)


# ===================================================================== registre des questions
QUESTIONS = []  # dicts : id, theme, titre, explication, fn(D) -> résultat, origine


def question(theme, titre, explication=""):
    """Décorateur : @question("B. Naissances…", "En quels mois… ?") def ma_fonction(D): return {...}"""
    def deco(fn):
        QUESTIONS.append({"id": f"{fn.__module__}.{fn.__name__}.{len(QUESTIONS)}", "theme": theme, "titre": titre,
                          "explication": explication, "fn": fn, "origine": "py"})
        return fn
    return deco


def message(texte, n=0):
    return {"type": "message", "texte": texte, "n": n}


def L(r, texte=None):
    """Ligne du tableau de détail : (texte, id de la personne)."""
    return (texte or r["nom"], r["id"])


def grande(r):
    """Une des 4 branches de grands-parents (« PAPA – DUPONT »…), sinon None."""
    return r["branche"] if " – " in (r["branche"] or "") else None


def vie(r):
    return f"{r['n'].y if r['n'] else '?'}–{r['d'].y if r['d'] else ''}"


A, B, C_, D_, E, F_, G_, H_, I_, J = ("A. Mon arbre en chiffres", "B. Naissances, mariages, décès", "C. Durée de vie",
                                       "D. Couples et familles", "E. Prénoms", "F. Lieux et migrations",
                                       "G. Métiers et société", "H. Histoire", "I. Mes recherches", "J. Nuages de points")


# ---------------------------------------------------------------- A. arbre
@question(A, "1. Combien d'ancêtres ai-je trouvés à chaque génération ?",
          "Pour chaque génération : les ancêtres trouvés (numéro sosa) sur le nombre possible (2, 4, 8, 16…).")
def q01(D):
    g = Counter(r["gen"] for r in D.ancetres)
    if not g:
        return message("Aucun numéro sosa dans la base.")
    gens = list(range(1, max(g) + 1))
    pct = [100 * g[x] / 2 ** (x - 1) for x in gens]
    return {"type": "barres", "labels": [f"G{x}" + (" (moi)" if x == 1 else "") for x in gens], "series": {"% trouvés": pct},
            "textes": [f"{g[x]}/{2 ** (x - 1)}" for x in gens], "ylabel": "% des ancêtres possibles", "ymax": 105,
            "n": len(D.ancetres), "unite": "ancêtres",
            "lignes": [(f"Génération {x} : {g[x]} trouvés sur {2 ** (x - 1)} ({p:.0f} %)", None) for x, p in zip(gens, pct)]}


@question(A, "2. Jusqu'à quelle génération remonte chaque branche ?")
def q02(D):
    best = {}
    for r in D.ancetres:
        if r["sosa"] >= 4:
            b = D.branche_sosa(r["sosa"])
            if b not in best or r["gen"] > best[b]["gen"] or (r["gen"] == best[b]["gen"] and (r["n"] or dt(9999)).y < (best[b]["n"] or dt(9999)).y):
                best[b] = r
    if not best:
        return message("Pas encore d'ancêtres au-delà des grands-parents.")
    ks = sorted(best, key=lambda b: best[b]["gen"])
    return {"type": "barres", "horizontal": True, "labels": ks, "series": {"génération": [best[k]["gen"] for k in ks]},
            "textes": [f"G{best[k]['gen']} – {best[k]['nom']} ({vie(best[k])})" for k in ks], "xlabel": "génération la plus lointaine",
            "n": len(D.ancetres), "unite": "ancêtres", "lignes": [L(best[k], f"{k} : {best[k]['nom']} (G{best[k]['gen']})") for k in ks]}


@question(A, "3. Quelle part de mon arbre est complète (naissance, mariage, décès connus) ?",
          "Par génération : part des ancêtres dont on a la date de naissance, de mariage, de décès. "
          "Les personnes nées après 1925 sont laissées de côté pour le décès (peut-être vivantes).")
def q03(D):
    g = defaultdict(list)
    for r in D.ancetres:
        g[r["gen"]].append(r)
    if not g:
        return message("Aucun numéro sosa.")
    gens = sorted(g)
    maries = {}
    for c in D.C:
        for x in (c["mari"], c["femme"]):
            if x and c["mariage"]:
                maries[x["id"]] = True
    sn, sm, sd = [], [], []
    for x in gens:
        l = g[x]
        sn.append(100 * sum(1 for r in l if r["n"]) / len(l))
        lm = [r for r in l if r["sosa"] > 1]
        sm.append(100 * sum(1 for r in lm if maries.get(r["id"])) / len(lm) if lm else 0)
        ld = [r for r in l if not (r["n"] and r["n"].y > 1925)]
        sd.append(100 * sum(1 for r in ld if r["d"]) / len(ld) if ld else 0)
    return {"type": "barres", "labels": [f"G{x}" for x in gens], "series": {"naissance": sn, "mariage": sm, "décès": sd},
            "ylabel": "% des ancêtres trouvés", "ymax": 105, "n": len(D.ancetres), "unite": "ancêtres",
            "lignes": [(f"G{x} ({len(g[x])} ancêtres) : naissance {a:.0f} %, mariage {b:.0f} %, décès {c:.0f} %", None)
                       for x, a, b, c in zip(gens, sn, sm, sd)]}


@question(A, "4. Combien de personnes dans chaque branche ?")
def q04(D):
    c = Counter(r["branche"] for r in D.R.values())
    ks = [k for k, _ in c.most_common()]
    return {"type": "anneau", "labels": ks, "valeurs": [c[k] for k in ks], "n": len(D.R), "unite": "personnes",
            "lignes": [(f"{k} : {c[k]}", None) for k in ks]}


@question(A, "5. Ancêtres, famille, témoins : qui est dans ma base ?")
def q05(D):
    def cat(r):
        if r["sosa"]:
            return "Ancêtres directs (sosa)"
        if r["branche"].startswith("Témoins"):
            return "Témoins hors arbre"
        if r["branche"].startswith("Sans lien"):
            return "Sans lien"
        return "Famille (frères, sœurs, oncles, conjoints…)"
    c = Counter(cat(r) for r in D.R.values())
    ks = ["Ancêtres directs (sosa)", "Famille (frères, sœurs, oncles, conjoints…)", "Témoins hors arbre", "Sans lien"]
    return {"type": "barres", "horizontal": True, "labels": ks, "series": {"personnes": [c[k] for k in ks]},
            "textes": [str(c[k]) for k in ks], "n": len(D.R), "unite": "personnes"}


@question(A, "6. Quel est mon ancêtre le plus ancien, dans chaque branche ?",
          "Pour chaque branche de grand-parent : l'ancêtre direct né le plus tôt, avec sa vie (naissance → décès).")
def q06(D):
    best = {}
    for r in D.ancetres:
        b = D.branche_sosa(r["sosa"])
        if b and r["n"] and (b not in best or r["n"].num() < best[b]["n"].num()):
            best[b] = r
    items = []
    for b, r in sorted(best.items(), key=lambda x: x[1]["n"].num()):
        items.append((f"{b} — {r['nom']}", r["n"].y, r["d"].y if r["d"] else None, r["id"]))
    return {"type": "frise", "items": items, "xlabel": "année", "n": len(D.ancetres), "unite": "ancêtres directs",
            "lignes": [L(best[b], f"{b} : {best[b]['nom']} ({vie(best[b])}, sosa {best[b]['sosa']})") for b in best]}


@question(A, "7. Combien d'ancêtres manquent, par génération et par branche ?",
          "Couleur : part des ancêtres encore inconnus. Dans chaque case : trouvés / possibles.")
def q07(D):
    br = [D.branche_sosa(s) for s in (4, 5, 6, 7)]
    gmax = max([r["gen"] for r in D.ancetres] + [3])
    gens = list(range(3, gmax + 1))
    trouves = Counter((r["gen"], D.branche_sosa(r["sosa"])) for r in D.ancetres if r["sosa"] >= 4)
    mat, txt = [], []
    for g in gens:
        poss = 2 ** (g - 3)
        mat.append([100 * (poss - trouves[(g, b)]) / poss for b in br])
        txt.append([f"{trouves[(g, b)]}/{poss}" for b in br])
    return {"type": "chaleur", "lignes_lab": [f"G{g}" for g in gens], "colonnes": br, "matrice": mat, "textes": txt,
            "legende": "% manquants", "n": len(D.ancetres), "unite": "ancêtres"}


# ---------------------------------------------------------------- B. naissances, mariages, décès
def _par_mois(dates, titre_y):
    c = Counter(x.m for x in dates)
    return {"type": "barres", "labels": NOMS_MOIS, "series": {titre_y: [c[i] for i in range(1, 13)]},
            "textes": [str(c[i]) for i in range(1, 13)], "ylabel": titre_y, "n": len(dates)}


@question(B, "8. En quels mois naît-on le plus ?", "Seules les dates avec le mois connu (et pas « vers ») comptent.")
def q08(D):
    l = [r["n"] for r in D.famille if r["n"] and r["n"].m and not r["n"].approx and r["n_type"] == "Naissance"]
    return dict(_par_mois(l, "naissances"), unite="naissances au mois connu")


@question(B, "9. En quels mois meurt-on le plus ?", "Les hivers étaient-ils meurtriers ?")
def q09(D):
    l = [r["d"] for r in D.famille if r["d"] and r["d"].m and not r["d"].approx]
    return dict(_par_mois(l, "décès"), unite="décès au mois connu")


@question(B, "10. En quels mois se marie-t-on ?", "Autrefois l'Église déconseillait de se marier pendant le carême "
          "(février-mars) et l'Avent (décembre) ; on se mariait beaucoup en janvier-février et en novembre.")
def q10(D):
    l = [c["mariage"] for c in D.C if c["mariage"] and c["mariage"].m and not c["mariage"].approx]
    return dict(_par_mois(l, "mariages"), unite="mariages au mois connu")


@question(B, "11. Quels jours de la semaine se marie-t-on ?", "Calculé d'après les dates complètes de mariage.")
def q11(D):
    c, lignes = Counter(), []
    for u in D.C:
        d = u["mariage"].date() if u["mariage"] else None
        if d:
            c[d.weekday()] += 1
            lignes.append((f"{JOURS[d.weekday()]} {d.strftime('%d/%m/%Y')} : {(u['mari'] or {}).get('nom', '?')} × {(u['femme'] or {}).get('nom', '?')}",
                           (u["mari"] or u["femme"] or {}).get("id")))
    return {"type": "barres", "labels": JOURS, "series": {"mariages": [c[i] for i in range(7)]}, "textes": [str(c[i]) for i in range(7)],
            "n": sum(c.values()), "unite": "mariages à date complète", "lignes": sorted(lignes)}


@question(B, "12. Combien de jours entre la naissance et le baptême ?", "Chaque point : une personne dont on connaît les deux dates.")
def q12(D):
    pts = []
    for r in D.R.values():
        n = lire_date((D.m.premier(r["id"], "Naissance") or {}).get("date"))
        if n and r["b"] and n.date() and r["b"].date():
            j = (r["b"].date() - n.date()).days
            if 0 <= j < 3650:
                pts.append((n.num(), j, r["id"], f"{r['nom']} : {j} jour(s)"))
    if not pts:
        return message("Aucune personne n'a à la fois une date de naissance et une date de baptême complètes.")
    return {"type": "nuage", "series": {"personnes": pts}, "xlabel": "année de naissance", "ylabel": "jours avant le baptême",
            "n": len(pts), "unite": "personnes"}


@question(B, "13. Combien de naissances par décennie ?")
def q13(D):
    c = Counter(r["n"].y // 10 * 10 for r in D.famille if r["n"])
    if not c:
        return message("Aucune année de naissance.")
    ds = list(range(min(c), max(c) + 10, 10))
    return {"type": "barres", "labels": [str(d) for d in ds], "series": {"naissances": [c[d] for d in ds]}, "rotation": 60,
            "ylabel": "naissances", "n": sum(c.values()), "unite": "naissances datées"}


@question(B, "14. Combien d'événements connus par siècle ?")
def q14(D):
    grp = {"Naissance": "Naissances, baptêmes", "Baptême": "Naissances, baptêmes", "Mariage": "Mariages", "Décès": "Décès, inhumations",
           "Inhumation": "Décès, inhumations"}
    c = defaultdict(Counter)
    for f in D.m.F:
        x = lire_date(f.get("date"))
        if x:
            c[grp.get(f["type"], "Autres (métier, domicile…)")][siecle(x.y)] += 1
    ss = sorted({s for v in c.values() for s in v})
    ks = ["Naissances, baptêmes", "Mariages", "Décès, inhumations", "Autres (métier, domicile…)"]
    return {"type": "empile", "labels": [nom_siecle(s) for s in ss], "series": {k: [c[k][s] for s in ss] for k in ks},
            "ylabel": "événements", "n": sum(sum(v.values()) for v in c.values()), "unite": "événements datés"}


# ---------------------------------------------------------------- C. durée de vie
@question(C_, "15. À quel âge mourait-on, selon les siècles ?", "Boîte : la moitié des personnes sont dans la boîte ; le trait = l'âge médian.")
def q15(D):
    g = defaultdict(list)
    for r in D.famille:
        if r["age"] is not None:
            g[siecle(r["n"].y)].append(r["age"])
    ss = sorted(g)
    return {"type": "boites", "labels": [f"nés au {nom_siecle(s)}" for s in ss], "valeurs": [g[s] for s in ss],
            "ylabel": "âge au décès (ans)", "n": sum(len(v) for v in g.values()), "unite": "personnes (naissance et décès connus)"}


@question(C_, "16. Les femmes vivaient-elles plus longtemps que les hommes ?")
def q16(D):
    h = [r["age"] for r in D.famille if r["age"] is not None and r["sexe"] == "H"]
    f = [r["age"] for r in D.famille if r["age"] is not None and r["sexe"] == "F"]
    med = lambda l: sorted(l)[len(l) // 2] if l else 0
    return {"type": "histo", "series": {"hommes": h, "femmes": f}, "bins": list(range(0, 111, 5)), "xlabel": "âge au décès (ans)",
            "ylabel": "personnes", "n": len(h) + len(f), "unite": "personnes",
            "note": f"Âge médian au décès : hommes {med(h):.0f} ans ({len(h)}), femmes {med(f):.0f} ans ({len(f)})."}


@question(C_, "17. Qui a vécu le plus longtemps ?")
def q17(D):
    l = sorted((r for r in D.famille if r["age"] is not None), key=lambda r: -r["age"])[:10][::-1]
    return {"type": "barres", "horizontal": True, "labels": [f"{r['nom']} ({vie(r)})" for r in l],
            "series": {"âge": [r["age"] for r in l]}, "textes": [f"{int(r['age'])} ans" for r in l], "xlabel": "âge au décès",
            "pids": [r["id"] for r in l], "n": sum(1 for r in D.famille if r["age"] is not None), "unite": "personnes",
            "lignes": [L(r, f"{r['nom']} : {int(r['age'])} ans") for r in l[::-1]]}


@question(C_, "18. Combien d'enfants mouraient avant 5 ans ?",
          "Par siècle de naissance. Attention : les enfants morts jeunes manquent souvent dans un arbre, le vrai chiffre est plus haut.")
def q18(D):
    g = defaultdict(lambda: [0, 0])
    morts = []
    for r in D.famille:
        if r["age"] is not None:
            s = siecle(r["n"].y)
            g[s][1] += 1
            if r["age"] < 5:
                g[s][0] += 1
                morts.append(L(r, f"{r['nom']} ({vie(r)}) : {r['age']:.1f} an(s)"))
    ss = sorted(g)
    return {"type": "barres", "labels": [nom_siecle(s) for s in ss], "series": {"% morts avant 5 ans": [100 * g[s][0] / g[s][1] for s in ss]},
            "textes": [f"{g[s][0]}/{g[s][1]}" for s in ss], "ylabel": "% des personnes", "n": sum(v[1] for v in g.values()),
            "unite": "personnes (naissance et décès connus)", "lignes": morts}


@question(C_, "19. L'âge au décès diffère-t-il selon les branches ?")
def q19(D):
    g = defaultdict(list)
    for r in D.famille:
        if r["age"] is not None and grande(r):
            g[grande(r)].append(r["age"])
    ks = sorted(g)
    return {"type": "boites", "labels": ks, "valeurs": [g[k] for k in ks], "ylabel": "âge au décès (ans)", "rotation": 20,
            "n": sum(len(v) for v in g.values()), "unite": "personnes"}


@question(C_, "20. Quelles années couvre chaque génération d'ancêtres ?", "De la première naissance au dernier décès connus de la génération.")
def q20(D):
    g = defaultdict(list)
    for r in D.ancetres:
        g[r["gen"]].append(r)
    items = []
    for x in sorted(g):
        ns = [r["n"].y for r in g[x] if r["n"]]
        ds = [r["d"].y for r in g[x] if r["d"]]
        if ns:
            items.append((f"G{x} ({len(g[x])} ancêtres)", min(ns), max(ds + ns), None))
    return {"type": "frise", "items": items, "xlabel": "année", "n": len(D.ancetres), "unite": "ancêtres"}


# ---------------------------------------------------------------- D. couples
@question(D_, "21. À quel âge se mariait-on, selon les époques ?", "Chaque point : un homme (bleu) ou une femme (orange) le jour de son mariage.")
def q21(D):
    h, f = [], []
    for c in D.C:
        if not c["mariage"]:
            continue
        for r, l in ((c["mari"], h), (c["femme"], f)):
            a = D.age_a(r, c["mariage"])
            if a is not None and 10 < a < 90:
                l.append((c["mariage"].num(), a, r["id"], f"{r['nom']} : {a:.0f} ans en {c['mariage'].y}"))
    return {"type": "nuage", "series": {"hommes": h, "femmes": f}, "xlabel": "année du mariage", "ylabel": "âge au mariage",
            "tendance": True, "n": len(h) + len(f), "unite": "mariés (âge connu)"}


@question(D_, "22. Quel écart d'âge entre les époux ?", "Âge du mari moins âge de la femme : positif = le mari est plus âgé.")
def q22(D):
    v, lignes = [], []
    for c in D.C:
        if c["mari"] and c["femme"] and c["mari"]["n"] and c["femme"]["n"]:
            e = annees(c["femme"]["n"], c["mari"]["n"])
            e = -e
            v.append(e)
            lignes.append(L(c["mari"], f"{c['mari']['nom']} × {c['femme']['nom']} : {e:+.0f} ans"))
    return {"type": "histo", "series": {"couples": v}, "bins": list(range(-20, 31, 2)), "xlabel": "écart d'âge (ans)",
            "ylabel": "couples", "n": len(v), "unite": "couples", "lignes": sorted(lignes, key=lambda x: x[0])}


@question(D_, "23. Combien d'enfants par couple, selon les générations ?",
          "Couples d'ancêtres directs ; génération = celle du mari ou de la femme sosa. Seuls les enfants présents dans la base comptent.")
def q23(D):
    g = defaultdict(list)
    for c in D.C:
        s = next((x for x in (c["mari"], c["femme"]) if x and x["sosa"]), None)
        if s and s["gen"] > 1:
            g[s["gen"]].append(len(c["enfants"]))
    gens = sorted(g)
    return {"type": "barres", "labels": [f"G{x}" for x in gens], "series": {"enfants en moyenne": [sum(g[x]) / len(g[x]) for x in gens]},
            "textes": [f"{sum(g[x]) / len(g[x]):.1f} ({len(g[x])} c.)" for x in gens], "ylabel": "enfants par couple",
            "n": sum(len(v) for v in g.values()), "unite": "couples d'ancêtres"}


@question(D_, "24. À quel âge avait-on son premier enfant ? Et son dernier ?")
def q24(D):
    g = defaultdict(list)
    for r in D.famille:
        enf = [D.R[e] for e in r["enfants"] if D.R[e]["n"]]
        if not enf or not r["n"]:
            continue
        enf.sort(key=lambda e: e["n"].num())
        qui = "Père" if r["sexe"] == "H" else "Mère"
        g[qui + ", 1er enfant"].append(annees(r["n"], enf[0]["n"]))
        if len(enf) > 1:
            g[qui + ", dernier enfant"].append(annees(r["n"], enf[-1]["n"]))
    ks = ["Père, 1er enfant", "Père, dernier enfant", "Mère, 1er enfant", "Mère, dernier enfant"]
    return {"type": "boites", "labels": ks, "valeurs": [[x for x in g[k] if 10 < x < 80] for k in ks], "ylabel": "âge du parent (ans)",
            "n": len(g["Père, 1er enfant"]) + len(g["Mère, 1er enfant"]), "unite": "parents"}


@question(D_, "25. Combien de temps entre le mariage et le premier enfant ?",
          "En mois. Négatif = l'enfant est né avant le mariage ; moins de 8 mois = conçu avant le mariage.")
def q25(D):
    v, lignes = [], []
    for c in D.C:
        e = next((e for e in c["enfants"] if e["n"] and e["n"].m), None)
        if c["mariage"] and e:
            x = mois_entre(c["mariage"], e["n"])
            if x is not None and -240 < x < 480:
                v.append(x)
                lignes.append(L(e, f"{x:+.0f} mois : {e['nom']} (parents mariés en {c['mariage'].y})"))
    avant = sum(1 for x in v if x < 8)
    return {"type": "histo", "series": {"couples": v}, "bins": list(range(-36, 121, 6)), "xlabel": "mois après le mariage",
            "ylabel": "couples", "n": len(v), "unite": "couples", "note": f"{avant} premier(s) enfant(s) né(s) moins de 8 mois après le mariage.",
            "lignes": sorted(lignes, key=lambda x: float(x[0].split()[0]))}


@question(D_, "26. Combien de remariages et de veuvages ?", "Nombre d'unions par personne ; en dessous, les remariés et le temps écoulé.")
def q26(D):
    c = Counter()
    lignes = []
    for r in D.famille:
        k = len(r["unions"])
        if k:
            c["3 ou plus" if k >= 3 else str(k)] += 1
        if k >= 2:
            us = [x for x in D.C if r["id"] in ((x["mari"] or {}).get("id"), (x["femme"] or {}).get("id"))]
            us.sort(key=lambda x: x["mariage"].num() if x["mariage"] else 9999)
            t = []
            for a, b in zip(us, us[1:]):
                conj = a["femme"] if (a["mari"] or {}).get("id") == r["id"] else a["mari"]
                if a["divorce"]:
                    t.append("divorce")
                elif conj and conj["d"] and b["mariage"]:
                    t.append(f"veuf/veuve, remarié(e) {annees(conj['d'], b['mariage']):.1f} an(s) après")
                else:
                    t.append("?")
            lignes.append(L(r, f"{r['nom']} : {k} unions — " + " ; ".join(t)))
    ks = ["1", "2", "3 ou plus"]
    return {"type": "barres", "labels": [f"{k} union(s)" for k in ks], "series": {"personnes": [c[k] for k in ks]},
            "textes": [str(c[k]) for k in ks], "n": sum(c.values()), "unite": "personnes mariées", "lignes": lignes}


@question(D_, "27. Combien de temps durait un mariage ?", "Du mariage au premier décès des deux époux (ou au divorce).")
def q27(D):
    v, lignes = [], []
    for c in D.C:
        fins = [x["d"] for x in (c["mari"], c["femme"]) if x and x["d"]] + ([c["divorce"]] if c["divorce"] else [])
        if c["mariage"] and fins and c["mari"] and c["femme"]:
            fin = min(fins, key=lambda x: x.num())
            a = annees(c["mariage"], fin)
            if a is not None and a >= 0:
                v.append(a)
                lignes.append(L(c["mari"], f"{a:.0f} ans : {c['mari']['nom']} × {c['femme']['nom']}"))
    return {"type": "histo", "series": {"mariages": v}, "bins": list(range(0, 76, 5)), "xlabel": "durée (ans)", "ylabel": "mariages",
            "n": len(v), "unite": "mariages", "lignes": sorted(lignes, key=lambda x: -float(x[0].split()[0]))}


# ---------------------------------------------------------------- E. prénoms
@question(E, "28. Quels sont les 20 prénoms les plus portés ?", "Tous les prénoms comptent (1er, 2e, 3e…).")
def q28(D):
    c = Counter(p for r in D.famille for p in r["prenoms"])
    l = c.most_common(20)[::-1]
    return {"type": "barres", "horizontal": True, "labels": [k for k, _ in l], "series": {"personnes": [v for _, v in l]},
            "textes": [str(v) for _, v in l], "n": len(D.famille), "unite": "personnes de la famille"}


@question(E, "29. Quels prénoms à quel siècle ?", "Les 15 prénoms les plus portés, comptés par siècle de naissance.")
def q29(D):
    c = Counter(p for r in D.famille for p in r["prenoms"])
    top = [k for k, _ in c.most_common(15)]
    g = defaultdict(Counter)
    for r in D.famille:
        if r["n"]:
            for p in r["prenoms"]:
                g[siecle(r["n"].y)][p] += 1
    ss = sorted(g)
    return {"type": "chaleur", "lignes_lab": top, "colonnes": [nom_siecle(s) for s in ss],
            "matrice": [[g[s][p] for s in ss] for p in top], "textes": [[str(g[s][p] or "") for s in ss] for p in top],
            "legende": "personnes", "n": sum(1 for r in D.famille if r["n"]), "unite": "personnes nées à une date connue"}


@question(E, "30. Les prénoms se transmettent-ils ?",
          "L'enfant porte-t-il un prénom de son père, de sa mère, d'un grand-parent, de son parrain ou de sa marraine ?")
def q30(D):
    parr = defaultdict(list)  # enfant -> prénoms de parrain/marraine
    for f_id, l in getattr(D.m, "PF", {}).items():
        f = D.m.FI.get(f_id)
        for pa in l:
            if f and pa.get("role") in ("parrain", "marraine") and f.get("personne_id") in D.R and pa["personne_id"] in D.R:
                parr[f["personne_id"]] += D.R[pa["personne_id"]]["prenoms"]
    ks = ["prénom du père", "prénom de la mère", "prénom d'un grand-parent", "prénom du parrain/marraine", "aucun"]
    g = defaultdict(Counter)
    for r in D.famille:
        if not r["n"] or not r["prenoms"] or not (r["pere"] in D.R or r["mere"] in D.R):
            continue
        mes = {cle(p) for p in r["prenoms"]}
        pr = lambda i: {cle(p) for p in D.R[i]["prenoms"]} if i in D.R else set()
        gp = set()
        for par in (r["pere"], r["mere"]):
            if par in D.R:
                gp |= pr(D.R[par]["pere"]) | pr(D.R[par]["mere"])
        if mes & pr(r["pere"]):
            k = ks[0]
        elif mes & pr(r["mere"]):
            k = ks[1]
        elif mes & gp:
            k = ks[2]
        elif mes & {cle(p) for p in parr.get(r["id"], [])}:
            k = ks[3]
        else:
            k = ks[4]
        g[siecle(r["n"].y)][k] += 1
    ss = sorted(g)
    return {"type": "empile", "pourcent": True, "labels": [nom_siecle(s) for s in ss], "series": {k: [g[s][k] for s in ss] for k in ks},
            "ylabel": "% des enfants", "n": sum(sum(v.values()) for v in g.values()), "unite": "enfants (un parent connu)",
            "note": "Un enfant est compté une seule fois, dans la première case qui marche (père, puis mère, puis grand-parent…)."}


@question(E, "31. Combien de prénoms portait-on ?")
def q31(D):
    g = defaultdict(Counter)
    for r in D.famille:
        if r["n"] and r["prenoms"]:
            k = len(r["prenoms"])
            g[siecle(r["n"].y)]["4 ou plus" if k >= 4 else str(k)] += 1
    ss = sorted(g)
    ks = ["1", "2", "3", "4 ou plus"]
    return {"type": "empile", "pourcent": True, "labels": [nom_siecle(s) for s in ss],
            "series": {f"{k} prénom(s)": [g[s][k] for s in ss] for k in ks}, "ylabel": "% des personnes",
            "n": sum(sum(v.values()) for v in g.values()), "unite": "personnes"}


@question(E, "32. Les prénoms diffèrent-ils selon les branches ?", "Les 6 prénoms les plus portés dans chaque branche.")
def q32(D):
    g = defaultdict(Counter)
    for r in D.famille:
        for p in r["prenoms"] if grande(r) else []:
            g[grande(r)][p] += 1
    ks = sorted(g)
    return {"type": "multi", "sous": [(k, [x for x, _ in g[k].most_common(6)][::-1], [v for _, v in g[k].most_common(6)][::-1]) for k in ks],
            "n": len(D.famille), "unite": "personnes de la famille"}


@question(E, "33. Combien d'orthographes pour un même prénom ?",
          "Prénoms écrits de plusieurs façons (accents, y/i, h, lettres doublées). À corriger dans l'onglet 🔤 Prénoms si c'est le même.")
def q33(D):
    c = Counter(p for r in D.R.values() for p in r["prenoms"])
    g = defaultdict(set)
    for p in c:
        g[cle_proche(p)].add(p)
    grp = sorted((v for v in g.values() if len(v) > 1), key=lambda v: -sum(c[x] for x in v))[:20][::-1]
    if not grp:
        return message("Aucun prénom écrit de plusieurs façons.")
    return {"type": "barres", "horizontal": True, "labels": [" / ".join(sorted(v)) for v in grp],
            "series": {"personnes": [sum(c[x] for x in v) for v in grp]},
            "textes": [", ".join(f"{x} {c[x]}" for x in sorted(v)) for v in grp], "n": len(D.R), "unite": "personnes"}


# ---------------------------------------------------------------- F. lieux
SANS_GPS = ("Les communes n'ont pas encore leurs coordonnées GPS (colonnes latitude / longitude de la table « lieux ») : "
            "la carte ne peut pas être dessinée. En attendant, voici les mêmes chiffres en barres.")


@question(F_, "34. Où sont nés mes ancêtres et ma famille ? (carte)", "Un point par commune ; plus il est gros, plus il y a de naissances.")
def q34(D):
    c = Counter(D.commune(r["n_lieu"]) or r["n_lieu"] for r in D.famille if r["n_lieu"])
    pts = [(D.gps_commune(l)[1], D.gps_commune(l)[0], n, D.nom_lieu(l)) for l, n in c.items() if D.gps_commune(l)]
    n = sum(c.values())
    if not pts:
        l = c.most_common(20)[::-1]
        return {"type": "barres", "horizontal": True, "labels": [D.nom_lieu(k) for k, _ in l], "series": {"naissances": [v for _, v in l]},
                "textes": [str(v) for _, v in l], "n": n, "unite": "naissances situées", "note": SANS_GPS}
    return {"type": "carte", "points": pts, "n": n, "unite": "naissances situées",
            "note": f"{len(c) - len(pts)} commune(s) sans GPS ne sont pas sur la carte." if len(c) > len(pts) else ""}


@question(F_, "35. Dans quels départements et pays est-on né ?", "Département pour la France, pays pour l'étranger.")
def q35(D):
    c = Counter(D.region(r["n_lieu"]) or "?" for r in D.famille if r["n_lieu"])
    l = c.most_common(25)[::-1]
    return {"type": "barres", "horizontal": True, "labels": [k for k, _ in l], "series": {"naissances": [v for _, v in l]},
            "textes": [str(v) for _, v in l], "n": sum(c.values()), "unite": "naissances situées"}


ORDRE_PROX = ["Même commune", "Même département", "Même pays", "Autre pays"]


@question(F_, "36. Meurt-on loin de là où on est né ?", "Lieu de naissance comparé au lieu de décès.")
def q36(D):
    c, kms, lignes = Counter(), [], []
    for r in D.famille:
        p = D.proximite(r["n_lieu"], r["d_lieu"])
        if p:
            c[p] += 1
            a, b = D.gps_commune(r["n_lieu"]), D.gps_commune(r["d_lieu"])
            if a and b:
                kms.append(km(a, b))
            if p != "Même commune":
                lignes.append(L(r, f"{r['nom']} : né(e) à {D.nom_lieu(D.commune(r['n_lieu']) or r['n_lieu'])}, "
                                   f"mort(e) à {D.nom_lieu(D.commune(r['d_lieu']) or r['d_lieu'])}"))
    res = {"type": "barres", "labels": ORDRE_PROX, "series": {"personnes": [c[k] for k in ORDRE_PROX]},
           "textes": [str(c[k]) for k in ORDRE_PROX], "n": sum(c.values()), "unite": "personnes (2 lieux connus)", "lignes": lignes}
    if kms:
        res["note"] = f"Distance médiane : {sorted(kms)[len(kms) // 2]:.0f} km (sur {len(kms)} personnes dont les 2 communes ont un GPS)."
    return res


@question(F_, "37. Quand chaque branche est-elle arrivée à Paris ?", "Du premier au dernier événement connu à Paris, branche par branche.")
def q37(D):
    g = defaultdict(list)
    for r in D.famille:
        for f in r["faits"]:
            x = lire_date(f.get("date"))
            if x and f.get("lieu_id") and grande(r) and D.est_paris(f["lieu_id"]):
                g[grande(r)].append((x.y, r))
    items, lignes = [], []
    for b, l in sorted(g.items(), key=lambda kv: min(y for y, _ in kv[1])):
        l.sort(key=lambda t: t[0])
        items.append((b, l[0][0], l[-1][0], l[0][1]["id"]))
        lignes.append(L(l[0][1], f"{b} : premier à Paris en {l[0][0]} — {l[0][1]['nom']}"))
    if not items:
        return message("Aucun événement situé à Paris.")
    return {"type": "frise", "items": items, "xlabel": "année", "n": len(D.famille), "unite": "personnes de la famille", "lignes": lignes}


@question(F_, "38. D'où vers où : les migrations de génération en génération",
          "Lignes : où est né le parent ; colonnes : où est né l'enfant (département, ou pays si étranger). "
          "Ce qui sort de la diagonale, ce sont les migrations.")
def q38(D):
    c = Counter()
    for r in D.famille:
        if not r["n_lieu"]:
            continue
        for par in (r["pere"], r["mere"]):
            if par in D.R and D.R[par]["n_lieu"]:
                a, b = D.region(D.R[par]["n_lieu"]), D.region(r["n_lieu"])
                if a and b:
                    c[(a, b)] += 1
    if not c:
        return message("Pas assez de lieux de naissance connus pour les parents et les enfants.")
    tot = Counter()
    for (a, b), v in c.items():
        tot[a] += v
        tot[b] += v
    top = [k for k, _ in tot.most_common(12)]
    return {"type": "chaleur", "lignes_lab": top, "colonnes": top, "matrice": [[c[(a, b)] for b in top] for a in top],
            "textes": [[str(c[(a, b)] or "") for b in top] for a in top], "legende": "liens parent → enfant", "rotation": 45,
            "n": sum(c.values()), "unite": "liens parent-enfant (2 lieux connus)",
            "lignes": [(f"{a} → {b} : {v}", None) for (a, b), v in c.most_common() if a != b]}


@question(F_, "39. Se mariait-on avec quelqu'un du même village ?", "Lieu de naissance du mari comparé à celui de la femme.")
def q39(D):
    c, lignes = Counter(), []
    for u in D.C:
        if u["mari"] and u["femme"]:
            p = D.proximite(u["mari"]["n_lieu"], u["femme"]["n_lieu"])
            if p:
                c[p] += 1
                lignes.append(L(u["mari"], f"{p} : {u['mari']['nom']} ({D.nom_lieu(D.commune(u['mari']['n_lieu']) or u['mari']['n_lieu'])}) × "
                                           f"{u['femme']['nom']} ({D.nom_lieu(D.commune(u['femme']['n_lieu']) or u['femme']['n_lieu'])})"))
    return {"type": "barres", "labels": ORDRE_PROX, "series": {"couples": [c[k] for k in ORDRE_PROX]}, "textes": [str(c[k]) for k in ORDRE_PROX],
            "n": sum(c.values()), "unite": "couples (2 lieux de naissance connus)", "lignes": sorted(lignes)}


@question(F_, "40. Quelles communes reviennent le plus, siècle par siècle ?", "Tous les événements (naissance, mariage, décès, domicile…).")
def q40(D):
    g = defaultdict(Counter)
    for f in D.m.F:
        x = lire_date(f.get("date"))
        if x and f.get("lieu_id"):
            c = D.commune(f["lieu_id"])
            if c:
                g[siecle(x.y)][D.nom_lieu(c)] += 1
    ss = sorted(g)
    return {"type": "multi", "sous": [(nom_siecle(s), [k for k, _ in g[s].most_common(6)][::-1], [v for _, v in g[s].most_common(6)][::-1]) for s in ss],
            "n": sum(sum(v.values()) for v in g.values()), "unite": "événements situés"}


@question(F_, "41. Qui est né à l'étranger, et où ?")
def q41(D):
    c, lignes = Counter(), []
    situes = 0
    for r in D.famille:
        p = D.pays(r["n_lieu"]) if r["n_lieu"] else None
        if p:
            situes += 1
            if D.L[p]["nom"].lower() != "france":
                c[D.L[p]["nom"]] += 1
                lignes.append(L(r, f"{D.L[p]['nom']} : {r['nom']} ({vie(r)})"))
    if not c:
        return message("Personne n'est né hors de France (d'après les lieux connus).", situes)
    ks = [k for k, _ in c.most_common()]
    return {"type": "anneau", "labels": ks, "valeurs": [c[k] for k in ks], "n": situes, "unite": "naissances situées",
            "note": f"{sum(c.values())} personne(s) née(s) hors de France sur {situes}.", "lignes": sorted(lignes)}


# ---------------------------------------------------------------- G. métiers
@question(G_, "42. Quels métiers dans la famille ?", "D'après les renseignements « Métier » et les métiers notés sur les actes (témoins…).")
def q42(D):
    c, qui = Counter(), defaultdict(list)
    for r in D.R.values():
        for m in set(r["metiers"]):
            c[m] += 1
            qui[m].append(r)
    l = c.most_common(25)[::-1]
    if not l:
        return message("Aucun métier noté.")
    return {"type": "barres", "horizontal": True, "labels": [k for k, _ in l], "series": {"personnes": [v for _, v in l]},
            "textes": [str(v) for _, v in l], "n": sum(1 for r in D.R.values() if r["metiers"]), "unite": "personnes au métier connu",
            "lignes": [L(r, f"{k} : {r['nom']}") for k, _ in l[::-1] for r in qui[k]]}


@question(G_, "43. Comment les métiers évoluent-ils au fil du temps ?",
          "Métiers regroupés en grandes familles, par période de naissance (50 ans). « Autre » = métier non classé.")
def q43(D):
    g = defaultdict(Counter)
    for r in D.R.values():
        if r["n"] and r["metiers"]:
            g[r["n"].y // 50 * 50][categorie_metier(r["metiers"][0])] += 1
    if not g:
        return message("Aucun métier avec une date de naissance connue.")
    ps = sorted(g)
    ks = [k for k, _ in CATEGORIES_METIERS] + ["Autre"]
    ks = [k for k in ks if any(g[p][k] for p in ps)]
    return {"type": "aires", "x": [f"{p}–{p + 49}" for p in ps], "series": {k: [g[p][k] for p in ps] for k in ks},
            "ylabel": "% des personnes", "n": sum(sum(v.values()) for v in g.values()), "unite": "personnes (métier et naissance connus)"}


@question(G_, "44. Qui savait signer ?", "D'après les actes où la personne présente a signé (ou déclaré ne pas savoir).")
def q44(D):
    g = defaultdict(lambda: [0, 0])
    for f_id, l in getattr(D.m, "PF", {}).items():
        f = D.m.FI.get(f_id)
        x = lire_date(f.get("date")) if f else None
        for pa in l:
            s = (pa.get("signe") or "").lower()
            r = D.R.get(pa["personne_id"])
            if x and r and s in ("oui", "non"):
                k = (siecle(x.y), "hommes" if r["sexe"] == "H" else "femmes")
                g[k][1] += 1
                g[k][0] += s == "oui"
    if not g:
        return message("Aucune signature notée sur les actes.")
    ss = sorted({s for s, _ in g})
    pct = lambda s, x: 100 * g[(s, x)][0] / g[(s, x)][1] if g[(s, x)][1] else 0
    return {"type": "barres", "labels": [nom_siecle(s) for s in ss], "series": {x: [pct(s, x) for s in ss] for x in ("hommes", "femmes")},
            "ylabel": "% qui signent", "ymax": 105, "n": sum(v[1] for v in g.values()), "unite": "présences sur des actes",
            "lignes": [(f"{nom_siecle(s)}, {x} : {g[(s, x)][0]} signent sur {g[(s, x)][1]}", None) for s in ss for x in ("hommes", "femmes") if g[(s, x)][1]]}


@question(G_, "45. Le métier se transmet-il de père en fils ?")
def q45(D):
    g = defaultdict(Counter)
    lignes = []
    ks = ["même métier", "même famille de métiers", "différent"]
    for r in D.R.values():
        p = D.R.get(r["pere"])
        if r["sexe"] == "H" and p and r["metiers"] and p["metiers"]:
            if set(r["metiers"]) & set(p["metiers"]):
                k = ks[0]
            elif {categorie_metier(x) for x in r["metiers"]} & {categorie_metier(x) for x in p["metiers"]} - {"Autre"}:
                k = ks[1]
            else:
                k = ks[2]
            s = siecle(r["n"].y) if r["n"] else None
            g[nom_siecle(s) if s else "date ?"][k] += 1
            lignes.append(L(r, f"{k} : {p['nom']} ({', '.join(set(p['metiers']))}) → {r['nom']} ({', '.join(set(r['metiers']))})"))
    if not g:
        return message("Aucun père et fils dont les deux métiers sont connus.")
    ss = sorted(g)
    return {"type": "empile", "labels": ss, "series": {k: [g[s][k] for s in ss] for k in ks}, "ylabel": "pères et fils",
            "n": sum(sum(v.values()) for v in g.values()), "unite": "paires père-fils", "lignes": sorted(lignes)}


# ---------------------------------------------------------------- H. histoire
@question(H_, "46. Qui a été touché par la Grande Guerre ?",
          "Les hommes de la famille nés entre 1865 et 1900 (en âge d'être mobilisés en 1914-1918). "
          "Rouge : mort pendant la guerre ; violet : service militaire noté dans la base.")
def q46(D):
    items, lignes = [], []
    for r in sorted(D.famille, key=lambda r: r["n"].num() if r["n"] else 0):
        if r["sexe"] == "H" and r["n"] and 1865 <= r["n"].y <= 1900:
            mort = bool(r["d"] and 1914 <= r["d"].y <= 1919)
            mil = any(f["type"] == "Militaire" for f in r["faits"])
            coul = 7 if mort else (6 if mil else 0)
            items.append((r["nom"], r["n"].y, r["d"].y if r["d"] else None, r["id"], coul))
            lignes.append(L(r, f"{r['nom']} ({vie(r)})" + (" — mort pendant la guerre" if mort else "") + (" — militaire" if mil else "")))
    if not items:
        return message("Aucun homme de la famille né entre 1865 et 1900.")
    return {"type": "frise", "items": items, "fenetre": (1914, 1918.9), "xlabel": "année", "xmin": 1860, "xmax": 1960,
            "n": len(items), "unite": "hommes nés 1865-1900", "lignes": lignes}


@question(H_, "47. La déportation : qui, quand, d'où ?", "Renseignements « Déportation » de la base, avec la vie de chaque personne.")
def q47(D):
    items, lignes = [], []
    for r in D.R.values():
        for f in r["faits"]:
            if f["type"] == "Déportation":
                x = lire_date(f.get("date"))
                items.append((f"{r['nom']}", r["n"].y if r["n"] else (x.y - 40 if x else 1900), x.y if x else None, r["id"], 7))
                lignes.append(L(r, f"{r['nom']} ({vie(r)}) : déporté(e) le {f.get('date') or '?'} depuis {f.get('lieu') or '?'} {f.get('detail') or ''}"))
    if not items:
        return message("Aucun renseignement « Déportation » dans la base.")
    return {"type": "frise", "items": items, "fenetre": (1942, 1944.9), "xlabel": "année", "n": len(items), "unite": "personnes",
            "lignes": lignes, "note": "La barre va de la naissance à la déportation."}


@question(H_, "48. Combien de naturalisations, et quand ?")
def q48(D):
    c, lignes = Counter(), []
    for f in D.m.F:
        if f["type"] == "Naturalisation":
            x = lire_date(f.get("date"))
            if x:
                c[x.y] += 1
                if f.get("personne_id") in D.R:
                    lignes.append(L(D.R[f["personne_id"]], f"{x.y} : {D.R[f['personne_id']]['nom']}"))
    if not c:
        return message("Aucune naturalisation datée.")
    ys = sorted(c)
    return {"type": "barres", "labels": [str(y) for y in ys], "series": {"naturalisations": [c[y] for y in ys]},
            "textes": [str(c[y]) for y in ys], "n": sum(c.values()), "unite": "naturalisations", "lignes": sorted(lignes)}


# ---------------------------------------------------------------- I. recherches
@question(I_, "49. Quelle part de mes renseignements a une source ?", "Source = un acte, un document noté (colonne source ou lien vers la table des sources).")
def q49(D):
    lies = set()
    try:
        lies = {x[0] for x in D.con.execute("select cast(fait_id as text) from faits_sources").fetchall()}
    except Exception:
        pass
    g = defaultdict(lambda: [0, 0])
    for f in D.m.F:
        g[f["type"]][1] += 1
        g[f["type"]][0] += bool((f.get("source") or "").strip() or f["id"] in lies)
    ks = sorted(g, key=lambda k: g[k][1])
    return {"type": "barres", "horizontal": True, "labels": ks, "series": {"% sourcés": [100 * g[k][0] / g[k][1] for k in ks]},
            "textes": [f"{g[k][0]}/{g[k][1]}" for k in ks], "xlabel": "% avec une source", "xmax": 105,
            "n": sum(v[1] for v in g.values()), "unite": "renseignements"}


@question(I_, "50. Mes trouvailles dans le temps", "Fiches créées ou modifiées, d'après le journal de la base "
          "(la restructuration automatique et l'import Heredis sont laissés de côté).")
def q50(D):
    tables = ("personnes", "faits", "unions", "participations", "sepultures", "commentaires")
    rows = D.con.execute("select table_nom, substr(horodatage, 1, 10), donnees from journal where table_nom in " + str(tables)).fetchall()
    c = defaultdict(Counter)
    for t, j, d in rows:
        try:
            o = (json.loads(d or "{}") or {}).get("origine") or ""
        except Exception:
            o = ""
        if o in ("migration", "heredis"):
            continue
        c[t][j] += 1
    jours = sorted({j for v in c.values() for j in v})
    if not jours:
        return message("Le journal est vide.")
    mensuel = len(jours) > 45
    cles = sorted({j[:7] if mensuel else j for j in jours})
    agg = {t: Counter() for t in c}
    for t, v in c.items():
        for j, n in v.items():
            agg[t][j[:7] if mensuel else j] += n
    ks = [t for t in tables if t in agg]
    return {"type": "empile", "labels": [k[8:10] + "/" + k[5:7] if not mensuel else k[5:7] + "/" + k[:4] for k in cles],
            "series": {t: [agg[t][k] for k in cles] for t in ks}, "ylabel": "enregistrements", "rotation": 60,
            "n": sum(sum(v.values()) for v in agg.values()), "unite": "enregistrements"}


# ---------------------------------------------------------------- J. nuages de points
def _droite(pts):
    """Régression linéaire simple : (pente, ordonnée, r)."""
    n = len(pts)
    if n < 3:
        return None
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    syy = sum((p[1] - my) ** 2 for p in pts)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts)
    if not sxx or not syy:
        return None
    a = sxy / sxx
    return a, my - a * mx, sxy / math.sqrt(sxx * syy)


@question(J, "51. Âge au décès selon l'année de naissance", "Vit-on plus vieux au fil des siècles ? Chaque point : une personne.")
def j01(D):
    h = [(r["n"].num(), r["age"], r["id"], f"{r['nom']} : {r['age']:.0f} ans") for r in D.famille if r["age"] is not None and r["sexe"] == "H"]
    f = [(r["n"].num(), r["age"], r["id"], f"{r['nom']} : {r['age']:.0f} ans") for r in D.famille if r["age"] is not None and r["sexe"] == "F"]
    return {"type": "nuage", "series": {"hommes": h, "femmes": f}, "xlabel": "année de naissance", "ylabel": "âge au décès",
            "tendance": True, "n": len(h) + len(f), "unite": "personnes"}


@question(J, "52. Âge du père et âge de la mère à chaque naissance", "Chaque point : un enfant.")
def j02(D):
    pts = []
    for r in D.R.values():
        p, m = D.R.get(r["pere"]), D.R.get(r["mere"])
        if r["n"] and p and m and p["n"] and m["n"]:
            a, b = annees(p["n"], r["n"]), annees(m["n"], r["n"])
            if 10 < a < 80 and 10 < b < 60:
                pts.append((a, b, r["id"], f"{r['nom']} : père {a:.0f} ans, mère {b:.0f} ans"))
    return {"type": "nuage", "series": {"enfants": pts}, "xlabel": "âge du père", "ylabel": "âge de la mère", "diagonale": True,
            "n": len(pts), "unite": "enfants (âges des 2 parents connus)"}


@question(J, "53. Âge du mari et âge de la femme au mariage", "Au-dessous de la diagonale : le mari est plus âgé.")
def j03(D):
    pts = []
    for c in D.C:
        a, b = D.age_a(c["mari"], c["mariage"]), D.age_a(c["femme"], c["mariage"])
        if a is not None and b is not None and 10 < a < 90 and 10 < b < 90:
            pts.append((a, b, c["mari"]["id"], f"{c['mari']['nom']} {a:.0f} ans × {c['femme']['nom']} {b:.0f} ans ({c['mariage'].y})"))
    return {"type": "nuage", "series": {"couples": pts}, "xlabel": "âge du mari", "ylabel": "âge de la femme", "diagonale": True,
            "n": len(pts), "unite": "couples"}


@question(J, "54. Combien d'années par génération ?", "Chaque point : un ancêtre, placé selon sa génération et son année de naissance. "
          "La pente de la droite donne la durée moyenne d'une génération.")
def j04(D):
    pts = [(r["gen"], r["n"].num(), r["id"], f"{r['nom']} (G{r['gen']}, né(e) en {r['n'].y})") for r in D.ancetres if r["n"]]
    d = _droite(pts)
    return {"type": "nuage", "series": {"ancêtres": pts}, "xlabel": "génération", "ylabel": "année de naissance", "tendance": True,
            "n": len(pts), "unite": "ancêtres", "note": f"Une génération ≈ {-d[0]:.1f} ans." if d else ""}


@question(J, "55. Âge de la mère selon le rang de l'enfant", "1er enfant, 2e, 3e… : la mère vieillit à chaque naissance.")
def j05(D):
    pts = []
    for r in D.famille:
        if r["sexe"] == "F" and r["n"]:
            enf = sorted((D.R[e] for e in r["enfants"] if D.R[e]["n"]), key=lambda e: e["n"].num())
            for i, e in enumerate(enf, 1):
                a = annees(r["n"], e["n"])
                if 10 < a < 60:
                    pts.append((i, a, e["id"], f"{e['nom']} : {i}e enfant, mère {a:.0f} ans"))
    return {"type": "nuage", "series": {"enfants": pts}, "xlabel": "rang de l'enfant", "ylabel": "âge de la mère", "tendance": True,
            "jitter": 0.15, "n": len(pts), "unite": "enfants"}


@question(J, "56. Se marier jeune donnait-il plus d'enfants ?", "Âge de la femme au mariage et nombre d'enfants du couple dans la base.")
def j06(D):
    pts = []
    for c in D.C:
        a = D.age_a(c["femme"], c["mariage"])
        if a is not None and 10 < a < 60:
            pts.append((a, len(c["enfants"]), c["femme"]["id"], f"{c['femme']['nom']} : mariée à {a:.0f} ans, {len(c['enfants'])} enfant(s)"))
    return {"type": "nuage", "series": {"couples": pts}, "xlabel": "âge de la femme au mariage", "ylabel": "enfants", "tendance": True,
            "jitter": 0.12, "n": len(pts), "unite": "couples"}


@question(J, "57. La longévité se transmet-elle ?", "Âge au décès des parents et des enfants.")
def j07(D):
    pp, pm = [], []
    for r in D.R.values():
        if r["age"] is None:
            continue
        for par, l in ((r["pere"], pp), (r["mere"], pm)):
            p = D.R.get(par)
            if p and p["age"] is not None:
                l.append((p["age"], r["age"], r["id"], f"{r['nom']} {r['age']:.0f} ans ; {'père' if l is pp else 'mère'} {p['age']:.0f} ans"))
    return {"type": "nuage", "series": {"avec le père": pp, "avec la mère": pm}, "xlabel": "âge au décès du parent",
            "ylabel": "âge au décès de l'enfant", "tendance": True, "n": len(pp) + len(pm), "unite": "paires parent-enfant"}


@question(J, "58. Âge au décès du mari et de la femme", "Au-dessus de la diagonale : la femme a vécu plus vieux que son mari.")
def j08(D):
    pts = []
    for c in D.C:
        if c["mari"] and c["femme"] and c["mari"]["age"] is not None and c["femme"]["age"] is not None:
            pts.append((c["mari"]["age"], c["femme"]["age"], c["mari"]["id"],
                        f"{c['mari']['nom']} {c['mari']['age']:.0f} ans × {c['femme']['nom']} {c['femme']['age']:.0f} ans"))
    return {"type": "nuage", "series": {"couples": pts}, "xlabel": "âge au décès du mari", "ylabel": "âge au décès de la femme",
            "diagonale": True, "n": len(pts), "unite": "couples"}


@question(J, "59. L'écart d'âge entre époux au fil du temps", "Mari plus âgé = au-dessus de 0.")
def j09(D):
    pts = []
    for c in D.C:
        if c["mariage"] and c["mari"] and c["femme"] and c["mari"]["n"] and c["femme"]["n"]:
            e = -annees(c["femme"]["n"], c["mari"]["n"])
            pts.append((c["mariage"].num(), e, c["mari"]["id"], f"{c['mari']['nom']} × {c['femme']['nom']} : {e:+.0f} ans"))
    return {"type": "nuage", "series": {"couples": pts}, "xlabel": "année du mariage", "ylabel": "écart d'âge (mari − femme)",
            "tendance": True, "zero": True, "n": len(pts), "unite": "couples"}


@question(J, "60. Combien de temps entre deux naissances ?", "Mois écoulés depuis l'enfant précédent, selon le rang.")
def j10(D):
    pts = []
    for c in D.C:
        enf = [e for e in c["enfants"] if e["n"] and e["n"].m]
        for i, (a, b) in enumerate(zip(enf, enf[1:]), 2):
            x = mois_entre(a["n"], b["n"])
            if x is not None and 0 < x < 300:
                pts.append((i, x, b["id"], f"{b['nom']} : {x:.0f} mois après {a['nom']}"))
    return {"type": "nuage", "series": {"naissances": pts}, "xlabel": "rang de l'enfant", "ylabel": "mois depuis le précédent",
            "jitter": 0.15, "tendance": True, "n": len(pts), "unite": "naissances"}


@question(J, "61. Porte-t-on plus de prénoms selon l'époque ?")
def j11(D):
    pts = [(r["n"].num(), len(r["prenoms"]), r["id"], f"{r['nom']}") for r in D.famille if r["n"] and r["prenoms"]]
    return {"type": "nuage", "series": {"personnes": pts}, "xlabel": "année de naissance", "ylabel": "nombre de prénoms",
            "jitter": 0.15, "tendance": True, "n": len(pts), "unite": "personnes"}


@question(J, "62. Se marier tard, vivre longtemps ?", "Âge au premier mariage et âge au décès.")
def j12(D):
    prem = {}
    for c in D.C:
        for r in (c["mari"], c["femme"]):
            if r and c["mariage"] and (r["id"] not in prem or c["mariage"].num() < prem[r["id"]].num()):
                prem[r["id"]] = c["mariage"]
    h, f = [], []
    for pid, mar in prem.items():
        r = D.R[pid]
        a = D.age_a(r, mar)
        if a is not None and r["age"] is not None and 10 < a < 90:
            (h if r["sexe"] == "H" else f).append((a, r["age"], pid, f"{r['nom']} : marié(e) à {a:.0f}, mort(e) à {r['age']:.0f}"))
    return {"type": "nuage", "series": {"hommes": h, "femmes": f}, "xlabel": "âge au premier mariage", "ylabel": "âge au décès",
            "tendance": True, "n": len(h) + len(f), "unite": "personnes"}


@question(J, "63. Les familles sont-elles plus petites au fil du temps ?", "Nombre d'enfants (dans la base) selon l'année de naissance de la mère.")
def j13(D):
    pts = [(r["n"].num(), len(r["enfants"]), r["id"], f"{r['nom']} : {len(r['enfants'])} enfant(s)")
           for r in D.famille if r["sexe"] == "F" and r["n"] and r["enfants"]]
    return {"type": "nuage", "series": {"mères": pts}, "xlabel": "année de naissance de la mère", "ylabel": "enfants",
            "jitter": 0.12, "tendance": True, "n": len(pts), "unite": "mères"}


@question(J, "64. L'âge des témoins sur les actes", "Chaque point : une présence sur un acte (témoin, déclarant, parrain…) dont l'âge est noté.")
def j14(D):
    g = defaultdict(list)
    for f_id, l in getattr(D.m, "PF", {}).items():
        f = D.m.FI.get(f_id)
        x = lire_date(f.get("date")) if f else None
        for pa in l:
            try:
                a = float(re.search(r"\d+", str(pa.get("age") or "")).group())
            except Exception:
                continue
            if x and pa["personne_id"] in D.R:
                g[pa.get("role") or "?"].append((x.num(), a, pa["personne_id"], f"{D.R[pa['personne_id']]['nom']} ({pa.get('role')}), {a:.0f} ans"))
    if not g:
        return message("Aucun âge noté pour les témoins.")
    return {"type": "nuage", "series": dict(g), "xlabel": "année de l'acte", "ylabel": "âge", "n": sum(len(v) for v in g.values()),
            "unite": "présences"}


# ===================================================================== questions SQL (ajoutées par toi)
TYPES_SQL = {
    "barres": "Barres : 1re colonne = étiquette, 2e = nombre",
    "barres couchées": "Barres horizontales : 1re colonne = étiquette, 2e = nombre",
    "anneau": "Anneau (parts) : 1re colonne = étiquette, 2e = nombre",
    "courbe": "Courbe : 1re colonne = x (année…), 2e = y",
    "nuage de points": "Nuage : 1re colonne = x, 2e = y, 3e (facultative) = id de la personne, 4e (facultative) = groupe (couleur)",
    "histogramme": "Histogramme : une seule colonne de nombres (âges, années…)",
}
AIDE_SQL = """Écris une requête SELECT (une seule, sans « ; » au milieu). Elle peut lire toutes les tables de la base
(personnes, faits, unions, lieux, prenoms…) et deux tables toutes prêtes, recalculées à chaque fois :

stat_personnes : id, nom, prenoms, sexe ('H'/'F'), sosa, generation, branche,
    annee_naissance, mois_naissance, jour_naissance, lieu_naissance (commune), departement_naissance
    (ou pays si étranger), annee_deces, mois_deces, lieu_deces, age_deces (ans, avec décimales),
    nb_prenoms, nb_enfants, nb_unions, metiers, pere_id, mere_id

stat_couples : id, mari_id, femme_id, mari, femme, annee_mariage, mois_mariage,
    age_mari, age_femme (âges au mariage), nb_enfants, annee_divorce

Exemples :
  Barres — combien de personnes par lieu de décès :
    select lieu_deces, count(*) from stat_personnes where lieu_deces is not null group by 1 order by 2 desc limit 15
  Nuage de points — année de naissance / nombre d'enfants, couleur selon le sexe :
    select annee_naissance, nb_enfants, id, sexe from stat_personnes where annee_naissance is not null
  Histogramme — âges au décès des ancêtres directs :
    select age_deces from stat_personnes where sosa is not null and age_deces is not null

Rien ne peut être modifié dans la base par ces requêtes (lecture seule)."""


def executer_sql(D, sql):
    s = sql.strip().rstrip(";").strip()
    if not re.match(r"(?is)^(select|with)\b", s) or ";" in s:
        raise ValueError("Seule une requête SELECT (ou WITH … SELECT), sans « ; » au milieu, est acceptée.")
    if re.search(r"(?i)\b(insert|update|delete|drop|alter|create|attach|detach|copy|export|import|pragma|install|load|checkpoint)\b",
                 re.sub(r"'[^']*'", "", s)):
        raise ValueError("La requête contient un mot interdit (elle doit seulement lire).")
    D.tables_sql()
    cur = D.con.execute(s)
    cols = [d[0] for d in cur.description]
    return cols, cur.fetchall()


def question_sql(q):
    def fn(D):
        cols, rows = executer_sql(D, q["sql"])
        t = q.get("type", "barres")
        if not rows:
            return message("La requête ne renvoie aucune ligne.")
        num = lambda v: float(v) if isinstance(v, (int, float)) else None
        if t in ("barres", "barres couchées", "anneau"):
            rows = [r for r in rows if len(r) > 1 and num(r[1]) is not None]
            labels, vals = [str(r[0]) for r in rows], [num(r[1]) for r in rows]
            if t == "anneau":
                return {"type": "anneau", "labels": labels, "valeurs": vals, "n": len(rows), "unite": "lignes"}
            h = t == "barres couchées"
            return {"type": "barres", "horizontal": h, "labels": labels[::-1] if h else labels,
                    "series": {cols[1]: vals[::-1] if h else vals}, "n": len(rows), "unite": "lignes",
                    "xlabel": cols[1] if h else "", "ylabel": "" if h else cols[1]}
        if t == "courbe":
            rows = sorted((r for r in rows if num(r[0]) is not None and num(r[1]) is not None), key=lambda r: r[0])
            return {"type": "courbe", "x": [num(r[0]) for r in rows], "series": {cols[1]: [num(r[1]) for r in rows]},
                    "xlabel": cols[0], "ylabel": cols[1], "n": len(rows), "unite": "lignes"}
        if t == "nuage de points":
            g = defaultdict(list)
            for r in rows:
                if len(r) > 1 and num(r[0]) is not None and num(r[1]) is not None:
                    pid = r[2] if len(r) > 2 else None
                    g[str(r[3]) if len(r) > 3 else "points"].append(
                        (num(r[0]), num(r[1]), pid, (D.R[pid]["nom"] if pid in D.R else "") + f" ({r[0]} ; {r[1]})"))
            return {"type": "nuage", "series": dict(g), "xlabel": cols[0], "ylabel": cols[1], "tendance": True,
                    "n": sum(len(v) for v in g.values()), "unite": "points"}
        if t == "histogramme":
            v = [num(r[0]) for r in rows if num(r[0]) is not None]
            return {"type": "histo", "series": {cols[0]: v}, "xlabel": cols[0], "ylabel": "nombre", "n": len(v), "unite": "valeurs"}
        return message(f"Type de graphique inconnu : {t}")
    return fn


# ===================================================================== dessin
def dessiner(fig, r, D):
    """Dessine le résultat r dans la figure ; renvoie la liste des zones cliquables [(artiste, [(pid, texte)])]."""
    fig.clear()
    t = r.get("type")
    cliques = []
    if t == "message":
        fig.text(0.5, 0.5, r.get("texte", ""), ha="center", va="center", wrap=True, fontsize=12, color=NOIR)
        return cliques
    if t == "multi":
        sous = r["sous"]
        k = len(sous)
        nc = 3 if k > 4 else 2 if k > 1 else 1
        nl = math.ceil(k / nc)
        for i, (titre, labels, vals) in enumerate(sous):
            ax = fig.add_subplot(nl, nc, i + 1)
            ax.barh(range(len(labels)), vals, color=COUL[0], height=0.7)
            ax.set_yticks(range(len(labels)), labels, fontsize=8)
            ax.set_title(titre, fontsize=9, color=NOIR)
            _style(ax)
        fig.tight_layout()
        return cliques
    ax = fig.add_subplot(111)
    if t == "barres":
        labels, series = r["labels"], r["series"]
        k = len(series)
        w = 0.8 / k
        pos = list(range(len(labels)))
        for i, (nom, vals) in enumerate(series.items()):
            dec = [p - 0.4 + w * (i + 0.5) for p in pos]
            if r.get("horizontal"):
                bars = ax.barh(dec, vals, height=w * 0.92, color=COUL[i % 8], label=nom)
            else:
                bars = ax.bar(dec, vals, width=w * 0.92, color=COUL[i % 8], label=nom)
            if r.get("textes") and i == 0 and k == 1:
                for b, tx in zip(bars, r["textes"]):
                    if r.get("horizontal"):
                        ax.annotate(tx, (b.get_width(), b.get_y() + b.get_height() / 2), xytext=(4, 0), textcoords="offset points",
                                    va="center", fontsize=8, color=NOIR)
                    else:
                        ax.annotate(tx, (b.get_x() + b.get_width() / 2, b.get_height()), xytext=(0, 3), textcoords="offset points",
                                    ha="center", fontsize=8, color=NOIR)
            if r.get("pids") and i == 0:
                for b, pid in zip(bars, r["pids"]):
                    cliques.append((b, [(pid, D.R[pid]["nom"] if pid in D.R else pid)]))
        if r.get("horizontal"):
            ax.set_yticks(pos, labels, fontsize=9)
            ax.set_xlabel(r.get("xlabel", ""))
            if r.get("xmax"):
                ax.set_xlim(0, r["xmax"])
            if r.get("textes") and k == 1:
                ax.set_xlim(0, max([v for v in list(series.values())[0]] + [1]) * (1.6 if max(len(x) for x in r["textes"]) > 12 else 1.15))
        else:
            ax.set_xticks(pos, labels, rotation=r.get("rotation", 0), ha="right" if r.get("rotation") else "center", fontsize=9)
            ax.set_ylabel(r.get("ylabel", ""))
            if r.get("ymax"):
                ax.set_ylim(0, r["ymax"])
        if k > 1:
            ax.legend(frameon=False, labelcolor=NOIR)
    elif t == "empile":
        labels, series = r["labels"], r["series"]
        tot = [sum(v[i] for v in series.values()) or 1 for i in range(len(labels))]
        bas = [0] * len(labels)
        for i, (nom, vals) in enumerate(series.items()):
            v = [100 * a / b for a, b in zip(vals, tot)] if r.get("pourcent") else vals
            ax.bar(range(len(labels)), v, bottom=bas, color=COUL[i % 8], label=nom, width=0.7, edgecolor="white", linewidth=1.5)
            bas = [a + b for a, b in zip(bas, v)]
        ax.set_xticks(range(len(labels)), labels, rotation=r.get("rotation", 0), ha="right" if r.get("rotation") else "center", fontsize=9)
        ax.set_ylabel(r.get("ylabel", ""))
        ax.legend(frameon=False, fontsize=8, labelcolor=NOIR, loc="upper left", bbox_to_anchor=(1.01, 1))
    elif t == "aires":
        x, series = r["x"], r["series"]
        tot = [sum(v[i] for v in series.values()) or 1 for i in range(len(x))]
        ys = [[100 * a / b for a, b in zip(v, tot)] for v in series.values()]
        ax.stackplot(range(len(x)), ys, labels=list(series), colors=COUL[:len(ys)], edgecolor="white", linewidth=1)
        ax.set_xticks(range(len(x)), x, rotation=30, ha="right", fontsize=9)
        ax.set_ylabel(r.get("ylabel", ""))
        ax.set_ylim(0, 100)
        ax.legend(frameon=False, fontsize=8, labelcolor=NOIR, loc="upper left", bbox_to_anchor=(1.01, 1))
    elif t == "anneau":
        labels, vals = list(r["labels"]), list(r["valeurs"])
        if len(labels) > 8:
            labels, vals = labels[:7] + ["Autres"], vals[:7] + [sum(vals[7:])]
        tot = sum(vals) or 1
        ax.pie(vals, labels=[f"{l}\n{v:g} ({100 * v / tot:.0f} %)" for l, v in zip(labels, vals)], colors=COUL[:len(vals)],
               startangle=90, counterclock=False, wedgeprops={"width": 0.42, "edgecolor": "white", "linewidth": 2},
               textprops={"color": NOIR, "fontsize": 9})
        ax.set_aspect("equal")
    elif t == "histo":
        series = {k: v for k, v in r["series"].items() if v}
        if not series:
            fig.clear()
            fig.text(0.5, 0.5, "Pas de données.", ha="center", color=NOIR)
            return cliques
        bins = r.get("bins") or 20
        if len(series) == 1:
            ax.hist(list(series.values())[0], bins=bins, color=COUL[0], edgecolor="white", linewidth=1.5)
        else:
            for i, (nom, v) in enumerate(series.items()):
                ax.hist(v, bins=bins, histtype="step", linewidth=2.2, color=COUL[i % 8], label=nom)
            ax.legend(frameon=False, labelcolor=NOIR)
        ax.set_xlabel(r.get("xlabel", ""))
        ax.set_ylabel(r.get("ylabel", ""))
    elif t == "boites":
        labs = [f"{l}\n({len(v)})" for l, v in zip(r["labels"], r["valeurs"])]
        vals = [v if v else [float("nan")] for v in r["valeurs"]]
        bp = ax.boxplot(vals, patch_artist=True, widths=0.5, medianprops={"color": NOIR, "linewidth": 2})
        for b in bp["boxes"]:
            b.set_facecolor(COUL[0] + "55")
            b.set_edgecolor(COUL[0])
        ax.set_xticks(range(1, len(labs) + 1), labs, rotation=r.get("rotation", 0), ha="right" if r.get("rotation") else "center", fontsize=9)
        ax.set_ylabel(r.get("ylabel", ""))
    elif t == "nuage":
        import random
        rnd = random.Random(1)
        tous = []
        for i, (nom, pts) in enumerate(r["series"].items()):
            if not pts:
                continue
            j = r.get("jitter", 0)
            xs = [p[0] + (rnd.uniform(-j, j) if j else 0) for p in pts]
            ys = [p[1] + (rnd.uniform(-j, j) if j else 0) for p in pts]
            sc = ax.scatter(xs, ys, s=34, color=COUL[i % 8], label=f"{nom} ({len(pts)})", edgecolors="white", linewidths=0.8, alpha=0.9)
            cliques.append((sc, [(p[2], p[3] if len(p) > 3 else "") for p in pts]))
            tous += pts
            if r.get("tendance"):
                d = _droite(pts)
                if d:
                    a, b, cor = d
                    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
                    ax.plot([x0, x1], [a * x0 + b, a * x1 + b], color=COUL[i % 8], linewidth=2, linestyle="--")
        if not tous:
            fig.clear()
            fig.text(0.5, 0.5, "Pas assez de données pour ce nuage de points.", ha="center", color=NOIR, fontsize=12)
            return []
        if r.get("diagonale"):
            lo = min(min(p[0], p[1]) for p in tous)
            hi = max(max(p[0], p[1]) for p in tous)
            ax.plot([lo, hi], [lo, hi], color=NOIR, linewidth=1, linestyle=":")
        if r.get("zero"):
            ax.axhline(0, color=NOIR, linewidth=1, linestyle=":")
        ax.set_xlabel(r.get("xlabel", ""))
        ax.set_ylabel(r.get("ylabel", ""))
        if len(r["series"]) > 1 or r.get("tendance"):
            ax.legend(frameon=False, labelcolor=NOIR)
    elif t == "chaleur":
        import numpy as np
        mat = np.array(r["matrice"], dtype=float)
        im = ax.imshow(mat, cmap="Blues", aspect="auto")
        ax.set_xticks(range(len(r["colonnes"])), r["colonnes"], rotation=r.get("rotation", 20), ha="right", fontsize=9)
        ax.set_yticks(range(len(r["lignes_lab"])), r["lignes_lab"], fontsize=9)
        mx = mat.max() if mat.size else 1
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                tx = r["textes"][i][j] if r.get("textes") else f"{mat[i, j]:g}"
                ax.text(j, i, tx, ha="center", va="center", fontsize=8, color="white" if mx and mat[i, j] > mx * 0.6 else NOIR)
        cb = fig.colorbar(im, ax=ax)
        cb.set_label(r.get("legende", ""), color=NOIR)
        for s in ax.spines.values():
            s.set_visible(False)
        fig.tight_layout()
        return cliques
    elif t == "frise":
        items = r["items"]
        if r.get("fenetre"):
            ax.axvspan(*r["fenetre"], color="#fde2e2")
        for i, it in enumerate(items):
            lab, a, b, pid = it[:4]
            c = COUL[it[4] if len(it) > 4 else i % 8]
            fin = b if b else a + 1
            bar = ax.barh(i, max(fin - a, 0.8), left=a, height=0.6, color=c, edgecolor=c if b else NOIR, linestyle="-" if b else ":")
            ax.annotate(f"{a}–{b or '?'}", (fin, i), xytext=(4, 0), textcoords="offset points", va="center", fontsize=8, color=NOIR)
            if pid:
                cliques.append((bar[0], [(pid, lab)]))
        ax.set_yticks(range(len(items)), [it[0] for it in items], fontsize=8)
        ax.invert_yaxis()
        ax.set_xlabel(r.get("xlabel", ""))
        if r.get("xmin"):
            ax.set_xlim(left=r["xmin"])
        if r.get("xmax"):
            ax.set_xlim(right=r["xmax"])
    elif t == "courbe":
        for i, (nom, v) in enumerate(r["series"].items()):
            ax.plot(r["x"], v, color=COUL[i % 8], linewidth=2, marker="o", markersize=4, label=nom)
        ax.set_xlabel(r.get("xlabel", ""))
        ax.set_ylabel(r.get("ylabel", ""))
        if len(r["series"]) > 1:
            ax.legend(frameon=False, labelcolor=NOIR)
    elif t == "carte":
        pts = r["points"]
        mx = max(p[2] for p in pts)
        fr = [p for p in pts if -5.5 <= p[0] <= 10 and 41 <= p[1] <= 51.5]  # France métropolitaine
        loin = [p for p in pts if p not in fr]
        fig.clear()
        vues = [(fr, "France", 10)] + ([(pts, f"Le monde ({len(loin)} lieu(x) hors de France métropolitaine)", 0)] if loin else [])
        for k, (pp, titre_v, nlab) in enumerate(vues):
            ax = fig.add_subplot(1, len(vues), k + 1) if len(vues) > 1 else fig.add_subplot(111)
            if not pp:
                continue
            ax.scatter([p[0] for p in pp], [p[1] for p in pp], s=[30 + 400 * p[2] / mx for p in pp], color=COUL[0],
                       alpha=0.75, edgecolors="white", linewidths=1)
            for p in sorted(pp, key=lambda p: -p[2])[:nlab]:
                ax.annotate(f"{p[3]} ({p[2]})", (p[0], p[1]), xytext=(5, 4), textcoords="offset points", fontsize=8, color=NOIR)
            if k:
                for p in loin:
                    ax.annotate(f"{p[3]} ({p[2]})", (p[0], p[1]), xytext=(5, 4), textcoords="offset points", fontsize=7, color=NOIR)
            ax.set_title(titre_v, fontsize=10, color=NOIR)
            ax.set_xlabel("longitude")
            ax.set_ylabel("latitude")
            moy = sum(p[1] for p in pp) / len(pp)
            ax.set_aspect(1 / max(math.cos(moy * math.pi / 180), 0.2), adjustable="datalim")
            _style(ax)
    else:
        fig.text(0.5, 0.5, f"Type de graphique inconnu : {t}", ha="center", color=NOIR)
    _style(ax)
    fig.tight_layout()
    return cliques


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#999999")
    ax.tick_params(colors=NOIR, labelsize=9)
    ax.xaxis.label.set_color(NOIR)
    ax.yaxis.label.set_color(NOIR)
    ax.grid(True, color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)


# ===================================================================== questions Python ajoutées (dossier statistiques/)
def charger_questions_python():
    erreurs = []
    if not os.path.isdir(DOSSIER_PERSO):
        return erreurs
    for f in sorted(glob.glob(os.path.join(DOSSIER_PERSO, "*.py"))):
        if os.path.basename(f).startswith("_"):
            continue
        try:
            g = {"question": question, "message": message, "L": L, "vie": vie, "lire_date": lire_date, "annees": annees,
                 "siecle": siecle, "nom_siecle": nom_siecle, "Counter": Counter, "defaultdict": defaultdict, "__name__": "stat_" + os.path.basename(f)[:-3]}
            with open(f, encoding="utf-8") as fh:
                exec(compile(fh.read(), f, "exec"), g)
        except Exception:
            erreurs.append(f"{os.path.basename(f)} :\n{traceback.format_exc()[-800:]}")
    return erreurs


# ===================================================================== l'onglet
def setup(app):
    import matplotlib
    matplotlib.use("TkAgg")
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    matplotlib.rcParams.update({"text.color": NOIR, "axes.labelcolor": NOIR, "xtick.color": NOIR, "ytick.color": NOIR,
                                "axes.titlecolor": NOIR, "font.size": 10})
    erreurs_py = charger_questions_python()

    def build(cadre):
        etat = {"D": None, "cliques": [], "res": None, "q": None}

        haut = ttk.Frame(cadre, padding=4)
        haut.pack(fill="x")
        ttk.Label(haut, text="Chercher une question :").pack(side="left")
        filtre = tk.StringVar()
        ttk.Entry(haut, textvariable=filtre, width=30).pack(side="left", padx=4)
        for t, fn in (("➕ Nouvelle question (SQL)…", lambda: editer_sql()), ("✏ Modifier ma question…", lambda: editer_sql(etat["q"]) if etat["q"] else
                                    messagebox.showinfo("Statistiques", "Choisis d'abord une de tes questions (marquées « SQL »).")),
                      ("🗑 Supprimer ma question", lambda: supprimer_sql()), ("❓ Aide", lambda: aide()),
                      ("🖼 Enregistrer l'image…", lambda: enregistrer_image())):
            ttk.Button(haut, text=t, command=fn).pack(side="left", padx=2)

        pane = ttk.PanedWindow(cadre, orient="horizontal")
        pane.pack(fill="both", expand=True)
        g, d = ttk.Frame(pane, padding=2), ttk.Frame(pane, padding=4)
        pane.add(g, weight=1)
        pane.add(d, weight=4)

        tv = ttk.Treeview(g, show="tree")
        tv.column("#0", width=380)
        sb = ttk.Scrollbar(g, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")

        titre = tk.StringVar(value="Choisis une question à gauche.")
        tk.Label(d, textvariable=titre, font=("Segoe UI", 13, "bold"), fg=NOIR, anchor="w", justify="left", wraplength=900).pack(fill="x")
        expl = tk.StringVar()
        tk.Label(d, textvariable=expl, fg=NOIR, anchor="w", justify="left", wraplength=900).pack(fill="x")

        vpane = ttk.PanedWindow(d, orient="vertical")
        vpane.pack(fill="both", expand=True)
        haut_g = ttk.Frame(vpane)
        bas = ttk.Frame(vpane)
        vpane.add(haut_g, weight=4)
        vpane.add(bas, weight=1)

        fig = Figure(figsize=(9, 5.2), dpi=96)
        canvas = FigureCanvasTkAgg(fig, master=haut_g)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        survol = tk.StringVar()
        tk.Label(haut_g, textvariable=survol, fg=NOIR, anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")

        info = tk.StringVar()
        tk.Label(bas, textvariable=info, fg=NOIR, anchor="w", justify="left", wraplength=900, font=("Segoe UI", 10, "bold")).pack(fill="x")
        dv = ttk.Treeview(bas, columns=("t",), show="headings", height=6)
        dv.heading("t", text="Le détail (double-clic sur une ligne avec une personne : aller sur sa fiche)")
        dv.column("t", width=900)
        dsb = ttk.Scrollbar(bas, command=dv.yview)
        dv.configure(yscrollcommand=dsb.set)
        dv.pack(side="left", fill="both", expand=True)
        dsb.pack(side="left", fill="y")

        def donnees():
            if etat["D"] is None:
                etat["D"] = Donnees(app)
            return etat["D"]

        def toutes():
            qs = list(QUESTIONS)
            try:
                perso = json.loads(app.setting(REGLAGE, "[]") or "[]")
            except Exception:
                perso = []
            for q in perso:
                qs.append({"id": "sql:" + q["id"], "theme": q.get("theme") or "K. Mes questions", "titre": q["titre"],
                           "explication": q.get("explication", ""), "fn": question_sql(q), "origine": "sql", "brut": q})
            return qs

        def remplir(*_):
            f = cle(filtre.get())
            tv.delete(*tv.get_children(""))
            etat["index"] = {}
            themes = {}
            for q in toutes():
                if f and f not in cle(q["titre"] + " " + q["theme"]):
                    continue
                if q["theme"] not in themes:
                    themes[q["theme"]] = tv.insert("", "end", text=q["theme"], open=bool(f) or q["theme"] == A)
                tv.insert(themes[q["theme"]], "end", iid=q["id"], text=q["titre"] + ("   (SQL)" if q["origine"] == "sql" else ""))
                etat["index"][q["id"]] = q
            # trier les thèmes par nom
            for i, k in enumerate(sorted(themes)):
                tv.move(themes[k], "", i)

        def afficher(q):
            etat["q"] = q
            titre.set(q["titre"])
            expl.set(q.get("explication") or "")
            survol.set("")
            dv.delete(*dv.get_children(""))
            try:
                r = q["fn"](donnees()) or message("Pas de réponse.")
            except Exception:
                r = message("Erreur en calculant cette question :\n\n" + traceback.format_exc()[-700:])
            etat["res"] = r
            try:
                etat["cliques"] = dessiner(fig, r, donnees())
            except Exception:
                etat["cliques"] = dessiner(fig, message("Erreur en dessinant :\n" + traceback.format_exc()[-600:]), donnees())
            canvas.draw_idle()
            txt = f"Sur {r.get('n', 0)} {r.get('unite', 'personnes connues')}." if r.get("type") != "message" or r.get("n") else ""
            if r.get("note"):
                txt += ("   " if txt else "") + r["note"]
            info.set(txt)
            for i, (t, pid) in enumerate(r.get("lignes") or []):
                dv.insert("", "end", iid=f"{i}|{pid or ''}", values=(t,))

        def choisir(*_):
            s = tv.selection()
            if s and s[0] in etat.get("index", {}):
                afficher(etat["index"][s[0]])

        def aller_detail(*_):
            s = dv.selection()
            if s:
                pid = s[0].split("|", 1)[1]
                if pid:
                    app.goto_person(pid)

        def trouver(ev):
            for art, pts in etat["cliques"]:
                ok, info_ = art.contains(ev)
                if ok:
                    if "ind" in info_ and len(info_["ind"]):
                        return pts[info_["ind"][0]]
                    return pts[0]
            return None

        def bouge(ev):
            if ev.inaxes is None:
                return
            x = trouver(ev)
            survol.set((x[1] + ("   — clic : aller sur la fiche" if x[0] else "")) if x else "")

        def clic(ev):
            if ev.inaxes is None:
                return
            x = trouver(ev)
            if x and x[0] and x[0] in app.m.P:
                app.goto_person(x[0])

        canvas.mpl_connect("motion_notify_event", bouge)
        canvas.mpl_connect("button_press_event", clic)

        def enregistrer_image():
            if not etat["q"]:
                messagebox.showinfo("Statistiques", "Choisis d'abord une question : son graphique sera enregistré en image.")
                return
            nom = re.sub(r"[^\w\- ]", "", etat["q"]["titre"])[:60].strip() or "statistique"
            p = filedialog.asksaveasfilename(defaultextension=".png", initialfile=nom + ".png", filetypes=[("Image PNG", "*.png")])
            if p:
                fig.savefig(p, dpi=150, bbox_inches="tight", facecolor="white")

        def aide():
            w = tk.Toplevel(cadre)
            w.title("Ajouter des questions")
            t = tk.Text(w, width=110, height=34, wrap="word", fg=NOIR, bg="white", font=("Consolas", 10))
            t.insert("1.0", AIDE_SQL + "\n\n\nEN PYTHON (pour des calculs plus poussés) :\n"
                     f"dépose un fichier .py dans {DOSSIER_PERSO}\n(voir le fichier _exemple.py qui s'y trouve), puis F5."
                     + ("\n\nERREURS dans tes fichiers Python :\n" + "\n".join(erreurs_py) if erreurs_py else ""))
            t.configure(state="disabled")
            t.pack(fill="both", expand=True)

        def sauver_perso(liste):
            app.set_setting(REGLAGE, json.dumps(liste, ensure_ascii=False))

        def lire_perso():
            try:
                return json.loads(app.setting(REGLAGE, "[]") or "[]")
            except Exception:
                return []

        def editer_sql(q=None):
            if q is not None and q.get("origine") != "sql":
                messagebox.showinfo("Statistiques", "Seules les questions que tu as ajoutées (marquées « SQL ») se modifient ici.")
                return
            brut = (q or {}).get("brut") or {}
            w = tk.Toplevel(cadre)
            w.title("Ma question" if brut else "Nouvelle question")
            w.transient(cadre.winfo_toplevel())
            frm = ttk.Frame(w, padding=8)
            frm.pack(fill="both", expand=True)
            vt = tk.StringVar(value=brut.get("titre", ""))
            vth = tk.StringVar(value=brut.get("theme", "K. Mes questions"))
            vty = tk.StringVar(value=brut.get("type", "barres"))
            ve = tk.StringVar(value=brut.get("explication", ""))
            ttk.Label(frm, text="Question :").grid(row=0, column=0, sticky="w")
            ttk.Entry(frm, textvariable=vt, width=80).grid(row=0, column=1, sticky="we")
            ttk.Label(frm, text="Thème :").grid(row=1, column=0, sticky="w")
            ttk.Combobox(frm, textvariable=vth, values=sorted({x["theme"] for x in toutes()} | {"K. Mes questions"}), width=40).grid(row=1, column=1, sticky="w")
            ttk.Label(frm, text="Graphique :").grid(row=2, column=0, sticky="w")
            cty = ttk.Combobox(frm, textvariable=vty, values=list(TYPES_SQL), state="readonly", width=40)
            cty.grid(row=2, column=1, sticky="w")
            aide_t = tk.StringVar(value=TYPES_SQL.get(vty.get(), ""))
            tk.Label(frm, textvariable=aide_t, fg=NOIR).grid(row=3, column=1, sticky="w")
            vty.trace_add("write", lambda *_: aide_t.set(TYPES_SQL.get(vty.get(), "")))
            ttk.Label(frm, text="Explication :").grid(row=4, column=0, sticky="w")
            ttk.Entry(frm, textvariable=ve, width=80).grid(row=4, column=1, sticky="we")
            ttk.Label(frm, text="Requête SQL :").grid(row=5, column=0, sticky="nw")
            txt = tk.Text(frm, width=90, height=12, font=("Consolas", 10), fg=NOIR, bg="white")
            txt.grid(row=5, column=1, sticky="nsew")
            txt.insert("1.0", brut.get("sql", "select lieu_deces, count(*) from stat_personnes\nwhere lieu_deces is not null\ngroup by 1 order by 2 desc limit 15"))
            res = tk.StringVar()
            tk.Label(frm, textvariable=res, fg=NOIR, justify="left", anchor="w", wraplength=700).grid(row=6, column=1, sticky="w")
            bt = ttk.Frame(frm)
            bt.grid(row=7, column=1, sticky="e", pady=6)

            def essai():
                try:
                    cols, rows = executer_sql(donnees(), txt.get("1.0", "end"))
                    res.set(f"OK : {len(rows)} ligne(s), colonnes : {', '.join(cols)}\n" + "\n".join(str(r) for r in rows[:3]))
                    return True
                except Exception as e:
                    res.set(f"Erreur : {e}")
                    return False

            def ok():
                if not vt.get().strip():
                    res.set("Donne un titre à la question.")
                    return
                if not essai():
                    return
                liste = lire_perso()
                nouv = {"id": brut.get("id") or uuid.uuid4().hex[:10], "titre": vt.get().strip(), "theme": vth.get().strip() or "K. Mes questions",
                        "type": vty.get(), "explication": ve.get().strip(), "sql": txt.get("1.0", "end").strip()}
                liste = [x for x in liste if x["id"] != nouv["id"]] + [nouv]
                sauver_perso(liste)
                w.destroy()
                remplir()
                if tv.exists("sql:" + nouv["id"]):
                    tv.see("sql:" + nouv["id"])
                    tv.selection_set("sql:" + nouv["id"])

            ttk.Button(bt, text="Essayer", command=essai).pack(side="left", padx=3)
            ttk.Button(bt, text="Enregistrer la question", command=ok).pack(side="left", padx=3)
            ttk.Button(bt, text="Annuler", command=w.destroy).pack(side="left", padx=3)
            frm.columnconfigure(1, weight=1)
            frm.rowconfigure(5, weight=1)

        def supprimer_sql():
            q = etat["q"]
            if not q or q.get("origine") != "sql":
                messagebox.showinfo("Statistiques", "Choisis d'abord une de tes questions (marquées « SQL »).")
                return
            if messagebox.askyesno("Statistiques", f"Supprimer la question « {q['titre']} » ?"):
                sauver_perso([x for x in lire_perso() if x["id"] != q["brut"]["id"]])
                etat["q"] = None
                remplir()

        tv.bind("<<TreeviewSelect>>", choisir)
        dv.bind("<Double-1>", aller_detail)
        filtre.trace_add("write", remplir)

        def rafraichir():
            etat["D"] = None
            if etat["q"]:
                afficher(etat["q"])

        app.on("data_changed", rafraichir)
        remplir()

    app.add_main_tab("📊 Statistiques", build, groupe="analyse")
