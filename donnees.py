# -*- coding: utf-8 -*-
"""
Couche d'accès aux données (base SQLite, schéma de REFONTE BASE/schema.sql).

La base est normalisée : identifiants entiers, vraies clés étrangères, une information à un seul endroit.
Chaque ligne est désignée par son id entier (passé à l'appli sous forme de texte, ex. « 96 ») :
il n'y a plus d'identifiant texte (H96, HE135…). Cette couche fait la traduction entre les tables et l'appli :

    lire("faits")                      -> liste de dicts « logiques » (type, date lisible, lieu complet…)
    upsert("faits", {...})             -> écrit dans faits, dates, lieux, faits_sources, faits_details…
    update("personnes", "H96", nom=…)  -> modifie seulement ce qui est donné
    delete("unions", "HU12")           -> supprime (les clés étrangères font le reste : ON DELETE CASCADE)

Toutes les modifications sont notées dans le journal avec l'id de la ligne.
"""
import os, re, json, uuid, sqlite3, socket, datetime, hashlib, unicodedata

ICI = os.path.dirname(os.path.abspath(__file__))
SCHEMA_SQL = os.path.join(ICI, "schema.sql")

MOIS = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
MOIS_INV = {v: k for k, v in MOIS.items()}
MOIS_REP = {"VEND": 1, "BRUM": 2, "FRIM": 3, "NIVO": 4, "PLUV": 5, "VENT": 6, "GERM": 7, "FLOR": 8, "PRAI": 9,
            "MESS": 10, "THER": 11, "FRUC": 12, "COMP": 13}
MOIS_REP_INV = {v: k for k, v in MOIS_REP.items()}
MOIS_FR = {"janvier": 1, "janv": 1, "février": 2, "fevrier": 2, "févr": 2, "fevr": 2, "mars": 3, "avril": 4, "avr": 4,
           "mai": 5, "juin": 6, "juillet": 7, "juil": 7, "août": 8, "aout": 8, "septembre": 9, "sept": 9, "octobre": 10,
           "oct": 10, "novembre": 11, "nov": 11, "décembre": 12, "decembre": 12, "déc": 12, "dec": 12}
DEBUT_AN = {1: (1792, 9, 22), 2: (1793, 9, 22), 3: (1794, 9, 22), 4: (1795, 9, 23), 5: (1796, 9, 22), 6: (1797, 9, 22),
            7: (1798, 9, 22), 8: (1799, 9, 23), 9: (1800, 9, 23), 10: (1801, 9, 23), 11: (1802, 9, 23), 12: (1803, 9, 24),
            13: (1804, 9, 23), 14: (1805, 9, 23)}
ROMAINS = {"I": 1, "V": 5, "X": 10, "L": 50}


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def new_code():
    return uuid.uuid4().hex[:12]


def hid(prefix, *parts):
    return prefix + hashlib.md5("|".join(str(p) for p in parts).lower().encode("utf-8")).hexdigest()[:10]


def sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")


def cle(s):
    return re.sub(r"[\s\-']+", " ", sans_accent(s or "").lower()).strip()


# ===================================================================== dates
def romain(s):
    s = s.upper()
    t = 0
    for i, ch in enumerate(s):
        v = ROMAINS.get(ch, 0)
        t += -v if i + 1 < len(s) and ROMAINS.get(s[i + 1], 0) > v else v
    return t


def vers_romain(n):
    out = ""
    for v, l in ((50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            out += l
            n -= v
    return out


def _iso(y, m, d):
    return f"{y:04d}" + (f"-{m:02d}" if m else "") + (f"-{d:02d}" if m and d else "")


def gregorien(cal, j, m, a):
    """Équivalent grégorien triable (AAAA, AAAA-MM ou AAAA-MM-JJ) d'une date écrite dans le calendrier cal."""
    if a is None:
        return None
    if cal == "républicain":
        if a not in DEBUT_AN or not m:
            return None
        y0, m0, d0 = DEBUT_AN[a]
        d = datetime.date(y0, m0, d0) + datetime.timedelta(days=(m - 1) * 30 + ((j or 1) - 1))
        return d.isoformat() if j else _iso(d.year, d.month, 0)
    if cal == "julien" and j and m:
        a_, m_ = (a - 1, m + 12) if m <= 2 else (a, m)
        jd = int(365.25 * (a_ + 4716)) + int(30.6001 * (m_ + 1)) + j - 1524
        z = jd + 0.5
        al = int((z - 1867216.25) / 36524.25)
        A = z + 1 + al - int(al / 4)
        B = A + 1524
        C = int((B - 122.1) / 365.25)
        D = int(365.25 * C)
        E = int((B - D) / 30.6001)
        day = int(B - D - int(30.6001 * E))
        mon = E - 1 if E < 14 else E - 13
        return _iso(C - 4716 if mon > 2 else C - 4715, mon, day)
    return _iso(a, m or 0, j or 0)


def _une_date(t, cal):
    """« 23 SEP 1883 », « SEP 1883 », « 1883 », « 23/09/1883 », « 09/1883 », « 23 septembre 1883 », républicain."""
    t = t.strip()
    if cal == "républicain":
        m = re.fullmatch(r"(?:(\d{1,2}) )?([A-Z]{4}) an ([IVXL]+)", t)
        if m and MOIS_REP.get(m.group(2)):
            return {"jour": int(m.group(1)) if m.group(1) else None, "mois": MOIS_REP[m.group(2)], "annee": romain(m.group(3))}
        return None
    m = re.fullmatch(r"(?:(?:(\d{1,2}) )?([A-Za-z]{3}) )?(\d{3,4})", t)
    if m:
        mo = MOIS.get((m.group(2) or "").upper()) if m.group(2) else None
        if m.group(2) and not mo:
            return None
        return {"jour": int(m.group(1)) if m.group(1) else None, "mois": mo, "annee": int(m.group(3))}
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{3,4})", t)
    if m:
        return {"jour": int(m.group(1)), "mois": int(m.group(2)), "annee": int(m.group(3))}
    m = re.fullmatch(r"(\d{1,2})/(\d{3,4})", t)
    if m:
        return {"jour": None, "mois": int(m.group(1)), "annee": int(m.group(2))}
    m = re.fullmatch(r"(?i)(?:le\s+)?(\d{1,2})(?:er)?\s+([a-zéèûôA-Z]+)\.?\s+(\d{3,4})", t)
    if m and MOIS_FR.get(m.group(2).lower()):
        return {"jour": int(m.group(1)), "mois": MOIS_FR[m.group(2).lower()], "annee": int(m.group(3))}
    m = re.fullmatch(r"(?i)([a-zéèûôA-Z]+)\.?\s+(\d{3,4})", t)
    if m and MOIS_FR.get(m.group(1).lower()):
        return {"jour": None, "mois": MOIS_FR[m.group(1).lower()], "annee": int(m.group(2))}
    return None


def lire_date(txt):
    """Texte (format GEDCOM de l'ancienne base, ou tapé à la française) -> dict pour la table dates, ou None."""
    t = re.sub(r"\s+", " ", (txt or "")).strip()
    t = re.sub(r"\s*\(calendrier (républicain|julien)\)\s*$", "", t)
    if not t:
        return None
    cal = "grégorien"
    m = re.match(r"@#D(FRENCH R|JULIAN)@\s*", t)
    if m:
        cal = "républicain" if m.group(1) == "FRENCH R" else "julien"
        t = t[m.end():]
    elif re.search(r"\ban [IVXL]+\b", t):
        cal = "républicain"
        mm = re.fullmatch(r"(\d{1,2}) ([a-zéèûô ]+) an ([IVXL]+)", t.lower())
        if mm:
            noms = {"vendémiaire": 1, "brumaire": 2, "frimaire": 3, "nivôse": 4, "pluviôse": 5, "ventôse": 6,
                    "germinal": 7, "floréal": 8, "prairial": 9, "messidor": 10, "thermidor": 11, "fructidor": 12}
            if mm.group(2).strip() in noms:
                t = f"{mm.group(1)} {MOIS_REP_INV[noms[mm.group(2).strip()]]} an {mm.group(3).upper()}"
    r = {"precision": "exact", "calendrier": cal}
    for motif, prec in ((r"(?i)(?:BET|entre) (.+) (?:AND|et) (.+)", "entre"), (r"(?i)(?:FROM|du|de) (.+) (?:TO|au|à) (.+)", "période")):
        m = re.fullmatch(motif, t)
        if m:
            a, b = _une_date(m.group(1), cal), _une_date(m.group(2), cal)
            if a and b:
                r.update(precision=prec, **a, jour_fin=b["jour"], mois_fin=b["mois"], annee_fin=b["annee"])
                return r
            return None
    m = re.match(r"(?i)(ABT|EST|CAL|BEF|AFT|vers|avant|après|apres|env\.?|environ)\s+", t)
    if m:
        r["precision"] = {"abt": "vers", "est": "vers", "cal": "calculée", "bef": "avant", "aft": "après", "vers": "vers",
                          "avant": "avant", "après": "après", "apres": "après", "env": "vers", "env.": "vers",
                          "environ": "vers"}[m.group(1).lower()]
        t = t[m.end():]
    a = _une_date(t, cal)
    if not a:
        return None
    r.update(a)
    return r


def ecrire_date(d):
    """Ligne de la table dates -> texte au format compris par le reste de l'appli (fdate, year…)."""
    if not d or d.get("annee") is None:
        return ""
    cal = d.get("calendrier") or "grégorien"

    def un(j, m, a):
        if cal == "républicain":
            return " ".join(x for x in (str(j) if j else "", MOIS_REP_INV.get(m, "") if m else "", f"an {vers_romain(a)}") if x)
        return " ".join(x for x in (str(j) if j and m else "", MOIS_INV.get(m, "") if m else "", str(a)) if x)
    deb = un(d.get("jour"), d.get("mois"), d["annee"])
    p = d.get("precision") or "exact"
    if p == "entre":
        s = f"BET {deb} AND {un(d.get('jour_fin'), d.get('mois_fin'), d.get('annee_fin'))}"
    elif p == "période":
        s = f"FROM {deb} TO {un(d.get('jour_fin'), d.get('mois_fin'), d.get('annee_fin'))}"
    else:
        s = {"exact": "", "vers": "ABT ", "avant": "BEF ", "après": "AFT ", "calculée": "CAL "}[p] + deb
    pre = {"républicain": "@#DFRENCH R@ ", "julien": "@#DJULIAN@ "}.get(cal, "")
    return pre + s


def lire_heure(txt):
    t = (txt or "").lower().strip()
    if t == "midi":
        return 12, 0
    if t == "minuit":
        return 0, 0
    m = re.fullmatch(r"(\d{1,2})\s*(?:h|:)\s*(\d{1,2})?\s*(du soir|de relevée|de l'après-midi|du matin)?", t)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3) and m.group(3) != "du matin" and h < 12:
        h += 12
    return (h, mi) if 0 <= h <= 23 and 0 <= mi <= 59 else None


