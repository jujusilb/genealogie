# -*- coding: utf-8 -*-
"""Export de la base au format GEDCOM 5.5.1 (lisible par Heredis, Geneanet, Ancestry, Gramps…).

Ajoute « Exporter en GEDCOM (Heredis, Geneanet…)… » dans le menu Fichier.
"""
import os
import re
import zipfile
import datetime
from tkinter import filedialog, messagebox

EXTENSION = {
    "nom": "Export GEDCOM",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Menu Fichier > Exporter en GEDCOM : fichier pour Heredis, Geneanet, Ancestry, Gramps…",
}


def setup(app):
    def exporter_menu():
        dossier = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # à côté du dossier APPLI
        p = filedialog.asksaveasfilename(title="Exporter en GEDCOM", defaultextension=".ged", initialdir=dossier,
                                         initialfile=datetime.datetime.now().strftime("%Y%m%d") + "_genealogie.ged",
                                         filetypes=[("GEDCOM", "*.ged")])
        if not p:
            return
        perso = messagebox.askyesno("Exporter en GEDCOM",
                                    "Mettre aussi tes COMMENTAIRES et tes RÉCITS corrigés dans le fichier (en notes) ?\n\n"
                                    "Oui : pour Heredis ou pour toi.\nNon : si tu veux le publier (Geneanet…) ou l'envoyer.")
        bilan = exporter(app.m, p, app.fdate, inclure_perso=perso)
        messagebox.showinfo("Exporter en GEDCOM",
                            f"Fichier créé :\n{p}\n\n{bilan['personnes']} personnes, {bilan['familles']} familles, "
                            f"{bilan['renseignements']} renseignements.\n\n"
                            "Heredis : Fichier > Importer > GEDCOM (crée un nouveau dossier : ton arbre actuel n'est pas touché).\n"
                            "Geneanet : Mon arbre > Importer un fichier GEDCOM.")

    app.add_menu_command("Exporter en GEDCOM (Heredis, Geneanet…)…", exporter_menu, menu="exporter")

    def exporter_gedzip_menu():
        dossier = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        p = filedialog.asksaveasfilename(title="Exporter en GEDZIP (GEDCOM + images des actes)", defaultextension=".gdz",
                                         initialdir=dossier, initialfile=datetime.datetime.now().strftime("%Y%m%d") + "_genealogie.gdz",
                                         filetypes=[("GEDZIP", "*.gdz"), ("Zip", "*.zip")])
        if not p:
            return
        perso = messagebox.askyesno("Exporter en GEDZIP", "Mettre aussi tes COMMENTAIRES et tes RÉCITS corrigés (en notes) ?")
        app.config(cursor="watch")
        app.update()
        try:
            bilan = exporter_gedzip(app, p, inclure_perso=perso)
        finally:
            app.config(cursor="")
        messagebox.showinfo("Exporter en GEDZIP",
                            f"Fichier créé :\n{p}\n\n{bilan['personnes']} personnes, {bilan['familles']} familles, "
                            f"{bilan['renseignements']} renseignements,\n{bilan['images']} images (dont {bilan['photos']} photos "
                            f"des personnes et des couples, {bilan['photos_rattachees']} rattachées à leur fiche), {bilan['textes']} transcriptions "
                            f"({bilan['mo']} Mo).\n\nPour l'ouvrir sur un autre ordinateur : installer l'appli, puis au premier "
                            "lancement choisir ce fichier (ou menu Importer > « Importer un arbre GEDCOM ou GEDZIP… »).")

    app.add_menu_command("Exporter en GEDZIP (GEDCOM + images des actes et transcriptions)…", exporter_gedzip_menu, menu="exporter")


IMAGES = (".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff", ".bmp", ".webp", ".pdf")


RE_MORCEAU = re.compile(r"(\s*\(\d+\)|[\s_-]*\d{1,2}|\s+(bis|suite|fin))+$", re.I)   # « … 2 », « … (3) », « … suite »


RE_HD = re.compile(r"(?i)(^|[\s_\-(])hd([\s_\-).]|$)")   # « naissance X HD FRAD029_….jpg »


