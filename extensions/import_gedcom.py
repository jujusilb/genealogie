# -*- coding: utf-8 -*-
"""Import d'un arbre GEDCOM (.ged) ou GEDZIP (.gdz / .zip = le GEDCOM + les images des actes et les transcriptions).

- Menu Importer > « Importer un arbre GEDCOM ou GEDZIP… ».
- Premier lancement (base vide) : une fenêtre d'accueil demande l'arbre (GEDCOM / GEDZIP) et, si besoin, le dossier
  des sources (images des actes) et celui des transcriptions.
Le fichier importé n'est jamais modifié. Les images d'un GEDZIP sont copiées dans le dossier « DOCUMENTS » de l'appli.
"""
import os, re, sys, zipfile, datetime, traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

EXTENSION = {
    "nom": "Import GEDCOM / GEDZIP",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Importer un arbre GEDCOM (.ged) ou GEDZIP (GEDCOM + images) ; accueil au premier lancement.",
}
NOIR = "#000000"

TYPES_INDI = {"BIRT": "Naissance", "CHR": "Baptême", "BAPM": "Baptême", "DEAT": "Décès", "BURI": "Inhumation",
              "CREM": "Crémation", "OCCU": "Métier", "RESI": "Domicile", "CENS": "Recensement", "NATU": "Naturalisation",
              "FCOM": "Première communion", "WILL": "Testament", "EMIG": "Émigration", "IMMI": "Immigration",
              "CONF": "Confirmation", "GRAD": "Diplôme", "EDUC": "Études", "RELI": "Religion", "RETI": "Retraite",
              "ADOP": "Adoption", "BARM": "Bar mitzvah", "BASM": "Bat mitzvah", "BLES": "Bénédiction", "PROB": "Succession",
              "ORDN": "Ordination", "NATI": "Nationalité", "TITL": "Titre", "DSCR": "Description", "PROP": "Propriété",
              "_MILT": "Militaire", "_MILI": "Militaire", "MILI": "Militaire"}
TYPES_FAM = {"MARR": "Mariage", "DIV": "Divorce", "DIVF": "Divorce", "MARC": "Contrat de mariage", "MARB": "Publication des bans",
             "ENGA": "Fiançailles", "RESI": "Domicile du couple", "ANUL": "Annulation", "MARL": "Licence de mariage",
             "MARS": "Contrat de mariage", "CENS": "Recensement"}


# ------------------------------------------------------------------ lecture du fichier
class Noeud:
    __slots__ = ("niv", "xref", "tag", "val", "kids")

    def __init__(self, niv, xref, tag, val):
        self.niv, self.xref, self.tag, self.val, self.kids = niv, xref, tag, val, []

    def un(self, tag):
        return next((k for k in self.kids if k.tag == tag), None)

    def v(self, tag):
        k = self.un(tag)
        return (k.val or "").strip() if k else ""

    def tous(self, tag):
        return [k for k in self.kids if k.tag == tag]


