# -*- coding: utf-8 -*-
"""
Extension : Lieux.
Grand onglet « 📍 Lieux » : tous les lieux de la base rangés en arbre (pays > département > commune > arrondissement).
- À droite : les renseignements (naissances, décès…) qui ont lieu à l'endroit choisi ; double-clic = aller sur la personne.
- Boutons : nouveau lieu, modifier (nom, type, code INSEE, note), déplacer (changer de « parent »),
  fusionner deux lieux (doublons), anciens noms, supprimer (seulement s'il ne sert à rien).
Toutes les modifications passent par app.db (journalisées). Le texte « lieu » des renseignements est remis à jour.
"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

EXTENSION = {
    "nom": "Lieux",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Arbre des lieux (pays, départements, communes…) : voir qui y est né, renommer, déplacer, fusionner les doublons.",
}

TYPES = ["continent", "pays", "région", "département", "district", "commune", "arrondissement", "voie", "numéro", "hameau / lieu-dit", "adresse",
         "établissement", "hôpital", "cimetière", "camp", "lieu non situé"]
NOIR, BLANC = "#000000", "#ffffff"

# Régions d'avant la réforme de 2016 (22 régions de métropole + outre-mer).
# Les départements disparus (Seine, Seine-et-Oise…) sont rangés dans la région qui les contenait.
REGIONS = {
    "Alsace": "Bas-Rhin|Haut-Rhin",
    "Aquitaine": "Dordogne|Gironde|Landes|Lot-et-Garonne|Pyrénées-Atlantiques|Basses-Pyrénées",
    "Auvergne": "Allier|Cantal|Haute-Loire|Puy-de-Dôme",
    "Basse-Normandie": "Calvados|Manche|Orne",
    "Bourgogne": "Côte-d'Or|Nièvre|Saône-et-Loire|Yonne",
    "Bretagne": "Côtes-d'Armor|Côtes-du-Nord|Finistère|Ille-et-Vilaine|Morbihan",
    "Centre": "Cher|Eure-et-Loir|Indre|Indre-et-Loire|Loir-et-Cher|Loiret",
    "Champagne-Ardenne": "Ardennes|Aube|Marne|Haute-Marne",
    "Corse": "Corse|Corse-du-Sud|Haute-Corse",
    "Franche-Comté": "Doubs|Jura|Haute-Saône|Territoire de Belfort",
    "Haute-Normandie": "Eure|Seine-Maritime|Seine-Inférieure",
    "Île-de-France": "Paris|Seine|Seine-et-Oise|Seine-et-Marne|Yvelines|Essonne|Hauts-de-Seine|Seine-Saint-Denis|"
                     "Val-de-Marne|Val-d'Oise",
    "Languedoc-Roussillon": "Aude|Gard|Hérault|Lozère|Pyrénées-Orientales",
    "Limousin": "Corrèze|Creuse|Haute-Vienne",
    "Lorraine": "Meurthe-et-Moselle|Meurthe|Meuse|Moselle|Vosges",
    "Midi-Pyrénées": "Ariège|Aveyron|Haute-Garonne|Gers|Lot|Hautes-Pyrénées|Tarn|Tarn-et-Garonne",
    "Nord-Pas-de-Calais": "Nord|Pas-de-Calais",
    "Pays de la Loire": "Loire-Atlantique|Loire-Inférieure|Maine-et-Loire|Mayenne|Sarthe|Vendée",
    "Picardie": "Aisne|Oise|Somme",
    "Poitou-Charentes": "Charente|Charente-Maritime|Charente-Inférieure|Deux-Sèvres|Vienne",
    "Provence-Alpes-Côte d'Azur": "Alpes-de-Haute-Provence|Basses-Alpes|Hautes-Alpes|Alpes-Maritimes|"
                                  "Bouches-du-Rhône|Var|Vaucluse",
    "Rhône-Alpes": "Ain|Ardèche|Drôme|Isère|Loire|Rhône|Savoie|Haute-Savoie",
    "Outre-mer": "Guadeloupe|Martinique|Guyane|La Réunion|Réunion|Mayotte|Saint-Pierre-et-Miquelon|"
                 "Nouvelle-Calédonie|Polynésie française|Wallis-et-Futuna",
}
from saisie_lieux import CONTINENTS, NOM_CONTINENT, ouvrir_lieu


def _cle(s):
    """Nom sans accents, sans tirets ni majuscules : « Côtes-d'Armor » = « cotes d armor »."""
    import unicodedata
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    return " ".join("".join(c if c.isalnum() else " " for c in s).split())


