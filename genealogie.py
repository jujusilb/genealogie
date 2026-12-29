# -*- coding: utf-8 -*-
"""
GÉNÉALOGIE – application principale.

- Base de données : SQLite (APPLI/donnees/genealogie.sqlite), schéma APPLI/schema.sql, accès par donnees.py.
- L'arbre Heredis et le dossier SOURCE ne sont JAMAIS modifiés (lecture seule).
- Chaque modification est notée dans un journal -> sauvegarde, voyage, fusion.
- Ce fichier = le moteur (base, fiche, saisie, sauvegardes, voyage). Tout le reste (onglets, récit, GEDCOM,
  statistiques…) = extensions : fichiers .py dans APPLI/extensions, retirables (voir LISEZMOI_EXTENSIONS.txt).
"""
import os, re, sys, csv, json, uuid, glob, shutil, socket, sqlite3, zipfile, hashlib, datetime, traceback
import importlib.util
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog


# ------------------------------------------------------------------ tableaux : tri par clic sur l'en-tête
# Tous les tableaux (ttk.Treeview) de l'appli et des extensions deviennent triables : un clic sur l'en-tête
# trie la colonne, un second clic inverse l'ordre (▲ / ▼). Les en-têtes qui ont déjà leur propre tri sont laissés tels quels.
def _cle_tri(v):
    import unicodedata as _u
    t = str(v or "").strip()
    m_ = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{3,4})", t)            # 23/09/1883
    if m_:
        return (1, int(m_.group(3)), int(m_.group(2)), int(m_.group(1)), "")
    m_ = re.fullmatch(r"(\d{1,2})/(\d{3,4})", t)                       # 09/1925
    if m_:
        return (1, int(m_.group(2)), int(m_.group(1)), 0, "")
    m_ = re.fullmatch(r"-?\d+(?:[.,]\d+)?", t)                          # 1883, 12, 3,5
    if m_:
        x = float(t.replace(",", "."))
        return (1, x, 0, 0, "") if 1000 <= x <= 2100 and "." not in t and "," not in t else (0, x, 0, 0, "")
    sans = _u.normalize("NFD", t).encode("ascii", "ignore").decode().lower()
    return (2 if t else 3, 0, 0, 0, sans)                                  # vides à la fin


def _trier_treeview(tv, col):
    etat = getattr(tv, "_tri_etat", None)
    inverse = bool(etat and etat[0] == col and not etat[1])
    tv._tri_etat = (col, inverse)

    def val(i):
        return tv.item(i, "text") if col == "#0" else tv.set(i, col)

    def trier(parent):
        enfants = list(tv.get_children(parent))
        pleins = sorted((i for i in enfants if str(val(i)).strip()), key=lambda i: _cle_tri(val(i)), reverse=inverse)
        enfants = pleins + [i for i in enfants if not str(val(i)).strip()]   # les cases vides toujours à la fin
        for k, i in enumerate(enfants):
            tv.move(i, parent, k)
            trier(i)
    trier("")
    for c in ("#0",) + tuple(tv["columns"]):   # flèche sur la colonne triée seulement
        try:
            txt = tv.heading(c, "text")
        except tk.TclError:
            continue
        txt = re.sub(r" [▲▼]$", "", txt)
        tv.heading(c, text=txt + ((" ▼" if inverse else " ▲") if c == col else ""), _tri_interne=True)


_heading_origine = ttk.Treeview.heading


def _heading_triable(self, column, option=None, **kw):
    interne = kw.pop("_tri_interne", False)
    if not interne and option is None and "text" in kw and "command" not in kw:
        try:
            deja = _heading_origine(self, column, "command")
        except tk.TclError:
            deja = ""
        if not deja:
            kw["command"] = lambda c=column, tv=self: _trier_treeview(tv, c)
    return _heading_origine(self, column, option, **kw)


ttk.Treeview.heading = _heading_triable

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import donnees
import saisie_lieux

APPLI = os.path.dirname(os.path.abspath(__file__))
DONNEES = os.path.join(APPLI, "donnees")
DB_PATH = os.path.join(DONNEES, "genealogie.sqlite")
EXT_DIR = os.path.join(APPLI, "extensions")
A_IMPORTER = os.path.join(APPLI, "A_IMPORTER")
AUTO = os.path.join(A_IMPORTER, "AUTO")  # lots de modifications déposés pendant que l'appli tourne : intégrés tout seuls
SAUVEGARDES = os.path.join(APPLI, "SAUVEGARDES")
SOURCE_DEFAUT = os.path.join(os.path.dirname(APPLI), "SOURCE")
VERSION = "1.8.0"      # gros changement . nouveauté . correction : à faire monter à chaque envoi (et NOUVEAUTES.md)
DB_PRINCIPALE = DB_PATH
# "--base chemin.sqlite" : ouvrir une autre base (ex. la fusion de toutes les généalogies)
if "--base" in sys.argv and sys.argv.index("--base") + 1 < len(sys.argv):
    DB_PATH = os.path.abspath(sys.argv[sys.argv.index("--base") + 1])
    SAUVEGARDES = os.path.join(os.path.dirname(DB_PATH), "SAUVEGARDES_" + os.path.splitext(os.path.basename(DB_PATH))[0])


# fonctions de ceux qui reçoivent les actes (rôle sur un acte, ou métier)
FONCTIONS_ACTES = {"Maires": "maire", "Adjoints au maire": "adjoint au maire",
                   "Officiers de l'état civil": "officier de l'état civil"}


def fonction_acte(texte):
    """« Adjoint au maire du 18e » -> "adjoint au maire" ; « maire » -> "maire" ; « officier de l'état civil » -> … ; sinon None."""
    mots = norm(texte or "")       # liste de mots en majuscules sans accents
    t = " " + " ".join(mots) + " "
    if "ADJOINT" in mots and "MAIRE" in mots:
        return "adjoint au maire"
    if "OFFICIER" in mots and " ETAT CIVIL " in t:
        return "officier de l'état civil"
    if "MAIRE" in mots:
        return "maire"
    return None


NAV_FOND, NAV_SURVOL, NAV_CHOISI = "#eef2f7", "#dbe4f0", "#1a4fa0"  # barre de gauche


def base_principale():
    return os.path.normcase(os.path.abspath(DB_PATH)) == os.path.normcase(os.path.abspath(DB_PRINCIPALE))

TYPES_BASE = [  # (nom, categorie, ordre)
    ("Naissance", "vie", 1), ("Baptême", "vie", 2), ("Mariage", "vie", 3), ("Décès", "vie", 4), ("Inhumation", "vie", 5),
    ("Métier", "autre", 10), ("Domicile", "autre", 11), ("Domicile du couple", "autre", 12), ("Recensement", "autre", 13),
    ("Naturalisation", "autre", 14), ("Militaire", "autre", 15), ("Déportation", "autre", 16), ("Divorce", "autre", 17),
    ("Première communion", "autre", 18), ("Événement", "autre", 19), ("Note", "autre", 20)]

# ===================================================================== cases particulières d'un fait
# Table faits_details : une ligne par case remplie (régiment, convoi n°, parrain hors base…).
# Les libellés lisibles viennent de types_faits.champs, ou de LIBELLES_CASES (rempli par les extensions).
LIBELLES_CASES = {}  # type -> {clé: libellé}


def details_txt(f, sauf=()):
    """Cases particulières d'un fait, en clair : « régiment : 118e RI ; au (fin) : 1919 »."""
    perso = {}
    if f.get("_cases"):
        try:
            perso = {c[0]: c[1] for c in json.loads(f["_cases"])}
        except Exception:
            perso = {}
    out = []
    for k, v in (f.get("details") or {}).items():
        if not v or k in sauf:
            continue
        lab = perso.get(k) if perso.get(k) not in (None, "", k) else None  # libellé = clé : case créée toute seule
        lab = lab or LIBELLES_CASES.get(f["type"], {}).get(k) or k.replace("_", " ")
        out.append(lab if v == "oui" else f"{lab} : {fdate(v) if k == 'fin' else v}")
    return " ; ".join(out)


# Le schéma de la base est dans schema.sql (SQLite, identifiants entiers, clés étrangères).

TABLES = {  # tables « logiques » vues par l'appli (colonnes telles que donnees.Base.lire les rend)
    "personnes": ["id", "nom", "prenoms", "sexe", "sosa", "pere_id", "mere_id", "surnom", "note", "origine", "modifie_le"],
    "unions": ["id", "conjoint1_id", "conjoint2_id", "rang1", "rang2", "note", "origine", "modifie_le"],
    "personnes_unions": ["id", "personne_id", "union_id", "ordre"],   # N-N : qui fait partie de quelle union, n° de noce
    "personnes_roles": ["id", "personne_id", "role", "groupe", "note"],   # N-N : rôles sans acte (« arbre », « écarté »…)
    "faits": ["id", "personne_id", "union_id", "type", "date", "lieu", "adresse", "detail", "age", "source", "origine", "modifie_le"],
    "types_faits": ["id", "categorie", "ordre", "modifie_le", "champs"],  # champs = cases propres (JSON), sinon celles du code
    "faits_details": ["id", "fait_id", "champ", "valeur", "origine", "modifie_le"],  # cases particulières d'un fait
    "commentaires": ["id", "personne_id", "texte", "origine", "modifie_le"],
    "recits": ["id", "texte", "modifie_le"],  # id = la personne ; récit retouché à la main
    "sepultures": ["id", "personne_id", "cimetiere", "commune", "division", "ligne", "numero", "concession",
                   "date_inhumation", "etat", "fichiers", "note", "avec", "origine", "modifie_le"],
    # témoins, déclarants, parrains… : une ligne par présence d'une personne sur un acte (= un fait)
    "participations": ["id", "personne_id", "fait_id", "role", "age", "metier", "domicile", "lien", "signe", "note",
                       "source", "origine", "modifie_le", "source_id"],
    # ===== nouveau MCD =====
    "prenoms": ["id", "libelle", "origine", "modifie_le"],
    "personnes_prenoms": ["id", "personne_id", "prenom_id", "ordre", "usuel", "origine", "modifie_le"],
    "noms": ["id", "libelle", "origine", "modifie_le"],
    "personnes_noms": ["id", "personne_id", "nom_id", "type", "ordre", "note", "origine", "modifie_le"],
    "lieux": ["id", "nom", "type", "parent_id", "code_insee", "latitude", "longitude", "note", "origine", "modifie_le"],
    "lieux_noms": ["id", "lieu_id", "nom", "note", "origine", "modifie_le"],
    "filiations": ["id", "enfant_id", "parent_id", "role", "type", "certitude", "source_id", "note", "origine", "modifie_le"],
    "sources": ["id", "titre", "fichier", "cote", "note", "origine", "modifie_le"],
    "actes": ["id", "type", "titre", "texte", "fichier_texte", "source_id", "note", "origine", "modifie_le"],
    "actes_fichiers": ["id", "acte_id", "fichier", "fichier_texte", "ordre", "origine", "modifie_le"],
    "faits_sources": ["id", "fait_id", "source_id", "acte_id", "note", "origine", "modifie_le"],
}
TABLES["faits"] = TABLES["faits"] + ["lieu_id"]
TABLES["sepultures"] = TABLES["sepultures"] + ["lieu_id"]
# emplacement précis de la tombe (pour la retrouver sur place)
COLS_TOMBE = ["allee", "colonne", "case_urne", "latitude", "longitude", "reperes"]
TABLES["sepultures"] = TABLES["sepultures"] + COLS_TOMBE
# ce qu'on a lu et choisi de ne pas mettre en base (témoins hors famille, homonymes, bureaux…), avec la raison
TABLES["ecartes"] = ["id", "quoi", "genre", "raison", "date_doc", "personne_id", "source_id", "acte_id", "fichier", "ecarte_le", "note"]


def sexe_heredis(v):
    """Heredis code le sexe en caractères : 109 = 'm', 102 = 'f' (parfois 1/2)."""
    if v in (1, 109, "m", "M"):
        return "H"
    if v in (2, 102, "f", "F"):
        return "F"
    return ""


class DejaOuverte(Exception):
    pass


def prendre_verrou(db_path):
    """Une seule fenêtre de l'appli à la fois sur une base (fichier .verrou bloqué tant que l'appli tourne)."""
    import msvcrt
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)   # installation neuve : pas encore de dossier
    f = open(db_path + ".verrou", "a+")
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        raise DejaOuverte()
    return f


def montrer_fenetre_existante():
    """Ramène au premier plan une fenêtre « Généalogie » déjà ouverte (Windows). Renvoie True si trouvée."""
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        trouve = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _):
            n = u.GetWindowTextLengthW(h)
            if n and u.IsWindowVisible(h):
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, b, n + 1)
                if b.value.startswith("Généalogie"):
                    trouve.append(h)
            return True
        u.EnumWindows(cb, 0)
        for h in trouve:
            u.ShowWindow(h, 9)          # restaurer si réduite
            u.SetForegroundWindow(h)
        return bool(trouve)
    except Exception:
        return False


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def new_id():
    return uuid.uuid4().hex[:12]


# ===================================================================== dates
MOIS = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
REP = {"VEND": "vendémiaire", "BRUM": "brumaire", "FRIM": "frimaire", "NIVO": "nivôse", "PLUV": "pluviôse",
       "VENT": "ventôse", "GERM": "germinal", "FLOR": "floréal", "PRAI": "prairial", "MESS": "messidor",
       "THER": "thermidor", "FRUC": "fructidor", "COMP": "jours complémentaires"}
QUAL = {"ABT": "vers", "BEF": "avant", "AFT": "après", "CAL": "vers", "EST": "vers", "BET": "entre", "AND": "et",
        "FROM": "de", "TO": "à", "INT": ""}
ROMAN = {"I": 1, "V": 5, "X": 10}


def _roman(s):
    t = 0
    for i, c in enumerate(s):
        v = ROMAN.get(c, 0)
        t += -v if i + 1 < len(s) and ROMAN.get(s[i + 1], 0) > v else v
    return t


def fdate(d):
    """Date lisible en français (accepte le format Heredis/GEDCOM ou ce que tu tapes)."""
    d = (d or "").strip()
    if not d:
        return ""
    m = re.match(r"(?i)^(?:le\s+)?(\d{1,2})(?:er)?\s+([a-zéèûô]+)\.?\s+(\d{4})$", d)
    if m:
        mo = {"janv": 1, "janvier": 1, "févr": 2, "fevr": 2, "février": 2, "fevrier": 2, "mars": 3, "avr": 4, "avril": 4,
              "mai": 5, "juin": 6, "juil": 7, "juillet": 7, "août": 8, "aout": 8, "sept": 9, "septembre": 9, "oct": 10,
              "octobre": 10, "nov": 11, "novembre": 11, "déc": 12, "dec": 12, "décembre": 12, "decembre": 12}.get(m.group(2).lower())
        if mo:
            return f"{int(m.group(1)):02d}/{mo:02d}/{m.group(3)}"
    if not re.search(r"[A-Z]{3}", d) or d.lower().startswith(("vers", "avant", "après", "entre")):
        if "@#" not in d:
            return d  # déjà saisi à la française
    rep = "@#DFRENCH R@" in d
    d = re.sub(r"@#D[^@]*@", "", d).strip()
    out, toks, i = [], d.split(), 0
    while i < len(toks):
        t = toks[i]
        if t in QUAL:
            if QUAL[t]:
                out.append(QUAL[t])
            i += 1
            continue
        if rep:
            out.append(REP.get(t, t))
            i += 1
            continue
        # jour mois année / mois année / année
        if t.isdigit() and i + 2 < len(toks) and toks[i + 1] in MOIS and toks[i + 2].isdigit():
            out.append(f"{int(t):02d}/{MOIS[toks[i + 1]]:02d}/{toks[i + 2]}")
            i += 3
        elif t in MOIS and i + 1 < len(toks) and toks[i + 1].isdigit():
            out.append(f"{MOIS[t]:02d}/{toks[i + 1]}")
            i += 2
        else:
            out.append(t)
            i += 1
    s = " ".join(out)
    return s + (" (calendrier républicain)" if rep else "")


def fdate_iso(s):
    """'2026-12-13T10:20:00' -> '13/12/2026'"""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s or "")
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else (s or "")


def year(d):
    d = d or ""
    m = re.search(r"\b(\d{4})\b", d)
    if m:
        return int(m.group(1))
    m = re.search(r"\ban ([IVX]+)\b", d)
    if m:
        return 1791 + _roman(m.group(1))
    return None


def date_complete(d):
    s = fdate(d)
    return bool(re.fullmatch(r"\d{2}/\d{2}/\d{4}", s)) or ("républicain" in s and re.search(r"^\d+ ", s) is not None)


def norm(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]", " ", s).split()


# ===================================================================== base
# ===================================================================== lieux (table « lieux »)
# Arbre pays > département > commune > arrondissement, et passage texte <-> lieu.
# Fait partie du moteur : c'est ainsi que la base range un lieu tapé dans un renseignement.
import hashlib, unicodedata