def cle_acte(nom):
    """« Naissance DUPONT Jean 1862 (2) » et « naissance dupont jean HD FRAD… » -> même clé."""
    import unicodedata
    s = os.path.splitext(nom)[0]
    s = re.split(r"(?i)(?:^|[\s_\-(])hd(?:[\s_\-).]|$)", s)[0]
    s = re.sub(r"(?i)\s*\(recoll[ée]\)", "", s)
    s = RE_MORCEAU.sub("", s)
    s = re.sub(r"[\s_-]*\b1[5-9]\d\d\b\s*$", "", s)        # année en fin de nom
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s.lower()).split())


def remplacer_par_hd(images, racine_a, garder=()):
    """Dans un dossier où l'acte existe en HD (« … HD … »), on met la HD et on enlève les morceaux et le « (recollé) »
    du même acte, sauf les fichiers rattachés à un acte en base (« garder ») : l'appli en a besoin.
    Modifie images ; renvoie la liste des fichiers enlevés."""
    enleves = []
    dossiers = {}
    for rel in images:
        dossiers.setdefault(os.path.dirname(rel), []).append(rel)
    for d, rels in dossiers.items():
        try:
            fs = os.listdir(os.path.join(racine_a, d))
        except OSError:
            continue
        hd = {cle_acte(f): f for f in fs if RE_HD.search(os.path.splitext(f)[0]) and f.lower().endswith(IMAGES)}
        if not hd:
            continue
        for rel in rels:
            f = os.path.basename(rel)
            k = cle_acte(f)
            if k in hd and not RE_HD.search(os.path.splitext(f)[0]):
                images.setdefault(os.path.normpath(os.path.join(d, hd[k])), images[rel] + " (HD)")
                if rel not in garder:
                    del images[rel]
                    enleves.append(rel)
    return enleves


MOTS_UNION = ("mariage", "noces", "union", "couple", "fiancailles", "fiançailles")


def photos_des_personnes(app, racine_a):
    """Photos du médaillon et de l'onglet Photos (celles que l'extension Portraits rattache aux personnes, couples compris),
    les photos choisies pour les médaillons, et les photos de mariage / d'union des dossiers « photo ».
    -> {chemin relatif au dossier des sources: titre}"""
    import time
    res = {}
    port = getattr(app, "portraits", None)
    if port:
        if not port.pret:          # la recherche des photos tourne encore : on l'attend (2 minutes au plus)
            debut = time.time()
            while not port.pret and time.time() - debut < 120:
                app.update()
                time.sleep(0.05)
        noms = {}
        for pid, l in port.photos.items():
            for x in l:
                noms.setdefault(x["f"], []).append(app.m.nom(pid))
        for f, n in noms.items():
            res[os.path.normpath(os.path.relpath(f, racine_a))] = "Photo : " + ", ".join(n)
        try:
            import json
            for pid, c in json.loads(app.setting("portraits_choix", "{}") or "{}").items():
                if c.get("f") and not os.path.isabs(c["f"]):
                    res.setdefault(os.path.normpath(c["f"]), "Médaillon : " + app.m.nom(pid))
        except Exception:
            pass
    if racine_a and os.path.isdir(racine_a):
        for d, dirs, fs in os.walk(racine_a):
            dirs[:] = [x for x in dirs if not x.startswith("_")]   # _DOUBLONS, _A TRIER… : non
            rel_d = os.path.relpath(d, racine_a)
            if "photo" not in rel_d.lower():
                continue
            for f in fs:
                if f.lower().endswith(IMAGES[:-1]) and (any(m in f.lower() for m in MOTS_UNION)
                                                       or os.path.basename(d).lower() in ("union", "unions", "mariage", "mariages")):
                    res.setdefault(os.path.normpath(os.path.join(rel_d, f)), "Photo d'union : " + os.path.splitext(f)[0])
    return res