REGION_DE = {_cle(d): r for r, ds in REGIONS.items() for d in ds.split("|")}
CONTINENT_DE = {_cle(p): c for c, ps in CONTINENTS.items() for p in ps.split("|")}
GROUPES_HAUT = ["Europe", "Afrique", "Asie et Proche-Orient", "Amériques", "Océanie", "Autres pays",
                "Camps", "Lieux non situés", "Adresses à ranger", "Autres"]


def adresse_propre(a):
    """Adresse lisible, ou None si ce n'est pas une adresse (« Paris 18 », une date…)."""
    import re
    a = (a or "").strip().strip(",;.").strip()
    a = re.sub(r"^(à son domicile|en son domicile|domicilié[e]?|demeurant)\s*,?\s*", "", a, flags=re.I).strip()
    if not a or re.fullmatch(r"(?i)paris\s*\d*(e|ème|er)?", a) or re.fullmatch(r"[\d\s/.-]+", a):
        return None
    if re.search(r"(?i)\b(janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|"
                 r"décembre|decembre)\s+\d{4}\b", a):
        return None
    return a[0].upper() + a[1:]


ABREV = {"r": "rue", "bd": "boulevard", "bld": "boulevard", "bould": "boulevard", "av": "avenue", "ave": "avenue",
         "imp": "impasse", "pge": "passage", "pass": "passage", "pl": "place", "sq": "square", "fg": "faubourg",
         "fbg": "faubourg", "st": "saint", "ste": "sainte", "gal": "general", "mcel": "marcel", "ch": "chemin"}


def voie_numero(a):
    """« 49 rue Championnet » ou « R. Championnet 49 » -> ("Rue Championnet", "49", précision)."""
    import re
    extra = ""
    m = re.search(r"\s*\(([^)]*)\)\s*$", a)
    if m:
        extra, a = m.group(1), a[:m.start()]
    a = a.strip(" ,;.")
    num = ""
    m = re.match(r"(?i)^(\d+(?:\s*-\s*\d+)?\s*(?:bis|ter|b)?)\b[\s,]*(.+)$", a)
    if m:
        num, a = m.group(1), m.group(2)
    else:
        m = re.match(r"(?i)^(.+?)[\s,]+(?:n[o°]\s*)?(\d+(?:\s*-\s*\d+)?\s*(?:bis|ter)?)$", a)
        if m:
            a, num = m.group(1), m.group(2)
    a = a.strip(" ,;.")
    return (a[:1].upper() + a[1:]) if a else "", " ".join(num.split()), extra.strip()


def tri_nom(n):
    """Ordre naturel : 2 avant 10, « 7bis » après 7."""
    import re
    m = re.match(r"\s*(\d+)", n or "")
    return (0, int(m.group(1)), (n or "").lower()) if m else (1, 0, (n or "").lower())


def cle_voie(v):
    return " ".join(ABREV.get(w, w) for w in _cle(v).split())