def hid(prefix, *parts):
    return prefix + hashlib.md5("|".join(str(p) for p in parts).lower().encode("utf-8")).hexdigest()[:10]


def sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def cle(s):
    return re.sub(r"[\s\-']+", " ", sans_accent(s or "").lower()).strip()


# ------------------------------------------------------------------ lieux
PAYS = {"france": "France", "romania": "Roumanie", "roumanie": "Roumanie", "russie": "Russie", "germany": "Allemagne",
        "allemagne": "Allemagne", "poland": "Pologne", "pologne": "Pologne", "algeria": "Algérie", "palestine": "Palestine",
        "chne": "Chine", "chine": "Chine"}
DEPTS = {"nievre": "Nièvre", "75": "Paris", "seine": "Paris"}
# communes écrites seules : département connu (vérifiable), sinon laissées sans parent
SEULES = {"clamart": ("Clamart", "Hauts-de-Seine"), "dijon": ("Dijon", "Côte-d'Or"), "villejuif": ("Villejuif", "Val-de-Marne"),
          "baille": ("Baillé", "Ille-et-Vilaine")}
CAMPS = {"auschwitz": "Auschwitz", "dachau": "Dachau", "sobibor": "Sobibor", "neuengamme": "Neuengamme"}
ARR = {1: "Louvre", 2: "Bourse", 3: "Temple", 4: "Hôtel-de-Ville", 5: "Panthéon", 6: "Luxembourg", 7: "Palais-Bourbon",
       8: "Élysée", 9: "Opéra", 10: "Entrepôt", 11: "Popincourt", 12: "Reuilly", 13: "Gobelins", 14: "Observatoire",
       15: "Vaugirard", 16: "Passy", 17: "Batignolles-Monceau", 18: "Buttes-Montmartre", 19: "Buttes-Chaumont", 20: "Ménilmontant"}
CORRECTIONS = {"saint hilaire le grand": "Saint-Hilaire-le-Grand", "pouilly sur loire": "Pouilly-sur-Loire",
               "jassy": "Iași (Jassy)", "tian tain": "Tianjin (Tian Tain)", "tchernobyl": "Tchernobyl", "galatz": "Galați (Galatz)"}
# anciens noms / autres graphies connus (rangés dans lieux_noms)
ALIAS = {("La Grandville", "commune"): [("Cons-la-Grandville", "ancien nom (registres du XVIIIe s.)")],
         ("Lambézellec", "commune"): [("", "commune rattachée à Brest en 1945")]}


class Lieux:
    def __init__(self, base, origine="manuel"):
        self.b = base
        self.n = 0
        self.origine = origine

    def lieu(self, nom, typ, parent=None, note=None):
        nb = self.b.un("select count(*) from lieux")
        lid = self.b.creer_lieu(nom, typ, parent, note)
        if self.b.un("select count(*) from lieux") > nb:   # lieu tout juste créé
            self.n += 1
            for alias, an in ALIAS.get((nom, typ), []):
                if alias:
                    self.b.upsert("lieux_noms", dict(lieu_id=lid, nom=alias, note=an))
                elif an:
                    self.b.update("lieux", lid, note=an)
        return lid

    def pays(self, p):
        return self.lieu(PAYS.get(cle(p), p.strip().title()), "pays")

    def dept(self, d, pays_id):
        d = d.strip()
        return self.lieu(DEPTS.get(cle(d)) or saisie_lieux.nom_propre("departement", d), "département", pays_id)

    def commune(self, c, dept_id):
        c = c.strip()
        c = CORRECTIONS.get(cle(c), c[:1].upper() + c[1:])
        return self.lieu(c, "commune", dept_id)

    def paris_arr(self, num, france):
        paris = self.commune("Paris", self.dept("Paris", france))
        if not num:
            return paris
        num = int(num)
        return self.lieu(f"Paris {num:02d}" + (f" {ARR[num]}" if num in ARR else ""), "arrondissement", paris)

    def depuis_texte(self, t):
        """Texte libre (« Brest, Finistère, FRANCE », « Paris 18e », « Bagneux (Hauts-de-Seine) »…) -> id de lieu."""
        t = (t or "").strip()
        if not t or t == "?":
            return None
        france = self.pays("France")
        m = re.match(r"(?i)^paris\s*(\d{1,2})?\s*(e|er)?\b", t)
        if m:
            return self.paris_arr(m.group(1), france)
        m = re.match(r"^(.+?)\s*\((.+)\)$", t)          # Commune (Département)
        if m:
            return self.commune(m.group(1), self.dept(m.group(2), france))
        k = cle(t)
        if k in CAMPS:
            return self.lieu(CAMPS[k], "camp")
        if k in SEULES:
            c, d = SEULES[k]
            return self.commune(c, self.dept(d, france))
        if k == "corse":
            return self.lieu("Corse", "région", france)
        if re.match(r"^\d", t):                          # adresse seule, sans commune
            return self.lieu(t, "adresse")
        parts = [p.strip() for p in t.split(",")]
        if len(parts) == 1:
            return self.lieu(CORRECTIONS.get(k, t[:1].upper() + t[1:]), "lieu non situé")
        if parts[0] == "?":
            return self.pays(parts[-1])
        if len(parts) == 2:
            if cle(parts[1]) in PAYS:                    # Commune, PAYS
                return self.commune(parts[0], self.pays(parts[1]))
            return self.commune(parts[0], self.dept(parts[1], france))  # Commune, Département (France)
        pays = self.pays(parts[-1])
        if cle(parts[0]) == "oswiecim":
            return self.commune("Oświęcim", self.lieu("Powiat Oświęcimski", "district", pays))
        return self.commune(parts[0], self.dept(parts[1], pays))




# ------------------------------------------------------------------ noms complets
def noms_complets(base):
    """dict code de lieu -> nom complet (« Commune, Département, Pays »)."""
    return base.noms_lieux()


Lieux.resoudre = lambda self, texte: self.b.resoudre_lieu(texte)
donnees.Base.analyseur_lieux = staticmethod(lambda base, texte: Lieux(base).depuis_texte(texte))


class Base(donnees.Base):
    """La base SQLite (voir donnees.py) + quelques corrections propres à l'appli."""

    def __init__(self, path=None):
        super().__init__(path or DB_PATH)
        if not self.un("select count(*) from types_faits"):
            for n, c, o in TYPES_BASE:
                self.upsert("types_faits", dict(id=n, categorie=c, ordre=o), log=False)

    def corriger_parents_et_sosa(self):
        """Remet père et mère dans l'ordre quand ils sont inversés (père = femme, mère = homme),
        puis recalcule les numéros Sosa à partir de la personne n°1. Renvoie le nombre de corrections."""
        P = {r["id"]: r for r in self.lire("personnes")}
        n = 0
        for pid, r in P.items():
            pe, me = r["pere_id"], r["mere_id"]
            spe, sme = (P.get(pe) or {}).get("sexe", ""), (P.get(me) or {}).get("sexe", "")
            if (pe and spe == "F" and sme != "F") or (me and sme == "H" and spe != "H"):
                self.update("personnes", pid, pere_id=me or None, mere_id=pe or None)
                n += 1
        un = [i for i, r in P.items() if r["sosa"] == 1]
        if un:
            P = {r["id"]: r for r in self.lire("personnes")}
            calc, pile = {}, [(un[0], 1)]
            while pile:
                i, k = pile.pop()
                if i in P and (i not in calc or k < calc[i]):
                    calc[i] = k
                    pile += [(P[i]["pere_id"], 2 * k), (P[i]["mere_id"], 2 * k + 1)]
            for i, r in P.items():
                if calc.get(i) != r["sosa"]:
                    self.update("personnes", i, sosa=calc.get(i))
        return n


# ===================================================================== modèle en mémoire
class Modele:
    """Vue pratique de la base : personnes, liens, faits, branches."""

    def __init__(self, base):
        self.base = base
        self.reload()

    def reload(self):
        b = self.base
        self.P = {r["id"]: r for r in b.lire("personnes")}
        for pid, lib, u in b.con.execute("select cast(p.id as text), pr.libelle, pp.usuel from personnes_prenoms pp join prenoms pr on pr.id=pp.prenom_id "
                                         "join personnes p on p.id=pp.personne_id where pp.usuel=1").fetchall():
            if pid in self.P:
                self.P[pid]["prenom_usuel"] = lib
        for p in self.P.values():
            p.setdefault("prenom_usuel", "")
        self.U = {r["id"]: r for r in b.lire("unions")}
        self.F = b.lire("faits")
        self.LN = b.noms_lieux()  # code de lieu -> « Commune, Département, Pays »
        self.NIV = saisie_lieux.Niveaux(b)  # les lieux par niveaux (voie, commune, département…)
        for p in self.P.values():
            p["faits"], p["unions"], p["enfants"] = [], [], []
        self.RANG = {}  # (personne, union) -> n° de noce de cette personne (1 = premier mariage)
        for u in self.U.values():   # table personnes_unions (N-N) : chaque membre de l'union, avec son n° de noce
            membres = u.get("membres") or [{"personne_id": x, "ordre": r} for x, r in
                                           ((u["conjoint1_id"], u.get("rang1")), (u["conjoint2_id"], u.get("rang2"))) if x]
            for mb in membres:
                a = mb["personne_id"]
                if a in self.P:
                    o = next((x["personne_id"] for x in membres if x["personne_id"] != a), None)
                    self.P[a]["unions"].append((u["id"], o))
                    if mb.get("ordre"):
                        self.RANG[(a, u["id"])] = int(mb["ordre"])
        for k, p in self.P.items():  # les unions dans l'ordre des noces (sans n° : à la fin, dans l'ordre de saisie)
            p["unions"].sort(key=lambda t, k=k: self.RANG.get((k, t[0]), 99))
        for f in self.F:
            if f["personne_id"] in self.P:
                self.P[f["personne_id"]]["faits"].append(f)
            elif f["union_id"] in self.U:
                u = self.U[f["union_id"]]
                for w in [x["personne_id"] for x in u.get("membres") or []] or [u["conjoint1_id"], u["conjoint2_id"]]:
                    if w in self.P:
                        self.P[w]["faits"].append(f)
        for p in self.P.values():
            for par in (p["pere_id"], p["mere_id"]):
                if par in self.P:
                    self.P[par]["enfants"].append(p["id"])
            p["faits"].sort(key=lambda f: (year(f["date"]) or 9999, f["date"] or ""))
        tf = b.lire("types_faits")
        self.types = [r["id"] for r in tf]
        self.CASES = {r["id"]: r["champs"] for r in tf if r["champs"]}
        self.DET = {}  # cases particulières : fait_id -> {clé: valeur}
        self.DET_ID = {}  # (fait_id, clé) -> code de la case
        for r in b.lire("faits_details"):
            self.DET.setdefault(r["fait_id"], {})[r["champ"]] = r["valeur"]
            self.DET_ID[(r["fait_id"], r["champ"])] = r["id"]
        for f in self.F:
            f["details"] = self.DET.get(f["id"], {})
            f["_cases"] = self.CASES.get(f["type"])
        self._listes = {}
        self.C = {}  # commentaires par personne
        for c in b.lire("commentaires"):
            self.C.setdefault(c["personne_id"], []).append(c)
        self.R = {r["id"]: r for r in b.lire("recits")}
        self.S = {}  # sépultures par personne
        for r in b.lire("sepultures"):
            self.S.setdefault(r["personne_id"], []).append(r)
        self.PA, self.PF = {}, {}  # participations par personne / par fait (acte)
        for r in b.lire("participations"):
            self.PA.setdefault(r["personne_id"], []).append(r)
            self.PF.setdefault(r["fait_id"], []).append(r)
        self.FI = {f["id"]: f for f in self.F}
        self.branches()
        for p in self.P.values():
            if self.temoin_seul(p["id"]):
                p["branche"] = "Témoins (hors arbre)"
        self._idx = {}

    CHAMPS = ["Nom + prénoms", "Nom", "Prénoms", "Surnom", "Ville / lieu (tous renseignements)", "Ville de naissance",
              "Ville de mariage", "Ville de décès", "Métier", "Adresse", "Date / année", "Détail / note / source", "Commentaires", "Tout"]

    def champs(self, pid):
        """Mots cherchables de la personne, par champ (calculé une fois)."""
        if pid in self._idx:
            return self._idx[pid]
        p = self.P[pid]
        fl = p["faits"]
        lieux = lambda *t: " ".join(f["lieu"] or "" for f in fl if not t or f["type"] in t)
        d = {
            "Nom + prénoms": f"{p['nom']} {p['prenoms']}", "Nom": p["nom"], "Prénoms": p["prenoms"], "Surnom": p["surnom"],
            "Ville / lieu (tous renseignements)": lieux(),
            "Ville de naissance": lieux("Naissance", "Baptême"), "Ville de mariage": lieux("Mariage"),
            "Ville de décès": lieux("Décès", "Inhumation"),
            "Métier": " ".join(f["detail"] or "" for f in fl if f["type"] == "Métier"),
            "Adresse": " ".join(f["adresse"] or "" for f in fl),
            "Date / année": " ".join(f"{f['date'] or ''} {fdate(f['date'])}" for f in fl),
            "Détail / note / source": " ".join(f"{f['detail'] or ''} {f['source'] or ''}" for f in fl) + " " + (p["note"] or ""),
            "Commentaires": " ".join(c["texte"] or "" for c in self.C.get(pid, [])),
        }
        for t in set(f["type"] for f in fl):
            d["Renseignement : " + t] = " ".join(f"{f['type']} {fdate(f['date'])} {f['date'] or ''} {f['lieu'] or ''} {f['adresse'] or ''} {f['detail'] or ''}"
                                                  for f in fl if f["type"] == t)
        d["Tout"] = " ".join(d.values())
        self._idx[pid] = {k: norm(v) for k, v in d.items()}
        return self._idx[pid]

    # ---- listes pour l'autocomplétion (calculées une fois par rechargement)
    def _liste(self, k, fn):
        if k not in self._listes:
            self._listes[k] = fn()
        return self._listes[k]

    def liste_lieux(self):
        return self._liste("lieux", lambda: sorted(set(self.LN.values()) | {f["lieu"] for f in self.F if f.get("lieu")}, key=str.lower))

    def liste_metiers(self):
        def calc():
            s = {f["detail"].strip() for f in self.F if f["type"] == "Métier" and (f["detail"] or "").strip()}
            s |= {(r["metier"] or "").strip() for rr in self.PA.values() for r in rr if (r["metier"] or "").strip()}
            s |= {v.strip() for d in self.DET.values() for k, v in d.items() if k in ("metier", "nouveau", "ancien", "de") and v}
            return sorted(s, key=str.lower)
        return self._liste("metiers", calc)

    def etiquette(self, pid):
        v = self.vie(pid)
        return f"{self.nom(pid)}" + (f" ({v})" if v else "")

    def index_etiquettes(self):
        return self._liste("etiq", lambda: {self.etiquette(i): i for i in self.P})

    def liste_personnes(self):
        return self._liste("pers", lambda: sorted(self.index_etiquettes(), key=str.lower))

    def liste_prenoms(self):
        return self._liste("prenoms", lambda: sorted({m for p in self.P.values() for m in (p["prenoms"] or "").split()}, key=str.lower))

    def liste_noms(self):
        return self._liste("noms", lambda: sorted({(p["nom"] or "").strip() for p in self.P.values() if (p["nom"] or "").strip()}, key=str.lower))

    def nom(self, pid):
        p = self.P.get(pid)
        return f"{(p['nom'] or '').upper()} {p['prenoms'] or ''}".strip() if p else "?"

    def faits(self, pid, *types):
        return [f for f in self.P[pid]["faits"] if f["type"] in types] if pid in self.P else []

    def temoin_seul(self, pid):
        """Personne qui n'apparaît que sur des actes (témoin, déclarant…) : sans parents, conjoint, enfant ni sosa.
        Dès qu'on la relie à la famille, elle rejoint l'arbre toute seule."""
        p = self.P.get(pid)
        return bool(p and pid in getattr(self, "PA", {}) and not p["sosa"] and not p["unions"] and not p["enfants"]
                    and p["pere_id"] not in self.P and p["mere_id"] not in self.P)

    def fonctions(self, pid):
        """Fonctions d'état civil d'une personne : {"maire", "adjoint au maire", "officier de l'état civil"}
        d'après son rôle sur les actes (participations) ou ses renseignements « Métier »."""
        out = set()
        textes = [r.get("role") for r in self.PA.get(pid, [])] + [r.get("metier") for r in self.PA.get(pid, [])]
        textes += [f.get("detail") for f in self.P.get(pid, {}).get("faits", []) if f.get("type") == "Métier"]
        for t in textes:
            f = fonction_acte(t)
            if f:
                out.add(f)
        return out

    def acte_txt(self, f):
        """'la naissance de François LAVERNE (10 pluviôse an X)'"""
        if not f:
            return "un acte inconnu"
        art = {"Naissance": "la naissance", "Baptême": "le baptême", "Mariage": "le mariage", "Décès": "le décès",
               "Inhumation": "l'inhumation"}.get(f["type"], f"« {f['type']} »")
        if f["personne_id"] in self.P:
            qui = self.nom(f["personne_id"])
        elif f["union_id"] in self.U:
            u = self.U[f["union_id"]]
            qui = " et ".join(self.nom(x) for x in (u["conjoint1_id"], u["conjoint2_id"]) if x in self.P)
        else:
            qui = "?"
        d = fdate(f["date"])
        return f"{art} de {qui}" + (f" ({d})" if d else "")

    def rang(self, pid, uid):
        """N° de noce de pid pour l'union uid (1, 2…), ou None s'il n'est pas noté."""
        return getattr(self, "RANG", {}).get((pid, uid))

    def premier(self, pid, *types):
        """Le renseignement le plus précis (date complète, puis lieu) parmi ces types."""
        l = self.faits(pid, *types)
        if not l:
            return None
        return sorted(l, key=lambda f: (not date_complete(f["date"]), not f["date"], not f["lieu"],
                                        types.index(f["type"]) if f["type"] in types else 9))[0]

    def lieu_court(self, lieu):
        """« Rue X, Brest, Finistère, France » -> « Brest » : la commune (jamais la rue ni le numéro seuls)."""
        i = self.NIV.par_nom.get(lieu or "")
        return self.NIV.court(i) if i else (lieu or "").split(",")[0].strip()

    def autres_versions(self, pid, garde, *types):
        """Les autres versions (dates/lieux différents) d'un même événement."""
        if not garde:
            return []
        vus = {(fdate(garde["date"]), self.lieu_court(garde["lieu"]).lower())}
        out = []
        for f in self.faits(pid, *types):
            k = (fdate(f["date"]), self.lieu_court(f["lieu"]).lower())
            if f is garde or k in vus or (not f["date"] and not f["lieu"]):
                continue
            vus.add(k)
            out.append(f)
        return out

    def vie(self, pid):
        n = self.premier(pid, "Naissance", "Baptême")
        d = self.premier(pid, "Décès", "Inhumation")
        a = year(n["date"]) if n else None
        b = year(d["date"]) if d else None
        if not a and not b:
            return ""
        return f"{a or '?'} – {b or ''}".strip()

    def fratrie(self, pid):
        p = self.P[pid]
        s = set()
        for par in (p["pere_id"], p["mere_id"]):
            if par in self.P:
                s |= set(self.P[par]["enfants"])
        s.discard(pid)
        return sorted(s, key=lambda x: year((self.premier(x, "Naissance", "Baptême") or {}).get("date")) or 9999)

    def branches(self):
        lab = {}
        by = {p["sosa"]: p for p in self.P.values() if p["sosa"]}
        for n in (4, 5, 6, 7):
            if n in by:
                lab[n] = ("PAPA" if n in (4, 5) else "MAMAN") + " – " + (by[n]["nom"] or "").upper()
        for p in self.P.values():
            p["branche"] = None
            n = p["sosa"]
            if not n:
                continue
            if n == 1:
                p["branche"] = "MOI"
            elif n in (2, 3):
                p["branche"] = "PAPA" if n == 2 else "MAMAN"
            else:
                while n > 7:
                    n //= 2
                p["branche"] = lab.get(n, "?")
        from collections import deque
        dq = deque(p["id"] for p in self.P.values() if p["branche"])
        while dq:
            i = dq.popleft()
            p = self.P[i]
            for j in [p["pere_id"], p["mere_id"]] + p["enfants"] + [o for _, o in p["unions"]]:
                if j in self.P and not self.P[j]["branche"]:
                    self.P[j]["branche"] = "MOI (fratrie, enfants…)" if p["branche"].startswith("MOI") else p["branche"]
                    dq.append(j)
        for p in self.P.values():
            p["branche"] = p["branche"] or "Sans lien"