def exporter_gedzip(app, chemin, inclure_perso=True):
    """GEDZIP = un zip avec « gedcom.ged » et les fichiers qu'il cite : images des actes (dossier ACTES, mêmes chemins que
    dans le dossier des sources) et transcriptions (dossier TRANSCRIPTIONS). Seules les images utilisées sont mises :
    celles des actes en base, des sépultures, celles qui ont une transcription, et les photos des personnes et des couples
    (médaillons, onglet Photos, photos de mariage)."""
    import tempfile
    vis = getattr(app, "visionneuse", None)
    racine_a = vis.ch.actes() if vis else os.path.normpath(app.setting("actes_dossier", ""))
    racine_t = vis.ch.transcriptions() if vis else os.path.normpath(app.setting("transcriptions_dossier", ""))
    images = {}   # chemin relatif -> titre
    for r in app.base.q("select af.fichier, a.titre from actes_fichiers af join actes a on a.id=af.acte_id where af.fichier is not null"):
        images[os.path.normpath(r["fichier"])] = r["titre"] or ""
    for r in app.base.q("select fichier from sepultures_fichiers"):
        images.setdefault(os.path.normpath(r["fichier"]), "Sépulture")
    textes = []
    if racine_t and os.path.isdir(racine_t):
        for d, dirs, fs in os.walk(racine_t):
            dirs[:] = [x for x in dirs if not x.startswith("_")]
            for f in fs:
                if f.lower().endswith(".txt") and not f.startswith("_"):
                    rel = os.path.relpath(os.path.join(d, f), racine_t)
                    textes.append(rel)
                    base_img = os.path.join(racine_a, os.path.splitext(rel)[0])
                    for ext in IMAGES + tuple(e.upper() for e in IMAGES):
                        if os.path.isfile(base_img + ext):
                            images.setdefault(os.path.normpath(os.path.splitext(rel)[0] + ext), os.path.splitext(f)[0])
                            break
    # actes en plusieurs morceaux : on ajoute aussi l'image recollée (« <racine> (recollé).jpg », même dossier)
    for rel, t in list(images.items()):
        d, f = os.path.split(rel)
        racine = RE_MORCEAU.sub("", os.path.splitext(f)[0]).strip()
        if racine and "recoll" not in f.lower():
            r2 = os.path.join(d, racine + " (recollé).jpg")
            if os.path.isfile(os.path.join(racine_a, r2)):
                images.setdefault(os.path.normpath(r2), (t or racine) + " (recollé)")
    # et tous les autres actes recollés, même pas encore en base ni transcrits
    if racine_a and os.path.isdir(racine_a):
        for d, dirs, fs in os.walk(racine_a):
            dirs[:] = [x for x in dirs if not x.startswith("_")]
            for f in fs:
                if f.lower().endswith(" (recollé).jpg"):
                    rel = os.path.normpath(os.path.relpath(os.path.join(d, f), racine_a))
                    images.setdefault(rel, os.path.splitext(f)[0])
    remplaces = remplacer_par_hd(images, racine_a, garder={os.path.normpath(r["fichier"]) for r in app.base.q(
        "select fichier from actes_fichiers where fichier is not null")})
    n_photos = len(images)
    for rel, t in photos_des_personnes(app, racine_a).items():
        images.setdefault(rel, t)
    # photos nommées et photos d'unions : chacune rattachée à sa fiche (elles restent aussi dans les documents)
    try:
        import export_heredis
    except ImportError:
        from extensions import export_heredis
    ph_pers, ph_unions, _seules = export_heredis.trouver_photos(app, list(app.m.P), racine=racine_a)
    rattache = {}
    for cle, d in (("P", ph_pers), ("U", ph_unions)):
        for x, l in d.items():
            for fch in l:
                rel = os.path.normpath(os.path.relpath(fch, racine_a))
                images.setdefault(rel, ("Photo : " if cle == "P" else "Photo d'union : ") + os.path.splitext(os.path.basename(fch))[0])
                rattache.setdefault("ACTES/" + rel.replace(os.sep, "/"), []).append((cle, x))
    n_photos = len(images) - n_photos
    presentes = {rel: t for rel, t in images.items() if os.path.isfile(os.path.join(racine_a, rel))}
    ordre = {os.path.normcase(os.path.normpath(f)): i for l in list(ph_pers.values()) + list(ph_unions.values())
             for i, f in enumerate(l)}
    medias = [("ACTES/" + rel.replace(os.sep, "/"), t) for rel, t in
              sorted(presentes.items(), key=lambda x: (ordre.get(os.path.normcase(os.path.join(racine_a, x[0])), 99), x[0]))]
    medias += [("TRANSCRIPTIONS/" + rel.replace(os.sep, "/"), "Transcription") for rel in sorted(textes)]
    tmp = tempfile.NamedTemporaryFile(suffix=".ged", delete=False)
    tmp.close()
    try:
        bilan = exporter(app.m, tmp.name, app.fdate, inclure_perso=inclure_perso, medias=medias, photos_de=rattache)
        en_cours = chemin + ".en_cours"
        with zipfile.ZipFile(en_cours, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(tmp.name, "gedcom.ged")
            # copie COMPLÈTE de la base (témoins, détails, sépultures, réglages…) : l'appli la reprend telle quelle à
            # l'import ; les autres logiciels l'ignorent et lisent gedcom.ged
            app.base.commit()
            z.writestr("base/genealogie.sql", "\n".join(app.base.con.iterdump()) + "\n")
            for rel in sorted(presentes):
                z.write(os.path.join(racine_a, rel), "ACTES/" + rel.replace(os.sep, "/"), compress_type=zipfile.ZIP_STORED)
            for rel in sorted(textes):
                z.write(os.path.join(racine_t, rel), "TRANSCRIPTIONS/" + rel.replace(os.sep, "/"))
        os.replace(en_cours, chemin)
    finally:
        os.remove(tmp.name)
    bilan.update(photos_rattachees=sum(len(v) for v in rattache.values()), photos=n_photos, images=len(presentes), textes=len(textes), mo=round(os.path.getsize(chemin) / 2 ** 20))
    return bilan


MOIS_G = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

# type de renseignement -> (balise GEDCOM, "valeur" = le détail va sur la ligne de la balise)
TAGS = {"Naissance": "BIRT", "Baptême": "BAPM", "Décès": "DEAT", "Inhumation": "BURI", "Métier": "OCCU",
        "Domicile": "RESI", "Domicile du couple": "RESI", "Recensement": "CENS", "Naturalisation": "NATU",
        "Première communion": "FCOM", "Mariage": "MARR", "Divorce": "DIV", "Crémation": "CREM",
        "Testament": "WILL", "Émigration": "EMIG", "Immigration": "IMMI", "Confirmation": "CONF",
        "Contrat de mariage": "MARC", "Publication des bans": "MARB", "Fiançailles": "ENGA"}
TAGS_FAMILLE = {"MARR", "DIV", "MARC", "MARB", "ENGA"}


def _gdate_simple(s):
    s = s.strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{3,4})", s)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{int(m.group(1))} {MOIS_G[int(m.group(2)) - 1]} {m.group(3)}"
    m = re.fullmatch(r"(\d{1,2})/(\d{3,4})", s)
    if m and 1 <= int(m.group(1)) <= 12:
        return f"{MOIS_G[int(m.group(1)) - 1]} {m.group(2)}"
    if re.fullmatch(r"\d{3,4}", s):
        return s
    return None


