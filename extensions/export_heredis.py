# -*- coding: utf-8 -*-
"""
Extension : export vers Heredis (.hmwz).
Menu Exporter > « Exporter vers Heredis (.hmwz, ordinateur et mobile)… ».

Heredis pour Android (et iOS) n'ouvre que ses propres fichiers .hmwz. Un .hmwz est un zip :
    <Nom>.hmw/<Nom>.heredis     (une base SQLite au format Heredis, version 804 = Heredis 2022)
    <Nom>.hmw/Media/...         (les photos, facultatif)
Le fichier est fabriqué à partir de « heredis/modele_vide.heredis » : la structure d'un vrai fichier Heredis, vidée
de toutes ses données (tables, index et déclencheurs de Heredis gardés tels quels). Les déclencheurs de Heredis
calculent eux-mêmes une partie des champs (nombre d'unions, événement principal…) ; le reste est recalculé à la fin.

Ce qui part : les personnes (de l'arbre seulement, ou aussi les témoins, maires…), leurs noms et prénoms, les unions
(mari, femme, enfants), les événements avec date, heure, lieu, subdivision (rue, hameau…), âge et détail en note,
les métiers, les sépultures, les numéros sosa, les sources (avec la transcription de l'acte) et les témoins des
actes. Ce qui ne part pas (encore) : les photos.
Lecture seule sur la base de l'appli.
"""
import os
import json
import re
import uuid
import math
import shutil
import sqlite3
import zipfile
import datetime
import tempfile
import unicodedata

EXTENSION = {
    "nom": "Export Heredis",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Menu Exporter > Exporter vers Heredis (.hmwz) : fichier natif pour Heredis ordinateur, Android et iOS.",
}
MODELE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "heredis", "modele_vide.heredis")

# type de l'appli -> code EventType de Heredis (les autres : 15 « Événement » avec un titre)
CODES = {"Naissance": 4, "Inhumation": 6, "Baptême": 8, "Décès": 12, "Naturalisation": 18, "Métier": 23,
         "Domicile": 30, "Première communion": 32, "Mariage": 61, "Domicile du couple": 64}
NOMS_CODES = {4: "NAISSANCE", 6: "INHUMATION", 8: "BAPTEME", 12: "DECES", 15: "EVENEMENT", 18: "NATURALISATION",
              23: "PROFESSION", 30: "DOMICILE", 32: "PREMIERE COMMUNION", 61: "MARIAGE", 64: "DOMICILE DU COUPLE"}
SEXE = {"H": 109, "F": 102}          # 'm', 'f' ; inconnu = 63 ('?')
MOIS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
SANS_DATE = 100000000000.0           # valeur de Heredis pour « pas de date »


def ucd(s):
    """Forme de tri de Heredis : majuscules, sans accents, tirets remplacés par des espaces."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return s.upper().replace("-", " ").strip()


def jdn(y, m, d):
    a = (14 - m) // 12
    y2, m2 = y + 4800 - a, m + 12 * a - 3
    return d + (153 * m2 + 2) // 5 + 365 * y2 + y2 // 4 - y2 // 100 + y2 // 400 - 32045


def date_tri(dged, heure=""):
    """Date GEDCOM -> DateTri de Heredis (jour julien × 1440, + minutes) et jour de l'année."""
    s = (dged or "").strip()
    if not s:
        return 0.0, 0
    mod = ""
    m = re.match(r"^(ABT|CAL|EST|BEF|AFT|FROM|TO|BET)\s+(.*)$", s)
    if m:
        mod, s = m.group(1), m.group(2)
        s = re.split(r"\s+(AND|TO)\s+", s)[0]
    m = re.fullmatch(r"(\d{1,2}) ([A-Z]{3}) (\d{3,4})", s)
    m2 = re.fullmatch(r"([A-Z]{3}) (\d{3,4})", s)
    m3 = re.fullmatch(r"(\d{3,4})", s)
    try:
        if m and m.group(2) in MOIS:
            y, mo, d = int(m.group(3)), MOIS.index(m.group(2)) + 1, int(m.group(1))
            v = jdn(y, mo, d)
            # jour de l'année compté sur une année bissextile (comme Heredis : le 28 août = 241)
            jour = (datetime.date(2000, mo, min(d, 29 if mo == 2 else d)) - datetime.date(2000, 1, 1)).days + 1
        elif m2 and m2.group(1) in MOIS:
            y, mo = int(m2.group(2)), MOIS.index(m2.group(1)) + 1
            v, jour = jdn(y, mo, 1), 0
            if mod == "AFT":
                v = jdn(y + (mo == 12), mo % 12 + 1, 1) - 1
        elif m3:
            y = int(m3.group(1))
            v, jour = jdn(y, 1, 1), 0
            if mod == "AFT":
                v = jdn(y + 1, 1, 1) - 1
        else:
            return 0.0, 0
    except ValueError:
        return 0.0, 0
    t = v * 1440.0
    hm = re.fullmatch(r"(\d{1,2}):(\d{2})", heure or "")
    if hm and jour:
        t += int(hm.group(1)) * 60 + int(hm.group(2))
    if mod == "BEF":
        t -= 0.1
    elif mod == "AFT":
        t += 1439.9 if not (m2 or m3) else 0.0
    return t, jour