# ===================================================================== fiche "ce qu'on sait / ne sait pas"
TYPES_AVEC_PRECISION = {"Naissance", "Baptême", "Décès", "Inhumation", "Domicile", "Domicile du couple", "Recensement"}


def _det(f, sauf=()):
    """Cases particulières + précision écrite (description) pour les types dont la ligne ne la montre pas déjà."""
    d = details_txt(f, sauf)
    if f.get("type") in TYPES_AVEC_PRECISION and (f.get("detail") or "").strip():
        d = f"{f['detail'].strip()}" + (f" ; {d}" if d else "")
    return f"  – {d}" if d else ""


_ABREV_VOIE = {"r": "rue", "bd": "boulevard", "bld": "boulevard", "av": "avenue", "imp": "impasse", "pge": "passage",
               "pl": "place", "sq": "square", "fg": "faubourg", "st": "saint", "ste": "sainte", "gal": "general",
               "mcel": "marcel"}


def adresse_utile(f):
    """Précision d'adresse à afficher à côté du lieu (la rue et le numéro sont rangés dans le lieu lui-même)."""
    return (f.get("adresse") or "").strip()


def _lieu(f):
    s = ""
    if f.get("lieu"):
        s += f" à {f['lieu']}"
    a = adresse_utile(f)
    if a:
        s += f" ({a})"
    return s


def _acte(f):
    """« 📜 acte transcrit » quand la transcription de l'acte est rattachée à cet événement."""
    return "   📜 acte transcrit" if f and f.get("actes") else ""


def fiche(m, pid, extra_sections=()):
    """Retourne une liste de (style, texte). styles : titre, sous, ok, manque, indice, info, normal"""
    p = m.P[pid]
    L = []
    L.append(("titre", m.nom(pid)))
    sub = [f"Sosa {p['sosa']}" if p["sosa"] else "pas ancêtre direct", p["branche"]]
    if p.get("prenom_usuel"):
        sub.append(f"prénom usuel : {p['prenom_usuel']}")
    if p["surnom"]:
        sub.append(f"dit « {p['surnom']} »")
    L.append(("sous", "  •  ".join(sub)))
    inconnu = []
    by = year((m.premier(pid, "Naissance", "Baptême") or {}).get("date"))
    enfants_y = sorted(y for y in (year((m.premier(c, "Naissance", "Baptême") or {}).get("date")) for c in p["enfants"]) if y)
    autres = [f for f in p["faits"] if f["type"] not in ("Naissance", "Baptême", "Mariage", "Décès", "Inhumation")]
    dernier = max((year(f["date"]) for f in p["faits"] if year(f["date"])), default=None)

    # ---- naissance
    L.append(("", ""))
    n = m.premier(pid, "Naissance")
    bap = m.premier(pid, "Baptême")
    if n and (n["date"] or n["lieu"]):
        L.append(("ok", f"NAISSANCE : {fdate(n['date']) or 'date inconnue'}{_lieu(n)}{_det(n)}" + _acte(n)))
        for v in m.autres_versions(pid, n, "Naissance"):
            L.append(("indice", f"      autre version : {fdate(v['date']) or '?'}{_lieu(v)}" + (f"   [{v['source']}]" if v.get("source") else "")))
        if not n["date"]:
            inconnu.append("date de naissance")
        elif not date_complete(n["date"]):
            inconnu.append(f"date exacte de naissance (on a seulement « {fdate(n['date'])} »)")
        if not n["lieu"]:
            inconnu.append("lieu de naissance")
    elif bap:
        L.append(("ok", f"NAISSANCE : inconnue – baptême le {fdate(bap['date']) or '?'}{_lieu(bap)}" + _acte(bap)))
        inconnu.append("date de naissance (on a seulement le baptême)")
    else:
        ind = []
        d = m.premier(pid, "Décès")
        if d and d.get("age") and year(d["date"]):
            a = re.search(r"\d+", d["age"])
            if a:
                ind.append(f"âge au décès {d['age']} → née vers {year(d['date']) - int(a.group())}".replace("née", "né" if p["sexe"] != "F" else "née"))
        if enfants_y:
            ind.append(f"premier enfant né en {enfants_y[0]} → naissance probablement avant {enfants_y[0] - 15}")
        L.append(("manque", "NAISSANCE : inconnue" + (f"  (indice : {' ; '.join(ind)})" if ind else "")))
        inconnu.append("date et lieu de naissance")

    # ---- mariage(s)
    if not p["unions"]:
        L.append(("normal", "MARIAGE : aucun conjoint connu dans l'arbre"))
    for uid, o in p["unions"]:
        mf = [f for f in m.F if f["union_id"] == uid and f["type"] == "Mariage"]
        who = m.nom(o) if o else "conjoint inconnu"
        enf_u = sorted(y for c in p["enfants"] if (o and o in (m.P[c]["pere_id"], m.P[c]["mere_id"]))
                       for y in [year((m.premier(c, "Naissance", "Baptême") or {}).get("date"))] if y)
        div = [f for f in m.F if f["union_id"] == uid and f["type"] == "Divorce"]
        rg = m.rang(pid, uid)
        noce = f" ({'1re' if rg == 1 else f'{rg}e'} noce)" if rg else ""
        if mf and (mf[0]["date"] or mf[0]["lieu"]):
            f = mf[0]
            L.append(("ok", f"MARIAGE{noce} avec {who} : {fdate(f['date']) or 'date inconnue'}{_lieu(f)}"
                      + (f"  – {f['detail']}" if f.get("detail") else "") + _det(f) + _acte(f)))
            if not f["date"]:
                inconnu.append(f"date du mariage avec {who}")
            elif not date_complete(f["date"]):
                inconnu.append(f"date exacte du mariage avec {who} (on a « {fdate(f['date'])} »)")
            if not f["lieu"]:
                inconnu.append(f"lieu du mariage avec {who}")
        else:
            ind = [f"union avec {who} connue"]
            if enf_u:
                ind.append(f"premier enfant né en {enf_u[0]} → mariage probablement avant")
            L.append(("manque", f"MARIAGE{noce} avec {who} : inconnu  (indice : {' ; '.join(ind)})"))
            inconnu.append(f"date et lieu du mariage avec {who}")
        for f in div:
            L.append(("info", f"   divorce : {fdate(f['date']) or 'date inconnue'}{_lieu(f)}"))

    # ---- décès
    d = m.premier(pid, "Décès")
    inh = m.premier(pid, "Inhumation")
    if d and (d["date"] or d["lieu"]):
        L.append(("ok", f"DÉCÈS : {fdate(d['date']) or 'date inconnue'}{_lieu(d)}" + (f"  (âge : {d['age']})" if d.get("age") else "") + _det(d) + _acte(d)))
        for v in m.autres_versions(pid, d, "Décès"):
            L.append(("indice", f"      autre version : {fdate(v['date']) or '?'}{_lieu(v)}" + (f"   [{v['source']}]" if v.get("source") else "")))
        if not d["date"]:
            inconnu.append("date du décès")
        elif not date_complete(d["date"]):
            inconnu.append(f"date exacte du décès (on a « {fdate(d['date'])} »)")
        if not d["lieu"]:
            inconnu.append("lieu du décès")
    elif inh and (inh["date"] or inh["lieu"]):
        L.append(("ok", f"DÉCÈS : inconnu – inhumation {fdate(inh['date']) or ''}{_lieu(inh)}"))
        inconnu.append("date exacte du décès (on a seulement l'inhumation)")
    else:
        if by and by >= datetime.date.today().year - 100:
            L.append(("normal", "DÉCÈS : rien de noté (peut-être vivant)"))
        else:
            ind = []
            dep = m.premier(pid, "Déportation")
            if dep:
                ind.append(f"déporté{'e' if p['sexe'] == 'F' else ''} le {fdate(dep['date'])}{_lieu(dep)}")
            if dernier:
                ind.append(f"dernier fait connu en {dernier} → décès après {dernier}")
            L.append(("manque", "DÉCÈS : inconnu" + (f"  (indice : {' ; '.join(ind)})" if ind else "")))
            inconnu.append("date et lieu du décès")

    # ---- parents
    if not p["pere_id"]:
        inconnu.append("le père")
    if not p["mere_id"]:
        inconnu.append("la mère")

    L.append(("", ""))
    L.append(("sous2", "CE QUE L'ON NE SAIT PAS"))
    if inconnu:
        for x in inconnu:
            L.append(("manque", f"  • {x}"))
    else:
        L.append(("ok", "  rien d'essentiel ne manque 👍"))

    L.append(("", ""))
    L.append(("sous2", "AUTRES ÉVÉNEMENTS"))
    lignes = []
    sources = []   # chaque source n'est écrite qu'une fois, en bas ; les lignes portent son numéro [1], [2]…
    transcrits = set()   # sources dont l'acte est transcrit en base (📜)
    for f in autres:
        t = f["type"]
        y = year(f["date"])
        if t in ("Domicile", "Domicile du couple", "Recensement"):
            # la rue et le numéro sont dans le lieu ; « adresse » ne garde qu'une précision (« chez ses parents »)
            if f["lieu"]:
                adr = f["lieu"] + (f" ({f['adresse']})" if f["adresse"] else "")
            else:
                adr = f["adresse"] or "adresse non notée"
            quand = (f" (connu le {fdate(f['date'])})" if date_complete(f["date"]) else f" (connu en {fdate(f['date'])})") if f["date"] else ""
            s = f"{t} : {adr}{quand}" + _det(f)
        elif t == "Métier":
            s = f"Métier : {f['detail'] or '?'}" + (f" ({fdate(f['date'])}{_lieu(f)})" if f["date"] or f["lieu"] else "") + _det(f)
        else:
            s = f"{t} : " + " ".join(x for x in (fdate(f["date"]), _lieu(f).strip()) if x)
            if f["detail"]:
                s += f" – {f['detail']}"
            s += _det(f)
        if f.get("source"):
            for src in [x.strip() for x in f["source"].split(" ; ") if x.strip()]:
                if src not in sources:
                    sources.append(src)
            if f.get("actes"):
                transcrits.update(x.strip() for x in f["source"].split(" ; ") if x.strip())
            s += "   [" + ", ".join(str(sources.index(x.strip()) + 1) for x in f["source"].split(" ; ") if x.strip()) + "]"
        lignes.append(s)
    if p["note"]:
        lignes.append(f"Note : {p['note']}")
    if lignes:
        for s in lignes:
            L.append(("info", "  " + s))
        if sources:
            L.append(("", ""))
            L.append(("sous2", "SOURCES"))
            for k, src in enumerate(sources, 1):
                L.append(("info", f"  [{k}] {src}" + ("   📜 transcription en base" if src in transcrits else "")))
    else:
        L.append(("normal", "  aucun autre renseignement noté"))

    def part_txt(r, qui=True, role=True):
        x = [m.nom(r["personne_id"]) if qui else None, r["role"] if role else None, r["age"], r["metier"], r["domicile"],
             r["lien"] and f"« {r['lien']} »", "signe" if (r["signe"] or "").lower() in ("oui", "o", "1") else None,
             r["note"]]
        return ", ".join(v for v in x if v)
    temoins = [(f, m.PF[f["id"]]) for f in p["faits"] if f["id"] in getattr(m, "PF", {})]
    if temoins:
        L.append(("", ""))
        L.append(("sous2", "TÉMOINS ET DÉCLARANTS DE SES ACTES"))
        for f, rows in temoins:
            L.append(("normal", f"  {f['type']} ({fdate(f['date']) or '?'}) :"))
            for r in rows:
                L.append(("normal", f"     • {part_txt(r)}"))
    pres = getattr(m, "PA", {}).get(pid, [])
    if pres:
        L.append(("", ""))
        L.append(("sous2", f"PRÉSENT(E) SUR {len(pres)} ACTE(S)"))
        for r in pres:
            det = part_txt(r, qui=False, role=False)
            acte = m.acte_txt(m.FI.get(r['fait_id']))
            acte = "au " + acte[3:] if acte.startswith("le ") else "à " + acte  # « au décès », « à la naissance »
            L.append(("normal", f"  • {r['role'] or 'présent'} {acte}" + (f" — {det}" if det else "")))

    com = m.C.get(pid, [])
    if com:
        L.append(("", ""))
        L.append(("sous2", "MES COMMENTAIRES"))
        for c in com:
            L.append(("normal", f"  • ({(c['modifie_le'] or '')[:10]}) {c['texte'] or ''}"))

    for titre, fn in extra_sections:
        try:
            lines = fn(pid) or []
        except Exception as e:
            lines = [f"(erreur dans l'extension : {e})"]
        if lines:
            L.append(("", ""))
            L.append(("sous2", titre.upper()))
            for s in lines:
                L.append(("info", "  " + s))
    return L