def lire_texte_gedcom(octets):
    if octets.startswith(b"\xef\xbb\xbf"):
        return octets[3:].decode("utf-8", "replace")
    if octets[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return octets.decode("utf-16")
    tete = octets[:3000].decode("latin-1")
    char = re.search(r"\n\s*1\s+CHAR\s+(\S+)", tete)
    char = (char.group(1).upper() if char else "UTF-8")
    if char in ("UTF-8", "UTF8", "UNICODE"):
        try:
            return octets.decode("utf-8")
        except UnicodeDecodeError:
            pass
    return octets.decode("cp1252", "replace")   # ANSI / ANSEL (approché) / Latin-1


def analyser(texte):
    """Texte GEDCOM -> liste des enregistrements de niveau 0 (CONC / CONT recollés)."""
    racines, pile = [], []
    for ligne in texte.splitlines():
        m = re.match(r"^\s*(\d+)\s+(?:(@[^@]+@)\s+)?(\S+)(?: (.*))?$", ligne)
        if not m:
            continue
        niv, xref, tag, val = int(m.group(1)), m.group(2), m.group(3).upper(), m.group(4) or ""
        if tag in ("CONC", "CONT") and pile:
            parent = pile[-1] if pile[-1].niv == niv - 1 else next((p for p in reversed(pile) if p.niv == niv - 1), None)
            if parent:
                parent.val = (parent.val or "") + ("\n" if tag == "CONT" else "") + val
                continue
        n = Noeud(niv, xref, tag, val.replace("@@", "@") if not re.fullmatch(r"@[^@]+@", val.strip()) else val.strip())
        while pile and pile[-1].niv >= niv:
            pile.pop()
        if pile:
            pile[-1].kids.append(n)
        elif niv == 0:
            racines.append(n)
        pile.append(n)
    return racines


# ------------------------------------------------------------------ conversion
def date_appli(g, donnees):
    """Date GEDCOM -> date comprise par la base (None si illisible : elle ira dans le détail)."""
    g = re.sub(r"\s+", " ", (g or "").strip())
    if not g:
        return ""
    g = re.sub(r"@#DGREGORIAN@\s*", "", g)
    if g.startswith("@#DFRENCH R@"):
        g = re.sub(r"(@#DFRENCH R@ (?:\d{1,2} )?[A-Z]{4}) (\d{1,2})\b(?! an)",
                   lambda m: f"{m.group(1)} an {donnees.vers_romain(int(m.group(2)))}", g)
        g = re.sub(r"(AND|TO) ((?:\d{1,2} )?[A-Z]{4}) (\d{1,2})$", lambda m: f"{m.group(1)} {m.group(2)} an {donnees.vers_romain(int(m.group(3)))}", g)
    g = re.sub(r"^(INT) (.+?) \(.*\)$", r"\2", g)
    try:
        return g if donnees.lire_date(g) else None
    except Exception:
        return None


def texte_note(n, notes):
    v = (n.val or "").strip()
    if re.fullmatch(r"@[^@]+@", v):
        r = notes.get(v)
        return (r.val or "").strip() if r else ""
    return v


def titre_source(n, sources):
    v = (n.val or "").strip()
    if re.fullmatch(r"@[^@]+@", v):
        s = sources.get(v)
        t = (s.v("TITL") or s.v("ABBR") or (s.val or "").strip()) if s else ""
    else:
        t = v
    page = n.v("PAGE")
    return (t + (", " + page if page and t else page)).replace(" ; ", ", ").strip()


def adresse(n):
    a = n.un("ADDR")
    if not a:
        return ""
    morceaux = [(a.val or "").replace("\n", ", ")] + [a.v(t) for t in ("ADR1", "ADR2", "ADR3", "CITY", "POST")]
    return ", ".join(x for x in morceaux if x.strip())


def importer(base, chemin, avancer=None):
    """Ajoute à la base les personnes, familles et renseignements du GEDCOM. Renvoie un bilan (dict)."""
    import donnees
    if zipfile.is_zipfile(chemin):
        with zipfile.ZipFile(chemin) as z:
            geds = sorted((n for n in z.namelist() if n.lower().endswith(".ged")), key=lambda n: (n.count("/"), n != "gedcom.ged"))
            if not geds:
                raise ValueError("Ce fichier zip ne contient pas de GEDCOM (.ged).")
            octets = z.read(geds[0])
    else:
        octets = open(chemin, "rb").read()
    recs = analyser(lire_texte_gedcom(octets))
    if not any(r.tag == "INDI" for r in recs):
        raise ValueError("Aucune personne (INDI) dans ce fichier : est-ce bien un GEDCOM ?")
    notes = {r.xref: r for r in recs if r.tag == "NOTE" and r.xref}
    sources = {r.xref: r for r in recs if r.tag == "SOUR" and r.xref}
    indis = [r for r in recs if r.tag == "INDI" and r.xref]
    fams = [r for r in recs if r.tag == "FAM" and r.xref]
    bilan = dict(personnes=0, familles=0, renseignements=0, dates_texte=0)
    ids = {}

    def fait(cible, type_, n, union=False):
        val = (n.val or "").strip()
        val = "" if val.upper() == "Y" or re.fullmatch(r"@[^@]+@", val) else val
        if n.tag in ("EVEN", "FACT"):
            type_ = n.v("TYPE") or ("Événement" if n.tag == "EVEN" else "Fait")
        details = [val] if val else []
        d = date_appli(n.v("DATE"), donnees)
        if d is None:
            details.append("date : " + n.v("DATE"))
            bilan["dates_texte"] += 1
            d = ""
        for nn in n.tous("NOTE"):
            t = texte_note(nn, notes)
            if t:
                details.append(t)
        srcs = [titre_source(s, sources) for s in n.tous("SOUR")]
        ligne = dict(type=type_, date=d, lieu=n.v("PLAC"), adresse=adresse(n), age=n.v("AGE"),
                     detail=" — ".join(details), source=" ; ".join(s for s in srcs if s))
        ligne["union_id" if union else "personne_id"] = cible
        try:
            base.upsert("faits", ligne, log=False)
        except Exception:
            ligne["detail"] = " — ".join(details + ([f"date : {d}"] if d else []))
            ligne["date"] = ""
            base.upsert("faits", ligne, log=False)
        bilan["renseignements"] += 1

    # 1) les personnes
    for k, r in enumerate(indis):
        nm = r.un("NAME")
        nom = prenoms = surnom = ""
        if nm:
            brut = nm.val or ""
            mm = re.search(r"/([^/]*)/", brut)
            nom = nm.v("SURN") or (mm.group(1) if mm else "")
            prenoms = nm.v("GIVN") or re.sub(r"\s+", " ", re.sub(r"/[^/]*/", " ", brut)).strip()
            surnom = nm.v("NICK")
        sexe = {"M": "H", "F": "F"}.get(r.v("SEX").upper()[:1], "")
        note = "\n".join(t for t in (texte_note(n, notes) for n in r.tous("NOTE")) if t
                         and not t.startswith(("Commentaire : ", "Récit : ")))
        pid = base.upsert("personnes", dict(nom=nom.strip(), prenoms=prenoms.strip(), sexe=sexe, surnom=surnom,
                                            note=note), log=False)
        ids[r.xref] = pid
        for n in r.tous("NOTE"):
            t = texte_note(n, notes)
            if t.startswith("Commentaire : "):
                base.upsert("commentaires", dict(personne_id=pid, texte=t[len("Commentaire : "):]), log=False)
            elif t.startswith("Récit : "):
                base.upsert("recits", dict(id=pid, texte=t[len("Récit : "):]), log=False)
        bilan["personnes"] += 1
        if avancer and k % 25 == 0:
            avancer(f"Personnes : {k}/{len(indis)}")

    # 2) les familles : couple (union) et enfants
    for k, f in enumerate(fams):
        mari, femme = ids.get(f.v("HUSB")), ids.get(f.v("WIFE"))
        evts = [n for n in f.kids if n.tag in TYPES_FAM or n.tag == "EVEN"]
        uid = None
        if (mari and femme) or (evts and (mari or femme)):
            uid = base.upsert("unions", dict(conjoint1_id=mari or femme, conjoint2_id=femme if mari else None,
                                             note="\n".join(texte_note(n, notes) for n in f.tous("NOTE"))), log=False)
            bilan["familles"] += 1
            for n in evts:
                fait(uid, TYPES_FAM.get(n.tag, "Événement"), n, union=True)
        for c in f.tous("CHIL"):
            enf = ids.get((c.val or "").strip())
            if enf:
                ch = {}
                pedi = (c.v("_FREL") + c.v("_MREL")).lower()
                if mari and "adopt" not in pedi:
                    ch["pere_id"] = mari
                if femme and "adopt" not in pedi:
                    ch["mere_id"] = femme
                if ch:
                    base.upsert("personnes", dict(id=enf, **ch), log=False)
        if avancer and k % 25 == 0:
            avancer(f"Familles : {k}/{len(fams)}")

    # 3) les renseignements de chaque personne
    for k, r in enumerate(indis):
        for n in r.kids:
            if n.tag in TYPES_INDI or n.tag in ("EVEN", "FACT"):
                fait(ids[r.xref], TYPES_INDI.get(n.tag, "Événement"), n)
        if avancer and k % 25 == 0:
            avancer(f"Renseignements : {k}/{len(indis)}")
    base.commit()
    return bilan


def sql_du_zip(chemin):
    """Texte de base/genealogie.sql si le GEDZIP vient de cette appli (copie complète de la base), sinon None."""
    if not zipfile.is_zipfile(chemin):
        return None
    with zipfile.ZipFile(chemin) as z:
        n = next((x for x in z.namelist() if x.lower().endswith("genealogie.sql")), None)
        return z.read(n).decode("utf-8") if n else None


def restaurer_base(base, sql):
    """Remplace la base (vide) par la copie complète contenue dans le GEDZIP."""
    import sqlite3
    tmp = sqlite3.connect(":memory:")
    tmp.executescript(sql)
    base.commit()
    tmp.backup(base.con)
    tmp.close()
    base._cache = {}
    # chemins de l'autre ordinateur : sans objet ici
    base.con.execute("delete from reglages where cle in ('actes_dossier','transcriptions_dossier','export_dossier','derniere_personne','dernier_export')")
    base.commit()
    n = base.un("select count(*) from personnes")
    return dict(personnes=n, familles=base.un("select count(*) from unions"),
                renseignements=base.un("select count(*) from faits"), dates_texte=0, complet=True)


def extraire_documents(chemin, dossier):
    """Images et transcriptions d'un GEDZIP -> dossier. Renvoie (dossier des actes, dossier des transcriptions, nb fichiers)."""
    n = 0
    with zipfile.ZipFile(chemin) as z:
        for info in z.infolist():
            nom = info.filename
            if info.is_dir() or nom.lower().endswith(".ged"):
                continue
            cible = os.path.normpath(os.path.join(dossier, *nom.split("/")))
            if not cible.startswith(os.path.normpath(dossier) + os.sep):
                continue   # chemin dangereux (« ../ ») : ignoré
            os.makedirs(os.path.dirname(cible), exist_ok=True)
            with z.open(info) as src, open(cible, "wb") as dst:
                dst.write(src.read())
            n += 1
    actes = os.path.join(dossier, "ACTES")
    trans = os.path.join(dossier, "TRANSCRIPTIONS")
    return (actes if os.path.isdir(actes) else dossier), (trans if os.path.isdir(trans) else None), n


def setup(app):
    M = app.moteur
    DOCS = os.path.join(M.APPLI, "DOCUMENTS")

    def lancer_import(chemin, actes=None, trans=None, parent=None):
        """Import complet : arbre, puis documents (GEDZIP) et réglages des dossiers. Renvoie True si fait."""
        if app.m.P and not messagebox.askyesno(
                "Importer", f"Ta base contient déjà {len(app.m.P)} personnes.\n\nL'import AJOUTE les personnes du fichier "
                            "(sans les rapprocher des tiennes : il peut y avoir des doublons).\n\nUne sauvegarde est faite avant. "
                            "Continuer ?", parent=parent):
            return False
        if app.m.P:
            app.sauvegarder_silencieux("avant_import_gedcom")
        app.config(cursor="watch")
        app.update()
        try:
            def avancer(t):
                app.status.set("Import : " + t)
                app.update()
            sql = None if app.m.P else sql_du_zip(chemin)
            if sql:
                avancer("copie complète de la base…")
                bilan = restaurer_base(app.base, sql)
                app.set_setting("machine", __import__("socket").gethostname())
            else:
                bilan = importer(app.base, chemin, avancer)
            n_docs = 0
            if zipfile.is_zipfile(chemin):
                avancer("copie des images et transcriptions…")
                a, t, n_docs = extraire_documents(chemin, DOCS)
                if n_docs:
                    actes = actes or a
                    trans = trans or t
        except Exception as e:
            traceback.print_exc()
            app.config(cursor="")
            messagebox.showerror("Importer", f"Import impossible :\n{e}", parent=parent)
            return False
        if actes:
            app.set_setting("actes_dossier", os.path.normpath(actes))
        if trans:
            app.set_setting("transcriptions_dossier", os.path.normpath(trans))
        app.data_changed()
        app.refresh_list()
        # l'inventaire des actes et les photos ont été analysés au démarrage, avec l'ancien dossier et sans l'arbre :
        # on relance, maintenant que l'arbre importé est chargé
        for nom_ext in ("inventaire", "portraits"):
            ext_ = getattr(app, nom_ext, None)
            if actes and ext_ is not None and hasattr(ext_, "lancer"):
                try:
                    ext_.lancer()
                except Exception:
                    traceback.print_exc()
        if trans and hasattr(app, "synchroniser_transcriptions_silencieux"):
            app.synchroniser_transcriptions_silencieux()   # les transcriptions du dossier -> table des actes
        app.config(cursor="")
        app.status.set("Import terminé.")
        messagebox.showinfo("Importer", ("Base complète reprise du GEDZIP (témoins, détails, sépultures compris).\n\n"
                                         if bilan.get("complet") else "") + f"Import terminé :\n\n{bilan['personnes']} personnes\n{bilan['familles']} couples\n"
                                        f"{bilan['renseignements']} renseignements" +
                            (f"\n{bilan['dates_texte']} date(s) non comprise(s), gardée(s) en texte dans le détail"
                             if bilan["dates_texte"] else "") +
                            (f"\n\n{n_docs} images / transcriptions copiées dans :\n{DOCS}" if n_docs else "") +
                            (f"\n\nDossier des sources : {actes}" if actes else
                             "\n\nPas de dossier de sources : la visionneuse d'actes n'aura pas d'images "
                             "(menu Outils > Inventaire des actes > choisir le dossier, pour l'ajouter plus tard)."),
                            parent=parent)
        return True

    def menu_import():
        p = filedialog.askopenfilename(title="Arbre à importer", filetypes=[("GEDCOM ou GEDZIP", "*.ged *.gdz *.zip"),
                                                                            ("Tous les fichiers", "*.*")])
        if p:
            lancer_import(p)

    def accueil():
        w = tk.Toplevel(app)
        w.title("Bienvenue — première ouverture")
        w.transient(app)
        fr = ttk.Frame(w, padding=16)
        fr.pack(fill="both", expand=True)
        ttk.Label(fr, text="Bienvenue !", font=("Segoe UI", 16, "bold"), foreground=NOIR).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(fr, foreground=NOIR, wraplength=720, justify="left", font=("Segoe UI", 10),
                  text="Ta base est vide. Indique ton arbre, et si tu les as, le dossier de tes sources et celui de tes "
                       "transcriptions. Tu pourras tout changer plus tard.").grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 12))
        v = {k: tk.StringVar() for k in ("arbre", "actes", "trans")}
        lignes = (("arbre", "1. Ton arbre : fichier GEDCOM (.ged) ou GEDZIP (.gdz / .zip = GEDCOM + images des actes)",
                   lambda: filedialog.askopenfilename(parent=w, title="Ton arbre", filetypes=[
                       ("GEDCOM ou GEDZIP", "*.ged *.gdz *.zip"), ("Tous les fichiers", "*.*")])),
                  ("actes", "2. Dossier de tes sources (images des actes, photos) — facultatif.\n"
                            "    Sans lui, la visionneuse d'actes n'a pas d'images. Inutile avec un GEDZIP : les images sont dedans.",
                   lambda: filedialog.askdirectory(parent=w, title="Dossier de tes sources (images des actes)")),
                  ("trans", "3. Dossier de tes transcriptions (fichiers .txt) — facultatif. Inutile avec un GEDZIP.",
                   lambda: filedialog.askdirectory(parent=w, title="Dossier de tes transcriptions")))
        r = 2
        for k, texte, choisir in lignes:
            ttk.Label(fr, text=texte, foreground=NOIR, justify="left", font=("Segoe UI", 10, "bold" if k == "arbre" else "normal")
                      ).grid(row=r, column=0, columnspan=3, sticky="w", pady=(8, 2))
            ttk.Entry(fr, textvariable=v[k], width=80).grid(row=r + 1, column=0, columnspan=2, sticky="we")
            ttk.Button(fr, text="Choisir…", command=lambda k=k, c=choisir: v[k].set(c() or v[k].get())).grid(row=r + 1, column=2, padx=6)
            r += 2

        def go():
            arbre = v["arbre"].get().strip()
            actes, trans = v["actes"].get().strip() or None, v["trans"].get().strip() or None
            for x in (actes, trans):
                if x and not os.path.isdir(x):
                    messagebox.showwarning("Bienvenue", f"Dossier introuvable :\n{x}", parent=w)
                    return
            if not arbre:
                if actes:
                    app.set_setting("actes_dossier", os.path.normpath(actes))
                if trans:
                    app.set_setting("transcriptions_dossier", os.path.normpath(trans))
                if not messagebox.askyesno("Bienvenue", "Pas d'arbre choisi : commencer avec une base vide ?\n\n"
                                                        "(Menu Importer > « Importer un arbre GEDCOM ou GEDZIP… » plus tard.)", parent=w):
                    return
                w.destroy()
                return
            if not os.path.isfile(arbre):
                messagebox.showwarning("Bienvenue", f"Fichier introuvable :\n{arbre}", parent=w)
                return
            if lancer_import(arbre, actes, trans, parent=w):
                w.destroy()
        bb = ttk.Frame(fr)
        bb.grid(row=r, column=0, columnspan=3, sticky="e", pady=(16, 0))
        ttk.Button(bb, text="Commencer avec une base vide", command=w.destroy).pack(side="right")
        ttk.Button(bb, text="✔ Importer et commencer", command=go).pack(side="right", padx=8)
        w.update_idletasks()
        w.geometry(f"+{app.winfo_rootx() + 120}+{app.winfo_rooty() + 100}")
        w.grab_set()

    app.importer_gedcom = lancer_import
    app.accueil_premier_lancement = accueil
    app.add_menu_command("Importer un arbre GEDCOM ou GEDZIP (GEDCOM + images)…", menu_import, menu="importer")
    app.on("base_vide", accueil)