def ecrire_heure(h, mi):
    if h is None:
        return ""
    if h == 12 and not mi:
        return "midi"
    return f"{h} h" + (f" {mi:02d}" if mi else "")


# ===================================================================== base
TYPES_UNION = {"Mariage", "Divorce", "Contrat de mariage", "Publication des bans", "Domicile du couple", "Séparation",
               "PACS", "Fiançailles"}


class DateIllisible(ValueError):
    pass


def _entier(v):
    """« 2 », 2 -> 2 ; vide, 0 ou texte -> None (n° de noce)."""
    t = str(v if v is not None else "").strip()
    return int(t) if t.isdigit() and int(t) > 0 else None


class Base:
    """Base SQLite (identifiants entiers, clés étrangères) + lignes « logiques » pour l'appli."""

    def __init__(self, path):
        self.path = path
        neuf = not os.path.exists(path)
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.execute("PRAGMA journal_mode = WAL")
        if neuf:
            self.con.executescript(open(SCHEMA_SQL, encoding="utf-8").read())
            for c in ("grégorien", "julien", "républicain"):
                self.con.execute("insert into types_calendrier(libelle) values (?)", [c])
            for k, t in enumerate(["pays", "région", "département", "district", "commune", "arrondissement", "voie", "numéro",
                                   "hameau / lieu-dit", "établissement", "hôpital", "cimetière", "camp", "lieu non situé"]):
                self.con.execute("insert into types_lieux(libelle, ordre) values (?,?)", [t, k])
            self.con.commit()
        self._migrer()
        self.alerte = None   # fonction(titre, message) fournie par l'appli (date illisible…)
        self._cache = {}
        if not self.get_setting("machine"):
            self.set_setting("machine", socket.gethostname())

    def _migrer(self):
        """Tables ajoutées au schéma après la création de la base : créées si elles manquent."""
        if not self.con.execute("select 1 from sqlite_master where type='table' and name='ecartes'").fetchone():
            sql = open(SCHEMA_SQL, encoding="utf-8").read()
            debut = sql.index("CREATE TABLE ecartes")
            self.con.executescript(sql[debut:sql.index(");", debut) + 2])
            self.con.commit()
        if "conjoint1_id" in [r[1] for r in self.con.execute("pragma table_info(unions)")]:
            self._migrer_personnes_unions()
        self._migrer_roles()

    GROUPES_ROLES = {"témoin": "témoins", "déclarant": "témoins", "maire": "mairie", "adjoint au maire": "mairie",
                     "officier de l'état civil": "mairie", "célébrant": "religion", "parrain": "religion",
                     "marraine": "religion", "sage-femme": "santé", "membre du foyer": "foyer",
                     "arbre": "arbre", "écarté": "écartés"}

    def _migrer_roles(self):
        """29/12/2026 : groupes de rôles (colonne roles.groupe) et table N-N personnes_roles (rôles sans acte :
        « arbre », « écarté »…). Ne fait rien si c'est déjà en place."""
        fait = False
        if "groupe" not in [r[1] for r in self.con.execute("pragma table_info(roles)")]:
            self.con.execute("alter table roles add column groupe TEXT")
            fait = True
        if not self.con.execute("select 1 from sqlite_master where type='table' and name='personnes_roles'").fetchone():
            sql = open(SCHEMA_SQL, encoding="utf-8").read()
            debut = sql.index("CREATE TABLE personnes_roles")
            self.con.executescript(sql[debut:sql.index(");", debut) + 2])
            fait = True
        for lib, g in self.GROUPES_ROLES.items():   # rôles connus : groupe rempli s'il est vide ; « arbre », « écarté » créés
            if lib in ("arbre", "écarté"):
                self.con.execute("insert or ignore into roles(libelle, groupe) values (?, ?)", [lib, g])
            self.con.execute("update roles set groupe=? where libelle=? and groupe is null", [g, lib])
        self.con.commit()
        return fait
    def _migrer_personnes_unions(self):
        """29/12/2026 : les conjoints quittent la table unions (conjoint1_id, conjoint2_id, rang1, rang2) pour la table
        N-N personnes_unions (personne_id, union_id, ordre = n° de noce). Copie de la base faite avant, à côté d'elle."""
        import datetime
        self.con.commit()
        copie = os.path.splitext(self.path)[0] + "_avant_personnes_unions_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".sqlite"
        dst = sqlite3.connect(copie)
        self.con.backup(dst)
        dst.close()
        cols = [r[1] for r in self.con.execute("pragma table_info(unions)")]
        r1 = "rang1" if "rang1" in cols else "NULL"
        r2 = "rang2" if "rang2" in cols else "NULL"
        sql = open(SCHEMA_SQL, encoding="utf-8").read()
        def bloc(debut, fin=");"):
            i = sql.index(debut)
            return sql[i:sql.index(fin, i) + len(fin)]
        self.con.execute("PRAGMA foreign_keys = OFF")
        try:
            self.con.executescript(f"""
                BEGIN;
                {bloc("CREATE TABLE personnes_unions")}
                INSERT INTO personnes_unions (personne_id, union_id, ordre)
                    SELECT p, u, o FROM (SELECT conjoint1_id p, id u, {r1} o, 1 k FROM unions WHERE conjoint1_id IS NOT NULL
                                         UNION ALL
                                         SELECT conjoint2_id, id, {r2}, 2 FROM unions WHERE conjoint2_id IS NOT NULL)
                    ORDER BY u, k;
                CREATE TABLE unions_nouvelle (id INTEGER PRIMARY KEY, note TEXT);
                INSERT INTO unions_nouvelle (id, note) SELECT id, note FROM unions;
                DROP TABLE unions;
                ALTER TABLE unions_nouvelle RENAME TO unions;
                {bloc("CREATE INDEX ix_personnes_unions_union", ";")}
                {bloc("CREATE TRIGGER tr_union_sans_personne", "END;")}
                {bloc("CREATE VIEW v_unions AS", "FROM unions u;")}
                COMMIT;""")
        finally:
            self.con.execute("PRAGMA foreign_keys = ON")
        mauvais = self.con.execute("PRAGMA foreign_key_check").fetchall()
        if mauvais:
            raise RuntimeError(f"Migration personnes_unions : clés étrangères cassées {mauvais[:5]} — copie : {copie}")

    # ---------------------------------------------------------------- outils
    def q(self, sql, params=None):
        return [dict(r) for r in self.con.execute(sql, params or [])]

    def un(self, sql, params=None):
        r = self.con.execute(sql, params or []).fetchone()
        return r[0] if r else None

    def commit(self):
        self.con.commit()

    def id_de(self, table, code):
        """code -> entier (None si absent)."""
        if code in (None, ""):
            return None
        try:
            i = int(code)
        except (TypeError, ValueError):
            return None      # identifiant d'une ligne pas encore créée (ou ancien identifiant texte)
        return self.un(f"select id from {table} where id=?", [i])

    def code_de(self, table, i):
        return None if i is None else str(i)

    def dico(self, table, libelle, creer=True):
        lib = (libelle or "").strip()
        if not lib:
            return None
        i = self.un(f"select id from {table} where libelle=? collate nocase", [lib])
        if i is None and creer:
            i = self.con.execute(f"insert into {table}(libelle) values (?)", [lib]).lastrowid
        return i

    def get_setting(self, k, default=None):
        r = self.un("select valeur from reglages where cle=?", [k])
        return r if r is not None else default

    def set_setting(self, k, v):
        self.con.execute("insert or replace into reglages(cle, valeur) values (?,?)", [k, None if v is None else str(v)])
        self.con.commit()

    def _log(self, tbl, op, code, data, machine=None, ts=None, uid=None):
        self.con.execute("insert or ignore into journal(uuid, horodatage, machine, table_nom, operation, ligne_code, donnees) "
                         "values (?,?,?,?,?,?,?)",
                         [uid or uuid.uuid4().hex, ts or now(), machine or self.get_setting("machine"), tbl,
                          "suppression" if op == "delete" else "modification", code,
                          json.dumps(data, ensure_ascii=False, default=str)])

    def _avertir(self, titre, msg):
        if self.alerte:
            try:
                self.alerte(titre, msg)
            except Exception:
                pass

    def copy_to(self, dst):
        """Copie cohérente de la base (sauvegarde), même ouverte."""
        if os.path.exists(dst):
            os.remove(dst)
        self.con.commit()
        b = sqlite3.connect(dst)
        with b:
            self.con.backup(b)
        b.close()

    def checkpoint(self):
        try:
            self.con.commit()
            self.con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception:
            pass

    # ---------------------------------------------------------------- dates
    def _cal_id(self, nom):
        return self.un("select id from types_calendrier where libelle=?", [nom])

    def _ecrire_date(self, texte, ancien_id=None, heure=None):
        """Texte -> id dans dates (nouvelle ligne ; l'ancienne est supprimée par le déclencheur quand on la remplace)."""
        if not (texte or "").strip():
            return None
        d = lire_date(texte)
        if not d:
            raise DateIllisible(texte)
        tri = gregorien(d["calendrier"], d.get("jour"), d.get("mois"), d["annee"])
        tri_fin = gregorien(d["calendrier"], d.get("jour_fin"), d.get("mois_fin"), d.get("annee_fin")) if d.get("annee_fin") else None
        h = heure if heure is not None else (self.q("select heure, minute from dates where id=?", [ancien_id]) or [{}])[0]
        if isinstance(h, dict):
            h = (h.get("heure"), h.get("minute")) if h.get("heure") is not None else None
        return self.con.execute(
            "insert into dates(precision, type_calendrier_id, jour, mois, annee, heure, minute, jour_fin, mois_fin, annee_fin, tri, tri_fin)"
            " values (?,?,?,?,?,?,?,?,?,?,?,?)",
            [d["precision"], self._cal_id(d["calendrier"]), d.get("jour"), d.get("mois"), d["annee"],
             h[0] if h else None, h[1] if h else None, d.get("jour_fin"), d.get("mois_fin"), d.get("annee_fin"), tri, tri_fin]).lastrowid

    # ---------------------------------------------------------------- lieux
    def noms_lieux(self):
        """{code: nom complet} pour tous les lieux."""
        return {r["code"]: r["nom_complet"] for r in self.q("select cast(l.id as text) code, v.nom_complet from lieux l join v_lieux v on v.id=l.id")}

    def type_lieu_id(self, t):
        t = (t or "lieu non situé").strip()
        i = self.un("select id from types_lieux where libelle=?", [t])
        return i if i is not None else self.con.execute("insert into types_lieux(libelle, ordre) values (?, 99)", [t]).lastrowid

    def creer_lieu(self, nom, typ, parent_code=None, note=None, code=None):
        """Lieu (retrouvé s'il existe déjà avec ce nom, ce type et ce parent) -> code."""
        pid = self.id_de("lieux", parent_code)
        tid = self.type_lieu_id(typ)
        r = self.un("select cast(id as text) from lieux where lower(nom)=lower(?) and type_lieu_id=? and parent_id is ?", [nom, tid, pid])
        if r:
            return r
        code = str(self.con.execute("insert into lieux(nom, type_lieu_id, parent_id, note) values (?,?,?,?)",
                                    [nom, tid, pid, note]).lastrowid)
        self._log("lieux", "upsert", code, {"id": code, "nom": nom, "type": typ, "parent_id": parent_code, "note": note})
        return code

    def trouver_lieu(self, texte):
        """Texte tapé -> code d'un lieu déjà connu, sans rien créer. None si vide, inconnu, ou s'il y en a plusieurs."""
        t = re.sub(r"\s+", " ", (texte or "")).strip()
        if not t or t.strip("? ") == "":
            return None
        k = cle(t)
        for code, n in self.noms_lieux().items():          # 1) nom complet exact
            if cle(n) == k:
                return code
        seuls = [r["code"] for r in self.q("select cast(l.id as text) code, l.nom, t.libelle typ from lieux l join types_lieux t on t.id=l.type_lieu_id")
                 if cle(r["nom"]) == k and r["typ"] not in ("département", "numéro")]
        if len(seuls) == 1:                                 # 2) nom seul sans ambiguïté
            return seuls[0]
        al = [r["code"] for r in self.q("select cast(l.id as text) code, n.nom from lieux_noms n join lieux l on l.id=n.lieu_id") if cle(r["nom"]) == k]
        if len(al) == 1:                                    # 3) ancien nom
            return al[0]
        return None

    def resoudre_lieu(self, texte):
        """Texte tapé -> code de lieu (retrouvé, ou créé par l'analyseur de lieux de l'appli). None si vide ou « ? »."""
        t = re.sub(r"\s+", " ", (texte or "")).strip()
        if not t or t.strip("? ") == "":
            return None
        connu = self.trouver_lieu(t)
        if connu:
            return connu
        if self.analyseur_lieux:                            # 4) nouveau lieu (analyse « Commune, Département, Pays »)
            return self.analyseur_lieux(self, t)
        return self.creer_lieu(t, "lieu non situé")

    analyseur_lieux = None

    # ---------------------------------------------------------------- LECTURE logique
    def lire(self, tbl, code=None):
        """Lignes « logiques » (anciens noms de colonnes, codes à la place des entiers)."""
        f = getattr(self, "_lire_" + tbl)
        rows = f(code)
        return rows

    def _w(self, code, alias="t"):
        return (f" where {alias}.id=?", [code]) if code is not None else ("", [])

    def _lire_personnes(self, code=None):
        w, a = self._w(code, "p")
        rows = self.q(f"""select p.id _id, cast(p.id as text) id, v.nom, v.prenoms, coalesce(p.sexe,'') sexe, p.sosa, coalesce(p.surnom,'') surnom,
            (select cast(id as text) from personnes where id=v.pere_id) pere_id, (select cast(id as text) from personnes where id=v.mere_id) mere_id,
            coalesce((select group_concat(texte, char(10)) from notes n where n.personne_id=p.id and n.genre='fiche'),'') note
            from personnes p join v_personnes v on v.id=p.id {w} order by p.id""", a)
        for r in rows:
            r["nom"] = r["nom"] or ""
            r["prenoms"] = r["prenoms"] or ""
        return rows

    def _lire_unions(self, code=None):
        w, a = self._w(code, "u")
        rows = self.q(f"""select cast(u.id as text) id, coalesce(u.note,'') note from unions u {w} order by u.id""", a)
        membres = {}
        for uid, pid, ordre in self.con.execute("select cast(union_id as text), cast(personne_id as text), ordre "
                                                 "from personnes_unions order by union_id, id"):
            membres.setdefault(uid, []).append({"personne_id": pid, "ordre": ordre})
        for r in rows:   # « membres » : toutes les personnes de l'union ; conjoint1/2 et rang1/2 : les deux premières
            m = membres.get(r["id"], [])
            r["membres"] = m
            for k in (0, 1):
                r[f"conjoint{k + 1}_id"] = m[k]["personne_id"] if len(m) > k else None
                r[f"rang{k + 1}"] = m[k]["ordre"] if len(m) > k else None
        return rows

    def _lire_roles(self, code=None):
        w, a = self._w(code, "r")
        return self.q(f"select cast(r.id as text) id, r.libelle, coalesce(r.groupe,'') groupe from roles r {w} order by r.groupe, r.libelle", a)

    def _ecrire_roles(self, code, r):
        """Un rôle (par son libellé ou son id) et son groupe."""
        i = self.un("select id from roles where id=?", [code]) if code and str(code).isdigit() else None
        if i is None:
            i = self.dico("roles", r.get("libelle") or code)
        if "libelle" in r and r["libelle"]:
            self.con.execute("update roles set libelle=? where id=?", [r["libelle"].strip(), i])
        if "groupe" in r:
            self.con.execute("update roles set groupe=? where id=?", [(r["groupe"] or "").strip() or None, i])
        return i

    def _lire_personnes_roles(self, code=None):
        w, a = self._w(code, "pr")
        return self.q(f"""select cast(pr.id as text) id, cast(pr.personne_id as text) personne_id, ro.libelle role,
            coalesce(ro.groupe,'') groupe, coalesce(pr.note,'') note
            from personnes_roles pr join roles ro on ro.id=pr.role_id {w} order by pr.personne_id, ro.libelle""", a)

    def _ecrire_personnes_roles(self, code, r):
        """{"personne_id": …, "role": "arbre"} : une personne reçoit un rôle sans acte (sans doublon)."""
        i = self.un("select id from personnes_roles where id=?", [code])
        pid = self.id_de("personnes", r["personne_id"]) if "personne_id" in r else None
        rid = self.dico("roles", r["role"]) if r.get("role") else None
        if i is None and pid is not None and rid is not None:
            i = self.un("select id from personnes_roles where personne_id=? and role_id=?", [pid, rid])
        if i is None:
            if pid is None or rid is None:
                raise ValueError("personnes_roles : il faut personne_id et role")
            i = self.con.execute("insert into personnes_roles (id, personne_id, role_id) values (?, ?, ?)",
                                 [int(code) if code and str(code).isdigit() else None, pid, rid]).lastrowid
        champs = {}
        if pid is not None:
            champs["personne_id"] = pid
        if rid is not None:
            champs["role_id"] = rid
        if "note" in r:
            champs["note"] = (r["note"] or "").strip() or None
        if champs:
            self.con.execute(f"update personnes_roles set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        return i

    def _lire_personnes_unions(self, code=None):
        w, a = self._w(code, "pu")
        return self.q(f"""select cast(pu.id as text) id, cast(pu.personne_id as text) personne_id,
            cast(pu.union_id as text) union_id, pu.ordre from personnes_unions pu {w} order by pu.union_id, pu.id""", a)

    def _lire_faits(self, code=None):
        w, a = self._w(code, "f")
        rows = self.q(f"""select f.id _id, cast(f.id as text) id, (select cast(id as text) from personnes where id=f.personne_id) personne_id,
            (select cast(id as text) from unions where id=f.union_id) union_id, t.libelle type,
            d.precision, c.libelle calendrier, d.jour, d.mois, d.annee, d.heure, d.minute, d.jour_fin, d.mois_fin, d.annee_fin, d.tri,
            (select cast(id as text) from lieux where id=f.lieu_id) lieu_id, vl.nom_complet lieu, coalesce(f.lieu_precision,'') adresse,
            coalesce(m.libelle, f.description, '') detail, coalesce(f.age,'') age,
            coalesce((select group_concat(s.titre, ' ; ') from faits_sources fs join sources s on s.id=fs.source_id
                      where fs.fait_id=f.id),'') source,
            coalesce((select group_concat(fs.acte_id) from faits_sources fs where fs.fait_id=f.id and fs.acte_id is not null),'') actes
            from faits f join types_faits t on t.id=f.type_fait_id
            left join dates d on d.id=f.date_id left join types_calendrier c on c.id=d.type_calendrier_id
            left join v_lieux vl on vl.id=f.lieu_id left join metiers m on m.id=f.metier_id {w} order by f.id""", a)
        for r in rows:
            r["date"] = ecrire_date(r) if r["annee"] is not None else ""
            r["heure"] = ecrire_heure(r["heure"], r["minute"])
            r["lieu"] = r["lieu"] or ""
            for k in ("precision", "calendrier", "jour", "mois", "annee", "minute", "jour_fin", "mois_fin", "annee_fin"):
                r.pop(k, None)
        return rows

    def _lire_faits_details(self, code=None):
        rows = self.q("""select cast(d.id as text) id, cast(f.id as text) fait_id, ch.cle champ, d.valeur
            from faits_details d join faits f on f.id=d.fait_id join types_faits_champs ch on ch.id=d.champ_id""")
        # l'heure et la fin d'une période sont rangées dans la table dates : on les montre aussi comme des cases
        for r in self.q("""select cast(f.id as text) fait_id, d.heure, d.minute, d.precision, c.libelle calendrier, d.jour_fin, d.mois_fin, d.annee_fin
                           from faits f join dates d on d.id=f.date_id join types_calendrier c on c.id=d.type_calendrier_id
                           where d.heure is not null or d.precision='période'"""):
            if r["heure"] is not None:
                rows.append({"id": hid("FD", r["fait_id"], "heure"), "fait_id": r["fait_id"], "champ": "heure",
                             "valeur": ecrire_heure(r["heure"], r["minute"])})
        if code is not None:
            rows = [r for r in rows if r["id"] == code]
        return rows

    def _lire_types_faits(self, code=None):
        rows = self.q("""select t.id _id, t.libelle id, coalesce(c.libelle,'autre') categorie, t.ordre from types_faits t
                         left join categories_faits c on c.id=t.categorie_id order by t.ordre, t.libelle""")
        for r in rows:
            ch = self.q("select cle, libelle, genre from types_faits_champs where type_fait_id=? order by ordre, id", [r["_id"]])
            r["champs"] = json.dumps([[c["cle"], c["libelle"], c["genre"]] for c in ch], ensure_ascii=False) if ch else None
        return [r for r in rows if code is None or r["id"] == code]

    def _lire_participations(self, code=None):
        w, a = self._w(code, "pa")
        return self.q(f"""select cast(pa.id as text) id, cast(p.id as text) personne_id, cast(f.id as text) fait_id, r.libelle role,
            coalesce(pa.age_declare,'') age, coalesce(m.libelle,'') metier, coalesce(pa.domicile,'') domicile,
            coalesce(pa.lien,'') lien, case pa.signe when 1 then 'oui' when 0 then 'non' else '' end signe,
            coalesce(pa.note,'') note, coalesce(s.titre,'') source, cast(s.id as text) source_id
            from participations pa join personnes p on p.id=pa.personne_id join faits f on f.id=pa.fait_id
            join roles r on r.id=pa.role_id left join metiers m on m.id=pa.metier_id left join sources s on s.id=pa.source_id {w} order by pa.id""", a)

    def _lire_lieux(self, code=None):
        w, a = self._w(code, "l")
        return self.q(f"""select cast(l.id as text) id, l.nom, t.libelle type, (select cast(id as text) from lieux where id=l.parent_id) parent_id,
            l.code_insee, l.latitude, l.longitude, coalesce(l.note,'') note
            from lieux l join types_lieux t on t.id=l.type_lieu_id {w}""", a)

    def _lire_lieux_noms(self, code=None):
        w, a = self._w(code, "n")
        return self.q(f"""select cast(n.id as text) id, cast(l.id as text) lieu_id, n.nom, coalesce(n.note,'') note
            from lieux_noms n join lieux l on l.id=n.lieu_id {w}""", a)

    def _lire_commentaires(self, code=None):
        w, a = self._w(code, "n")
        w = (w + " and" if w else " where") + " n.genre='commentaire'"
        return self.q(f"""select cast(n.id as text) id, cast(p.id as text) personne_id, n.texte, coalesce(n.horodatage,'') modifie_le
            from notes n join personnes p on p.id=n.personne_id {w} order by n.horodatage, n.id""", a)

    def _lire_recits(self, code=None):
        return self.q("""select cast(p.id as text) id, n.texte from notes n join personnes p on p.id=n.personne_id where n.genre='récit'"""
                      + (" and cast(p.id as text)=?" if code else ""), [code] if code else [])

    def _lire_sepultures(self, code=None):
        w, a = self._w(code, "s")
        rows = self.q(f"""select s.id _id, cast(s.id as text) id, cast(l.id as text) lieu_code, l.nom lieu_nom, tl.libelle lieu_type,
            cast(pl.id as text) parent_code, s.division, s.allee, s.ligne, s.colonne, s.numero, s.case_urne, s.concession, s.etat,
            s.latitude, s.longitude, s.reperes, coalesce(s.note,'') note
            from sepultures s join lieux l on l.id=s.lieu_id join types_lieux tl on tl.id=l.type_lieu_id
            left join lieux pl on pl.id=l.parent_id {w}""", a)
        LN = self.noms_lieux()
        for r in rows:
            qui = [x["code"] for x in self.q("select cast(p.id as text) code from sepultures_personnes sp join personnes p on p.id=sp.personne_id "
                                              "where sp.sepulture_id=? order by sp.id", [r["_id"]])]
            r["personne_id"] = qui[0] if qui else None
            r["avec"] = "\n".join(qui[1:])
            if r["lieu_type"] == "cimetière":
                r["cimetiere"], r["lieu_id"] = r["lieu_nom"], r["parent_code"]
            else:
                r["cimetiere"], r["lieu_id"] = "", r["lieu_code"]
            r["commune"] = LN.get(r["lieu_id"], "")
            r["date_inhumation"] = self.un("""select cast(f.id as text) from sepultures_personnes sp join faits f on f.id=sp.inhumation_fait_id
                                             where sp.sepulture_id=? limit 1""", [r["_id"]]) or ""
            if r["date_inhumation"]:
                r["date_inhumation"] = (self._lire_faits(r["date_inhumation"]) or [{}])[0].get("date", "")
            r["fichiers"] = "\n".join(x["fichier"] for x in self.q("select fichier from sepultures_fichiers where sepulture_id=? "
                                                                    "order by ordre, id", [r["_id"]]))
            for k in ("lieu_code", "lieu_nom", "lieu_type", "parent_code"):
                r.pop(k)
        return rows

    def _lire_prenoms(self, code=None):
        return self.q("select id, libelle from prenoms" + (" where id=?" if code else ""), [code] if code else [])

    def _lire_noms(self, code=None):
        return self.q("select id, libelle from noms" + (" where id=?" if code else ""), [code] if code else [])

    def _lire_personnes_noms(self, code=None):
        return self.q("""select pn.id, cast(pn.personne_id as text) personne_id, pn.nom_id, pn.type, pn.ordre
                         from personnes_noms pn""" + (" where pn.id=?" if code else ""), [code] if code else [])

    def _lire_personnes_prenoms(self, code=None):
        return self.q("""select pp.id, cast(p.id as text) personne_id, pp.prenom_id, pp.ordre, case pp.usuel when 1 then 'oui' end usuel
                         from personnes_prenoms pp join personnes p on p.id=pp.personne_id""" + (" where pp.id=?" if code else ""),
                      [code] if code else [])

    def _lire_sources(self, code=None):
        w, a = self._w(code, "s")
        return self.q(f"select cast(s.id as text) id, s.titre, s.cote, coalesce(s.note,'') note from sources s {w}", a)

    def _lire_actes(self, code=None):
        w, a = self._w(code, "a")
        return self.q(f"""select cast(a.id as text) id, a.type, a.titre, a.texte, (select fichier_texte from actes_fichiers af where af.acte_id=a.id
            and fichier_texte is not null order by ordre limit 1) fichier_texte, (select cast(id as text) from sources where id=a.source_id) source_id,
            coalesce(a.note,'') note from actes a {w}""", a)

    def _lire_actes_fichiers(self, code=None):
        w, a = self._w(code, "af")
        return self.q(f"""select cast(af.id as text) id, cast(a.id as text) acte_id, af.fichier, af.fichier_texte, af.ordre
            from actes_fichiers af join actes a on a.id=af.acte_id {w}""", a)

    def _lire_ecartes(self, code=None):
        w, a = self._w(code, "e")
        return self.q(f"""select cast(e.id as text) id, e.quoi, coalesce(e.genre,'') genre, e.raison, coalesce(e.date_doc,'') date_doc,
            cast(e.personne_id as text) personne_id, cast(e.source_id as text) source_id, cast(e.acte_id as text) acte_id,
            coalesce(e.fichier,'') fichier, coalesce(e.ecarte_le,'') ecarte_le, coalesce(e.note,'') note from ecartes e {w}""", a)

    # ---------------------------------------------------------------- ÉCRITURE logique
    def upsert(self, tbl, row, log=True):
        row = dict(row)
        code = row.get("id")
        code = None if code in (None, "") else str(code)
        try:
            res = getattr(self, "_ecrire_" + tbl)(code, {k: v for k, v in row.items() if k not in ("id", "origine", "modifie_le")})
        except DateIllisible as e:
            self.con.rollback()
            self._avertir("Date non comprise", f"Je n'ai pas compris la date « {e} ».\n\nExemples : 23/09/1883, 09/1883, 1883, "
                                               "vers 1863, avant 1901, entre 09/1925 et 01/1926, du 11/08/1942 au 26/08/1942.")
            raise
        if res is not None:
            code = str(res)          # identifiant (entier) de la ligne écrite
        row["id"] = code
        if log:
            self._log(tbl, "upsert", code, row)
        self.con.commit()
        return code

    def references(self, table):
        """[(table, colonne)] de toutes les clés étrangères qui pointent vers « table »."""
        refs = []
        for (t,) in self.con.execute("select name from sqlite_master where type='table'").fetchall():
            for fk in self.con.execute(f"pragma foreign_key_list({t})").fetchall():
                if fk[2] == table:
                    refs.append((t, fk[3]))
        return refs

    def rediriger(self, table, ancien, cible):
        """Toutes les clés étrangères qui pointent vers la ligne « ancien » de « table » sont redirigées vers « cible »,
        puis la ligne « ancien » est supprimée (ex. prénom mal écrit « Joel » -> « Joël »).
        Si une ligne redirigée ferait doublon (même personne, même prénom…), le doublon est retiré.
        Renvoie le nombre de liens redirigés."""
        a, c = int(ancien), int(cible)
        if a == c:
            return 0
        if self.un(f"select count(*) from {table} where id in (?,?)", [a, c]) != 2:
            raise ValueError("ligne introuvable")
        n = 0
        try:
            for t, col in self.references(table):
                for (rid,) in self.con.execute(f"select rowid from {t} where {col}=?", [a]).fetchall():
                    self.con.execute("savepoint redir")
                    try:
                        self.con.execute(f"update {t} set {col}=? where rowid=?", [c, rid])
                    except sqlite3.IntegrityError:
                        self.con.execute("rollback to redir")
                        self.con.execute(f"delete from {t} where rowid=?", [rid])
                    self.con.execute("release redir")
                    n += 1
            self.con.execute(f"delete from {table} where id=?", [a])
            self._log(table, "delete", str(a), {"remplace_par": str(c), "liens_rediriges": n})
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise
        return n

    def usages_lieu(self, code):
        """Nombre de renseignements, sépultures et lieux rangés dedans qui utilisent ce lieu."""
        i = self.id_de("lieux", code)
        return self.un("select (select count(*) from faits where lieu_id=?) + (select count(*) from sepultures where lieu_id=?)"
                       " + (select count(*) from lieux where parent_id=?)", [i, i, i]) if i else 0

    def remplacer_lieu(self, code, cible):
        """Fusion : tout ce qui pointe sur le lieu « code » passe sur « cible » (renseignements, sépultures, lieux rangés dedans,
        anciens noms). Chaque changement passe par update() pour être noté dans le journal."""
        i = self.id_de("lieux", code)
        for (c,) in self.con.execute("select cast(id as text) from faits where lieu_id=?", [i]).fetchall():
            self.update("faits", c, lieu_id=cible)
        for (c,) in self.con.execute("select cast(id as text) from sepultures where lieu_id=?", [i]).fetchall():
            self.con.execute("update sepultures set lieu_id=? where id=?", [self.id_de("lieux", cible), c])
            self._log("sepultures", "upsert", c, (self.lire("sepultures", c) or [{}])[0])
            self.con.commit()
        for (c,) in self.con.execute("select cast(id as text) from lieux where parent_id=?", [i]).fetchall():
            self.update("lieux", c, parent_id=cible)
        for (c,) in self.con.execute("select cast(id as text) from lieux_noms where lieu_id=?", [i]).fetchall():
            self.update("lieux_noms", c, lieu_id=cible)

    def update(self, tbl, rid, **changes):
        changes["id"] = rid
        return self.upsert(tbl, changes)

    def delete(self, tbl, rid, log=True):
        if tbl in ("personnes", "unions", "faits", "lieux", "sources", "actes", "sepultures", "participations",
                   "lieux_noms", "actes_fichiers", "faits_sources", "ecartes", "personnes_unions", "personnes_roles"):
            phys = {"faits_sources": "faits_sources"}.get(tbl, tbl)
            self.con.execute(f"delete from {phys} where id=?", [rid])
        elif tbl == "faits_details":
            self._suppr_detail(rid)
        elif tbl == "commentaires":
            self.con.execute("delete from notes where id=? and genre='commentaire'", [rid])
        elif tbl == "recits":
            self.con.execute("delete from notes where genre='récit' and personne_id=?", [self.id_de("personnes", rid)])
        elif tbl in ("prenoms", "noms", "personnes_prenoms", "personnes_noms", "metiers"):
            self.con.execute(f"delete from {tbl} where id=?", [rid])
        elif tbl == "types_faits":
            self.con.execute("delete from types_faits where libelle=?", [rid])
        else:
            raise KeyError(f"table inconnue : {tbl}")
        if log:
            self._log(tbl, "delete", rid, {})
        self.con.commit()

    # -- personnes
    def _ecrire_personnes(self, code, r):
        i = self.id_de("personnes", code)
        if i is None:
            i = self.con.execute("insert into personnes default values").lastrowid
        champs = {}
        if "sexe" in r:
            champs["sexe"] = r["sexe"] if r["sexe"] in ("H", "F") else None
        if "sosa" in r:
            champs["sosa"] = r["sosa"] or None
        if "surnom" in r:
            champs["surnom"] = (r["surnom"] or "").strip() or None
        if champs:
            self.con.execute(f"update personnes set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        if "nom" in r:
            self.con.execute("delete from personnes_noms where personne_id=? and type='naissance'", [i])
            for k, mot in enumerate([(r["nom"] or "").strip()] if (r["nom"] or "").strip() else [], 1):
                self.con.execute("insert into personnes_noms(personne_id, nom_id, type, ordre) values (?,?,?,?)",
                                 [i, self.dico("noms", mot), "naissance", k])
        if "prenoms" in r:
            self._sync_prenoms(i, r["prenoms"])
        for champ, role in (("pere_id", "père"), ("mere_id", "mère")):
            if champ in r:
                self.con.execute("delete from filiations where enfant_id=? and role=? and type='biologique'", [i, role])
                par = self.id_de("personnes", r[champ])
                if par and par != i:
                    self.con.execute("insert into filiations(enfant_id, parent_id, role, type) values (?,?,?, 'biologique')", [i, par, role])
        if "note" in r:
            self.con.execute("delete from notes where personne_id=? and genre='fiche'", [i])
            if (r["note"] or "").strip():
                self.con.execute("insert into notes(personne_id, genre, texte, horodatage) values (?, 'fiche', ?, ?)",
                                 [i, r["note"].strip(), now()])
        return i

    def _sync_prenoms(self, pid, texte):
        mots = (texte or "").split()
        avant = self.q("select pp.id, pp.ordre, pp.prenom_id, pp.usuel, lower(pr.libelle) lib from personnes_prenoms pp "
                       "join prenoms pr on pr.id=pp.prenom_id where pp.personne_id=? order by pp.ordre", [pid])
        usuel = next((a["lib"] for a in avant if a["usuel"]), None)
        if [a["lib"] for a in avant] == [m.lower() for m in mots] and \
                [self.un("select libelle from prenoms where id=?", [a["prenom_id"]]) for a in avant] == mots:
            return
        self.con.execute("delete from personnes_prenoms where personne_id=?", [pid])
        for o, m in enumerate(mots, 1):
            prid = self.dico("prenoms", m)
            self.con.execute("insert into personnes_prenoms(personne_id, prenom_id, ordre, usuel) values (?,?,?,?)",
                             [pid, prid, o, 1 if usuel and m.lower() == usuel else 0])

    def prenom_id(self, libelle):
        i = self.dico("prenoms", libelle)
        self.con.commit()
        return i

    def sync_prenoms(self, pid_code, texte):
        self._sync_prenoms(self.id_de("personnes", pid_code), texte)
        self.con.commit()

    def set_prenom_usuel(self, pid_code, libelle):
        pid = self.id_de("personnes", pid_code)
        lib = (libelle or "").strip().lower()
        self.con.execute("update personnes_prenoms set usuel = case when lower((select libelle from prenoms where id=prenom_id))=? "
                         "and ?<>'' then 1 else 0 end where personne_id=?", [lib, lib, pid])
        self._log("personnes", "upsert", pid_code, {"id": pid_code, "prenom_usuel": libelle})
        self.con.commit()

    # -- unions
    def _ecrire_unions(self, code, r):
        i = self.id_de("unions", code)
        if i is None:
            i = self.con.execute("insert into unions default values").lastrowid
        if "note" in r:
            self.con.execute("update unions set note=? where id=?", [(r["note"] or "").strip() or None, i])
        # conjoint1_id / conjoint2_id / rang1 / rang2 (ancienne forme, toujours acceptée) -> table personnes_unions :
        # « conjoint 1 » = la 1re ligne de l'union, « conjoint 2 » = la 2e.
        for k in (1, 2):
            lignes = self.con.execute("select id, personne_id from personnes_unions where union_id=? order by id", [i]).fetchall()
            ici = lignes[k - 1] if len(lignes) >= k else None
            if f"conjoint{k}_id" in r:
                pid = self.id_de("personnes", r[f"conjoint{k}_id"])
                if pid is None:
                    if ici:
                        self.con.execute("delete from personnes_unions where id=?", [ici[0]])
                        ici = None
                elif ici:
                    if ici[1] != pid:
                        self.con.execute("update personnes_unions set personne_id=? where id=?", [pid, ici[0]])
                elif not any(l[1] == pid for l in lignes):
                    self.con.execute("insert into personnes_unions (personne_id, union_id) values (?, ?)", [pid, i])
                    ici = self.con.execute("select id, personne_id from personnes_unions where union_id=? and personne_id=?",
                                           [i, pid]).fetchone()
            if f"rang{k}" in r and ici:
                self.con.execute("update personnes_unions set ordre=? where id=?", [_entier(r[f"rang{k}"]), ici[0]])
        return i

    # -- personnes_unions (qui fait partie de quelle union, avec son n° de noce)
    def _ecrire_personnes_unions(self, code, r):
        i = self.un("select id from personnes_unions where id=?", [code])
        pid = self.id_de("personnes", r["personne_id"]) if "personne_id" in r else None
        uid = self.id_de("unions", r["union_id"]) if "union_id" in r else None
        if i is None and pid is not None and uid is not None:
            i = self.un("select id from personnes_unions where personne_id=? and union_id=?", [pid, uid])
        if i is None:
            if pid is None or uid is None:
                raise ValueError("personnes_unions : il faut personne_id et union_id")
            i = self.con.execute("insert into personnes_unions (id, personne_id, union_id) values (?, ?, ?)",
                                 [int(code) if code and str(code).isdigit() else None, pid, uid]).lastrowid
        champs = {}
        if pid is not None:
            champs["personne_id"] = pid
        if uid is not None:
            champs["union_id"] = uid
        if "ordre" in r:
            champs["ordre"] = _entier(r["ordre"])
        if champs:
            self.con.execute(f"update personnes_unions set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        return i

    # -- types de faits
    def _ecrire_types_faits(self, code, r):
        i = self.un("select id from types_faits where libelle=?", [code])
        cat = self.dico("categories_faits", r.get("categorie") or "autre") if "categorie" in r else None
        if i is None:
            i = self.con.execute("insert into types_faits(libelle, categorie_id, concerne, ordre) values (?,?,?,?)",
                                 [code, cat or self.dico("categories_faits", "autre"),
                                  "union" if code in TYPES_UNION else "personne", r.get("ordre")]).lastrowid
        else:
            if cat:
                self.con.execute("update types_faits set categorie_id=? where id=?", [cat, i])
            if "ordre" in r:
                self.con.execute("update types_faits set ordre=? where id=?", [r["ordre"], i])
        if "champs" in r:
            try:
                champs = json.loads(r["champs"]) if r["champs"] else []
            except ValueError:
                champs = []
            gardees = []
            for k, ch in enumerate(champs):
                cle_, lib, genre = (list(ch) + [None, None, None])[:3] if isinstance(ch, (list, tuple)) else \
                    (ch.get("cle"), ch.get("libelle"), ch.get("genre"))
                if not cle_:
                    continue
                genre = genre if genre in ("texte", "date", "oui/non", "nombre") else "texte"
                gardees.append(cle_)
                cid = self.un("select id from types_faits_champs where type_fait_id=? and cle=?", [i, cle_])
                if cid:
                    self.con.execute("update types_faits_champs set libelle=?, genre=?, ordre=? where id=?", [lib or cle_, genre, k, cid])
                else:
                    self.con.execute("insert into types_faits_champs(type_fait_id, cle, libelle, genre, ordre) values (?,?,?,?,?)",
                                     [i, cle_, lib or cle_, genre, k])
            # cases retirées de la liste : supprimées seulement si aucune valeur ne les utilise
            for c in self.q("select id, cle from types_faits_champs where type_fait_id=?", [i]):
                if c["cle"] not in gardees and not self.un("select 1 from faits_details where champ_id=?", [c["id"]]):
                    self.con.execute("delete from types_faits_champs where id=?", [c["id"]])

    def type_fait_id(self, libelle):
        i = self.un("select id from types_faits where libelle=?", [libelle])
        if i is None:
            self._ecrire_types_faits(libelle, {})
            i = self.un("select id from types_faits where libelle=?", [libelle])
        return i

    # -- faits
    def _ecrire_faits(self, code, r):
        i = self.id_de("faits", code)
        ancien = self.q("select * from faits where id=?", [i])[0] if i else None
        type_lib = r.get("type") or (self.un("select libelle from types_faits where id=?", [ancien["type_fait_id"]]) if ancien else None)
        if not type_lib:
            raise ValueError("Renseignement sans type")
        champs = {"type_fait_id": self.type_fait_id(type_lib)}
        if "personne_id" in r or "union_id" in r:
            p = self.id_de("personnes", r.get("personne_id")) if r.get("personne_id") else None
            u = self.id_de("unions", r.get("union_id")) if r.get("union_id") and not p else None
            if p is None and u is None and ancien:
                p, u = ancien["personne_id"], ancien["union_id"]
            champs["personne_id"], champs["union_id"] = p, u
        if "date" in r:
            champs["date_id"] = self._ecrire_date(r["date"], ancien["date_id"] if ancien else None)
        if "lieu_id" in r and r["lieu_id"]:
            champs["lieu_id"] = self.id_de("lieux", r["lieu_id"])
        elif "lieu" in r:
            champs["lieu_id"] = self.id_de("lieux", self.resoudre_lieu(r["lieu"]))
        elif "lieu_id" in r:
            champs["lieu_id"] = None
        if "adresse" not in r and "lieu_id" in champs and ancien and ancien["lieu_precision"]:
            r = dict(r, adresse=ancien["lieu_precision"])   # lieu changé : la précision gardée est revue ci-dessous
        if "adresse" in r:
            adr = (r["adresse"] or "").strip()
            lid = champs["lieu_id"] if "lieu_id" in champs else (ancien["lieu_id"] if ancien else None)
            t_lieu = self.un("select t.libelle from lieux l join types_lieux t on t.id=l.type_lieu_id where l.id=?", [lid]) if lid else None
            if adr and (t_lieu == "numéro" or (t_lieu == "voie" and re.search(r"(?i)\b(rue|avenue|boulevard|bd|place|villa|impasse|passage|quai|chemin)\b", adr))):
                # la rue (et le numéro) sont déjà dans le lieu : on ne garde que la précision
                mpar = re.search(r"\(([^)]*)\)\s*$", adr)
                adr = mpar.group(1).strip() if mpar else ("" if re.search(r"\d|rue|avenue|boulevard|bd|place|villa|impasse|passage|quai|chemin",
                                                                       adr, re.I) else adr)
            champs["lieu_precision"] = adr or None
        if "age" in r:
            champs["age"] = (r["age"] or "").strip() or None
        if "detail" in r:
            d = (r["detail"] or "").strip() or None
            if type_lib == "Métier":
                champs["metier_id"], champs["description"] = self.dico("metiers", d), None
            else:
                champs["description"], champs["metier_id"] = d, None
        if i is None:
            if "personne_id" not in champs:
                raise ValueError("Renseignement sans personne ni couple")
            i = self.con.execute(f"insert into faits({','.join(champs)}) values ({','.join('?' * len(champs))})",
                                 list(champs.values())).lastrowid
        else:
            self.con.execute(f"update faits set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        if "source" in r:
            self._ecrire_source_texte(i, r["source"])
        if "heure" in r:
            self._ecrire_heure(i, r["heure"])
        return i

    def _ecrire_source_texte(self, fid, texte):
        """La source écrite en texte : on la retrouve (même titre) ou on la crée, et on la relie au fait."""
        self.con.execute("delete from faits_sources where fait_id=?", [fid])
        for t in [x.strip() for x in re.split(r"\s;\s", texte or "") if x.strip()]:
            s = self.un("select id from sources where titre=?", [t])
            if s is None:
                s = self.con.execute("insert into sources(titre) values (?)", [t]).lastrowid
            self.con.execute("insert or ignore into faits_sources(fait_id, source_id) values (?,?)", [fid, s])

    def _ecrire_heure(self, fid, texte):
        did = self.un("select date_id from faits where id=?", [fid])
        h = lire_heure(texte) if (texte or "").strip() else None
        if did is None:
            if h:
                self._avertir("Heure sans date", "L'heure est notée seulement quand le renseignement a une date.")
            return
        self.con.execute("update dates set heure=?, minute=? where id=?", [h[0] if h else None, h[1] if h else None, did])

    # -- cases particulières
    def _ecrire_faits_details(self, code, r):
        fait = r.get("fait_id")
        champ = r.get("champ")
        if not fait or not champ:
            old = self._lire_faits_details(code)
            if not old:
                return
            fait, champ = fait or old[0]["fait_id"], champ or old[0]["champ"]
        fid = self.id_de("faits", fait)
        if fid is None:
            return
        val = (r.get("valeur") or "").strip()
        if champ == "heure":
            self._ecrire_heure(fid, val)
            return
        if champ == "fin":   # fin d'une période : rangée dans la date du fait (précision « période »)
            did = self.un("select date_id from faits where id=?", [fid])
            if did is not None:
                if val:
                    d = lire_date(val)
                    if not d:
                        raise DateIllisible(val)
                    cal = self.un("select c.libelle from dates x join types_calendrier c on c.id=x.type_calendrier_id where x.id=?", [did])
                    self.con.execute("update dates set precision='période', jour_fin=?, mois_fin=?, annee_fin=?, tri_fin=? where id=?",
                                     [d.get("jour"), d.get("mois"), d["annee"], gregorien(cal, d.get("jour"), d.get("mois"), d["annee"]), did])
                else:
                    self.con.execute("update dates set precision='exact', jour_fin=null, mois_fin=null, annee_fin=null, tri_fin=null "
                                     "where id=? and precision='période'", [did])
                return
        tid = self.un("select type_fait_id from faits where id=?", [fid])
        cid = self.un("select id from types_faits_champs where type_fait_id=? and cle=?", [tid, champ])
        if cid is None:
            cid = self.con.execute("insert into types_faits_champs(type_fait_id, cle, libelle) values (?,?,?)",
                                   [tid, champ, champ]).lastrowid
        self.con.execute("delete from faits_details where fait_id=? and champ_id=?", [fid, cid])
        if val:
            return self.con.execute("insert into faits_details(fait_id, champ_id, valeur) values (?,?,?)", [fid, cid, val]).lastrowid

    def _suppr_detail(self, code):
        if self.un("select 1 from faits_details where id=?", [code]):
            self.con.execute("delete from faits_details where id=?", [code])
            return
        for r in self._lire_faits_details():
            if r["id"] == code:
                if r["champ"] == "heure":
                    self._ecrire_heure(self.id_de("faits", r["fait_id"]), "")


    # -- participations
    def _ecrire_participations(self, code, r):
        i = self.un("select id from participations where id=?", [code])
        if i is None and r.get("fait_id") and r.get("personne_id"):
            i = self.un("select pa.id from participations pa join roles ro on ro.id=pa.role_id where pa.fait_id=? and pa.personne_id=? "
                        "and ro.libelle=?", [self.id_de("faits", r["fait_id"]), self.id_de("personnes", r["personne_id"]),
                                             r.get("role") or "témoin"])
        champs = {}
        if "personne_id" in r:
            champs["personne_id"] = self.id_de("personnes", r["personne_id"])
        if "fait_id" in r:
            champs["fait_id"] = self.id_de("faits", r["fait_id"])
        if "role" in r or i is None:
            champs["role_id"] = self.dico("roles", r.get("role") or "témoin")
        if "age" in r:
            champs["age_declare"] = (r["age"] or "").strip() or None
        if "metier" in r:
            champs["metier_id"] = self.dico("metiers", r["metier"])
        for c in ("domicile", "lien", "note"):
            if c in r:
                champs[c] = (r[c] or "").strip() or None
        if "signe" in r:
            champs["signe"] = {"oui": 1, "non": 0}.get((r["signe"] or "").strip().lower())
        if r.get("source_id"):
            champs["source_id"] = self.id_de("sources", r["source_id"])
        elif "source" in r:
            t = (r["source"] or "").strip()
            s = self.un("select id from sources where titre=?", [t]) if t else None
            if t and s is None:
                s = self.con.execute("insert into sources(titre) values (?)", [t]).lastrowid
            champs["source_id"] = s
        if i is None:
            i = self.con.execute(f"insert into participations({','.join(champs)}) values ({','.join('?' * len(champs))})",
                             list(champs.values())).lastrowid
        elif champs:
            self.con.execute(f"update participations set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        return i

    # -- lieux
    def _ecrire_lieux(self, code, r):
        i = self.id_de("lieux", code)
        champs = {}
        if "nom" in r:
            champs["nom"] = (r["nom"] or "").strip()
        if "type" in r or i is None:
            champs["type_lieu_id"] = self.type_lieu_id(r.get("type"))
        if "parent_id" in r:
            par = self.id_de("lieux", r["parent_id"])
            if par == i and i is not None:
                raise ValueError("Un lieu ne peut pas être rangé dans lui-même")
            champs["parent_id"] = par
        for c in ("code_insee", "note"):
            if c in r:
                champs[c] = (r[c] or "").strip() or None
        for c in ("latitude", "longitude"):
            if c in r:
                champs[c] = r[c]
        if i is None:
            i = self.con.execute(f"insert into lieux({','.join(champs)}) values ({','.join('?' * len(champs))})", list(champs.values())).lastrowid
        elif champs:
            self.con.execute(f"update lieux set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        return i

    def _ecrire_lieux_noms(self, code, r):
        i = self.un("select id from lieux_noms where id=?", [code])
        champs = {}
        if "lieu_id" in r:
            champs["lieu_id"] = self.id_de("lieux", r["lieu_id"])
        for c in ("nom", "note"):
            if c in r:
                champs[c] = (r[c] or "").strip() or None
        if i is None:
            i = self.con.execute(f"insert into lieux_noms({','.join(champs)}) values ({','.join('?' * len(champs))})", list(champs.values())).lastrowid
        else:
            self.con.execute(f"update lieux_noms set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        return i

    # -- commentaires / récits
    def _ecrire_commentaires(self, code, r):
        i = self.un("select id from notes where id=?", [code])
        if i is None:
            i = self.con.execute("insert into notes(personne_id, genre, texte, horodatage) values (?, 'commentaire', ?, ?)",
                                 [self.id_de("personnes", r.get("personne_id")), r.get("texte") or "", now()]).lastrowid
        else:
            if "texte" in r:
                self.con.execute("update notes set texte=?, horodatage=? where id=?", [r["texte"] or "", now(), i])
        return i

    def _ecrire_recits(self, code, r):
        pid = self.id_de("personnes", code)
        self.con.execute("delete from notes where personne_id=? and genre='récit'", [pid])
        if (r.get("texte") or "").strip():
            self.con.execute("insert into notes(personne_id, genre, texte, horodatage) values (?, 'récit', ?, ?)", [pid, r["texte"], now()])

    # -- sépultures
    def _ecrire_sepultures(self, code, r):
        i = self.un("select id from sepultures where id=?", [code])
        ancien = self._lire_sepultures(code)[0] if i else {}
        lieu_commune = r["lieu_id"] if r.get("lieu_id") else (self.resoudre_lieu(r["commune"]) if r.get("commune") else ancien.get("lieu_id"))
        cim = r["cimetiere"] if "cimetiere" in r else ancien.get("cimetiere")
        lieu = self.creer_lieu(cim.strip(), "cimetière", lieu_commune) if (cim or "").strip() else lieu_commune
        if not lieu:
            raise ValueError("Une sépulture doit avoir un cimetière ou une commune")
        champs = {"lieu_id": self.id_de("lieux", lieu)}
        for c in ("division", "allee", "ligne", "colonne", "numero", "case_urne", "concession", "etat", "reperes", "note"):
            if c in r:
                champs[c] = (str(r[c]) if r[c] is not None else "").strip() or None
        for c in ("latitude", "longitude"):
            if c in r:
                champs[c] = r[c] or None
        if i is None:
            i = self.con.execute(f"insert into sepultures({','.join(champs)}) values ({','.join('?' * len(champs))})",
                                 list(champs.values())).lastrowid
        else:
            self.con.execute(f"update sepultures set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        if "personne_id" in r or "avec" in r:
            qui = [r.get("personne_id", ancien.get("personne_id"))] + re.split(r"[\s,;]+", r.get("avec", ancien.get("avec")) or "")
            self.con.execute("delete from sepultures_personnes where sepulture_id=?", [i])
            for q in dict.fromkeys(x for x in qui if x):
                p = self.id_de("personnes", q)
                if p:
                    inh = self.un("select f.id from faits f join types_faits t on t.id=f.type_fait_id where f.personne_id=? "
                                  "and t.libelle='Inhumation' limit 1", [p])
                    self.con.execute("insert or ignore into sepultures_personnes(sepulture_id, personne_id, inhumation_fait_id) "
                                     "values (?,?,?)", [i, p, inh])
        if "fichiers" in r:
            self.con.execute("delete from sepultures_fichiers where sepulture_id=?", [i])
            for k, f in enumerate(x.strip() for x in (r["fichiers"] or "").splitlines() if x.strip()):
                self.con.execute("insert into sepultures_fichiers(sepulture_id, fichier, ordre) values (?,?,?)", [i, f, k + 1])
        return i

    # -- dictionnaires de prénoms / noms
    def _lire_metiers(self, code=None):
        return self.q("select id, libelle from metiers" + (" where id=?" if code else ""), [code] if code else [])

    def _ecrire_metiers(self, code, r):
        if str(code).isdigit() and self.un("select 1 from metiers where id=?", [int(code)]):
            self.con.execute("update metiers set libelle=? where id=?", [r["libelle"].strip(), int(code)])
        else:
            self.dico("metiers", r.get("libelle"))

    def _ecrire_noms(self, code, r):
        if str(code).isdigit() and self.un("select 1 from noms where id=?", [int(code)]):
            self.con.execute("update noms set libelle=? where id=?", [r["libelle"].strip(), int(code)])
        else:
            self.dico("noms", r.get("libelle"))

    def _ecrire_prenoms(self, code, r):
        if str(code).isdigit() and self.un("select 1 from prenoms where id=?", [int(code)]):
            self.con.execute("update prenoms set libelle=? where id=?", [r["libelle"].strip(), int(code)])
        else:
            self.dico("prenoms", r.get("libelle"))

    def _ecrire_personnes_prenoms(self, code, r):
        if "usuel" in r and str(code).isdigit():
            self.con.execute("update personnes_prenoms set usuel=? where id=?", [1 if r["usuel"] == "oui" else 0, int(code)])
        if "prenom_id" in r and str(code).isdigit():
            self.con.execute("update personnes_prenoms set prenom_id=? where id=?", [int(r["prenom_id"]), int(code)])

    # -- sources, actes
    def _ecrire_sources(self, code, r):
        i = self.id_de("sources", code)
        champs = {k: (r[k] or None) for k in ("titre", "cote", "note") if k in r}
        if i is None:
            champs.setdefault("titre", "?")
            i = self.con.execute(f"insert into sources({','.join(champs)}) values ({','.join('?' * len(champs))})", list(champs.values())).lastrowid
        elif champs:
            self.con.execute(f"update sources set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        return i

    def _ecrire_ecartes(self, code, r):
        i = self.id_de("ecartes", code)
        champs = {k: (r[k] or None) for k in ("quoi", "genre", "raison", "date_doc", "fichier", "ecarte_le", "note") if k in r}
        for k, t in (("personne_id", "personnes"), ("source_id", "sources"), ("acte_id", "actes")):
            if k in r:
                champs[k] = self.id_de(t, r[k])
        if i is None:
            champs.setdefault("quoi", "?")
            champs.setdefault("raison", "?")
            i = self.con.execute(f"insert into ecartes({','.join(champs)}) values ({','.join('?' * len(champs))})", list(champs.values())).lastrowid
        elif champs:
            self.con.execute(f"update ecartes set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        return i

    def _ecrire_actes(self, code, r):
        i = self.id_de("actes", code)
        champs = {k: r[k] for k in ("type", "titre", "texte", "note") if k in r}
        if "source_id" in r:
            champs["source_id"] = self.id_de("sources", r["source_id"])
        if i is None:
            i = self.con.execute(f"insert into actes({','.join(champs)}) values ({','.join('?' * len(champs))})",
                                 list(champs.values())).lastrowid
        elif champs:
            self.con.execute(f"update actes set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        return i

    def _ecrire_actes_fichiers(self, code, r):
        i = self.un("select id from actes_fichiers where id=?", [code])
        champs = {k: r[k] for k in ("fichier", "fichier_texte", "ordre") if k in r}
        if "acte_id" in r:
            champs["acte_id"] = self.id_de("actes", r["acte_id"])
        if i is None:
            aid = champs.get("acte_id")
            o = champs.get("ordre") or 1
            while self.un("select 1 from actes_fichiers where acte_id=? and ordre=?", [aid, o]):
                o += 1
            champs["ordre"] = o
            i = self.con.execute(f"insert into actes_fichiers({','.join(champs)}) values ({','.join('?' * len(champs))})",
                             list(champs.values())).lastrowid
        elif champs:
            self.con.execute(f"update actes_fichiers set {', '.join(k + '=?' for k in champs)} where id=?", list(champs.values()) + [i])
        return i

    def _ecrire_faits_sources(self, code, r):
        fid, sid = self.id_de("faits", r.get("fait_id")), self.id_de("sources", r.get("source_id"))
        if fid and sid:
            self.con.execute("insert or ignore into faits_sources(fait_id, source_id, note) values (?,?,?)",
                             [fid, sid, r.get("note")])
            if r.get("acte_id"):   # l'acte transcrit qui prouve le fait (« 📜 » dans la fiche)
                self.con.execute("update faits_sources set acte_id=? where fait_id=? and source_id=?",
                                 [self.id_de("actes", r["acte_id"]), fid, sid])


# ===================================================================== conversion (20/12/2026)
TABLES_LOGIQUES = {"commentaires": "notes", "recits": "personnes"}


def retirer_codes(path, sauvegarde):
    """Ancienne base avec des colonnes « code » (H96, HE135…) -> même base sans ces colonnes.
    Les id entiers et toutes les clés étrangères restent identiques. Le journal et le réglage
    « derniere_personne » sont traduits en id. Renvoie un petit rapport, ou None s'il n'y avait rien à faire."""
    old = sqlite3.connect(path)
    if "code" not in [r[1] for r in old.execute("pragma table_info(personnes)")]:
        old.close()
        return None
    old.execute("pragma wal_checkpoint(TRUNCATE)")
    old.close()
    import shutil
    os.makedirs(os.path.dirname(os.path.abspath(sauvegarde)), exist_ok=True)
    shutil.copy2(path, sauvegarde)
    tmp = path + ".conversion"
    if os.path.exists(tmp):
        os.remove(tmp)
    new = sqlite3.connect(tmp)
    new.executescript(open(SCHEMA_SQL, encoding="utf-8").read())
    new.execute("pragma foreign_keys = OFF")
    new.execute("attach database ? as ancienne", [sauvegarde])
    tables = [r[0] for r in new.execute("select name from main.sqlite_master where type='table' and name<>'sqlite_sequence'")]
    rapport = []
    for t in tables:
        cols = [r[1] for r in new.execute(f"pragma main.table_info({t})")]
        vieux = [r[1] for r in new.execute(f"pragma ancienne.table_info({t})")]
        communs = [c for c in cols if c in vieux]
        if not communs:
            continue
        new.execute(f"insert into main.{t} ({','.join(communs)}) select {','.join(communs)} from ancienne.{t}")
        n = new.execute(f"select count(*) from main.{t}").fetchone()[0]
        m = new.execute(f"select count(*) from ancienne.{t}").fetchone()[0]
        if n != m:
            raise RuntimeError(f"table {t} : {m} lignes avant, {n} après")
    # journal : code -> id
    n_j = 0
    for (tbl,) in new.execute("select distinct table_nom from main.journal").fetchall():
        phys = TABLES_LOGIQUES.get(tbl, tbl)
        if "code" not in [r[1] for r in new.execute(f"pragma ancienne.table_info({phys})")]:
            continue
        n_j += new.execute(f"update main.journal set ligne_code = (select cast(a.id as text) from ancienne.{phys} a "
                           f"where a.code = main.journal.ligne_code) where table_nom=? and ligne_code in "
                           f"(select code from ancienne.{phys})", [tbl]).rowcount
    # réglage « dernière personne »
    new.execute("update main.reglages set valeur = (select cast(id as text) from ancienne.personnes where code = valeur) "
                "where cle='derniere_personne' and valeur in (select code from ancienne.personnes)")
    new.commit()
    new.execute("detach database ancienne")
    pb = new.execute("pragma foreign_key_check").fetchall()
    ok = new.execute("pragma integrity_check").fetchone()[0]
    new.close()
    if pb or ok != "ok":
        os.remove(tmp)
        raise RuntimeError(f"contrôle après conversion : {len(pb)} lien(s) cassé(s), intégrité {ok}")
    for ext in ("-wal", "-shm"):
        if os.path.exists(path + ext):
            os.remove(path + ext)
    os.replace(tmp, path)
    rapport.append(f"{len(tables)} tables recopiées sans les colonnes « code » ; {n_j} lignes du journal traduites en id.")
    return "\n".join(rapport)