# ===================================================================== dialogues
class Formulaire(tk.Toplevel):
    def __init__(self, master, titre, champs, valeurs=None, extra=None):
        """champs : liste de (cle, libelle, type, options) ; type = entry|text|combo|combo_libre|auto|auto_mot
        (auto / auto_mot : options = fonction qui renvoie la liste des suggestions ; auto_mot complète le dernier mot)
        type « lieu » : options = (base, fonction des suggestions) ; un lieu inconnu est précisé avant d'enregistrer"""
        super().__init__(master)
        self.title(titre)
        self.transient(master)
        self.resizable(True, False)
        self.result = None
        self.vars = {}
        self.lieux = {}      # cases « lieu » : clé -> (base, texte de départ)
        valeurs = valeurs or {}
        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        for i, (k, lab, typ, opts) in enumerate(champs):
            ttk.Label(f, text=lab).grid(row=i, column=0, sticky="nw", pady=3, padx=(0, 8))
            if typ == "text":
                w = tk.Text(f, height=4, width=50, wrap="word")
                w.insert("1.0", valeurs.get(k) or "")
                self.vars[k] = w
            elif typ in ("combo", "combo_libre"):
                v = tk.StringVar(value=valeurs.get(k) or (opts[0] if opts and typ == "combo" else ""))
                w = ttk.Combobox(f, textvariable=v, values=opts, width=48,
                                 state="readonly" if typ == "combo" else "normal")
                if typ == "combo_libre" and opts:  # suggestions pendant la frappe
                    Suggestions(w, lambda opts=list(opts): opts)
                self.vars[k] = v
            elif typ in ("auto", "auto_mot"):  # case libre + suggestions (opts = fonction qui donne la liste)
                v = tk.StringVar(value=valeurs.get(k) or "")
                w = ttk.Entry(f, textvariable=v, width=50)
                Suggestions(w, opts, "mot" if typ == "auto_mot" else "tout")
                self.vars[k] = v
            else:
                v = tk.StringVar(value=valeurs.get(k) or "")
                w = ttk.Entry(f, textvariable=v, width=50)
                self.vars[k] = v
                if typ == "lieu":
                    base, source = opts
                    Suggestions(w, source)
                    self.lieux[k] = (base, v.get().strip())
                    saisie_lieux.bouton_lieu(f, w, base).grid(row=i, column=2, padx=(6, 0))
            w.grid(row=i, column=1, sticky="ew", pady=3)
            if i == 0:
                w.focus_set()
        f.columnconfigure(1, weight=1)
        if extra:
            ttk.Label(f, text=extra, foreground="#000000", wraplength=420, justify="left").grid(row=len(champs), column=0, columnspan=2, sticky="w", pady=(6, 0))
        b = ttk.Frame(self, padding=(10, 0, 10, 10))
        b.pack(fill="x")
        ttk.Button(b, text="Enregistrer", command=self.ok).pack(side="right")
        ttk.Button(b, text="Annuler", command=self.destroy).pack(side="right", padx=6)
        self.bind("<Return>", lambda e: self.ok() if not isinstance(e.widget, tk.Text) else None)
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()
        self.wait_window()

    def ok(self):
        for k, (base, avant) in self.lieux.items():
            t = self.vars[k].get().strip()
            if t != avant:
                t = saisie_lieux.verifier_lieu(self, base, t)
                if t is None:
                    return
                self.vars[k].set(t)
        self.result = {k: (v.get("1.0", "end").strip() if isinstance(v, tk.Text) else v.get().strip()) for k, v in self.vars.items()}
        self.destroy()


class ChoixPersonne(tk.Toplevel):
    def __init__(self, master, modele, titre="Choisir une personne", nouveau=True):
        super().__init__(master)
        self.title(titre)
        self.transient(master)
        self.m = modele
        self.result = None
        f = ttk.Frame(self, padding=8)
        f.pack(fill="both", expand=True)
        self.v = tk.StringVar()
        e = ttk.Entry(f, textvariable=self.v, width=50)
        e.pack(fill="x")
        e.focus_set()
        self.lb = ttk.Treeview(f, columns=("n", "v"), show="headings", height=14)
        self.lb.heading("n", text="Personne"); self.lb.heading("v", text="Vie")
        self.lb.column("n", width=330); self.lb.column("v", width=110)
        self.lb.pack(fill="both", expand=True, pady=6)
        self.lb.bind("<Double-1>", lambda e: self.ok())
        self.v.trace_add("write", lambda *a: self.fill())
        b = ttk.Frame(f); b.pack(fill="x")
        ttk.Button(b, text="Choisir", command=self.ok).pack(side="right")
        if nouveau:
            ttk.Button(b, text="➕ Créer une nouvelle personne", command=self.nouv).pack(side="left")
        self.fill()
        self.grab_set()
        self.wait_window()

    def fill(self):
        self.lb.delete(*self.lb.get_children())
        q = norm(self.v.get())
        l = []
        for p in self.m.P.values():
            words = norm(p["nom"]) + norm(p["prenoms"])
            if all(any(w.startswith(t) for w in words) for t in q):
                l.append(p)
        for p in sorted(l, key=lambda p: (p["nom"] or "", p["prenoms"] or ""))[:300]:
            self.lb.insert("", "end", iid=p["id"], values=(self.m.nom(p["id"]), self.m.vie(p["id"])))

    def ok(self):
        s = self.lb.selection()
        if s:
            self.result = s[0]
            self.destroy()

    def nouv(self):
        self.result = "__nouveau__"
        self.destroy()


class Suggestions:
    """Autocomplétion : une petite liste s'ouvre sous la case pendant qu'on tape.
    mode « tout » (la case entière), « mot » (le dernier mot : prénoms), « liste » (après le dernier « ; »).
    Flèches haut / bas pour choisir, Entrée ou clic pour prendre, Échap pour fermer."""

    def __init__(self, widget, source, mode="tout", largeur=260):
        self.w, self.source, self.mode, self.largeur = widget, source, mode, largeur
        self.pop = self.lb = None
        widget.bind("<KeyRelease>", self._tape, add="+")
        widget.bind("<Down>", lambda e: self._bouge(1), add="+")
        widget.bind("<Up>", lambda e: self._bouge(-1), add="+")
        widget.bind("<Return>", self._entree, add="+")
        widget.bind("<Tab>", lambda e: self.fermer(), add="+")
        widget.bind("<Escape>", self._echap, add="+")
        widget.bind("<FocusOut>", lambda e: widget.after(200, self._si_perdu), add="+")
        widget.bind("<Destroy>", lambda e: self.fermer(), add="+")

    def _morceau(self):
        t = self.w.get()
        if self.mode == "mot":
            return t.split(" ")[-1]
        if self.mode == "liste":
            return t.split(";")[-1].strip()
        return t.strip()

    def _tape(self, e):
        if e.keysym in ("Down", "Up", "Return", "Escape", "Tab", "Left", "Right", "Shift_L", "Shift_R", "Control_L", "Control_R"):
            return
        q = sans_accent(self._morceau()).lower()
        if not q:
            return self.fermer()
        opts = self.source() or []
        debut = [o for o in opts if sans_accent(o).lower().startswith(q)]
        dedans = [o for o in opts if q in sans_accent(o).lower() and o not in debut]
        res = (debut + dedans)[:40]
        if not res or (len(res) == 1 and res[0] == self._morceau()):
            return self.fermer()
        self._montrer(res)

    def _montrer(self, res):
        if not self.pop:
            self.pop = tk.Toplevel(self.w)
            self.pop.wm_overrideredirect(True)
            self.pop.attributes("-topmost", True)
            self.lb = tk.Listbox(self.pop, height=8, font=("Segoe UI", 10), foreground="#000000", background="#ffffff",
                                 selectbackground="#1a4fa0", selectforeground="#ffffff", activestyle="none", exportselection=False)
            self.lb.pack(fill="both", expand=True)
            self.lb.bind("<ButtonRelease-1>", lambda e: self._prendre())
        self.lb.delete(0, "end")
        for r in res:
            self.lb.insert("end", r)
        self.lb.configure(height=min(8, len(res)))
        x, y = self.w.winfo_rootx(), self.w.winfo_rooty() + self.w.winfo_height()
        self.pop.geometry(f"{max(self.w.winfo_width(), self.largeur)}x{min(8, len(res)) * 20 + 6}+{x}+{y}")

    def _bouge(self, d):
        if not self.pop:
            return None
        s = self.lb.curselection()
        i = max(0, min(self.lb.size() - 1, (s[0] + d) if s else 0))
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(i)
        self.lb.see(i)
        return "break"

    def _entree(self, e):
        if self.pop and self.lb.curselection():
            self._prendre()
            return "break"
        self.fermer()
        return None

    def _echap(self, e):
        if self.pop:
            self.fermer()
            return "break"
        return None

    def _prendre(self):
        s = self.lb.curselection() if self.lb else ()
        if not s:
            return
        v = self.lb.get(s[0])
        t = self.w.get()
        if self.mode == "mot":
            t = " ".join(t.split(" ")[:-1] + [v]) + " "
        elif self.mode == "liste":
            t = "; ".join([x.strip() for x in t.split(";")[:-1] if x.strip()] + [v]) + "; "
        else:
            t = v
        self.w.delete(0, "end")
        self.w.insert(0, t)
        self.w.icursor("end")
        self.fermer()
        self.w.focus_set()
        self.w.event_generate("<<Suggestion>>")

    def _si_perdu(self):
        try:
            if self.w.focus_get() is not self.lb:
                self.fermer()
        except (tk.TclError, KeyError):
            self.fermer()

    def fermer(self):
        if self.pop:
            try:
                self.pop.destroy()
            except tk.TclError:
                pass
        self.pop = self.lb = None


saisie_lieux.Suggestions = Suggestions


class FenetreIdentite(tk.Toplevel):
    """Identité + champs de base de base, rangés par rubrique : NAISSANCE / MARIAGE(S) / DÉCÈS.
    pid = None : nouvelle personne. Après fermeture : self.result = id de la personne (ou None si annulé)."""
    NOIR, FOND = "#000000", "#ffffff"

    def __init__(self, app, pid=None, defaults=None):
        super().__init__(app)
        self.app, self.m, self.base, self.pid = app, app.m, app.base, pid
        self.result = None
        p = dict(self.m.P[pid]) if pid else dict(defaults or {})
        self.title(f"Identité – {self.m.nom(pid)}" if pid else "Nouvelle personne")
        self.transient(app)
        self.configure(background=self.FOND)
        self.e = {}  # clé -> widget
        self.orig = {}  # clé -> valeur affichée au départ
        self.blocs = []  # (clé, type, fait existant, union_id)
        self.conjoints = {}  # clé du bloc mariage -> personne choisie
        self.a_supprimer = set()  # blocs mariage à effacer
        cadre = tk.Frame(self, background=self.FOND, padx=16, pady=8)
        cadre.pack(fill="both", expand=True)
        self.cadre = cadre
        self.ligne = 0

        # ---- identité
        self._titre("IDENTITÉ", premier=True)
        r = self._rangee()
        self._case(r, "nom", "Nom", p.get("nom"), 26, self.m.liste_noms)
        self._case(r, "prenoms", "Prénoms", p.get("prenoms"), 34, self.m.liste_prenoms, "mot")
        r = self._rangee()
        self._lab(r, "Sexe")
        self.vsexe = tk.StringVar(value=p.get("sexe") or "")
        ttk.Combobox(r, textvariable=self.vsexe, values=["H", "F", ""], state="readonly", width=4).pack(side="left", padx=(0, 14))
        self._lab(r, "Prénom usuel")
        self.vusuel = tk.StringVar(value=p.get("prenom_usuel") or "")
        self.cusuel = ttk.Combobox(r, textvariable=self.vusuel, width=14, postcommand=self._maj_usuel)
        self.cusuel.pack(side="left", padx=(0, 14))
        self._case(r, "surnom", "Surnom", p.get("surnom"), 14)
        if pid:
            self._case(r, "sosa", "Sosa", str(p.get("sosa") or ""), 6)

        # ---- naissance
        n = self.m.premier(pid, "Naissance") if pid else None
        self._titre("NAISSANCE")
        r = self._rangee()
        self._date_lieu(r, "nais", n)
        self.blocs.append(("nais", "Naissance", n, None))

        # ---- mariage(s)
        for k, (uid, o) in enumerate(self.m.P[pid]["unions"] if pid else []):
            f = next((x for x in self.m.F if x["union_id"] == uid and x["type"] == "Mariage"), None)
            self._bloc_mariage(f"mar{k}", f, uid, o)
        self._bloc_mariage("mar_nouveau", None, None, None)

        # ---- décès
        d = self.m.premier(pid, "Décès") if pid else None
        self._titre("DÉCÈS")
        r = self._rangee()
        self._case(r, "dec_age", "âge", (d or {}).get("age"), 5)
        self._date_lieu(r, "dec", d, heure=True)
        self.blocs.append(("dec", "Décès", d, None))

        # ---- note
        self._titre("NOTE")
        self.note = tk.Text(cadre, height=3, width=80, wrap="word", font=("Segoe UI", 10), foreground=self.NOIR)
        self.note.insert("1.0", p.get("note") or "")
        self.note.grid(row=self.ligne, column=0, sticky="ew", pady=(2, 4))
        self.ligne += 1
        tk.Label(cadre, text="Dates : comme tu veux (28/09/1870, 09/1870, 1870, vers 1870, avant 1901).   "
                             "Lieux : tape quelques lettres et choisis dans la liste.",
                 background=self.FOND, foreground=self.NOIR, font=("Segoe UI", 9)).grid(row=self.ligne, column=0, sticky="w")
        b = tk.Frame(self, background=self.FOND, padx=16, pady=10)
        b.pack(fill="x")
        ttk.Button(b, text="💾 Enregistrer", command=self.ok).pack(side="right")
        ttk.Button(b, text="Annuler", command=self.destroy).pack(side="right", padx=6)
        self.bind("<Escape>", lambda e: self.destroy())
        self.e["nom"].focus_set()
        self.grab_set()
        self.wait_window()

    # ---- mise en page
    def _titre(self, txt, premier=False):
        if not premier:
            ttk.Separator(self.cadre).grid(row=self.ligne, column=0, sticky="ew", pady=(10, 4))
            self.ligne += 1
        tk.Label(self.cadre, text=txt, background=self.FOND, foreground=self.NOIR,
                 font=("Segoe UI", 11, "bold")).grid(row=self.ligne, column=0, sticky="w")
        self.ligne += 1

    def _rangee(self):
        r = tk.Frame(self.cadre, background=self.FOND)
        r.grid(row=self.ligne, column=0, sticky="w", padx=(18, 0), pady=3)
        self.ligne += 1
        return r

    def _lab(self, r, txt):
        tk.Label(r, text=txt + " :", background=self.FOND, foreground=self.NOIR, font=("Segoe UI", 10)).pack(side="left", padx=(0, 4))

    def _case(self, r, cle, lab, val, largeur, source=None, mode="tout"):
        self._lab(r, lab)
        w = ttk.Entry(r, width=largeur, font=("Segoe UI", 10))
        w.insert(0, val or "")
        w.pack(side="left", padx=(0, 14))
        if source:
            Suggestions(w, source, mode)
        self.e[cle] = w
        self.orig[cle] = val or ""
        return w

    def _date_lieu(self, r, cle, fait, heure=False):
        f = fait or {}
        self._case(r, cle + "_date", "le", fdate(f.get("date")) or f.get("date"), 18)
        if heure:
            self._case(r, cle + "_heure", "heure", (f.get("details") or {}).get("heure"), 11)
        w = self._case(r, cle + "_lieu", "à", f.get("lieu"), 36, self.m.liste_lieux)
        saisie_lieux.bouton_lieu(r, w, self.base).pack(side="left", padx=(0, 10))

    def _bloc_mariage(self, cle, fait, uid, conjoint):
        self._titre("MARIAGE" if uid else "MARIAGE (en ajouter un)")
        r = self._rangee()
        self._date_lieu(r, cle, fait, heure=True)
        r = self._rangee()
        self._lab(r, "avec")
        v = tk.StringVar(value=self.m.nom(conjoint) if conjoint else "(aucun conjoint choisi)")
        tk.Label(r, textvariable=v, background=self.FOND, foreground=self.NOIR, font=("Segoe UI", 10, "bold")).pack(side="left", padx=(0, 10))
        ttk.Button(r, text="👤 Changer de conjoint…" if conjoint else "👤 Choisir un conjoint…",
                   command=lambda: self._choisir(cle, v)).pack(side="left", padx=(0, 14))
        rg = self.m.rang(self.pid, uid) if (self.pid and uid) else None
        self._case(r, cle + "_rang", "n° de noce", str(rg) if rg else "", 4)
        if uid:  # erreur d'acte, homonyme… : le mariage (le couple) disparaît, les deux personnes restent
            etat = tk.Label(r, text="", background=self.FOND, foreground=self.NOIR, font=("Segoe UI", 10, "bold"))
            bs = ttk.Button(r, text="🗑 Supprimer le mariage", command=lambda: self._supprimer(cle, uid, conjoint, etat, bs))
            bs.pack(side="left", padx=8)
            etat.pack(side="left")
        self.blocs.append((cle, "Mariage", fait, uid))

    def _supprimer(self, cle, uid, conjoint, etat, bouton):
        if cle in self.a_supprimer:  # second clic : on annule
            self.a_supprimer.discard(cle)
            etat.config(text="")
            bouton.config(text="🗑 Supprimer le mariage")
            return
        qui = self.m.nom(conjoint) if conjoint else "conjoint inconnu"
        nf = sum(1 for f in self.m.F if f["union_id"] == uid)
        if messagebox.askyesno("Supprimer le mariage",
                               f"Supprimer le mariage avec {qui} ?\n\n"
                               f"Le couple et ses {nf} renseignement(s) (mariage, divorce…) seront effacés à l'enregistrement.\n"
                               f"{qui} reste dans la base ; les enfants gardent leurs parents.\n"
                               "Tu peux encore annuler (re-cliquer sur le bouton, ou « Annuler » la fenêtre).", parent=self):
            self.a_supprimer.add(cle)
            etat.config(text="→ sera supprimé à l'enregistrement")
            bouton.config(text="↩ Garder le mariage")

    def _choisir(self, cle, v):
        sx = self.vsexe.get()
        ch = ChoixPersonne(self, self.m, "Choisir le conjoint").result
        if ch == "__nouveau__":
            ch = self.app.nouvelle_personne({"sexe": "F" if sx == "H" else "H" if sx == "F" else ""})
        if ch:
            self.conjoints[cle] = ch
            self.m = self.app.m  # le modèle a pu être rechargé (personne créée)
            v.set(self.m.nom(ch))

    def _maj_usuel(self):
        self.cusuel["values"] = [""] + self.e["prenoms"].get().split()

    def _val(self, cle):
        return self.e[cle].get().strip() if cle in self.e else ""

    # ---- enregistrement
    def ok(self):
        nom, prenoms = self._val("nom"), self._val("prenoms")
        if not (nom or prenoms):
            return messagebox.showinfo("Identité", "Il faut au moins un nom ou un prénom.", parent=self)
        for cle in [c for c in self.e if c.endswith("_lieu")]:   # lieu nouveau : on demande où il est, avant d'enregistrer
            t = self._val(cle)
            if t != self.orig.get(cle, "") and cle[:-5] not in self.a_supprimer:
                t = saisie_lieux.verifier_lieu(self, self.base, t)
                if t is None:
                    return
                self.e[cle].delete(0, "end")
                self.e[cle].insert(0, t)
        row = dict(nom=nom, prenoms=prenoms, sexe=self.vsexe.get(), surnom=self._val("surnom"),
                   note=self.note.get("1.0", "end").strip())
        if self.pid:
            s = self._val("sosa")
            row["sosa"] = int(s) if s.isdigit() else None
            self.base.update("personnes", self.pid, **row)
            pid = self.pid
        else:
            pid = self.base.upsert("personnes", dict(row, origine="manuel"))
        usuel = self.vusuel.get().strip()
        if usuel and usuel.lower() not in [x.lower() for x in prenoms.split()]:
            messagebox.showwarning("Prénom usuel", f"« {usuel} » n'est pas dans les prénoms : prénom usuel non enregistré.", parent=self)
            usuel = ""
        self.base.set_prenom_usuel(pid, usuel)
        for cle, typ, fait, uid in self.blocs:
            if cle in self.a_supprimer and uid:
                for f in [f for f in self.m.F if f["union_id"] == uid]:
                    for r in self.m.PF.get(f["id"], []):
                        self.base.delete("participations", r["id"])
                    self.base.delete("faits", f["id"])
                self.base.delete("unions", uid)
                continue
            d, l, h = self._val(cle + "_date"), self._val(cle + "_lieu"), self._val(cle + "_heure")
            age = self._val("dec_age") if cle == "dec" else None
            if cle in self.conjoints and not uid:  # nouveau mariage, ou conjoint enfin connu
                uid = self.base.upsert("unions", dict(conjoint1_id=pid, conjoint2_id=self.conjoints[cle], origine="manuel"))
            elif cle in self.conjoints and uid:
                u = self.m.U.get(uid, {})
                self.base.update("unions", uid, **({"conjoint2_id": self.conjoints[cle]} if u.get("conjoint1_id") == pid
                                                   else {"conjoint1_id": self.conjoints[cle]}))
            rg = self._val(cle + "_rang")
            if typ == "Mariage" and rg != self.orig.get(cle + "_rang", ""):
                if rg and not (rg.isdigit() and int(rg) > 0):
                    messagebox.showwarning("N° de noce", f"« {rg} » n'est pas un numéro (1, 2, 3…) : non enregistré.", parent=self)
                elif uid:
                    u = self.base.lire("unions", uid)
                    c1 = (u[0]["conjoint1_id"] if u else None) == pid
                    self.base.update("unions", uid, **{("rang1" if c1 else "rang2"): rg})
            change = {}
            if d != self.orig.get(cle + "_date", ""):
                change["date"] = d
            if l != self.orig.get(cle + "_lieu", ""):
                change["lieu"] = l
            if age is not None and age != self.orig.get("dec_age", ""):
                change["age"] = age
            heure_change = cle + "_heure" in self.e and h != self.orig.get(cle + "_heure", "")
            if not change and not heure_change:
                continue
            if typ == "Mariage" and not uid:
                messagebox.showwarning("Mariage", "Mariage non enregistré : choisis d'abord le conjoint.", parent=self)
                continue
            if fait:
                if fait.get("origine") == "heredis":
                    change["origine"] = "heredis modifié"
                fid = self.base.upsert("faits", dict(id=fait["id"], **change)) if change else fait["id"]
            else:
                fid = self.base.upsert("faits", dict(type=typ, personne_id=None if uid else pid, union_id=uid, date=d, lieu=l,
                                                     age=age or "", origine="manuel"))
            if heure_change:
                i = hid("FD", fid, "heure")
                if h:
                    self.base.upsert("faits_details", dict(id=i, fait_id=fid, champ="heure", valeur=h, origine="manuel"))
                else:
                    self.base.delete("faits_details", i)
        self.result = pid
        self.destroy()