def heure_ged(h):
    """« midi », « 13 h », « 10 h 30 », « 4 h du matin » -> « HH:MM »."""
    h = (h or "").lower().strip()
    if not h:
        return ""
    if h.startswith("midi"):
        return "12:00"
    if h.startswith("minuit"):
        return "00:00"
    m = re.match(r"(\d{1,2})\s*(?:h|:)\s*(\d{1,2})?", h)
    if not m:
        return ""
    hh, mm = int(m.group(1)), int(m.group(2) or 0)
    if ("soir" in h or "relevée" in h or "après" in h) and hh < 12:
        hh += 12
    return f"{hh:02d}:{mm:02d}" if hh < 24 and mm < 60 else ""


def rtf(texte):
    """Petit RTF comme celui de Heredis (texte brut, accents en \\uN?)."""
    out = []
    for ch in texte or "":
        if ch in "\\{}":
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\par ")
        elif ch == "\t":
            out.append("\\tab ")
        elif ord(ch) > 127:
            out.append(f"\\u{ord(ch) if ord(ch) < 32768 else ord(ch) - 65536}?")
        else:
            out.append(ch)
    return ("{\\rtf1\\fbidis\\ansi\\ansicpg0\\uc1\\deff0\\deflang0\\deflangfe0{\\fonttbl{\\f0\\fnil Arial;}}{\\colortbl;}\r\n"
            "\r\n\r\n\\pard\\fi0\\li0\\ql\\ri0\\sb0\\sa0\\itap0 \\plain \\f0\\fs20 " + "".join(out) + "\\par}\r\n")


class _Ecrivain:
    def __init__(self, con):
        self.c = con
        self.next = 1
        self.now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.cache = {}

    def nouvel_id(self):
        i = self.next
        self.next += 1
        return i

    def ins(self, table, **v):
        if "CodeID" not in v and table not in ("IndividusUnions", "LiensProfessionsIndi", "NumerosSosa", "IndividusFullText",
                                              "NotesFullText", "OrdreEnfants", "OrdreUnions"):
            v["CodeID"] = self.nouvel_id()
        cols = [r[1] for r in self.c.execute(f'pragma table_info("{table}")')]
        if "DateCreation" in cols:
            v.setdefault("DateCreation", self.now)
        if "DateModification" in cols:
            v.setdefault("DateModification", self.now)
        k = list(v)
        self.c.execute(f'insert into "{table}" ({",".join(k)}) values ({",".join("?" * len(k))})', [v[x] for x in k])
        return v.get("CodeID")

    def unique(self, table, cle, **v):
        """Une seule ligne par valeur (noms, prénoms, lieux, métiers, sources…)."""
        if (table, cle) not in self.cache:
            self.cache[(table, cle)] = self.ins(table, **v)
        return self.cache[(table, cle)]

    def note(self, texte):
        texte = (texte or "").strip()
        if not texte:
            return None
        nid = self.ins("Notes", Note=texte, NoteRTF=rtf(texte), Private=0)
        self.c.execute("insert into NotesFullText (XrefNote, NoteUCD) values (?, ?)", (nid, ucd(texte)))
        return nid


def _lieux(con):
    """lieu_id (texte) -> dict(ville, code, dep, reg, pays, sub, lat, lon, cle)."""
    L = {str(r[0]): tuple(r)[1:] for r in con.execute(
        "select l.id, l.nom, t.libelle, l.parent_id, l.code_insee, l.latitude, l.longitude "
        "from lieux l left join types_lieux t on t.id = l.type_lieu_id")}
    res = {}
    for lid in L:
        chaine, x, vus = [], lid, set()
        while x in L and x not in vus:
            vus.add(x)
            chaine.append((x,) + L[x])
            x = str(L[x][2]) if L[x][2] is not None else None
        c = dict(ville=None, code="", dep="", reg="", pays="", sub=[], lat=None, lon=None, slat=None, slon=None)
        for (i, nom, typ, _p, insee, lat, lon) in chaine:
            if typ == "pays":
                c["pays"] = c["pays"] or nom
            elif typ == "région":
                c["reg"] = c["reg"] or nom
            elif typ in ("département", "district"):
                c["dep"] = c["dep"] or nom
            elif typ in ("arrondissement", "commune") and c["ville"] is None:
                c["ville"], c["code"] = nom, insee or ""
                c["lat"], c["lon"] = lat, lon
            elif typ == "commune":
                c["code"] = c["code"] or insee or ""
            elif c["ville"] is None:
                c["sub"].append(nom)
                if c["slat"] is None and lat is not None:
                    c["slat"], c["slon"] = lat, lon
        if c["ville"] is None:
            c["ville"] = c["sub"].pop(0) if c["sub"] else ""
            c["lat"], c["lon"] = c["slat"], c["slon"]
        c["sub"] = " ".join(c["sub"])
        res[lid] = c
    return res