def gdate(d, fdate):
    """Date de la base -> date GEDCOM. Ce qui est déjà au format GEDCOM (import Heredis) est gardé tel quel."""
    d = (d or "").strip()
    if not d:
        return ""
    if "@#" in d or re.search(r"\b(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC|ABT|BEF|AFT|BET|CAL|EST|FROM)\b", d):
        return d.upper()
    s = fdate(d)
    g = _gdate_simple(s)
    if g:
        return g
    low = s.lower()
    m = re.fullmatch(r"entre\s+(.+?)\s+et\s+(.+)", low)
    if m and _gdate_simple(m.group(1)) and _gdate_simple(m.group(2)):
        return f"BET {_gdate_simple(m.group(1))} AND {_gdate_simple(m.group(2))}"
    for mot, q in (("vers", "ABT"), ("env.", "ABT"), ("environ", "ABT"), ("avant", "BEF"), ("après", "AFT"), ("apres", "AFT")):
        if low.startswith(mot + " ") and _gdate_simple(low[len(mot):]):
            return f"{q} {_gdate_simple(low[len(mot):])}"
    return f"({s.replace('(', '').replace(')', '')})"  # date en texte libre, autorisée entre parenthèses


class _Ecrivain:
    """Écrit les lignes GEDCOM ; retours à la ligne -> CONT, lignes trop longues -> CONC."""
    def __init__(self):
        self.lignes = []

    def __call__(self, niveau, balise, valeur=""):
        valeur = "" if valeur is None else str(valeur)
        if not re.fullmatch(r"@[A-Z]\d+@", valeur):
            valeur = valeur.replace("@", "@@")
        for i, morceau in enumerate(valeur.replace("\r\n", "\n").replace("\r", "\n").split("\n")):
            tag, lv = (balise, niveau) if i == 0 else ("CONT", niveau + 1)
            while len(morceau) > 200:
                cut = 200
                while cut > 150 and morceau[cut - 1] == " ":  # ne pas couper juste après une espace
                    cut -= 1
                self.lignes.append(f"{lv} {tag} {morceau[:cut]}")
                morceau = morceau[cut:]
                tag, lv = "CONC", niveau + 1
            self.lignes.append(f"{lv} {tag} {morceau}".rstrip())