# ===================================================================== application
class App(tk.Tk):
    def __init__(self):
        try:   # Windows : l'appli a sa propre case dans la barre des tâches (sinon elle prend l'icône de Python)
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("genealogie.appli")
        except Exception:
            pass
        super().__init__()
        try:   # l'arbre 🌳 comme icône (fenêtre et barre des tâches)
            self.iconbitmap(default=os.path.join(APPLI, "icone.ico"))
        except Exception:
            pass
        self.title(f"Généalogie v{VERSION}" + ("" if base_principale() else f"   –   BASE : {os.path.basename(DB_PATH)}  (pas ta base principale)"))
        self.geometry("1400x860")
        os.makedirs(A_IMPORTER, exist_ok=True)
        os.makedirs(AUTO, exist_ok=True)
        os.makedirs(EXT_DIR, exist_ok=True)
        self._passer_en_sqlite()  # une seule fois : l'ancienne base DuckDB devient la base SQLite
        premier_lancement = not os.path.exists(DB_PATH)
        self.sauvegarde_auto()  # avant ouverture : simple copie du fichier
        try:
            self._verrou = prendre_verrou(DB_PATH)
            self._retirer_codes()
            self.base = Base()
            self.base.alerte = lambda t, m: messagebox.showwarning(t, m, parent=self)
        except DejaOuverte as e:
            if True:
                self.withdraw()
                vue = montrer_fenetre_existante()
                messagebox.showinfo("Généalogie", "L'appli est déjà ouverte" + (" : je te la remets au premier plan." if vue else
                                    ".\nCherche la fenêtre « Généalogie » dans la barre des tâches.") +
                                    "\n\n(Une seule fenêtre à la fois peut utiliser la base.)")
                self.destroy()
                sys.exit(0)
            raise
        self.db = self.base  # alias pour les extensions
        self.Formulaire, self.ChoixPersonne = Formulaire, ChoixPersonne  # dialogues réutilisables par les extensions
        self.fdate, self.year, self.norm, self.date_complete = fdate, year, norm, date_complete  # outils pour les extensions
        self.fiche = lambda pid, extra=True: fiche(self.m, pid, self._fiche_sections if extra else ())
        self.m = Modele(self.base)
        self.cur = None
        self._hooks = {"person_selected": [], "data_changed": [], "fermeture": [], "base_vide": [], "tic": []}
        self._importeurs = []       # (suffixes, fn) : fichiers de A_IMPORTER
        self.moteur = sys.modules[__name__]  # constantes et fonctions du moteur, pour les extensions
        self._person_tabs = []      # (titre, refresh)
        self._fiche_sections = []   # (titre, fn)
        self._ext_loaded = {}
        self._ext_courante = None   # extension en train de se charger
        self._ext_traces = {}       # extension -> [(libellé, action)] : ce qu'elle apporte (menu Extensions)
        self._menu_pret = False
        self._cmd_outils = {}       # extension -> [(libellé, action)] : menu Outils
        self._nav = []              # (groupe, titre, onglet) : barre de gauche
        self.build()
        self.charger_extensions()
        self._menu_extensions()
        self.refresh_list()
        dp = self.setting("derniere_personne")
        if dp and dp in self.m.P:
            self.set_setting("derniere_personne", None)
            self.after(300, lambda: self.goto_person(dp))
        if not base_principale():
            pass  # autre base : pas d'import automatique
        elif premier_lancement or not self.m.P:
            self.after(200, lambda: self.emit("base_vide"))  # ex. extension Heredis : proposer un import
        else:
            self.after(400, self.verifier_a_importer)
        self.protocol("WM_DELETE_WINDOW", self.quitter)
        self.bind_all("<F5>", lambda e: self.recharger())
        self._versions = self._etat_code()
        self.after(3000, self._surveiller)

    # ---------------------------------------------------------------- API extensions
    # dossiers des actes et des transcriptions : si celui des réglages n'existe pas sur cet ordinateur, on cherche
    # aussi là où l'import d'un GEDZIP les range (APPLI\DOCUMENTS\…), puis à côté du dossier APPLI
    DOSSIERS_DE_SECOURS = {"actes_dossier": (("DOCUMENTS", "ACTES"), ("..", "DOCUMENTS", "ACTES"), ("..", "SOURCE", "PRINCIPAL")),
                           "transcriptions_dossier": (("DOCUMENTS", "TRANSCRIPTIONS"), ("..", "DOCUMENTS", "TRANSCRIPTIONS"),
                                                      ("..", "TRANSCRIPTIONS"))}

    def setting(self, k, default=None):
        v = self.base.get_setting(k, default)
        if k in self.DOSSIERS_DE_SECOURS and not (v and os.path.isdir(v)):
            for morceaux in self.DOSSIERS_DE_SECOURS[k]:
                d = os.path.normpath(os.path.join(APPLI, *morceaux))
                if os.path.isdir(d):
                    return d
        return v

    def set_setting(self, k, v):
        self.base.set_setting(k, v)

    def on(self, evt, cb):
        self._hooks.setdefault(evt, []).append(cb)

    def emit(self, evt, *a):
        for cb in self._hooks.get(evt, []):
            try:
                cb(*a)
            except Exception:
                traceback.print_exc()

    def add_person_tab(self, titre, build, position=None):
        """build(frame) -> fonction refresh(person_id).
        position : rang voulu (Fiche = 0, Renseignements = 10, par défaut 100 = à la fin) ; ex. 1 = juste après « Fiche »."""
        fr = ttk.Frame(self.nb, padding=4)
        rang = 100 if position is None else position
        avant = [t for t in self.nb.tabs() if self._rangs.get(t, 100) <= rang]
        if len(avant) >= len(self.nb.tabs()):
            self.nb.add(fr, text=titre)
        else:
            self.nb.insert(len(avant), fr, text=titre)
        self._rangs[str(fr)] = rang
        self._trace(f"Onglet « {titre} » de la fiche", lambda: (self.top.select(0), self.nb.select(fr)))
        refresh = build(fr)
        self._person_tabs.append((titre, refresh))
        if self.cur and refresh:
            refresh(self.cur)

    GROUPES = [("arbre", "MON ARBRE"), ("recherches", "RECHERCHES"), ("references", "RÉFÉRENCES"),
               ("analyse", "ANALYSE"), ("autres", "AUTRES")]

    def add_main_tab(self, titre, build, groupe="autres"):
        """Grande page, choisie dans la barre de gauche.
        groupe : "arbre", "recherches", "references", "analyse" ou "autres" (rubrique de la barre de gauche)."""
        fr = ttk.Frame(self.top, padding=6)
        self.top.add(fr, text=titre)
        self._nav.append((groupe if groupe in dict(self.GROUPES) else "autres", titre, str(fr)))
        self._dessiner_nav()
        self._trace(f"Aller à « {titre} » (barre de gauche)", lambda: self.top.select(fr))
        build(fr)
        return fr

    def add_menu_command(self, label, cb, menu="extensions"):
        """menu = "importer", "exporter" (menus du haut du même nom), ou "outils" / "extensions" (menu Outils,
        rangé sous le nom de l'extension)."""
        if menu in ("importer", "exporter"):
            mm = self.m_importer if menu == "importer" else self.m_exporter
            if mm.index("end") is not None and mm.entrycget(0, "label").startswith("(aucun"):
                mm.delete(0)
            mm.add_command(label=label, command=cb)
            self._trace(f"{menu.capitalize()} > {label}", cb)
        else:
            self._cmd_outils.setdefault(self._ext_courante or "?", []).append((label, cb))
            self._trace(f"Outils > {label}", cb)
            if self._menu_pret:
                self._menu_extensions()

    def _trace(self, label, cb):
        self._ext_traces.setdefault(self._ext_courante or "?", []).append((label, cb))

    def _menu_extensions(self):
        """Menu Extensions : chaque extension active, avec ce qu'elle apporte (cliquable).
        Menu Outils : les commandes des extensions, rangées sous leur nom. Importer / Exporter vides : un mot d'aide."""
        self._menu_pret = True
        mo = self.m_outils
        if mo.index("end") is not None and mo.index("end") >= self._outils_base:
            mo.delete(self._outils_base, "end")
        for n in sorted(self._cmd_outils, key=lambda n: norm((self._ext_loaded.get(n) or {}).get("nom") or n)):
            nom = (self._ext_loaded.get(n) or {}).get("nom") or n
            cmds = self._cmd_outils[n]
            if len(cmds) == 1:
                mo.add_command(label=cmds[0][0], command=cmds[0][1])
                continue
            sous = tk.Menu(mo, tearoff=0)
            for label, cb in cmds:
                court = label.split(" : ", 1)[1] if label.lower().startswith(nom.lower().split()[0].lower()) and " : " in label else label
                sous.add_command(label=court[:1].upper() + court[1:], command=cb)
            mo.add_cascade(label=nom, menu=sous)
        for mm, quoi in ((self.m_importer, "d'import"), (self.m_exporter, "d'export"), (self.m_outils, "avec des outils")):
            if mm.index("end") is None:
                mm.add_command(label=f"(aucune extension {quoi} active : Extensions > Gérer les extensions…)",
                               command=self.gerer_extensions)
        m = self.m_ext
        if m.index("end") is not None and m.index("end") >= 4:
            m.delete(4, "end")
        actives = sorted(self._ext_loaded, key=lambda n: norm(self._ext_loaded[n].get("nom") or n))
        m.add_command(label=f"Extensions actives ({len(actives)}) :" if actives else
                      "Aucune extension active : cocher dans « Gérer les extensions… »", command=self.gerer_extensions)
        # (la liste détaillée de chaque extension est dans « Gérer les extensions… » : le menu reste court)

    def add_menu(self, titre):
        """Nouveau menu dans la barre (avant « Extensions ») ; renvoie le tk.Menu à remplir."""
        mm = tk.Menu(self.menubar, tearoff=0)
        self.menubar.insert_cascade(self.menubar.index("Extensions"), label=titre, menu=mm)
        self._trace(f"Menu « {titre} » en haut de la fenêtre",
                    lambda: messagebox.showinfo("Extensions", f"Ses commandes sont dans le menu « {titre} », en haut de la fenêtre."))
        return mm

    def add_importeur(self, suffixes, fn):
        """Fichiers déposés dans A_IMPORTER (ex. (".csv", ".txt")) : fn(chemin) les importe (proposé au démarrage)."""
        self._importeurs.append((tuple(s.lower() for s in suffixes), fn))

    def add_fiche_section(self, titre, fn):
        self._fiche_sections.append((titre, fn))
        self._trace(f"Partie « {titre} » dans la Fiche", lambda: (self.top.select(0), self.nb.select(0)))

    def _dessiner_nav(self):
        """Barre de gauche : rubriques, puis leurs pages ; la page affichée est en bleu."""
        if not hasattr(self, "nav_liens"):
            return
        for w in self.nav_liens.winfo_children():
            w.destroy()
        try:
            actuel = self.top.select()
        except Exception:
            actuel = None
        for g, titre_g in self.GROUPES:
            pages = [(t, o) for gg, t, o in self._nav if gg == g]
            if not pages:
                continue
            tk.Label(self.nav_liens, text=titre_g, bg=NAV_FOND, fg="#000000", font=("Segoe UI", 8, "bold"),
                     anchor="w", padx=16).pack(fill="x", pady=(12, 2))
            for t, o in pages:
                choisi = o == actuel
                b = tk.Label(self.nav_liens, text=t, anchor="w", padx=14, pady=6, cursor="hand2",
                             font=("Segoe UI", 11, "bold" if choisi else "normal"),
                             bg=NAV_CHOISI if choisi else NAV_FOND, fg="#ffffff" if choisi else "#000000")
                b.pack(fill="x", padx=8, pady=1)
                b.bind("<Button-1>", lambda e, o=o: self.top.select(o))
                if not choisi:
                    b.bind("<Enter>", lambda e, b=b: b.config(bg=NAV_SURVOL))
                    b.bind("<Leave>", lambda e, b=b: b.config(bg=NAV_FOND))

    def nouveautes(self):
        """Ce qui change à chaque version (NOUVEAUTES.md)."""
        try:
            with open(os.path.join(APPLI, "NOUVEAUTES.md"), encoding="utf-8") as fh:
                lignes = fh.read().splitlines()
        except OSError:
            return messagebox.showinfo("Nouveautés", f"Version {VERSION}.\n(Le fichier NOUVEAUTES.md est introuvable.)")
        w = tk.Toplevel(self)
        w.title(f"Nouveautés – version {VERSION}")
        w.transient(self)
        w.geometry("860x560")
        sb = ttk.Scrollbar(w)
        sb.pack(side="right", fill="y")
        t = tk.Text(w, wrap="word", font=("Segoe UI", 11), foreground="#000000", background="#ffffff", padx=14, pady=10,
                    yscrollcommand=sb.set)
        t.pack(fill="both", expand=True)
        sb.config(command=t.yview)
        t.tag_configure("titre", font=("Segoe UI", 13, "bold"), spacing1=10, spacing3=4)
        for l in lignes:
            titre = l.startswith("#")
            l = l.lstrip("# ") if titre else l.replace("**", "").replace("`", "")
            t.insert("end", ("•" + l[1:] if l.startswith("- ") else l) + "\n", "titre" if titre else ())
        t.config(state="disabled")
        w.bind("<Escape>", lambda e: w.destroy())

    def aide_rangement(self):
        messagebox.showinfo("Comment l'appli est rangée",
                            "À GAUCHE : les grandes pages, par rubrique (Mon arbre, Recherches, Références, Analyse).\n"
                            "Tout en bas à gauche : 💾 Faire une sauvegarde et 📦 Sauvegarde avec un nom "
                            "(tout est de toute façon enregistré automatiquement).\n\n"
                            "EN HAUT :\n"
                            "  Fichier : la base (nouvelle personne, sauvegardes, ouvrir une autre base, quitter)\n"
                            "  Importer : faire entrer des données (Heredis, notes, CSV…)\n"
                            "  Exporter : faire sortir des données (Excel, PDF d'un acte, GEDCOM…)\n"
                            "  Outils : visionneuse d'actes, explorateur SQL, réglages des extensions…\n"
                            "  Extensions : choisir ce qui est installé\n\n"
                            "SUR LA FICHE d'une personne : les onglets Fiche, Récit, Commentaires, Mini-arbre…")

    def goto_person(self, pid):
        if pid not in self.m.P:
            return
        if pid not in self.tv.get_children():
            self.direct.set(False); self.br.set("Toutes"); self.q.set(""); self.vue.set("Tout le monde")
            self.refresh_list()
        self.top.select(0)
        self.tv.selection_set(pid)
        self.tv.see(pid)

    def data_changed(self):
        self.m.reload()
        self.refresh_list()
        if self.cur in self.m.P:
            self.show(self.cur)
        self.emit("data_changed")

    # ---------------------------------------------------------------- interface
    def build(self):
        # Barre de menus, rangée par usage : Fichier (la base) · Importer · Exporter · Outils · … · Extensions · Aide
        self.menubar = menu = tk.Menu(self)
        self.m_fichier = mf = tk.Menu(menu, tearoff=0)
        mf.add_command(label="👤  Nouvelle personne…", command=self.nouvelle_personne)
        mf.add_separator()
        mf.add_command(label="Sauvegarder la base maintenant", command=self.sauvegarder)
        mf.add_command(label="📦  Sauvegarde avec un nom…", command=self.sauvegarde_nommee)
        mf.add_separator()
        mf.add_command(label="Ouvrir une autre base (ex. FUSION)…", command=self.ouvrir_base)
        mf.add_command(label="Revenir à ma base principale", command=lambda: self.relancer(None))
        mf.add_separator()
        mf.add_command(label="Recharger l'appli", accelerator="F5", command=self.recharger)
        mf.add_command(label="Quitter", command=self.quitter)
        menu.add_cascade(label="Fichier", menu=mf)
        self.m_importer = tk.Menu(menu, tearoff=0)
        menu.add_cascade(label="Importer", menu=self.m_importer)
        self.m_exporter = tk.Menu(menu, tearoff=0)
        menu.add_cascade(label="Exporter", menu=self.m_exporter)
        self.m_outils = tk.Menu(menu, tearoff=0)
        self._outils_base = 0  # les commandes des extensions viennent ensuite (_menu_extensions)
        menu.add_cascade(label="Outils", menu=self.m_outils)
        self.m_ext = tk.Menu(menu, tearoff=0)
        self.m_ext.add_command(label="Installer une extension…", command=self.installer_extension)
        self.m_ext.add_command(label="Gérer les extensions…", command=self.gerer_extensions)
        self.m_ext.add_command(label="Ouvrir le dossier des extensions", command=lambda: os.startfile(EXT_DIR))
        self.m_ext.add_separator()  # puis : les extensions actives (_menu_extensions)
        menu.add_cascade(label="Extensions", menu=self.m_ext)
        ma = tk.Menu(menu, tearoff=0)
        ma.add_command(label="Où sont mes données ?", command=self.ou_donnees)
        ma.add_command(label="Comment l'appli est rangée", command=self.aide_rangement)
        ma.add_separator()
        ma.add_command(label=f"Nouveautés (version {VERSION})", command=self.nouveautes)
        menu.add_cascade(label="Aide", menu=ma)
        self.config(menu=menu)

        self.status = tk.StringVar()
        ttk.Label(self, textvariable=self.status, anchor="w", relief="sunken").pack(side="bottom", fill="x")
        # bandeau « nouvelle version » / « modifications intégrées » (caché par défaut)
        self.bandeau = tk.Label(self, text="", bg="#ffe066", fg="#000000", font=("Segoe UI", 11, "bold"),
                                anchor="w", padx=10, pady=6, cursor="hand2")
        self.bandeau.bind("<Button-1>", lambda e: self._clic_bandeau())
        self.corps = tk.Frame(self, bg=NAV_FOND)
        self.corps.pack(fill="both", expand=True)
        # ---- barre de gauche : les grandes pages, rangées par rubrique, + enregistrer en bas
        self.nav = tk.Frame(self.corps, bg=NAV_FOND, width=230)
        self.nav.pack(side="left", fill="y")
        self.nav.pack_propagate(False)
        tk.Frame(self.corps, bg="#b9c3d1", width=1).pack(side="left", fill="y")
        tk.Label(self.nav, text="🌳  Généalogie", bg=NAV_FOND, fg="#000000", font=("Segoe UI", 15, "bold"),
                 anchor="w", padx=14, pady=12).pack(fill="x")
        self.nav_liens = tk.Frame(self.nav, bg=NAV_FOND)
        self.nav_liens.pack(fill="x")
        bas = tk.Frame(self.nav, bg=NAV_FOND)
        bas.pack(side="bottom", fill="x", pady=(0, 10))
        tk.Label(bas, text="LA BASE", bg=NAV_FOND, fg="#000000", font=("Segoe UI", 8, "bold"),
                 anchor="w", padx=16).pack(fill="x", pady=(6, 2))
        tk.Label(bas, text="✔ Tout est enregistré\n    automatiquement", bg=NAV_FOND, fg="#000000", font=("Segoe UI", 9),
                 anchor="w", justify="left", padx=16).pack(fill="x", pady=(0, 4))
        tk.Button(bas, text="💾  Faire une sauvegarde", command=self.sauvegarder, font=("Segoe UI", 11, "bold"),
                  bg="#c8f7c5", fg="#000000", activebackground="#a6eba2", activeforeground="#000000", relief="flat",
                  anchor="w", padx=14, pady=6, cursor="hand2", bd=0).pack(fill="x", padx=10, pady=2)
        tk.Button(bas, text="📦  Sauvegarde avec un nom…", command=self.sauvegarde_nommee, font=("Segoe UI", 10),
                  bg="#ffffff", fg="#000000", activebackground="#dde6f3", activeforeground="#000000", relief="flat",
                  anchor="w", padx=14, pady=5, cursor="hand2", bd=0).pack(fill="x", padx=10, pady=2)
        # ---- pages (onglets cachés : on les choisit dans la barre de gauche)
        st = ttk.Style(self)
        st.layout("Pages.TNotebook.Tab", [])
        st.configure("Pages.TNotebook", borderwidth=0, tabmargins=0)
        self.top = ttk.Notebook(self.corps, style="Pages.TNotebook")
        self.top.pack(side="left", fill="both", expand=True)
        self.top.bind("<<NotebookTabChanged>>", lambda e: self._dessiner_nav())

        pane = ttk.PanedWindow(self.top, orient="horizontal")
        self.top.add(pane, text="👤 Personnes")
        self._nav.append(("arbre", "👤 Personnes", str(pane)))
        left = ttk.Frame(pane, padding=6)
        right = ttk.Frame(pane, padding=6)
        pane.add(left, weight=2)
        pane.add(right, weight=3)

        ttk.Button(left, text="➕ Créer une personne", command=self.creer_personne).pack(fill="x", pady=(0, 6))
        f = ttk.Frame(left); f.pack(fill="x")
        # filtres les uns sous les autres, en pleine largeur (rien de coupé)
        ttk.Label(f, text="🔎 Chercher :", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w", pady=2)
        self.q = tk.StringVar()
        ttk.Entry(f, textvariable=self.q, font=("Segoe UI", 11)).grid(row=0, column=1, sticky="ew", padx=4, pady=2)
        self.q.trace_add("write", lambda *a: self.refresh_list())
        ttk.Label(f, text="dans :").grid(row=1, column=0, sticky="w", pady=2)
        self.champ = tk.StringVar(value="Nom + prénoms")
        self.champ_cb = ttk.Combobox(f, textvariable=self.champ, state="readonly")
        self.champ_cb.grid(row=1, column=1, sticky="ew", padx=4, pady=2)
        self.champ_cb.bind("<<ComboboxSelected>>", lambda e: self.refresh_list())
        ttk.Label(f, text="Branche :").grid(row=2, column=0, sticky="w", pady=2)
        self.br = tk.StringVar(value="Toutes")
        self.br_cb = ttk.Combobox(f, textvariable=self.br, state="readonly")
        self.br_cb.grid(row=2, column=1, sticky="ew", padx=4, pady=2)
        self.br_cb.bind("<<ComboboxSelected>>", lambda e: self.refresh_list())
        ttk.Label(f, text="Afficher :").grid(row=3, column=0, sticky="w", pady=2)
        self.vue = tk.StringVar(value="Arbre (sans les témoins seuls)")
        vue_cb = ttk.Combobox(f, textvariable=self.vue, state="readonly",
                              values=["Arbre (sans les témoins seuls)", "Témoins seuls (hors arbre)", "Tout le monde",
                                      "Maires", "Adjoints au maire", "Officiers de l'état civil"])
        vue_cb.grid(row=3, column=1, sticky="ew", padx=4, pady=2)
        vue_cb.bind("<<ComboboxSelected>>", lambda e: self.refresh_list())
        self.direct = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Ancêtres directs seulement", variable=self.direct, command=self.refresh_list).grid(
            row=4, column=1, sticky="w", padx=4, pady=2)
        ttk.Label(f, text="(un renseignement choisi dans « dans » + recherche vide = tous ceux qui l'ont)",
                  foreground="#000000", font=("Segoe UI", 8), wraplength=340).grid(row=5, column=0, columnspan=2, sticky="w")
        f.columnconfigure(1, weight=1)
        self.tv = ttk.Treeview(left, columns=("sosa", "nom", "prenoms", "vie"), show="headings", selectmode="browse")
        self._titres = {"sosa": "Sosa", "nom": "Nom", "prenoms": "Prénoms", "vie": "Vie"}
        for c, t, w in (("sosa", "Sosa", 40), ("nom", "Nom", 95), ("prenoms", "Prénoms", 115), ("vie", "Vie", 78)):
            self.tv.heading(c, text=t, command=lambda c=c: self.trier_liste(c))
            self.tv.column(c, width=w, anchor="center" if c in ("sosa", "vie") else "w")
        vs = ttk.Scrollbar(left, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=vs.set)
        self.tv.pack(side="left", fill="both", expand=True, pady=(8, 0))
        vs.pack(side="left", fill="y", pady=(8, 0))
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._sel())

        # ---- fiche à droite
        self.hb = hb = ttk.Frame(right); hb.pack(fill="x")  # en-tête (les extensions peuvent y ajouter un médaillon)
        self.head = tk.StringVar()
        self.head_lbl = ttk.Label(hb, textvariable=self.head, font=("Segoe UI", 14, "bold"), foreground="#000000")
        self.head_lbl.pack(side="left")
        bb = ttk.Frame(right); bb.pack(fill="x", pady=4)
        self.btn_ajout_fait = ttk.Button(bb, text="➕ Ajouter un renseignement", command=self.ajouter_fait)
        self.btn_ajout_fait.pack(side="left")
        mb = ttk.Menubutton(bb, text="👪 Ajouter un proche")
        mm = tk.Menu(mb, tearoff=0)
        for lab, rel in (("Père", "pere"), ("Mère", "mere"), ("Conjoint", "conjoint"), ("Enfant", "enfant"), ("Frère / sœur", "fratrie")):
            mm.add_command(label=lab, command=lambda r=rel: self.ajouter_proche(r))
        mb["menu"] = mm
        mb.pack(side="left", padx=6)
        ttk.Button(bb, text="✏ Identité", command=self.modifier_identite).pack(side="left")
        ttk.Button(bb, text="🗑 Supprimer la personne", command=self.supprimer_personne).pack(side="right")

        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True)
        # fiche
        t1 = ttk.Frame(self.nb, padding=2)
        self.nb.add(t1, text="Fiche")
        self.txt = tk.Text(t1, wrap="word", font=("Segoe UI", 11), padx=12, pady=8, relief="flat", foreground="#000000",
                           background="#ffffff", spacing1=1, spacing3=1)
        sb = ttk.Scrollbar(t1, command=self.txt.yview)
        self.txt.configure(yscrollcommand=sb.set)
        self.txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        noir = "#000000"  # tout le texte en noir (lisibilité) ; seuls la graisse et l'italique distinguent
        for tag, kw in {"titre": dict(font=("Segoe UI", 16, "bold"), foreground=noir), "sous": dict(foreground=noir),
                        "sous2": dict(font=("Segoe UI", 11, "bold"), foreground=noir, spacing1=4),
                        "ok": dict(foreground=noir), "manque": dict(foreground=noir, font=("Segoe UI", 11, "bold")),
                        "info": dict(foreground=noir), "normal": dict(foreground=noir),
                        "indice": dict(foreground=noir, font=("Segoe UI", 11, "italic"))}.items():
            self.txt.tag_configure(tag, **kw)
        self.txt.tag_configure("crayon", foreground="#1a4fa0", underline=True, font=("Segoe UI", 10))
        self.txt.tag_bind("modifiable", "<Button-1>", lambda e: self.modifier_identite())
        self.txt.tag_bind("modifiable", "<Enter>", lambda e: self.txt.config(cursor="hand2"))
        self.txt.tag_bind("modifiable", "<Leave>", lambda e: self.txt.config(cursor=""))
        # faits
        t3 = ttk.Frame(self.nb, padding=4)
        self.nb.add(t3, text="Événements (liste)")
        self._rangs = {str(t1): 0, str(t3): 10}  # ordre des onglets ; les extensions se placent avec « position »
        fte = ttk.Frame(t3)
        fte.pack(fill="both", expand=True)
        self.ft = ttk.Treeview(fte, columns=("type", "date", "lieu", "adr", "det", "src"), show="headings")
        for c, t, w in (("type", "Type", 110), ("date", "Date", 95), ("lieu", "Lieu", 230), ("adr", "Précision", 110),
                        ("det", "Détail / cases", 230), ("src", "Source", 200)):
            self.ft.heading(c, text=t); self.ft.column(c, width=w, stretch=False)
        fsx = ttk.Scrollbar(fte, orient="horizontal", command=self.ft.xview)
        self.ft.configure(xscrollcommand=fsx.set)
        fsx.pack(side="bottom", fill="x")
        self.ft.pack(fill="both", expand=True)
        self.ft.bind("<Double-1>", lambda e: self.modifier_fait())
        fb = ttk.Frame(t3); fb.pack(fill="x", pady=4)
        ttk.Button(fb, text="➕ Ajouter un événement", command=self.ajouter_fait).pack(side="left")
        ttk.Button(fb, text="✏ Modifier", command=self.modifier_fait).pack(side="left", padx=4)
        ttk.Button(fb, text="🗑 Supprimer", command=self.supprimer_fait).pack(side="left")
        ttk.Label(fb, text="Double-clic pour modifier.", foreground="#000000").pack(side="left", padx=10)

    # ---------------------------------------------------------------- liste
    def refresh_list(self):
        brs = sorted(set(p["branche"] for p in self.m.P.values()),
                     key=lambda b: (["MOI", "PAPA", "MAMAN"].index(b) if b in ("MOI", "PAPA", "MAMAN") else 3, b))
        self.br_cb["values"] = ["Toutes"] + brs
        types_presents = sorted(set(f["type"] for f in self.m.F if f["type"]))
        self.champ_cb["values"] = Modele.CHAMPS + ["Renseignement : " + t for t in types_presents]
        self.tv.delete(*self.tv.get_children())
        q = norm(self.q.get())
        rows = []
        for p in self.m.P.values():
            if self.direct.get() and not p["sosa"]:
                continue
            if self.br.get() != "Toutes" and p["branche"] != self.br.get():
                continue
            vue = self.vue.get()
            if vue in FONCTIONS_ACTES:  # maires, adjoints, officiers : d'après leur rôle sur les actes (ou leur métier)
                if FONCTIONS_ACTES[vue] not in self.m.fonctions(p["id"]):
                    continue
            else:
                ts = self.m.temoin_seul(p["id"])
                if (ts and vue.startswith("Arbre")) or (not ts and vue.startswith("Témoins")):
                    continue
            ch = self.champ.get()
            if q or ch.startswith("Renseignement : "):
                words = self.m.champs(p["id"]).get(ch)
                if words is None or (not words and not q):
                    continue
                if not all(any(w.startswith(t) for w in words) for t in q):
                    continue
            rows.append(p)
        rows = self._trier(rows)
        for p in rows:
            self.tv.insert("", "end", iid=p["id"], values=(p["sosa"] or "", (p["nom"] or "").upper(), p["prenoms"], self.m.vie(p["id"])))
        self.status.set(f"{len(rows)} / {len(self.m.P)} personnes   |   {'Base principale' if base_principale() else 'AUTRE BASE : ' + os.path.basename(DB_PATH)}   |   SOURCE et Heredis en lecture seule")
        if self.cur in self.tv.get_children():
            self.tv.selection_set(self.cur)
            self.tv.see(self.cur)

    # ---- tri de la liste (clic sur l'en-tête : une fois croissant, encore une fois décroissant)
    def trier_liste(self, col):
        c, sens = (self.setting("tri_personnes", "sosa:asc") or "sosa:asc").split(":")
        sens = ("desc" if sens == "asc" else "asc") if c == col else "asc"
        self.set_setting("tri_personnes", f"{col}:{sens}")
        self.refresh_list()

    def _trier(self, rows):
        try:
            col, sens = (self.setting("tri_personnes", "sosa:asc") or "sosa:asc").split(":")
        except ValueError:
            col, sens = "sosa", "asc"
        if col not in self._titres:
            col, sens = "sosa", "asc"
        for c, t in self._titres.items():
            self.tv.heading(c, text=t + ("  ▲" if c == col and sens == "asc" else "  ▼" if c == col else ""))
        txt = lambda v: " ".join(norm(v or ""))
        def annees(p):
            n = self.m.premier(p["id"], "Naissance", "Baptême")
            d = self.m.premier(p["id"], "Décès", "Inhumation")
            return (year(n["date"]) if n else None, year(d["date"]) if d else None)
        if col == "sosa":
            cle = lambda p: (p["sosa"],)
            vide = lambda p: not p["sosa"]
        elif col == "nom":
            cle = lambda p: (txt(p["nom"]), txt(p["prenoms"]))
            vide = lambda p: not txt(p["nom"]) or p["nom"].strip("? ") == ""
        elif col == "prenoms":
            cle = lambda p: (txt(p["prenoms"]), txt(p["nom"]))
            vide = lambda p: not txt(p["prenoms"])
        else:  # vie : par année de naissance, puis de décès
            cle = lambda p: (annees(p)[0] or annees(p)[1] or 0, annees(p)[1] or 0)
            vide = lambda p: annees(p) == (None, None)
        pleins = sorted((p for p in rows if not vide(p)), key=cle, reverse=(sens == "desc"))
        # les cases vides restent toujours à la fin, rangées par nom
        return pleins + sorted((p for p in rows if vide(p)), key=lambda p: (txt(p["nom"]), txt(p["prenoms"])))

    def _sel(self):
        s = self.tv.selection()
        if s and s[0] != self.cur:
            self.show(s[0])

    def show(self, pid):
        self.cur = pid
        self.head.set(self.m.nom(pid))
        self.txt.config(state="normal")
        self.txt.delete("1.0", "end")
        for style, t in fiche(self.m, pid, self._fiche_sections):
            if t.startswith(("NAISSANCE", "MARIAGE", "DÉCÈS")):  # clic = modifier (fenêtre Identité)
                self.txt.insert("end", t, (style, "modifiable"))
                self.txt.insert("end", "   ", (style, "modifiable"))
                self.txt.insert("end", "✏ modifier", (style, "modifiable", "crayon"))
                self.txt.insert("end", "\n", style)
            else:
                self.txt.insert("end", t + "\n", style)
        self.txt.config(state="disabled")
        self.ft.delete(*self.ft.get_children())
        for f in self.m.P[pid]["faits"]:
            det = " ; ".join(x for x in (f["detail"], details_txt(f)) if x)
            self.ft.insert("", "end", iid=f["id"], values=(f["type"], fdate(f["date"]), f["lieu"] or "", f["adresse"] or "",
                                                           det, f["source"] or ""))
        for titre, refresh in self._person_tabs:
            try:
                refresh and refresh(pid)
            except Exception:
                traceback.print_exc()
        self.emit("person_selected", pid)

    # ---------------------------------------------------------------- saisie
    def _types(self):
        return self.m.types

    def _assure_type(self, t):
        if t and t not in self.m.types:
            self.base.upsert("types_faits", dict(id=t, categorie="autre", ordre=100))

    def ajouter_fait(self, fait=None):
        """Ajoute (ou modifie, si fait a un id) un renseignement. Une extension peut fournir son propre formulaire :
        app.formulaire_fait = fonction(pid, fait)."""
        pid = self.cur
        if not pid:
            messagebox.showinfo("Renseignement", "Choisis d'abord une personne dans la liste.")
            return
        if getattr(self, "formulaire_fait", None):
            return self.formulaire_fait(pid, fait)
        p = self.m.P[pid]
        unions = {f"avec {self.m.nom(o)}": u for u, o in p["unions"]}
        vals = dict(fait or {})
        if fait and fait.get("union_id"):
            vals["union"] = next((k for k, v in unions.items() if v == fait["union_id"]), "")
        champs = [("type", "Type de renseignement", "combo_libre", self._types()),
                  ("date", "Date", "entry", None),
                  ("lieu", "Lieu (choisis ou tape une ville)", "lieu", (self.base, self.m.liste_lieux)),
                  ("adresse", "Adresse / précision", "entry", None), ("detail", "Détail", "text", None),
                  ("age", "Âge (sur l'acte)", "entry", None), ("source", "Source (où je l'ai trouvé)", "entry", None)]
        if unions:
            champs.insert(1, ("union", "Concerne le couple (mariage, divorce…)", "combo", [""] + list(unions)))
        r = Formulaire(self, f"Renseignement – {self.m.nom(pid)}", champs, vals,
                       extra="Date : tape comme tu veux, ex. 28/09/1870, 09/1870, 1870, vers 1870, avant 1901.\n"
                             "Lieu : tape quelques lettres et choisis ; pour un lieu nouveau, l'appli demande où il se trouve.\n"
                             "Type : choisis dans la liste ou tape un nouveau type ; il sera proposé ensuite pour tout le monde.").result
        if not r or not r.get("type"):
            return
        self._assure_type(r["type"])
        uid = unions.get(r.pop("union", ""), None)
        row = dict(id=(fait or {}).get("id"), personne_id=None if uid else pid, union_id=uid, **r)
        if fait and fait.get("origine") == "heredis":
            row["origine"] = "heredis modifié"
        row["origine"] = row.get("origine") or (fait or {}).get("origine") or "manuel"
        self.base.upsert("faits", row)
        self.data_changed()

    def rien_choisi(self, quoi="une ligne dans la liste"):
        """Message commun quand on clique sur un bouton sans avoir rien choisi."""
        messagebox.showinfo("Rien de choisi", f"Choisis d'abord {quoi}.", parent=self)

    def modifier_fait(self):
        s = self.ft.selection()
        if not s:
            self.rien_choisi("un événement dans la liste")
            return
        f = next((x for x in self.m.F if x["id"] == s[0]), None)
        if f:
            self.ajouter_fait(f)

    def supprimer_fait(self):
        s = self.ft.selection()
        if not s:
            self.rien_choisi("un événement dans la liste")
            return
        lies = self.m.PF.get(s[0], [])
        msg = "Supprimer cet événement ?" + (f"\n\nLes {len(lies)} personne(s) notée(s) dessus (témoins, parrain…) "
                                                "restent dans la base, mais ne seront plus rattachées à cet acte." if lies else "")
        if messagebox.askyesno("Supprimer", msg):
            for r in lies:
                self.base.delete("participations", r["id"])
            self.base.delete("faits", s[0])
            self.data_changed()

    def modifier_identite(self, pid=None):
        """Fenêtre Identité : nom, prénoms… puis NAISSANCE, MARIAGE(S), DÉCÈS (le, heure, à)."""
        pid = pid or self.cur
        if not pid:
            return
        if FenetreIdentite(self, pid).result:
            self.data_changed()

    def nouvelle_personne(self, defaults=None):
        pid = FenetreIdentite(self, None, defaults).result
        if pid:
            self.data_changed()
        return pid

    def creer_personne(self):
        """Bouton « Créer une personne » : fenêtre Identité vide, puis on affiche la nouvelle fiche."""
        pid = self.nouvelle_personne()
        if pid:
            self.top.select(0)
            self.goto_person(pid)

    def ajouter_proche(self, rel):
        pid = self.cur
        if not pid:
            return
        p = self.m.P[pid]
        ch = ChoixPersonne(self, self.m, f"Ajouter : {rel} de {self.m.nom(pid)}").result
        if not ch:
            return
        if ch == "__nouveau__":
            d = {"pere": {"nom": p["nom"], "sexe": "H"}, "mere": {"sexe": "F"}, "enfant": {"nom": p["nom"] if p["sexe"] == "H" else ""},
                 "fratrie": {"nom": p["nom"]}, "conjoint": {"sexe": "F" if p["sexe"] == "H" else "H" if p["sexe"] == "F" else ""}}[rel]
            ch = self.nouvelle_personne(d)
            if not ch:
                return
        if rel == "pere":
            self.base.update("personnes", pid, pere_id=ch)
        elif rel == "mere":
            self.base.update("personnes", pid, mere_id=ch)
        elif rel == "conjoint":
            self.base.upsert("unions", dict(conjoint1_id=pid, conjoint2_id=ch, origine="manuel"))
        elif rel == "enfant":
            sexe = p["sexe"]
            if sexe not in ("H", "F"):
                sexe = "H" if messagebox.askyesno("Parent", f"{self.m.nom(pid)} est-il le PÈRE ?\n(Non = la mère)") else "F"
            self.base.update("personnes", ch, **({"pere_id": pid} if sexe == "H" else {"mere_id": pid}))
        elif rel == "fratrie":
            self.base.update("personnes", ch, pere_id=p["pere_id"], mere_id=p["mere_id"])
        self.data_changed()

    def supprimer_personne(self):
        pid = self.cur
        if not pid:
            return
        if not messagebox.askyesno("Supprimer", f"Supprimer {self.m.nom(pid)} et tous ses renseignements ?\n"
                                                f"(une sauvegarde automatique existe dans {SAUVEGARDES})"):
            return
        for f in list(self.m.P[pid]["faits"]):
            if f["personne_id"] == pid:
                self.base.delete("faits", f["id"])
        for u, o in self.m.P[pid]["unions"]:
            self.base.delete("unions", u)
        for c in self.m.P[pid]["enfants"]:
            ch = self.m.P[c]
            self.base.update("personnes", c, **({"pere_id": ""} if ch["pere_id"] == pid else {"mere_id": ""}))
        self.base.delete("personnes", pid)
        self.cur = None
        self.data_changed()

    def _hash(self, path):
        return hashlib.md5(open(path, "rb").read()).hexdigest()

    def _marquer_importe(self, path):
        done = json.loads(self.base.get_setting("fichiers_importes", "[]"))
        done.append(self._hash(path))
        self.base.set_setting("fichiers_importes", json.dumps(done))

    def verifier_a_importer(self):
        done = set(json.loads(self.base.get_setting("fichiers_importes", "[]")))
        fn = lambda f: next((fn for suf, fn in self._importeurs if f.lower().endswith(suf)), None)
        att = [f for f in glob.glob(os.path.join(A_IMPORTER, "*")) if fn(f) and self._hash(f) not in done]
        if not att:
            return
        if messagebox.askyesno("Fichiers à importer", "Fichiers en attente dans A_IMPORTER :\n\n" +
                               "\n".join("• " + os.path.basename(f) for f in att) + "\n\nLes importer maintenant ?"):
            for f in att:
                fn(f)(f)

    # ---------------------------------------------------------------- sauvegardes / voyage
    def sauvegarde_auto(self):
        os.makedirs(SAUVEGARDES, exist_ok=True)
        if os.path.exists(DB_PATH) and os.path.getsize(DB_PATH) > 0:
            dst = os.path.join(SAUVEGARDES, "auto_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".sqlite")
            try:
                src = sqlite3.connect(DB_PATH)
                b = sqlite3.connect(dst)
                with b:
                    src.backup(b)
                b.close()
                src.close()
            except Exception:
                if os.path.exists(dst):
                    os.remove(dst)  # copie ratée (base déjà ouverte) : on ne garde pas un fichier incomplet
                return
            autos = sorted(glob.glob(os.path.join(SAUVEGARDES, "auto_*.sqlite")))
            for old in autos[:-10]:
                os.remove(old)

    def enregistrer_enregistrements(self):
        """Écrit pour de bon dans genealogie.sqlite tout ce qui attend encore dans le fichier -wal :
        après ça, une copie du fichier de la base contient tout, même appli ouverte."""
        try:
            self.base.checkpoint()
        except Exception as e:
            messagebox.showerror("Enregistrer", f"Je n'ai pas pu tout enregistrer :\n{e}")
            return
        wal = self.base.path + "-wal" if hasattr(self.base, "path") else ""
        reste = os.path.getsize(wal) if wal and os.path.exists(wal) else 0
        self.status.set("Tout est enregistré dans la base — " + datetime.datetime.now().strftime("%H:%M:%S"))
        messagebox.showinfo("Enregistrer", "C'est enregistré : toutes les modifications sont écrites dans la base."
                            + (f"\n\n(Il reste {reste} octets en attente : réessaie dans un instant.)" if reste else ""))

    def sauvegarde_nommee(self):
        """Sauvegarde complète sous un nom choisi (ex. BACKUP_PRE-RESTRUCTURATION), jamais effacée automatiquement."""
        from tkinter import simpledialog
        nom = simpledialog.askstring("Sauvegarde avec un nom", "Nom de la sauvegarde (sans .sqlite) :", parent=self)
        if not nom or not nom.strip():
            return
        nom = re.sub(r'[\\/:*?"<>|]', "_", nom.strip())
        if not nom.lower().endswith(".sqlite"):
            nom += ".sqlite"
        os.makedirs(SAUVEGARDES, exist_ok=True)
        dst = os.path.join(SAUVEGARDES, nom)
        if os.path.exists(dst) and not messagebox.askyesno("Sauvegarde", f"{nom} existe déjà.\nLe remplacer ?", parent=self):
            return
        try:
            self.base.checkpoint()
            self.base.copy_to(dst)
        except Exception as e:
            messagebox.showerror("Sauvegarde", f"La sauvegarde a échoué :\n{e}")
            return
        messagebox.showinfo("Sauvegarde", f"Sauvegarde faite :\n{dst}")

    def sauvegarder(self):
        os.makedirs(SAUVEGARDES, exist_ok=True)
        dst = os.path.join(SAUVEGARDES, "manuelle_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".sqlite")
        self.base.copy_to(dst)
        messagebox.showinfo("Sauvegarde", f"Base sauvegardée :\n{dst}")

    def sauvegarder_silencieux(self, prefix):
        os.makedirs(SAUVEGARDES, exist_ok=True)
        self.base.copy_to(os.path.join(SAUVEGARDES, f"{prefix}_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".sqlite"))

    def ouvrir_base(self):
        p = filedialog.askopenfilename(title="Ouvrir une base", initialdir=os.path.join(os.path.dirname(APPLI), "FUSION"),
                                       filetypes=[("Base généalogie", "*.sqlite")])
        if p:
            self.relancer(p)

    def _retirer_codes(self):
        """Une seule fois (20/12/2026) : les identifiants texte (H96, HE135…) disparaissent de la base,
        chaque ligne n'a plus que son id entier. Sauvegarde complète faite avant."""
        if not os.path.exists(DB_PATH):
            return
        sauv = os.path.join(SAUVEGARDES, "avant_ids_entiers_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".sqlite")
        try:
            rap = donnees.retirer_codes(DB_PATH, sauv)
        except Exception as e:
            messagebox.showerror("Identifiants entiers", f"La conversion n'a pas pu se faire :\n\n{e}\n\n"
                                                         f"Ta base n'a pas été modifiée. Copie de sécurité : {sauv}")
            self.destroy()
            sys.exit(1)
        if rap:
            messagebox.showinfo("Identifiants entiers",
                                "Les anciens identifiants texte (H96, HE135…) ont été retirés de la base :\n"
                                "chaque personne, union, renseignement, lieu… n'a plus que son id entier.\n\n"
                                f"{rap}\n\nCopie de la base d'avant : {sauv}")

    def _passer_en_sqlite(self):
        """Bascule DuckDB -> SQLite (décembre 2026). Si genealogie.sqlite n'existe pas encore mais que l'ancienne
        genealogie.duckdb est là, on la convertit (l'ancien fichier est gardé tel quel, comme sauvegarde).
        L'appli ne démarre jamais sur une base vide à côté de l'ancienne."""
        ancienne = os.path.splitext(DB_PATH)[0] + ".duckdb"
        if os.path.exists(DB_PATH) or not os.path.exists(ancienne):
            return
        self.withdraw()
        tmp = DB_PATH + ".en_cours"
        rapport = os.path.join(os.path.dirname(DB_PATH), "RAPPORT MIGRATION SQLITE.txt")
        for _ in range(2):
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
                import migration_duckdb
                texte = migration_duckdb.migrer(ancienne, tmp, rapport)
                os.replace(tmp, DB_PATH)
                break
            except Exception as e:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                verrou = "lock" in str(e).lower() or "utilis" in str(e).lower() or "being used" in str(e).lower()
                if verrou and messagebox.askretrycancel(
                        "Passage à la nouvelle base",
                        "L'ancienne base est encore ouverte par une autre fenêtre de l'appli.\n"
                        "Ferme toutes les fenêtres « Généalogie », puis clique sur Réessayer."):
                    continue
                messagebox.showerror("Passage à la nouvelle base",
                                     f"La conversion de la base n'a pas pu se faire :\n\n{e}\n\n"
                                     "Rien n'a été modifié. Ton ancienne base est intacte :\n" + ancienne)
                self.destroy()
                sys.exit(1)
        else:
            self.destroy()
            sys.exit(1)
        messagebox.showinfo("Passage à la nouvelle base",
                            "Ta base est passée en SQLite (identifiants entiers et clés étrangères).\n\n"
                            f"Nouvelle base : {DB_PATH}\n"
                            f"Ancienne base gardée telle quelle : {ancienne}\n"
                            f"Rapport détaillé : {rapport}")
        self.deiconify()

    def relancer(self, base):
        """Rouvre l'appli sur une autre base."""
        exe = sys.executable
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(w):
            exe = w
        args = [exe, os.path.abspath(__file__)] + (["--base", base] if base else [])
        import subprocess
        self.quitter()
        subprocess.Popen(args)

    def ou_donnees(self):
        messagebox.showinfo("Mes données",
                            f"Base : {DB_PATH}\nSauvegardes automatiques (10 dernières) : {SAUVEGARDES}\n"
                            f"Notes à importer : {A_IMPORTER}\nExtensions : {EXT_DIR}\n\n"
                            f"Machine : {self.base.get_setting('machine')}\n"
                            "Le dossier SOURCE et les arbres Heredis ne sont jamais modifiés.")

    # ---------------------------------------------------------------- extensions
    def _ext_off(self):
        return set(json.loads(self.base.get_setting("extensions_desactivees", "[]")))

    def charger_extensions(self):
        off = self._ext_off()
        for f in sorted(glob.glob(os.path.join(EXT_DIR, "*.py"))):
            name = os.path.splitext(os.path.basename(f))[0]
            if name.startswith("_") or name in off:
                continue
            self._charger(f)

    def _charger(self, path):
        name = os.path.splitext(os.path.basename(path))[0]
        if name in self._ext_loaded:
            return True
        try:
            spec = importlib.util.spec_from_file_location(f"ext_{name}", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self._ext_courante = name
            try:
                if hasattr(mod, "setup"):
                    mod.setup(self)
            finally:
                self._ext_courante = None
            self._ext_loaded[name] = getattr(mod, "EXTENSION", {"nom": name})
            if self._menu_pret:
                self._menu_extensions()  # installée en cours de route
            return True
        except Exception:
            messagebox.showerror("Extension", f"L'extension « {name} » n'a pas pu se charger :\n\n{traceback.format_exc()[-1500:]}")
            return False

    def installer_extension(self):
        p = filedialog.askopenfilename(title="Choisir une extension (.py)", filetypes=[("Extension", "*.py")])
        if not p:
            return
        dst = os.path.join(EXT_DIR, os.path.basename(p))
        name = os.path.splitext(os.path.basename(p))[0]
        if os.path.exists(dst) and os.path.abspath(dst) != os.path.abspath(p):
            if not messagebox.askyesno("Extension", f"« {name} » existe déjà. La remplacer ?\n(redémarrage nécessaire)"):
                return
            shutil.copy2(p, dst)
            messagebox.showinfo("Extension", "Remplacée. Redémarre l'appli pour l'utiliser.")
            return
        if os.path.abspath(dst) != os.path.abspath(p):
            shutil.copy2(p, dst)
        off = self._ext_off()
        off.discard(name)
        self.base.set_setting("extensions_desactivees", json.dumps(sorted(off)))
        if self._charger(dst):
            info = self._ext_loaded[name]
            if self.cur:
                self.show(self.cur)
            messagebox.showinfo("Extension", f"Extension installée et active :\n{info.get('nom', name)} {info.get('version', '')}\n\n{info.get('description', '')}")

    @staticmethod
    def _infos_extension(path):
        """Lit le dictionnaire EXTENSION du fichier sans le charger (nom, description…)."""
        import ast
        try:
            arbre = ast.parse(open(path, encoding="utf-8").read())
            for n in arbre.body:
                if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == "EXTENSION" for t in n.targets):
                    return ast.literal_eval(n.value)
        except Exception:
            pass
        return {}

    def gerer_extensions(self):
        """Cases à cocher : on coche / décoche autant qu'on veut, puis « Enregistrer » (un seul message)."""
        win = tk.Toplevel(self)
        win.title("Extensions")
        win.geometry("900x620")
        win.configure(bg="#ffffff")
        win.transient(self)
        tk.Label(win, text="Coche les extensions à utiliser, décoche celles à retirer, puis « Enregistrer ».",
                 bg="#ffffff", fg="#000000", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x", padx=10, pady=(10, 4))
        zone = tk.Frame(win, bg="#ffffff")
        zone.pack(fill="both", expand=True, padx=10)
        cv = tk.Canvas(zone, bg="#ffffff", highlightthickness=1, highlightbackground="#888888")
        sb = ttk.Scrollbar(zone, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        liste = tk.Frame(cv, bg="#ffffff")
        fen = cv.create_window(0, 0, window=liste, anchor="nw")
        liste.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(fen, width=e.width))
        win.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 * (e.delta // 120), "units"))

        cases = {}  # nom de fichier -> BooleanVar
        etat = tk.StringVar()

        def compter(*_):
            off = self._ext_off()
            n = sum(1 for k, v in cases.items() if v.get() == (k in off))
            etat.set(f"{n} changement(s) pas encore enregistré(s)." if n else "Aucun changement en attente.")

        def remplir():
            for w in liste.winfo_children():
                w.destroy()
            cases.clear()
            off = self._ext_off()
            for k, f in enumerate(sorted(glob.glob(os.path.join(EXT_DIR, "*.py")))):
                n = os.path.splitext(os.path.basename(f))[0]
                if n.startswith("_"):
                    continue
                info = self._ext_loaded.get(n) or self._infos_extension(f)
                v = tk.BooleanVar(value=n not in off)
                v.trace_add("write", compter)
                cases[n] = v
                fond = "#ffffff" if k % 2 == 0 else "#f0f4fa"
                ligne = tk.Frame(liste, bg=fond)
                ligne.pack(fill="x")
                tk.Checkbutton(ligne, variable=v, bg=fond, activebackground=fond, fg="#000000", selectcolor="#ffffff",
                               text=info.get("nom") or n, font=("Segoe UI", 10, "bold"), anchor="w", width=26,
                               ).pack(side="left", padx=(4, 6), pady=3)
                ch = "active" if n in self._ext_loaded else ("désactivée" if n in off else "pas chargée")
                tk.Label(ligne, text=ch, bg=fond, fg="#000000", width=11, anchor="w", font=("Segoe UI", 9)).pack(side="left")
                tk.Label(ligne, text=(info.get("description") or "") + f"   ({n}.py)", bg=fond, fg="#000000", anchor="w",
                         justify="left", wraplength=560, font=("Segoe UI", 9)).pack(side="left", fill="x", expand=True, pady=3)
            compter()

        def tout(val):
            for v in cases.values():
                v.set(val)

        def enregistrer():
            off = {n for n, v in cases.items() if not v.get()}
            avant = self._ext_off()
            # on garde aussi les désactivations d'extensions qui ne sont plus dans le dossier
            off |= {n for n in avant if n not in cases}
            if off == avant:
                messagebox.showinfo("Extensions", "Rien n'a changé.", parent=win)
                return
            self.base.set_setting("extensions_desactivees", json.dumps(sorted(off)))
            compter()
            if messagebox.askyesno("Extensions", "Enregistré. Les changements s'appliqueront au prochain démarrage.\n\n"
                                                 "Redémarrer l'appli maintenant ?", parent=win):
                win.destroy()
                self.recharger()

        def fermer():
            off = self._ext_off()
            if any(v.get() == (n in off) for n, v in cases.items()):
                r = messagebox.askyesnocancel("Extensions", "Tu as des changements pas enregistrés.\nLes enregistrer ?", parent=win)
                if r is None:
                    return
                if r:
                    enregistrer()
                    if not win.winfo_exists():
                        return
            win.destroy()

        tk.Label(win, textvariable=etat, bg="#ffffff", fg="#000000", font=("Segoe UI", 10), anchor="w").pack(fill="x", padx=10, pady=(6, 0))
        b = tk.Frame(win, bg="#ffffff")
        b.pack(fill="x", padx=10, pady=10)
        ttk.Button(b, text="☑ Tout cocher", command=lambda: tout(True)).pack(side="left")
        ttk.Button(b, text="☐ Tout décocher", command=lambda: tout(False)).pack(side="left", padx=6)
        ttk.Button(b, text="Installer…", command=lambda: (self.installer_extension(), remplir())).pack(side="left", padx=6)
        ttk.Button(b, text="Fermer", command=fermer).pack(side="right")
        tk.Button(b, text="💾  Enregistrer", command=enregistrer, font=("Segoe UI", 11, "bold"), bg="#c8f7c5", fg="#000000",
                  activebackground="#a6eba2", activeforeground="#000000", padx=14).pack(side="right", padx=8)
        win.protocol("WM_DELETE_WINDOW", fermer)
        remplir()

    # ---------------------------------------------------------------- mises à jour sans relancer
    def _etat_code(self):
        fichiers = [os.path.abspath(__file__)] + glob.glob(os.path.join(APPLI, "*.py")) + glob.glob(os.path.join(EXT_DIR, "*.py")) + glob.glob(os.path.join(EXT_DIR, "*", "*.py"))
        return {f: os.path.getmtime(f) for f in set(fichiers) if os.path.exists(f)}

    def _montrer_bandeau(self, texte, action=None, couleur="#ffe066", duree=None):
        self._bandeau_action = action
        self.bandeau.config(text=texte, bg=couleur)
        if not self.bandeau.winfo_ismapped():
            self.bandeau.pack(side="top", fill="x", before=self.corps)
        if duree:
            self.after(duree, lambda t=texte: self.bandeau.cget("text") == t and self.bandeau.pack_forget())

    def _clic_bandeau(self):
        a = getattr(self, "_bandeau_action", None)
        self.bandeau.pack_forget()
        if a:
            a()

    def _surveiller(self):
        """Toutes les 3 secondes : lots de modifications à intégrer, nouvelle version de l'appli."""
        try:
            self.emit("tic")  # toutes les 3 s (ex. explorateur SQL : la base a-t-elle changé ?)
            self._integrer_auto()
            if self._etat_code() != self._versions and getattr(self, "_bandeau_action", None) != self.recharger:
                self._montrer_bandeau("🔄  L'appli a été améliorée : appuie sur F5 ou clique ici pour la recharger "
                                      "(une seconde ; tes données sont déjà enregistrées).", self.recharger)
        except Exception:
            traceback.print_exc()
        self.after(3000, self._surveiller)

    def _integrer_auto(self):
        """Intègre les fichiers .json de A_IMPORTER/AUTO (déposés par Claude à ta demande).
        Format : {"description": "...", "operations": [
            {"op": "upsert", "table": "faits", "ligne": {...}},
            {"op": "update", "table": "sepultures", "id": "...", "changements": {...}},
            {"op": "delete", "table": "commentaires", "id": "..."}]}"""
        if not os.path.isdir(AUTO):
            os.makedirs(AUTO, exist_ok=True)
        lots = sorted(glob.glob(os.path.join(AUTO, "*.json")))
        if not lots or not base_principale() and not self.setting("auto_autre_base"):
            return
        self.sauvegarder_silencieux("avant_auto")
        faits, descr = 0, []
        for f in lots:
            dest = "integres"
            try:
                with open(f, encoding="utf-8") as fh:
                    lot = json.load(fh)
                for o in lot.get("operations", []):
                    t = o["table"]
                    if t not in TABLES:
                        raise ValueError(f"table inconnue : {t}")
                    if o["op"] == "upsert":
                        if t == "faits" and o["ligne"].get("type"):
                            self._assure_type(o["ligne"]["type"])
                        self.base.upsert(t, dict(o["ligne"]))
                    elif o["op"] == "update":
                        self.base.update(t, o["id"], **o["changements"])
                    elif o["op"] == "delete":
                        self.base.delete(t, o["id"])
                    faits += 1
                descr.append(lot.get("description") or os.path.basename(f))
            except Exception as e:
                dest = "erreurs"
                messagebox.showerror("Modifications automatiques", f"Je n'ai pas pu intégrer :\n{os.path.basename(f)}\n\n{e}")
            os.makedirs(os.path.join(AUTO, dest), exist_ok=True)
            shutil.move(f, os.path.join(AUTO, dest, datetime.datetime.now().strftime("%Y%m%d_%H%M%S_") + os.path.basename(f)))
        if faits:
            self.data_changed()
            self._montrer_bandeau("✅  Modifications intégrées : " + " ; ".join(descr), couleur="#b9f0b9", duree=20000)
            self.status.set(f"{faits} modification(s) intégrée(s) automatiquement (sauvegarde faite avant).")

    def recharger(self):
        """Relance l'appli sur la même base, au même endroit (après une amélioration du code)."""
        if self.cur:
            self.set_setting("derniere_personne", self.cur)
        self.relancer(None if base_principale() else DB_PATH)

    def quitter(self):
        self.emit("fermeture")  # les extensions enregistrent / ferment ce qui doit l'être
        try:
            self.base.checkpoint()
            self.base.con.close()
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    try:
        App().mainloop()
    except SystemExit:
        pass
    except Exception:
        err = traceback.format_exc()
        try:
            with open(os.path.join(APPLI, "erreur_demarrage.txt"), "w", encoding="utf-8") as fh:
                fh.write(f"{now()}\n{err}")
        except Exception:
            pass
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("Généalogie – erreur", "L'appli n'a pas pu démarrer.\n\n" + err[-1500:] +
                             f"\n\n(Détail enregistré dans {os.path.join(APPLI, 'erreur_demarrage.txt')})")