PHOTOS_PERSONNES = os.path.join("photos", "Photos nommées")   # dans le dossier des actes (SOURCE/PRINCIPAL)
PHOTOS_UNIONS = os.path.join("photos", "UNION")
IMAGES = (".jpg", ".jpeg", ".png", ".gif", ".bmp")


def _outils_noms():
    try:
        import portraits
    except ImportError:
        from extensions import portraits
    return portraits.norm, portraits.proche, portraits.MOTS_VIDES


def _racine_actes(app):
    inv = getattr(app, "inventaire", None)
    if inv:
        return inv.root()
    return os.path.normpath(app.setting("actes_dossier", os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "SOURCE", "PRINCIPAL")))


def trouver_photos(app, ok, racine=None):
    """Photos des personnes (Photos nommées) et des couples (UNION), d'après le nom du fichier.
    Renvoie (personnes {pid: [fichiers]}, unions {uid: [fichiers]}, non_reliees [fichiers])."""
    m = app.m
    norm, proche, vides = _outils_noms()
    gens = []
    for pid in ok:
        p = m.P[pid]
        sn = [t for t in norm(p["nom"]) if len(t) >= 2]
        pn = [t for t in norm(p["prenoms"]) if t.isalpha() and len(t) >= 2]
        if sn and pn:
            gens.append((pid, sn, pn))

    def qui(fichier, souple=False):
        """souple (photos de couples) : un prénom quelconque suffit, orthographe proche admise (Elisabeth/Elizabeth)."""
        toks = [t for t in norm(os.path.splitext(os.path.basename(fichier))[0]) if t.isalpha() and t not in vides]
        res = []
        for pid, sn, pn in gens:
            if not any(proche(t, s) for t in toks for s in sn):
                continue
            if pn[0] in toks or (souple and any(proche(t, x) for t in toks for x in pn)):
                sc = 10 + sum(1 for x in pn if x in toks)
                if len(pn) > 1 and any(toks[k:k + 2] == pn[:2] for k in range(len(toks))):
                    sc += 0.5
                res.append((pid, sc, tuple(sn)))
        best = {}
        for pid, sc, sn in res:                       # par nom de famille, celui qui a le plus de prénoms en commun
            best.setdefault(sn, []).append((sc, pid))
        return [pid for l in best.values() for sc, pid in l if sc == max(s for s, _ in l)]

    def images(d):
        try:
            return sorted(os.path.join(d, f) for f in os.listdir(d)
                          if f.lower().endswith(IMAGES) and os.path.isfile(os.path.join(d, f)))
        except OSError:
            return []

    racine = racine or _racine_actes(app)
    try:
        choix = json.loads(app.setting("portraits_choix", "{}") or "{}")
        exclus = json.loads(app.setting("portraits_exclus", "{}") or "{}")
    except Exception:
        choix, exclus = {}, {}
    couples = {}
    for uid, u in m.U.items():
        mb = [x["personne_id"] for x in (u.get("membres") or [])] or [x for x in (u.get("conjoint1_id"), u.get("conjoint2_id")) if x]
        couples[uid] = set(mb)

    def union_de(f):
        l = set(qui(f, souple=True))
        cand = [uid for uid, mb in couples.items() if len(mb) >= 2 and mb <= l]
        if not cand and len(l) == 1:                     # un seul nom : son union, s'il n'en a qu'une
            cand = [uid for uid, mb in couples.items() if l <= mb and len(mb) >= 2]
        return cand[0] if len(cand) == 1 else None

    pers, unions, seules = {}, {}, []
    for f in images(os.path.join(racine, PHOTOS_PERSONNES)):
        l = [pid for pid in qui(f) if os.path.relpath(f, racine) not in exclus.get(pid, [])]
        if len(l) == 1:
            pers.setdefault(l[0], []).append(f)
        elif len(l) >= 2 and union_de(f):                # « DUPONT Jean MARTIN Marie.jpg » : photo du couple
            unions.setdefault(union_de(f), []).append(f)
        else:
            seules.append(f)
    for pid, l in pers.items():                          # la photo du médaillon de l'appli passe en premier
        c = (choix.get(pid) or {}).get("f")
        if c:
            l.sort(key=lambda f: os.path.normcase(os.path.relpath(f, racine)) != os.path.normcase(c))
    for f in images(os.path.join(racine, PHOTOS_UNIONS)):
        u = union_de(f)
        if u:
            unions.setdefault(u, []).append(f)
        else:
            seules.append(f)
    return pers, unions, seules