def exporter(m, chemin, fdate, inclure_perso=True, medias=None, photos_de=None):
    """m = Modele de l'appli. inclure_perso : commentaires et récits modifiés mis en notes.
    photos_de = {fichier du zip: [("P", pid) ou ("U", union_id), …]} : la fiche renvoie à sa photo (OBJE).
    Renvoie un petit bilan (dict)."""
    w = _Ecrivain()
    lieux = _lieux(m)

    def lieu_gedcom(niv, lieu_id, texte):
        """PLAC en 6 champs, comme Heredis : ville, code, département, région, pays, subdivision ; + MAP si GPS."""
        champs, gps = lieux.get(str(lieu_id), (None, None)) if lieu_id not in (None, "") else (None, None)
        w(niv, "PLAC", champs or texte)
        if gps:
            w(niv + 1, "MAP")
            w(niv + 2, "LATI", f"{'N' if gps[0] >= 0 else 'S'}{abs(gps[0]):.6f}")
            w(niv + 2, "LONG", f"{'E' if gps[1] >= 0 else 'W'}{abs(gps[1]):.6f}")

    obje = {}                                   # ("P", pid) / ("U", uid) -> [@Mk@] (le médaillon d'abord)
    for k, (fichier, _t) in enumerate(medias or [], 1):
        for cle in (photos_de or {}).get(fichier, []):
            obje.setdefault(cle, []).append(f"@M{k}@")
    ids = {pid: f"@I{i}@" for i, pid in enumerate(sorted(m.P, key=lambda x: (m.P[x]["sosa"] or 10 ** 9, x)), 1)}

    # ---- familles : les unions, plus un couple "virtuel" pour chaque paire de parents sans union
    fams = []  # dict(id, mari, femme, union_id, enfants)
    par_couple = {}
    for uid, u in m.U.items():
        a, b = u["conjoint1_id"] if u["conjoint1_id"] in m.P else None, u["conjoint2_id"] if u["conjoint2_id"] in m.P else None
        if not a and not b:
            continue
        if (a and m.P[a]["sexe"] == "F") or (b and m.P[b]["sexe"] == "H"):
            a, b = b, a
        f = dict(mari=a, femme=b, union_id=uid, enfants=[])
        fams.append(f)
        par_couple.setdefault(frozenset(x for x in (a, b) if x), f)
    for pid in sorted(m.P):
        p = m.P[pid]
        pe, me = (p["pere_id"] if p["pere_id"] in m.P else None), (p["mere_id"] if p["mere_id"] in m.P else None)
        if not pe and not me:
            continue
        cle = frozenset(x for x in (pe, me) if x)
        f = par_couple.get(cle)
        if not f:
            f = dict(mari=pe, femme=me, union_id=None, enfants=[])
            fams.append(f)
            par_couple[cle] = f
        f["enfants"].append(pid)
    for i, f in enumerate(fams, 1):
        f["id"] = f"@F{i}@"
        naiss = lambda c: (m.premier(c, "Naissance", "Baptême") or {}).get("date")
        f["enfants"].sort(key=lambda c: (_annee(naiss(c)) or 9999))
    fam_de = {}
    for f in fams:
        for x in (f["mari"], f["femme"]):
            if x:
                fam_de.setdefault(x, []).append(f["id"])
    enfant_de = {c: f["id"] for f in fams for c in f["enfants"]}

    def evenement(niv, f, tag=None):
        t = f["type"] or "Événement"
        tag = tag or TAGS.get(t, "EVEN")
        val = ""
        if tag == "OCCU":
            val = f["detail"] or ""
        elif tag == "EVEN":
            val = ""
        w(niv, tag, val if val else ("Y" if tag in ("BIRT", "DEAT", "MARR", "CHR", "BURI") and not (f["date"] or f["lieu"]) else ""))
        if tag == "EVEN":
            w(niv + 1, "TYPE", t)
        if f["date"]:
            w(niv + 1, "DATE", gdate(f["date"], fdate))
        if f["lieu"]:
            lieu_gedcom(niv + 1, f.get("lieu_id"), f["lieu"])
        if f["adresse"]:
            w(niv + 1, "ADDR", f["adresse"])
        if f["age"]:
            w(niv + 1, "AGE", f["age"])
        if f["detail"] and tag != "OCCU":
            w(niv + 1, "NOTE", f["detail"])
        if f["source"]:
            w(niv + 1, "SOUR", f["source"])

    # ---- en-tête
    w(0, "HEAD")
    w(1, "SOUR", "GENEALOGIE_APPLI")
    w(2, "NAME", "Généalogie (appli perso)")
    auj = datetime.date.today()
    w(1, "DATE", f"{auj.day} {MOIS_G[auj.month - 1]} {auj.year}")
    w(1, "SUBM", "@U1@")
    w(1, "GEDC")
    w(2, "VERS", "5.5.1")
    w(2, "FORM", "LINEAGE-LINKED")
    w(1, "CHAR", "UTF-8")
    w(1, "LANG", "French")
    w(1, "PLAC")
    w(2, "FORM", "Town, Area code, County, Region, Country, Subdivision")
    w(0, "@U1@ SUBM")
    w(1, "NAME", "Généalogie")

    nb_faits = 0
    for pid, ref in ids.items():
        p = m.P[pid]
        w(0, f"{ref} INDI")
        nom, pre = (p["nom"] or "").strip(), (p["prenoms"] or "").strip()
        w(1, "NAME", f"{pre} /{nom.upper()}/".strip())
        if pre:
            w(2, "GIVN", pre)
        if nom:
            w(2, "SURN", nom.upper())
        if p["surnom"]:
            w(2, "NICK", p["surnom"])
        w(1, "SEX", {"H": "M", "F": "F"}.get(p["sexe"] or "", "U"))
        for f in p["faits"]:
            if f["personne_id"] != pid:
                continue  # faits de couple : dans la famille
            t = f["type"] or ""
            if t == "Note":
                w(1, "NOTE", " ".join(x for x in (fdate(f["date"]), f["lieu"], f["detail"]) if x))
            else:
                tag = TAGS.get(t, "EVEN")
                evenement(1, f, "EVEN" if tag in TAGS_FAMILLE else tag)
            nb_faits += 1
        for r in getattr(m, "S", {}).get(pid, []):  # sépultures
            w(1, "CREM" if "incinér" in (r.get("etat") or "") else "BURI")
            if r.get("date_inhumation"):
                w(2, "DATE", gdate(r["date_inhumation"], fdate))
            if r.get("lieu_id") or r.get("commune"):
                lieu_gedcom(2, r.get("lieu_id"), (r.get("commune") or "").replace(" (", ", ").rstrip(")"))
            emp = ", ".join(x for x in (r.get("cimetiere"), f"division {r['division']}" if r.get("division") else "",
                                        f"ligne {r['ligne']}" if r.get("ligne") else "",
                                        f"tombe n° {r['numero']}" if r.get("numero") else "",
                                        f"concession {r['concession']}" if r.get("concession") else "") if x)
            if emp:
                w(2, "ADDR", emp)
            if r.get("note"):
                w(2, "NOTE", r["note"])
            nb_faits += 1
        if p["note"]:
            w(1, "NOTE", p["note"])
        if inclure_perso:
            for c in m.C.get(pid, []):
                w(1, "NOTE", "Commentaire : " + (c["texte"] or ""))
            r = m.R.get(pid)
            if r and r.get("texte"):
                w(1, "NOTE", "Récit : " + r["texte"])
        for ref_m in obje.get(("P", pid), []):
            w(1, "OBJE", ref_m)
        if pid in enfant_de:
            w(1, "FAMC", enfant_de[pid])
        for fid in fam_de.get(pid, []):
            w(1, "FAMS", fid)

    for f in fams:
        w(0, f"{f['id']} FAM")
        if f["mari"]:
            w(1, "HUSB", ids[f["mari"]])
        if f["femme"]:
            w(1, "WIFE", ids[f["femme"]])
        if f["union_id"]:
            for fa in m.F:
                if fa["union_id"] == f["union_id"]:
                    t = fa["type"] or ""
                    tag = TAGS.get(t, "EVEN")
                    if tag in ("BIRT", "BAPM", "DEAT", "BURI", "OCCU", "NATU", "FCOM", "CENS"):
                        tag = "EVEN"
                    evenement(1, fa, tag)
                    nb_faits += 1
            u = m.U[f["union_id"]]
            if u.get("note"):
                w(1, "NOTE", u["note"])
            for ref_m in obje.get(("U", f["union_id"]), []):
                w(1, "OBJE", ref_m)
        for c in f["enfants"]:
            w(1, "CHIL", ids[c])
    for k, (fichier, titre) in enumerate(medias or [], 1):   # GEDZIP : les fichiers rangés dans le zip
        w(0, f"@M{k}@ OBJE")
        w(1, "FILE", fichier)
        w(2, "FORM", os.path.splitext(fichier)[1].lstrip(".").lower() or "txt")
        if titre:
            w(2, "TITL", titre)
    w(0, "TRLR")
    with open(chemin, "w", encoding="utf-8", newline="\r\n") as fh:   # pas de BOM : Heredis ne lit pas « 0 HEAD » derrière
        fh.write("\n".join(w.lignes) + "\n")
    return dict(personnes=len(ids), familles=len(fams), renseignements=nb_faits)