def setup(app):

    def build(cadre):
        haut = ttk.Frame(cadre, padding=6)
        haut.pack(fill="x")
        ttk.Label(haut, text="Chercher :").pack(side="left")
        q = tk.StringVar()
        ttk.Entry(haut, textvariable=q, width=30).pack(side="left", padx=4)
        info = tk.StringVar()
        ttk.Label(haut, textvariable=info, foreground=NOIR).pack(side="left", padx=10)

        pane = ttk.PanedWindow(cadre, orient="horizontal")
        pane.pack(fill="both", expand=True)
        g, d = ttk.Frame(pane, padding=4), ttk.Frame(pane, padding=4)
        pane.add(g, weight=3)
        pane.add(d, weight=2)

        tv = ttk.Treeview(g, columns=("type", "n", "note"), show="tree headings")
        tv.heading("#0", text="Lieu")
        tv.heading("type", text="Type")
        tv.heading("n", text="Renseignements")
        tv.heading("note", text="Note / anciens noms")
        tv.column("#0", width=300)
        tv.column("type", width=110)
        tv.column("n", width=110, anchor="center")
        tv.column("note", width=260)
        sb = ttk.Scrollbar(g, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        bt = ttk.Frame(g)                     # boutons du lieu : sous l'arbre des lieux, sur deux lignes au besoin
        bt.pack(side="bottom", fill="x", pady=6)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")

        ttk.Label(d, text="Renseignements à cet endroit (double-clic : aller sur la personne)").pack(anchor="w")
        fv = ttk.Treeview(d, columns=("qui", "type", "date"), show="headings", height=12)
        for c, t, w in (("qui", "Personne", 200), ("type", "Type", 100), ("date", "Date", 100)):
            fv.heading(c, text=t)
            fv.column(c, width=w)
        fv.pack(fill="both", expand=True)

        etat = {"L": {}, "N": {}, "cnt": {}}

        def charger():
            db = app.db
            etat["L"] = {str(r["id"]): r for r in db.lire("lieux")}
            faits = db.lire("faits")
            etat["N"] = {str(k): v for k, v in db.noms_lieux().items()}
            etat["cnt"] = {}
            for f in faits:
                if f["lieu_id"]:
                    etat["cnt"][f["lieu_id"]] = etat["cnt"].get(f["lieu_id"], 0) + 1
            etat["alias"] = {}
            for r in [r for r in db.lire("lieux_noms") if r["nom"]]:
                etat["alias"].setdefault(str(r["lieu_id"]), []).append(r["nom"])
            # adresses (domiciles, rues…) notées dans les renseignements, rangées sous leur commune
            adr = {}
            for fid, lid, a in [(f["id"], f["lieu_id"], f["adresse"]) for f in faits if f["lieu_id"] and f["adresse"]]:
                slid = str(lid)
                if (etat["L"].get(slid) or {}).get("type") in ("voie", "numéro"):
                    continue  # déjà rangé dans un vrai lieu « voie » / « numéro »
                propre = adresse_propre(a)
                if not propre:
                    continue
                voie, num, extra = voie_numero(propre)
                if not voie:
                    continue
                v = adr.setdefault(slid, {}).setdefault(cle_voie(voie), {"lib": voie, "fids": [], "num": {}})
                v["fids"].append(fid)
                nlib = (num or "(sans numéro)") + (f" ({extra})" if extra else "")
                v["num"].setdefault(_cle(nlib), [nlib, []])[1].append(fid)
            etat["adr"] = adr
            

        def total(i, enfants):
            return etat["cnt"].get(i, 0) + sum(total(e, enfants) for e in enfants.get(i, []))

        def tous_ouverts(parent=""):
            res = set()
            for i in tv.get_children(parent):
                if tv.item(i, "open"):
                    res.add(i)
                res |= tous_ouverts(i)
            return res

        def remplir(*_):
            ouverts = tous_ouverts()
            sel = tv.selection()
            tv.delete(*tv.get_children(""))
            L = etat["L"]
            ADR = etat.get("adr", {})
            enfants = {}
            for i, r in L.items():
                p = r["parent_id"] if r["parent_id"] in L else ""
                enfants.setdefault(p, []).append(i)
            filtre = _cle(q.get())
            garder = None    # lieux à montrer (ceux qui correspondent + ce qui les contient)
            plein = set()    # lieux dont le nom correspond : on montre toutes leurs adresses
            if filtre:
                garder = set()
                for i in L:
                    nom_ok = filtre in _cle(etat["N"].get(i, "")) or any(filtre in _cle(a) for a in etat["alias"].get(i, []))
                    adr_ok = any(filtre in k for k in ADR.get(i, {}))
                    if nom_ok:
                        plein.add(i)
                    if nom_ok or adr_ok:
                        j = i
                        while j in L and j not in garder:
                            garder.add(j)
                            j = L[j]["parent_id"]

            def ajoute(parent, i):
                if garder is not None and i not in garder:
                    return 0
                r = L[i]
                note = "; ".join(x for x in ([r["note"]] if r["note"] else []) +
                                 [f"ancien nom : {a}" for a in etat["alias"].get(i, [])])
                n = total(i, enfants)
                icone = {"voie": "🛣 ", "numéro": "🏠 "}.get(r["type"], "")
                tv.insert(parent, "end", iid=i, text=icone + (r["nom"] or ""), values=(r["type"] or "", n or "", note),
                          open=bool(filtre) or i in ouverts)
                ens = sorted(enfants.get(i, []), key=lambda e: tri_nom(L[e]["nom"]))
                if r["type"] == "pays" and _cle(r["nom"]) == "france":
                    groupe_regions(i, ens)
                else:
                    for e in ens:
                        ajoute(i, e)
                # les adresses de ce lieu (domiciles, rues…)
                for k, v in sorted(ADR.get(i, {}).items()):
                    if filtre and i not in plein and filtre not in k:
                        continue
                    vid = f"adr|{i}|{k}"
                    tv.insert(i, "end", iid=vid, text="🛣 " + v["lib"], values=("voie", len(v["fids"]), ""),
                              open=vid in ouverts)
                    def ordre(nk):
                        import re
                        m = re.match(r"\d+", nk)
                        return (0, int(m.group()), nk) if m else (1, 0, nk)
                    for nk in sorted(v["num"], key=ordre):
                        lib, fids = v["num"][nk]
                        tv.insert(vid, "end", iid=f"num|{i}|{k}|{nk}", text="🏠 " + lib, values=("numéro", len(fids), ""))
                return n

            def groupe(parent, gid, titre, ids, typ="groupe"):
                """Un dossier de classement (région, continent…) qui n'existe pas dans la base."""
                tv.insert(parent, "end", iid=gid, text=titre, values=(typ, "", ""), open=bool(filtre) or gid in ouverts)
                n = sum(ajoute(gid, e) for e in sorted(ids, key=lambda e: (L[e]["nom"] or "").lower()))
                if not tv.get_children(gid):
                    tv.delete(gid)
                else:
                    tv.set(gid, "n", n or "")

            def groupe_regions(fr, ens):
                par = {}
                for e in ens:
                    reg = REGION_DE.get(_cle(L[e]["nom"]))
                    if L[e]["type"] in ("département", "région") and reg:
                        par.setdefault(reg, []).append(e)
                    else:
                        par.setdefault("", []).append(e)
                for reg in sorted(k for k in par if k):
                    groupe(fr, f"grp|{fr}|{reg}", reg, par[reg], "région (avant 2016)")
                for e in par.get("", []):
                    ajoute(fr, e)

            haut = {}
            for i in enfants.get("", []):
                r = L[i]
                t, k = r["type"] or "", _cle(r["nom"])
                if t == "pays" and k == "france":
                    g = "France"
                elif t == "pays":
                    g = CONTINENT_DE.get(k, "Autres pays")
                elif t == "continent":
                    g = NOM_CONTINENT.get(k, "Autres")
                elif t == "camp":
                    g = "Camps"
                elif t == "lieu non situé":
                    g = "Lieux non situés"
                elif t == "adresse":
                    g = "Adresses à ranger"
                else:
                    g = "Autres"
                haut.setdefault(g, []).append(i)
            for i in haut.get("France", []):
                ajoute("", i)
            for g in GROUPES_HAUT:
                if haut.get(g):
                    groupe("", f"grp|{g}", g, haut[g], "continent" if g in CONTINENTS else "groupe")
            if sel and tv.exists(sel[0]):
                tv.selection_set(sel[0])
                tv.see(sel[0])
            nv = sum(1 for r in L.values() if r["type"] == "voie")
            nn = sum(1 for r in L.values() if r["type"] == "numéro")
            na = sum(len(v) for v in ADR.values())
            info.set(f"{len(L)} lieux dont {nv} voies et {nn} numéros" + (f" — {na} adresses encore en texte seulement" if na else ""))

        def montrer_faits(*_):
            fv.delete(*fv.get_children(""))
            s = tv.selection()
            if not s:
                return
            L = etat["L"]
            choix = str(s[0])

            if choix.startswith(("adr|", "num|")):
                # Cas d'une voie ou d'un numéro extrait du champ texte "adresse"
                part = choix.split("|")
                v = etat.get("adr", {}).get(part[1], {}).get(part[2], {"fids": [], "num": {}})
                fids = set(v["fids"] if part[0] == "adr" else v["num"].get(part[3], ["", []])[1])
                gardes = [f for f in app.m.F if f["id"] in fids]
            else:
                # Récupère tous les lieux réels contenus dans la sélection (nœud ou dossier grp|)
                if choix.startswith("grp|"):
                    ids, pile = set(), [choix]
                    while pile:
                        x = pile.pop()
                        for c in tv.get_children(x):
                            sc = str(c)
                            if sc in L:
                                ids.add(sc)
                            pile.append(sc)
                else:
                    ids = {choix}

                # Ajoute récursivement tous les enfants, petits-enfants, rues, numéros…
                pile = list(ids)
                while pile:
                    x = pile.pop()
                    for i, r in L.items():
                        pid_parent = str(r["parent_id"]) if r["parent_id"] is not None else ""
                        if pid_parent == x and i not in ids:
                            ids.add(i)
                            pile.append(i)

                gardes = [f for f in app.m.F if f.get("lieu_id") is not None and str(f.get("lieu_id")) in ids]

            for f in sorted(gardes, key=lambda f: (app.year(f["date"]) or 9999)):
                pid = f["personne_id"]
                if not pid and f["union_id"] in app.m.U:
                    u = app.m.U[f["union_id"]]
                    qui = " × ".join(app.m.nom(x) for x in (u["conjoint1_id"], u["conjoint2_id"]) if x in app.m.P)
                    pid = u["conjoint1_id"]
                else:
                    qui = app.m.nom(pid) if pid in app.m.P else "?"
                typ = f["type"] + (f" — {f['adresse']}" if f.get("adresse") and not choix.startswith(("adr|", "num|")) else "")
                # Indentation corrigée : bien DANS la boucle for !
                fv.insert("", "end", iid=f["id"], values=(qui, typ, app.fdate(f["date"])), tags=(pid or "",))

        def aller(*_):
            s = fv.selection()
            if s:
                pid = fv.item(s[0], "tags")
                if pid and pid[0] in app.m.P:
                    app.goto_person(pid[0])

        def resync(ids=None):
            """Plus rien à faire : le nom complet du lieu d'un renseignement est lu dans la table des lieux (clé étrangère)."""

        def descendants(i):
            ids, pile = {i}, [i]
            for _ in range(10000):
                if not pile:
                    break
                x = pile.pop()
                for (j,) in app.db.con.execute("select cast(id as text) from lieux where parent_id=?", [x]).fetchall():
                    if j not in ids:
                        ids.add(j)
                        pile.append(j)
            return ids

        def apres(lieu=None):
            if lieu:  # seuls les renseignements de ce lieu (et de ce qu'il contient) sont réécrits
                resync(descendants(lieu))
            app.data_changed()
            charger()
            remplir()
            montrer_faits()

        def choisir_lieu(titre, exclure=()):
            N = etat["N"]
            noms = sorted((n for i, n in N.items() if i not in exclure), key=str.lower)
            if "Ranger" in titre:
                noms = ["(aucun : tout en haut)"] + noms
            w = tk.Toplevel(cadre)
            w.title(titre)
            w.transient(cadre.winfo_toplevel())
            v = tk.StringVar()
            ttk.Label(w, text=titre, padding=8).pack(anchor="w")
            cb = ttk.Combobox(w, textvariable=v, values=noms, width=60)
            cb.pack(padx=8, fill="x")

            def filtrer(e):
                t = v.get().strip().lower()
                cb["values"] = [n for n in noms if t in n.lower()] or noms
            cb.bind("<KeyRelease>", filtrer)
            res = {}

            def ok():
                inv = {n: i for i, n in N.items() if i not in exclure}
                res["id"] = inv.get(v.get().strip())
                if v.get().strip() == "(aucun : tout en haut)":
                    res["id"] = ""
                w.destroy()
            ttk.Button(w, text="OK", command=ok).pack(pady=8)
            cb.focus_set()
            w.grab_set()
            w.wait_window()
            return res.get("id")

        def sel():
            s = tv.selection()
            if not s:
                messagebox.showinfo("Lieux", "Choisis d'abord un lieu dans l'arbre.")
                return None
            if s[0] not in etat["L"]:
                messagebox.showinfo("Lieux", "Ceci est un dossier de classement (région, continent) ou une adresse, "
                                             "pas un lieu de la base.\nChoisis un pays, un département ou une commune.")
                return None
            return s[0]

        def nouveau():
            """Nouveau lieu, niveau par niveau ; ce qui est choisi dans l'arbre sert de point de départ."""
            choix = tv.selection()[0] if tv.selection() and tv.selection()[0] in etat["L"] else None
            i = ouvrir_lieu(cadre, app.db, lieu_id=choix)
            if i:
                apres()
                if tv.exists(i):
                    tv.selection_set(i)
                    tv.see(i)

        def situer():
            """Un « lieu non situé » : dire enfin où il est. Tout ce qui y était rangé passe au lieu précisé."""
            i = sel()
            if not i:
                return
            r = etat["L"][i]
            if r["type"] not in ("lieu non situé", "adresse"):
                messagebox.showinfo("Situer", f"« {etat['N'][i]} » est déjà situé.\n"
                                              "Pour le ranger ailleurs : « Déplacer… ».")
                return
            j = ouvrir_lieu(cadre, app.db, texte="", lieu_id=None, message=f"Où se trouve « {r['nom']} » ? Écris son nom au bon niveau.")
            if not j or j == i:
                return
            charger()
            if j in descendants(i):
                messagebox.showinfo("Situer", "Ce lieu est rangé dans celui que tu veux situer : impossible.")
                return
            if not messagebox.askyesno("Situer", f"« {r['nom']} » devient :\n{etat['N'][j]}\n\nContinuer ?"):
                apres()
                return
            garde = {k: r[k] for k in ("latitude", "longitude", "note") if r.get(k) and not etat["L"][j].get(k)}
            fusionner_vers(i, j)
            if garde:
                app.db.update("lieux", j, **garde)
            apres()

        def modifier():
            i = sel()
            if not i:
                return
            r = etat["L"][i]
            import sys
            Formulaire = getattr(sys.modules.get("__main__"), "Formulaire", None) or __import__("genealogie").Formulaire
            res = Formulaire(cadre.winfo_toplevel(), f"Lieu – {etat['N'][i]}",
                             [("nom", "Nom", "entry", None), ("type", "Type", "combo_libre", TYPES),
                              ("code_insee", "Code INSEE", "entry", None), ("note", "Note", "text", None)],
                             {k: r.get(k) for k in ("nom", "type", "code_insee", "note")}).result
            if res and res.get("nom"):
                app.db.update("lieux", i, **{k: (v or None) for k, v in res.items()})
                apres(i)

        def deplacer():
            i = sel()
            if not i:
                return
            # on ne peut pas le ranger dans lui-même ni dans ce qu'il contient
            L, exclus, pile = etat["L"], {i}, [i]
            while pile:
                x = pile.pop()
                for j, r in L.items():
                    if r["parent_id"] == x and j not in exclus:
                        exclus.add(j)
                        pile.append(j)
            p = choisir_lieu(f"Ranger « {L[i]['nom']} » dans :", exclus)
            if p is None:
                return
            app.db.update("lieux", i, parent_id=p or None)
            apres(i)

        def fusionner():
            i = sel()
            if not i:
                return
            N = etat["N"]
            cible = choisir_lieu(f"« {N[i]} » est le même lieu que :", {i})
            if not cible:
                return
            if not messagebox.askyesno("Fusionner", f"Tout ce qui est à « {N[i]} » passera à « {N[cible]} ».\n"
                                       f"« {etat['L'][i]['nom']} » sera gardé comme ancien nom.\n\nContinuer ?"):
                return
            fusionner_vers(i, cible)
            apres(cible)

        def fusionner_vers(i, cible):
            """Tout ce qui pointe sur le lieu i (renseignements, sépultures, lieux rangés dedans, domiciles des témoins,
            anciens noms…) passe sur « cible », puis i est supprimé ; son nom est gardé comme ancien nom s'il diffère."""
            db = app.db
            if etat["L"][i]["nom"] != etat["L"][cible]["nom"]:
                db.upsert("lieux_noms", dict(lieu_id=cible, nom=etat["L"][i]["nom"], note="fusionné", origine="manuel"))
            db.rediriger("lieux", i, cible)

        def fusion_groupee():
            groupes = {}
            for i, r in etat["L"].items():
                groupes.setdefault((str(r.get("parent_id") or ""), _cle(r["nom"])), []).append(i)
            garder = lambda ids: max(ids, key=lambda j: (etat["cnt"].get(j, 0), any(ord(ch) > 127 for ch in etat["L"][j]["nom"])))
            paires = []
            for ids in groupes.values():
                if len(ids) > 1:
                    k = garder(ids)
                    paires += [(j, k) for j in ids if j != k]
            if not paires:
                messagebox.showinfo("Lieux", "Aucun doublon : pas deux lieux de même nom (aux accents, majuscules et traits "
                                             "d'union près) rangés au même endroit.")
                return
            w = tk.Toplevel(cadre)
            w.title("Fusionner les graphies proches")
            w.transient(cadre.winfo_toplevel())
            w.geometry("980x480")
            tk.Label(w, fg="#000000", justify="left", anchor="w", font=("Segoe UI", 10), wraplength=940,
                     text="Deux lieux rangés au même endroit, dont le nom ne diffère que par les accents, les majuscules ou "
                          "les traits d'union. Pour chaque ligne cochée, tout ce qui est au lieu de gauche passe au lieu de "
                          "droite (renseignements, sépultures, rues et numéros rangés dedans…), puis le lieu de gauche est "
                          "supprimé ; son nom est gardé comme ancien nom.\n"
                          "Clic sur une ligne : cocher / décocher.  Double-clic : inverser (garder l'autre).").pack(fill="x", padx=10, pady=8)
            pt = ttk.Treeview(w, columns=("ok", "mal", "nm", "bon", "nb"), show="headings")
            for c_, t_, wd in (("ok", "", 40), ("mal", "Supprimer", 360), ("nm", "Renseign.", 80),
                               ("bon", "Remplacer par", 360), ("nb", "Renseign.", 80)):
                pt.heading(c_, text=t_)
                pt.column(c_, width=wd, anchor="center" if c_ in ("ok", "nm", "nb") else "w")
            pt.pack(fill="both", expand=True, padx=10)
            lignes = {}

            def mettre(iid, mal, bon, coche="☑"):
                lignes[iid] = (mal, bon)
                pt.item(iid, values=(coche, etat["N"].get(mal, etat["L"][mal]["nom"]), etat["cnt"].get(mal, 0),
                                     etat["N"].get(bon, etat["L"][bon]["nom"]), etat["cnt"].get(bon, 0)))
            for k, (mal, bon) in enumerate(paires):
                pt.insert("", "end", iid=str(k))
                mettre(str(k), mal, bon)

            def clic(e):
                it = pt.identify_row(e.y)
                if it and pt.identify_region(e.x, e.y) == "cell":
                    mettre(it, *lignes[it], coche="☐" if pt.item(it, "values")[0] == "☑" else "☑")

            def inverser(e):
                it = pt.identify_row(e.y)
                if it:
                    mal, bon = lignes[it]
                    mettre(it, bon, mal, pt.item(it, "values")[0])
            pt.bind("<ButtonRelease-1>", clic)
            pt.bind("<Double-1>", inverser)

            def go():
                n = 0
                for it in pt.get_children():
                    if pt.item(it, "values")[0] != "☑":
                        continue
                    mal, bon = lignes[it]
                    if app.db.id_de("lieux", mal) and app.db.id_de("lieux", bon):
                        fusionner_vers(mal, bon)
                        n += 1
                w.destroy()
                apres()
                messagebox.showinfo("Lieux", f"{n} lieu(x) en double fusionné(s).\n"
                                             "(Si des rues ou des numéros se retrouvent en double, relance la fusion.)")
            b_ = ttk.Frame(w)
            b_.pack(fill="x", padx=10, pady=8)
            ttk.Button(b_, text="Fusionner les lignes cochées", command=go).pack(side="right")
            ttk.Button(b_, text="Annuler", command=w.destroy).pack(side="right", padx=6)
            w.grab_set()

        def anciens_noms():
            i = sel()
            if not i:
                return
            nom = simpledialog.askstring("Ancien nom", f"Ancien nom ou autre graphie de « {etat['N'][i]} » :", parent=cadre)
            if nom and nom.strip():
                note = simpledialog.askstring("Ancien nom", "Précision (ex. « avant 1789 », « en breton ») :", parent=cadre) or ""
                app.db.upsert("lieux_noms", dict(lieu_id=i, nom=nom.strip(), note=note.strip() or None, origine="manuel"))
                apres()

        def supprimer():
            i = sel()
            if not i:
                return
            db = app.db
            n = db.usages_lieu(i)
            if n:
                messagebox.showinfo("Supprimer", "Ce lieu sert encore (renseignements, sépultures ou lieux rangés dedans).\n"
                                    "Utilise plutôt « Fusionner » ou « Déplacer ».")
                return
            if messagebox.askyesno("Supprimer", f"Supprimer le lieu « {etat['N'][i]} » ?"):
                for r in [r for r in db.lire("lieux_noms") if r["lieu_id"] == i]:
                    db.delete("lieux_noms", r["id"])
                db.delete("lieux", i)
                apres()

        l1, l2 = ttk.Frame(bt), ttk.Frame(bt)
        l1.pack(fill="x")
        l2.pack(fill="x", pady=(4, 0))
        for t, fn in (("➕ Ajouter un lieu…", nouveau), ("Modifier…", modifier), ("Situer…", situer), ("Déplacer…", deplacer),
                      ("Ancien nom…", anciens_noms), ("Supprimer", supprimer)):
            ttk.Button(l1, text=t, command=fn).pack(side="left", padx=2)
        for t, fn in (("Remplacer par… (doublon, mal écrit)", fusionner), ("Fusionner les graphies proches…", fusion_groupee)):
            ttk.Button(l2, text=t, command=fn).pack(side="left", padx=2)

        tv.bind("<<TreeviewSelect>>", montrer_faits)
        tv.bind("<Double-1>", lambda e: modifier() if tv.focus() in etat["L"] else None)
        fv.bind("<Double-1>", aller)
        q.trace_add("write", remplir)

        def rafraichir():
            charger()
            remplir()
            montrer_faits()

        app.on("data_changed", lambda: (charger(), remplir()))
        rafraichir()

    app.add_main_tab("📍 Lieux", build, groupe="references")