def _vignettes(paires):
    """Miniatures JPEG (320 px au plus), comme celles que Heredis range dans MediasVignette.
    paires = [(photo, miniature)]. Avec Pillow si présent, sinon avec Windows (System.Drawing)."""
    try:
        from PIL import Image, ImageOps
        for src, dst in paires:
            try:
                with Image.open(src) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((320, 320))
                    im.save(dst, "JPEG", quality=85)
            except Exception:
                pass
        return
    except ImportError:
        pass
    if os.name != "nt" or not paires:
        return
    import subprocess
    liste = os.path.join(os.path.dirname(paires[0][1]), "liste.txt")
    with open(liste, "w", encoding="utf-8") as fh:
        for src, dst in paires:
            fh.write(f"{src}\t{dst}\n")
    ps = (
        "Add-Type -AssemblyName System.Drawing; "
        f"foreach ($l in [IO.File]::ReadAllLines('{liste}', [Text.Encoding]::UTF8)) {{ "
        "$a = $l.Split(\"`t\"); try { $i = [Drawing.Image]::FromFile($a[0]); "
        "$k = [Math]::Min(1.0, 320.0 / [Math]::Max($i.Width, $i.Height)); "
        "$w = [int][Math]::Max(1, $i.Width * $k); $h = [int][Math]::Max(1, $i.Height * $k); "
        "$b = New-Object Drawing.Bitmap $w, $h; $g = [Drawing.Graphics]::FromImage($b); "
        "$g.InterpolationMode = 'HighQualityBicubic'; $g.DrawImage($i, 0, 0, $w, $h); "
        "$b.Save($a[1], [Drawing.Imaging.ImageFormat]::Jpeg); $g.Dispose(); $b.Dispose(); $i.Dispose() } catch {} }")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=300,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), capture_output=True)
    except Exception:
        pass