def _lieux(m):
    """lieu_id -> (« ville,code,département,région,pays,subdivision », (lat, long) ou None)."""
    try:
        con = (getattr(m, "base", None) or getattr(m, "b")).con
        L = {r[0]: tuple(r)[1:] for r in con.execute(
            "select l.id, l.nom, t.libelle, l.parent_id, l.code_insee, l.latitude, l.longitude "
            "from lieux l left join types_lieux t on t.id = l.type_lieu_id")}
    except Exception:
        return {}
    res = {}
    for lid in L:
        chaine, x, vus = [], lid, set()
        while x in L and x not in vus:
            vus.add(x)
            chaine.append((x,) + L[x])
            x = L[x][2]
        c = {"ville": None, "code": "", "dep": "", "reg": "", "pays": "", "sub": []}
        for (i, nom, typ, _p, insee, lat, lon) in chaine:
            if typ == "pays":
                c["pays"] = c["pays"] or nom
            elif typ == "région":
                c["reg"] = c["reg"] or nom
            elif typ in ("département", "district"):
                c["dep"] = c["dep"] or nom
            elif typ in ("arrondissement", "commune") and c["ville"] is None:
                c["ville"], c["code"] = nom, insee or ""
            elif typ == "commune":
                c["code"] = c["code"] or insee or ""
            elif c["ville"] is None:
                c["sub"].append(nom)
        if c["ville"] is None:                 # camp, lieu non situé… : le plus précis sert de ville
            c["ville"] = c["sub"].pop(0) if c["sub"] else ""
        sub = " ".join(c["sub"])   # « 7 Rue du Général-Henrys » (pas de virgule : elle sépare les 6 champs)
        champs = ",".join(v.replace(",", " ") for v in (c["ville"], c["code"], c["dep"], c["reg"], c["pays"], sub))
        gps = next(((lat, lon) for (_i, _n, _t, _p, _c, lat, lon) in chaine if lat is not None and lon is not None), None)
        res[str(lid)] = (champs, gps)
    return res


def _annee(d):
    m = re.search(r"\b(\d{4})\b", d or "")
    return int(m.group(1)) if m else None