def exporter_heredis(app, chemin, avec_hors_arbre=False, avec_photos=True):
    """Écrit le .hmwz. Renvoie un bilan (dict)."""
    m, base = app.m, app.base
    con = base.con
    gdate = _gdate(app)
    nom_arbre = os.path.splitext(os.path.basename(chemin))[0]
    tmp = tempfile.mkdtemp()
    fichier = os.path.join(tmp, nom_arbre + ".heredis")
    shutil.copyfile(MODELE, fichier)
    h = sqlite3.connect(fichier)
    w = _Ecrivain(h)
    lieux = _lieux(con)

    # ---- qui part
    try:
        arbre = {str(r[0]) for r in con.execute(
            "select personne_id from personnes_roles pr join roles r on r.id = pr.role_id where r.libelle = 'arbre'")}
    except sqlite3.Error:
        arbre = set()
    if not arbre:
        arbre = {pid for pid, p in m.P.items() if p.get("branche") != "Témoins (hors arbre)"}
    qui = [pid for pid in m.P if avec_hors_arbre or pid in arbre]
    qui.sort(key=lambda x: (m.P[x]["sosa"] or 10 ** 9, int(x) if str(x).isdigit() else 0))
    ok = set(qui)

    # ---- personnes
    hid = {}
    for pid in qui:
        p = m.P[pid]
        nom = (p["nom"] or "").strip().upper() or "?"
        xnom = w.unique("Noms", nom, Nom=nom, NomTri=f"{nom}\t{nom}", NomUCD=ucd(nom), UppercaseByUser=0)
        prenoms = (p["prenoms"] or "").strip()
        metiers = []
        for f in p["faits"]:
            if f["type"] == "Métier" and f.get("detail") and f["detail"] not in metiers:
                metiers.append(f["detail"].strip())
        prof = ", ".join(metiers)
        note = "\n\n".join(x for x in [p.get("note") or ""] + ["Commentaire : " + (c["texte"] or "") for c in m.C.get(pid, [])] if x.strip())
        i = w.ins("Individus", XrefUnionParents=None, XrefPere=None, XrefMere=None, XrefNom=xnom, NomTri=f"{nom}\t{nom}",
                  Prenoms=prenoms, PrenomsUCD=ucd(prenoms), Profession=prof, ProfessionUCD=ucd(prof),
                  Sexe=SEXE.get(p["sexe"] or "", 63), Numero="", SansPosterite=0, Signature=0, Filiation=0, Marque=0,
                  Confidentiel=0, Secondaire=0, SansAlliance=0, Prefixe="", PrefixeUCD="", Suffixe="", SuffixeUCD="",
                  Surnom=p.get("surnom") or "", SurnomUCD=ucd(p.get("surnom")), Titre="", TitreUCD="",
                  FicheComplete=0, FicheCoherente=0, MainEventNaissanceTri=SANS_DATE, MainEventDecesTri=SANS_DATE,
                  AgeAuDecesTri=0.0, NombreUnions=0, NombreEnfants=0, NombreMedias=0, XrefNote=w.note(note),
                  NombreSources=0, PereIntrouvable=0, MereIntrouvable=0)
        hid[pid] = i
        h.execute("insert into IndividusFullText (XrefIndividu, PrenomsUCD, ProfessionUCD) values (?, ?, ?)",
                  (i, ucd(prenoms), ucd(prof)))
        for pr in prenoms.split():
            xp = w.unique("Prenoms", pr, Prenom=pr, PrenomUCD=ucd(pr), SexeDefaut=SEXE.get(p["sexe"] or "", 63),
                          UppercaseByUser=0)
            w.ins("LiensPrenoms", XrefIndividu=i, XrefPrenom=xp, Usuel=0)
        for mt in metiers:
            xm = w.unique("Professions", mt.lower(), NomProfession=mt, NomProfessionUCD=ucd(mt))
            h.execute("insert or ignore into LiensProfessionsIndi (XrefIndividu, XrefProfession) values (?, ?)", (i, xm))

    # ---- unions (une union de l'appli = une union Heredis ; les parents sans union en reçoivent une)
    hunion = {}
    def creer_union(a, b, uid=None):
        if a and b and m.P[a]["sexe"] == "F" and m.P[b]["sexe"] != "F":
            a, b = b, a
        if not a and b and m.P[b]["sexe"] == "H":
            a, b = b, None
        if a and not b and m.P[a]["sexe"] == "F":
            a, b = None, a
        divorce = uid and any(f["type"] == "Divorce" and f.get("union_id") == uid for f in m.F)
        x = w.ins("Unions", XrefEpoux=hid.get(a), XrefEpouse=hid.get(b), TypeUnion=3 if divorce else 0,
                  TypeUnionUCD="DIVORCE" if divorce else "MARIAGE", MainEventMariageTri=0.0, XrefMainEventMariage=None,
                  AgeUnionEpouxTri=0.0, AgeUnionEpouseTri=0.0, NombreEnfants=0, NombreMedias=0,
                  XrefNote=w.note(m.U[uid].get("note") if uid else ""))
        return x
    for uid, u in m.U.items():
        membres = [x["personne_id"] for x in (u.get("membres") or []) if x["personne_id"] in ok]
        if not membres:
            membres = [x for x in (u.get("conjoint1_id"), u.get("conjoint2_id")) if x in ok]
        if not membres:
            continue
        hunion[uid] = creer_union(membres[0], membres[1] if len(membres) > 1 else None, uid)
    par_couple = {}
    for uid, u in m.U.items():
        if uid in hunion:
            cles = [x for x in (u.get("conjoint1_id"), u.get("conjoint2_id")) if x in ok]
            par_couple.setdefault(frozenset(cles), hunion[uid])
    for pid in qui:
        p = m.P[pid]
        pe = p["pere_id"] if p["pere_id"] in ok else None
        me = p["mere_id"] if p["mere_id"] in ok else None
        if not pe and not me:
            continue
        cle = frozenset(x for x in (pe, me) if x)
        if cle not in par_couple:
            par_couple[cle] = creer_union(pe, me)
        h.execute("update Individus set XrefUnionParents=?, XrefPere=?, XrefMere=? where CodeID=?",
                  (par_couple[cle], hid.get(pe), hid.get(me), hid[pid]))

    # ---- sources (une source de l'appli = une source Heredis, avec la transcription de l'acte)
    src_faits = {}
    try:
        for fid, sid, titre, cote, texte in con.execute(
                "select fs.fait_id, fs.source_id, s.titre, s.cote, a.texte from faits_sources fs "
                "left join sources s on s.id = fs.source_id left join actes a on a.id = fs.acte_id"):
            src_faits.setdefault(str(fid), []).append((sid, titre or "", cote or "", texte or ""))
    except sqlite3.Error:
        pass

    def source(sid, titre, cote, texte):
        return w.unique("Sources", ("src", sid, titre), DateUtilisation=w.now, TypeSource=0, NatureActe=0, Certitude=0,
                        Private=0, Titre=titre, Document="", Cote=cote, Archivage="", Numero="", Auteur="", Email="",
                        Url="", DateGED="", TitreUCD=ucd(titre), DocumentUCD="", CoteUCD=ucd(cote), ArchivageUCD="",
                        NumeroUCD="", AuteurUCD="", DateTri=0.0, XrefRepository=None, XrefNote=None,
                        XrefNoteTranscription=w.note(texte))

    # ---- événements
    nb_ev = nb_src = nb_tem = 0
    def evenement(f, ind=None, uni=None, type_force=None):
        nonlocal nb_ev, nb_src, nb_tem
        t = type_force or f["type"] or "Événement"
        code = CODES.get(t, 15)
        if uni is not None and code not in (61, 64):
            code = 15
        if ind is not None and code in (61, 64):
            code = 15
        titre = "" if code != 15 else t
        if code == 23:
            titre = f.get("detail") or ""
        dged = gdate(f.get("date"))
        hg = heure_ged(f.get("heure"))
        tri, jour = date_tri(dged, hg)
        lid = str(f.get("lieu_id") or "")
        xl = xs = None
        if lid in lieux:
            L = lieux[lid]
            xl = w.unique("Lieux", ("lieu", L["ville"], L["dep"], L["pays"]), CodeLieu=L["code"], Ville=L["ville"],
                          Departement=L["dep"], Region=L["reg"], Pays=L["pays"], CodeLieuUCD=ucd(L["code"]),
                          VilleUCD=ucd(L["ville"]), DepartementUCD=ucd(L["dep"]), RegionUCD=ucd(L["reg"]),
                          PaysUCD=ucd(L["pays"]), UppercaseByUser=0, Latitude=L["lat"], Longitude=L["lon"],
                          DateUtilisation=w.now)
            if L["sub"]:
                xs = w.unique("Subdivisions", ("sub", xl, L["sub"]), Titre=L["sub"], TitreUCD=ucd(L["sub"]),
                              Latitude=2000000.0, Longitude=2000000.0, XrefLieu=xl)
        elif f.get("lieu"):
            xl = w.unique("Lieux", ("texte", f["lieu"]), CodeLieu="", Ville=f["lieu"], Departement="", Region="", Pays="",
                          CodeLieuUCD="", VilleUCD=ucd(f["lieu"]), DepartementUCD="", RegionUCD="", PaysUCD="",
                          UppercaseByUser=0, Latitude=None, Longitude=None, DateUtilisation=w.now)
        det = [x for x in ((f.get("adresse") or "").strip(), (f.get("detail") or "").strip() if code != 23 else "") if x]
        e = w.ins("Evenements", EventType=code, XrefLieu=xl, DateTri=tri, DateGed=dged, TimeGed=hg, JourDeLAnnee=jour,
                  XrefSubdivision=xs, Titre=titre, TitreUCD=ucd(titre), TriTitreUCD=ucd(titre) or NOMS_CODES[code],
                  TriTypeUCD=NOMS_CODES[code], ShowInTypesList=1, AgeSurActe=re.sub(r"\s*ans?$", "", f.get("age") or ""),
                  AgeLui="", AgeElle="", Cause="", CauseUCD="", RechercheActe=0, Private=0, NombreMedias=0,
                  NombreTemoins=0, NombreSources=0, XrefNote=w.note("\n".join(det)), Shared=0,
                  XrefIndividuProprio=ind, XrefUnionProprio=uni)
        nb_ev += 1
        for (sid, titre_s, cote, texte) in src_faits.get(str(f.get("id")), []):
            xs_ = source(sid, titre_s, cote, texte)
            w.ins("LiensSourceEvenement", XrefSource=xs_, XrefEvenement=e, Citation="", Private=0, Quality_Source=0,
                  Quality_Info=0, Quality_Evidence=0, XrefNote=None, XrefNoteTranscription=None)
            nb_src += 1
        for pa in m.PF.get(str(f.get("id")), []):
            if pa["personne_id"] in hid:
                com = ", ".join(x for x in (pa.get("metier"), pa.get("domicile"), pa.get("lien"), pa.get("note")) if x)
                w.ins("LienIndividuEvenement", XrefEvenement=e, XrefIndividuOrig=hid[pa["personne_id"]],
                      TypeLienIndividu=107, Commentaire=com, Age=re.sub(r"\s*ans?$", "", pa.get("age") or ""),
                      Titre=(pa.get("role") or "témoin").capitalize())
                nb_tem += 1
        return e

    for pid in qui:
        p = m.P[pid]
        for f in p["faits"]:
            if f["personne_id"] != pid or f["type"] == "Note":
                continue
            if f["type"] == "Métier" and not (f.get("date") or f.get("lieu")):
                continue                                    # métier sans date ni lieu : déjà dans la fiche
            evenement(f, ind=hid[pid])
        for r in m.S.get(pid, []):                         # sépultures -> inhumation
            emp = ", ".join(x for x in (r.get("cimetiere"), f"division {r['division']}" if r.get("division") else "",
                                        f"ligne {r['ligne']}" if r.get("ligne") else "",
                                        f"tombe n° {r['numero']}" if r.get("numero") else "",
                                        f"concession {r['concession']}" if r.get("concession") else "") if x)
            evenement(dict(id=None, type="Inhumation", date=r.get("date_inhumation"), lieu=r.get("commune"),
                           lieu_id=r.get("lieu_id"), adresse=emp, detail=r.get("note") or ""), ind=hid[pid])
    for uid, xu in hunion.items():
        for f in m.F:
            if f.get("union_id") == uid and not f.get("personne_id"):
                if f["type"] == "Divorce" or f["type"] not in ("Mariage", "Domicile du couple"):
                    evenement(f, uni=xu, type_force=f["type"])
                else:
                    evenement(f, uni=xu)

    # ---- sosa
    un = next((pid for pid in qui if m.P[pid]["sosa"] == 1), None)
    for pid in qui:
        s = m.P[pid]["sosa"]
        if s and un:
            h.execute("insert into NumerosSosa (XrefIndividu, Multiple, Generation, XrefDeCujus, SosaNumStr, FirstSosaNumStr) "
                      "values (?, 0, ?, ?, ?, ?)", (hid[pid], int(math.log2(s)) + 1, hid[un], str(s), str(s)))

    # ---- photos (rangées dans le zip sous <nom>.hmw/Media/#<CodeID>/<fichier>, comme Heredis)
    medias = []                                           # (CodeID, fichier)
    ph_pers, ph_unions, ph_seules = ({}, {}, []) if not avec_photos else trouver_photos(app, ok)
    deja = {}

    def media(f):
        if f in deja:
            return deja[f]
        st = os.stat(f)
        nom_f = os.path.basename(f)
        chem = f.replace("\\", "/")
        x = w.ins("Medias", DateModifFile=datetime.datetime.utcfromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                  DateUtilisation=w.now, FilePath=chem, FilePathUCD=chem.upper(), FileName=nom_f,
                  FileNameUCD=nom_f.upper(), DateGed="", DateTri=0.0, Private=0, FileSize=st.st_size, Uploadable=100,
                  Hash=0, HashOriginal=0, XrefNote=None)
        deja[f] = x
        medias.append((x, f))
        return x
    nb_ph = 0
    for pid, l in ph_pers.items():
        for k, f in enumerate(l):
            w.ins("LiensMediaIndividu", XrefMedia=media(f), Ordre=k, MediaPrincipal=1 if k == 0 else 0, XrefIndividu=hid[pid])
            nb_ph += 1
    nb_phu = 0
    for uid, l in ph_unions.items():
        if uid in hunion:
            for k, f in enumerate(l):
                w.ins("LiensMediaUnion", XrefMedia=media(f), Ordre=k, MediaPrincipal=1 if k == 0 else 0, XrefUnion=hunion[uid])
                nb_phu += 1
    if medias:
        vdir = os.path.join(tmp, "vignettes")
        os.makedirs(vdir, exist_ok=True)
        paires = [(f, os.path.join(vdir, f"{x}.jpg")) for x, f in medias]
        _vignettes(paires)
        for (x, f), (_s, v) in zip(medias, paires):
            if os.path.exists(v):
                with open(v, "rb") as fh:
                    h.execute("insert into MediasVignette (XrefMedia, Vignette) values (?, ?)", (x, fh.read()))

    # ---- champs calculés (comme Heredis)
    h.executescript("""
        UPDATE Individus SET MainEventNaissanceTri = COALESCE((SELECT DateTri FROM Evenements WHERE CodeID = Individus.XrefMainEventNaissance AND DateTri > 0), 100000000000.0);
        UPDATE Individus SET XrefMainEventDeces = (SELECT E.CodeID FROM Evenements E WHERE E.XrefIndividuProprio = Individus.CodeID AND E.EventType IN (12, 6) ORDER BY (E.DateTri = 0.0), E.EventType DESC, E.DateTri LIMIT 1);
        UPDATE Individus SET MainEventDecesTri = COALESCE((SELECT DateTri FROM Evenements WHERE CodeID = Individus.XrefMainEventDeces AND DateTri > 0), 100000000000.0);
        UPDATE Individus SET AgeAuDecesTri = CASE WHEN MainEventNaissanceTri < 100000000000.0 AND MainEventDecesTri < 100000000000.0 THEN MainEventDecesTri - MainEventNaissanceTri ELSE 0.0 END;
        UPDATE Individus SET NombreEnfants = (SELECT count(*) FROM Individus E WHERE E.XrefPere = Individus.CodeID OR E.XrefMere = Individus.CodeID);
        UPDATE Unions SET NombreEnfants = (SELECT count(*) FROM Individus E WHERE E.XrefUnionParents = Unions.CodeID);
        UPDATE Unions SET MainEventMariageTri = COALESCE((SELECT DateTri FROM Evenements WHERE CodeID = Unions.XrefMainEventMariage), 0.0);
        UPDATE Unions SET AgeUnionEpouxTri = CASE WHEN MainEventMariageTri > 0 AND (SELECT MainEventNaissanceTri FROM Individus WHERE CodeID = XrefEpoux) < 100000000000.0 THEN MainEventMariageTri - (SELECT MainEventNaissanceTri FROM Individus WHERE CodeID = XrefEpoux) ELSE 0.0 END;
        UPDATE Unions SET AgeUnionEpouseTri = CASE WHEN MainEventMariageTri > 0 AND (SELECT MainEventNaissanceTri FROM Individus WHERE CodeID = XrefEpouse) < 100000000000.0 THEN MainEventMariageTri - (SELECT MainEventNaissanceTri FROM Individus WHERE CodeID = XrefEpouse) ELSE 0.0 END;
        UPDATE Individus SET NombreSources = (SELECT count(*) FROM LiensSourceEvenement L JOIN Evenements E ON E.CodeID = L.XrefEvenement WHERE E.XrefIndividuProprio = Individus.CodeID);
    """)
    guid = str(uuid.uuid4()).upper()
    for k, v in (("NextID", str(w.next)), ("GUID", guid), ("DateCreation", w.now), ("DateModification", w.now),
                 ("Num1Sosa", str(hid.get(un, "")))):
        h.execute("update Informations set Value=? where Key=?", (v, k))
    h.execute("update Preferences set GUID=?", (guid,))
    h.commit()
    integ = h.execute("pragma integrity_check").fetchone()[0]
    bilan = dict(personnes=len(hid), unions=h.execute("select count(*) from Unions").fetchone()[0], evenements=nb_ev,
                 lieux=h.execute("select count(*) from Lieux").fetchone()[0], sources=nb_src, temoins=nb_tem,
                 photos=nb_ph, photos_unions=nb_phu, non_reliees=[os.path.basename(f) for f in ph_seules],
                 integrite=integ)
    h.close()
    if integ != "ok":
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError("le fichier Heredis fabriqué est abîmé : " + integ)
    with zipfile.ZipFile(chemin, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(fichier, f"{nom_arbre}.hmw/{nom_arbre}.heredis")
        for x, f in medias:                               # les photos sont déjà compressées : rangées telles quelles
            z.write(f, f"{nom_arbre}.hmw/Media/#{x}/{os.path.basename(f)}", compress_type=zipfile.ZIP_STORED)
    shutil.rmtree(tmp, ignore_errors=True)
    return bilan


def _gdate(app):
    """La conversion de date de l'export GEDCOM (même résultat dans les deux exports)."""
    try:
        import export_gedcom
    except ImportError:
        from extensions import export_gedcom
    return lambda d: export_gedcom.gdate(d, app.fdate)


def setup(app):
    from tkinter import filedialog, messagebox

    def menu():
        dossier = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        p = filedialog.asksaveasfilename(title="Exporter vers Heredis", defaultextension=".hmwz", initialdir=dossier,
                                         initialfile=datetime.datetime.now().strftime("%Y%m%d") + " genealogie.hmwz",
                                         filetypes=[("Heredis", "*.hmwz")])
        if not p:
            return
        hors = messagebox.askyesno("Exporter vers Heredis",
                                   "Mettre aussi les personnes HORS ARBRE (témoins, maires, déclarants…) ?\n\n"
                                   "Non : seulement les personnes de l'arbre (conseillé).\n"
                                   "Les témoins qui sont de la famille sont reliés à leurs actes dans les deux cas.")
        try:
            b = exporter_heredis(app, p, avec_hors_arbre=hors)
        except Exception as e:
            messagebox.showerror("Exporter vers Heredis", f"L'export a échoué :\n{e}")
            return
        messagebox.showinfo("Exporter vers Heredis",
                            f"Fichier créé : {p}\n\n{b['personnes']} personnes, {b['unions']} unions, {b['evenements']} "
                            f"événements, {b['lieux']} lieux, {b['sources']} sources, {b['temoins']} témoins, "
                            f"{b['photos']} photos de personnes, {b['photos_unions']} photos d'unions.\n\n"
                            + (f"Photos non reliées (nom de fichier à revoir) : {', '.join(b['non_reliees'])}\n\n"
                               if b['non_reliees'] else "") +
                            "Téléphone : envoie-toi ce fichier (mail, Drive…), puis dans Heredis : Ouvrir un fichier.\n"
                            "Ordinateur : Heredis > Fichier > Ouvrir.")

    app.add_menu_command("Exporter vers Heredis (.hmwz, ordinateur et mobile)…", menu, menu="exporter")
