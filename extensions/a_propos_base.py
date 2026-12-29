# -*- coding: utf-8 -*-
"""
Extension : À propos de la base.
Grande page « ℹ À propos de la base » (rubrique ANALYSE) : la base en chiffres, en tableau de bord.
- En haut, les grands chiffres : personnes de l'arbre, autres personnes (témoins, mairie…), couples, événements,
  lieux, actes.
- Puis une carte par thème (famille, couples, événements, lieux, actes et sources, rôles dans les actes, écartés),
  avec ses chiffres et des barres pour les répartitions (par branche, par type, par rôle…).
- En bas, le fichier de la base (taille, date, journal).
« ↻ Actualiser » refait le compte (il se refait aussi après chaque modification). Lecture seule.
"""
import os
import math
import datetime
import tkinter as tk
from tkinter import ttk

EXTENSION = {
    "nom": "À propos de la base",
    "version": "2.0",
    "auteur": "Claude",
    "description": "Page « ℹ À propos de la base » : la base en chiffres (grands chiffres, cartes par thème, barres).",
}
NOIR = "#000000"
BLANC = "#FFFFFF"
FOND = "#F2F4F7"
BORD = "#C9D1DC"
# une couleur par thème (barres et bandeau de la carte) ; le texte reste toujours noir
COULEURS = {"famille": "#4A7BD0", "couples": "#C0567E", "evenements": "#2E9C7A", "lieux": "#B9822A",
            "actes": "#6B5FC7", "roles": "#3C8FB0", "ecartes": "#A0603A"}
CLAIR = {"famille": "#E3ECFA", "couples": "#F8E3EC", "evenements": "#E0F3EC", "lieux": "#F7EEDC",
         "actes": "#EAE7FA", "roles": "#E0EFF5", "ecartes": "#F4E8E0"}


def nb(x):
    return f"{x:,}".replace(",", " ") if isinstance(x, int) else ("" if x is None else str(x))


def setup(app):
    def build(fr):
        haut = tk.Frame(fr, bg=FOND)
        haut.pack(fill="x")
        tk.Label(haut, text="La base en chiffres", font=("Segoe UI", 18, "bold"), fg=NOIR, bg=FOND).pack(side="left", padx=14, pady=(10, 6))
        info = tk.StringVar()
        ttk.Button(haut, text="↻ Actualiser", command=lambda: remplir()).pack(side="right", padx=14)
        tk.Label(haut, textvariable=info, font=("Segoe UI", 9), fg=NOIR, bg=FOND).pack(side="right")

        zone = tk.Frame(fr, bg=FOND)
        zone.pack(fill="both", expand=True)
        cv = tk.Canvas(zone, bg=FOND, highlightthickness=0)
        sb = ttk.Scrollbar(zone, command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        dedans = tk.Frame(cv, bg=FOND)
        fen = cv.create_window(0, 0, window=dedans, anchor="nw")
        etat = {"cartes": [], "largeur": 0}

        def redim(e):
            cv.itemconfigure(fen, width=e.width)
            if etat["largeur"] != e.width:
                placer(e.width)

        dedans.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", redim)
        cv.bind("<Enter>", lambda e: cv.bind_all("<MouseWheel>", lambda ev: cv.yview_scroll(int(-ev.delta / 120), "units")))
        cv.bind("<Leave>", lambda e: cv.unbind_all("<MouseWheel>"))

        def un(sql, args=()):
            try:
                r = app.base.con.execute(sql, args).fetchone()
                return r[0] if r else None
            except Exception:
                return None

        def tous(sql, args=()):
            try:
                return [tuple(r) for r in app.base.con.execute(sql, args).fetchall()]
            except Exception:
                return []

        # ---------------------------------------------------------------- éléments graphiques
        def grand_chiffre(parent, valeur, libelle, theme, detail=""):
            f = tk.Frame(parent, bg=BLANC, highlightbackground=BORD, highlightthickness=1)
            tk.Frame(f, bg=COULEURS[theme], height=5).pack(fill="x")
            tk.Label(f, text=nb(valeur), font=("Segoe UI", 26, "bold"), fg=NOIR, bg=BLANC).pack(anchor="w", padx=14, pady=(6, 0))
            tk.Label(f, text=libelle, font=("Segoe UI", 10, "bold"), fg=NOIR, bg=BLANC).pack(anchor="w", padx=14)
            tk.Label(f, text=detail, font=("Segoe UI", 9), fg=NOIR, bg=BLANC, justify="left", wraplength=190).pack(anchor="w", padx=14, pady=(0, 10))
            return f

        def carte(titre, theme):
            f = tk.Frame(dedans, bg=BLANC, highlightbackground=BORD, highlightthickness=1)
            bandeau = tk.Frame(f, bg=CLAIR[theme])
            bandeau.pack(fill="x")
            tk.Frame(bandeau, bg=COULEURS[theme], width=6).pack(side="left", fill="y")
            tk.Label(bandeau, text=titre, font=("Segoe UI", 12, "bold"), fg=NOIR, bg=CLAIR[theme]).pack(side="left", padx=10, pady=6)
            corps = tk.Frame(f, bg=BLANC)
            corps.pack(fill="both", expand=True, padx=12, pady=10)
            etat["cartes"].append(f)
            return corps

        def chiffres(corps, lignes):
            """Petits chiffres : [(libellé, valeur, précision)] sur deux colonnes."""
            g = tk.Frame(corps, bg=BLANC)
            g.pack(fill="x", anchor="w")
            for k, (lib, val, det) in enumerate(lignes):
                c = tk.Frame(g, bg=BLANC)
                c.grid(row=k // 2, column=k % 2, sticky="nw", padx=(0, 26), pady=3)
                tk.Label(c, text=nb(val), font=("Segoe UI", 15, "bold"), fg=NOIR, bg=BLANC).pack(anchor="w")
                tk.Label(c, text=lib + (f"  ({det})" if det else ""), font=("Segoe UI", 9), fg=NOIR, bg=BLANC,
                         wraplength=230, justify="left").pack(anchor="w")

        def barres(corps, titre, donnees, theme, maxi=10, trier=True):
            """Barres horizontales : [(libellé, valeur)], les plus grandes d'abord ; au-delà de maxi, « n autres »."""
            donnees = [(str(l), v) for l, v in donnees if v]
            if not donnees:
                return
            if trier:
                donnees.sort(key=lambda x: -x[1])
            if len(donnees) > maxi:
                reste = sum(v for _, v in donnees[maxi - 1:])
                donnees = donnees[:maxi - 1] + [(f"{len(donnees) - maxi + 1} autres", reste)]
            tk.Label(corps, text=titre, font=("Segoe UI", 10, "bold"), fg=NOIR, bg=BLANC).pack(anchor="w", pady=(10, 2))
            h, lab, larg = 22, 175, 240
            c = tk.Canvas(corps, bg=BLANC, highlightthickness=0, width=lab + larg + 70, height=h * len(donnees) + 4)
            c.pack(anchor="w")
            vmax = max(v for _, v in donnees)
            for k, (l, v) in enumerate(donnees):
                y = k * h + 2
                c.create_text(lab - 8, y + h / 2, text=l if len(l) <= 27 else l[:26] + "…", anchor="e", font=("Segoe UI", 9), fill=NOIR)
                w = max(3, larg * v / vmax)
                c.create_rectangle(lab, y + 4, lab + w, y + h - 4, fill=COULEURS[theme], outline="")
                c.create_text(lab + w + 6, y + h / 2, text=nb(v), anchor="w", font=("Segoe UI", 9, "bold"), fill=NOIR)

        def jauge(corps, libelle, part, total, theme):
            """« 246 sur 678 (36 %) » avec une barre de pourcentage."""
            if not total:
                return
            f = tk.Frame(corps, bg=BLANC)
            f.pack(fill="x", anchor="w", pady=(6, 0))
            pc = round(100 * part / total)
            tk.Label(f, text=f"{libelle} : {nb(part)} sur {nb(total)} ({pc} %)", font=("Segoe UI", 9), fg=NOIR, bg=BLANC).pack(anchor="w")
            c = tk.Canvas(f, bg=BLANC, highlightthickness=0, width=420, height=12)
            c.pack(anchor="w", pady=(2, 0))
            c.create_rectangle(0, 2, 420, 10, fill=CLAIR[theme], outline=BORD)
            c.create_rectangle(0, 2, 420 * part / total, 10, fill=COULEURS[theme], outline="")

        def placer(largeur):
            """Les cartes en grille : 2 colonnes si la page est assez large, sinon 1."""
            etat["largeur"] = largeur
            cols = 2 if largeur > 1050 else 1
            for k, f in enumerate(etat["cartes"]):
                f.grid(row=2 + k // cols, column=k % cols, sticky="nsew", padx=10, pady=8)
            for c in range(2):
                dedans.grid_columnconfigure(c, weight=1 if c < cols else 0, uniform="col" if c < cols else "")

        # ---------------------------------------------------------------- le compte
        def remplir(*_):
            for w in dedans.winfo_children():
                w.destroy()
            etat["cartes"] = []
            m = app.m
            P, U, F = m.P, m.U, m.F
            n_arbre = un("select count(*) from personnes_roles pr join roles r on r.id=pr.role_id where r.libelle='arbre'")
            if not n_arbre:   # pas encore de rôle « arbre » : d'après les branches
                n_arbre = sum(1 for p in P.values() if p.get("branche") != "Témoins (hors arbre)")
            mar = {f["union_id"] for f in F if f["type"] == "Mariage" and f.get("union_id")}

            # --- grands chiffres
            rang = tk.Frame(dedans, bg=FOND)
            rang.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=(4, 6))
            for k, (v, l, t, d) in enumerate((
                    (n_arbre, "personnes dans l'arbre", "famille", f"sur {nb(len(P))} fiches en tout"),
                    (len(P) - n_arbre, "autres personnes", "roles", "témoins, mairie, parrains… (hors arbre)"),
                    (len(U), "couples", "couples", f"{nb(len(mar & set(U)))} avec un mariage noté"),
                    (len(F), "événements", "evenements", "naissances, mariages, domiciles…"),
                    (un("select count(*) from lieux"), "lieux", "lieux",
                     f"{nb(un('select count(*) from lieux where latitude is not null'))} placés sur la carte"),
                    (un("select count(*) from actes"), "actes", "actes", f"{nb(un('select count(*) from actes_fichiers'))} images d'actes"))):
                grand_chiffre(rang, v, l, t, d).grid(row=0, column=k, sticky="nsew", padx=6)
                rang.grid_columnconfigure(k, weight=1, uniform="g")

            # --- famille
            c = carte("Famille", "famille")
            sosas = [int(p["sosa"]) for p in P.values() if str(p.get("sosa") or "").isdigit() and int(p["sosa"]) > 0]
            chiffres(c, [("hommes", sum(1 for p in P.values() if p.get("sexe") == "H"), ""),
                         ("femmes", sum(1 for p in P.values() if p.get("sexe") == "F"), ""),
                         ("ancêtres directs (sosa)", len(sosas), ""),
                         ("générations remontées", int(math.log2(max(sosas))) + 1 if sosas else 0,
                          f"sosa le plus haut : n° {max(sosas)}" if sosas else ""),
                         ("noms de famille", len({(p.get("nom") or "").upper() for p in P.values() if p.get("nom")}), ""),
                         ("prénoms différents", un("select count(*) from prenoms"), "")])
            nais = {f["personne_id"] for f in F if f["type"] in ("Naissance", "Baptême") and f.get("date")} & set(P)
            dec = {f["personne_id"] for f in F if f["type"] in ("Décès", "Inhumation") and (f.get("date") or f.get("lieu"))} & set(P)
            jauge(c, "Naissance (ou baptême) datée", len(nais), len(P), "famille")
            jauge(c, "Décès (ou inhumation) connu", len(dec), len(P), "famille")
            br = {}
            for p in P.values():
                b = p.get("branche") or "?"
                if b != "Témoins (hors arbre)":
                    br[b] = br.get(b, 0) + 1
            barres(c, "Personnes par branche", list(br.items()), "famille")

            # --- couples
            c = carte("Couples", "couples")
            chiffres(c, [("unions", len(U), ""), ("avec un mariage noté", len(mar & set(U)), ""),
                         ("divorces notés", sum(1 for f in F if f["type"] == "Divorce"), ""),
                         ("unions sans mariage noté", len(set(U) - mar), ""),
                         ("personnes avec plusieurs unions", sum(1 for p in P.values() if len(p.get("unions") or []) > 1), ""),
                         ("n° de noce renseignés", len(getattr(m, "RANG", {})), "")])
            siecles = {}
            for f in F:
                y = app.year(f.get("date")) if f["type"] == "Mariage" else None
                if y:
                    siecles[(y - 1) // 100 + 1] = siecles.get((y - 1) // 100 + 1, 0) + 1
            barres(c, "Mariages par siècle", [(f"{s}e siècle", n) for s, n in sorted(siecles.items())], "couples", trier=False)

            # --- événements
            c = carte("Événements", "evenements")
            annees = sorted(y for y in (app.year(f.get("date")) for f in F) if y)
            chiffres(c, [("événements", len(F), ""),
                         ("prouvés par un acte ou une source", un("select count(distinct fait_id) from faits_sources"), ""),
                         ("le plus ancien", str(annees[0]) if annees else "", ""),
                         ("le plus récent", str(annees[-1]) if annees else "", "")])
            types = {}
            for f in F:
                types[f["type"]] = types.get(f["type"], 0) + 1
            barres(c, "Par type", list(types.items()), "evenements")

            # --- lieux
            c = carte("Lieux", "lieux")
            nl = un("select count(*) from lieux") or 0
            chiffres(c, [("lieux", nl, ""),
                         ("utilisés par un événement", un("select count(distinct lieu_id) from faits where lieu_id is not null"), "")])
            jauge(c, "Placés sur la carte (GPS)", un("select count(*) from lieux where latitude is not null and longitude is not null") or 0, nl, "lieux")
            barres(c, "Par type de lieu", tous("select t.libelle, count(*) from lieux l join types_lieux t on t.id=l.type_lieu_id group by t.libelle"), "lieux")

            # --- actes et sources
            c = carte("Actes et sources", "actes")
            na = un("select count(*) from actes") or 0
            chiffres(c, [("actes", na, ""), ("images d'actes", un("select count(*) from actes_fichiers"), ""),
                         ("sources", un("select count(*) from sources"), ""),
                         ("actes transcrits", un("select count(*) from actes where texte is not null and trim(texte) <> ''"), "")])
            jauge(c, "Actes qui prouvent au moins un événement",
                  un("select count(distinct acte_id) from faits_sources where acte_id is not null") or 0, na, "actes")
            barres(c, "Actes par type", tous("select coalesce(type,'?'), count(*) from actes group by type"), "actes")

            # --- rôles
            c = carte("Rôles dans les actes", "roles")
            chiffres(c, [("rôles notés (participations)", un("select count(*) from participations"), ""),
                         ("personnes différentes", un("select count(distinct personne_id) from participations"), "")])
            barres(c, "Par rôle", tous("select r.libelle, count(*) from participations p join roles r on r.id=p.role_id group by r.libelle"), "roles")

            # --- écartés, notes, sépultures
            c = carte("Écartés, notes et sépultures", "ecartes")
            chiffres(c, [("écartés", un("select count(*) from ecartes"), ""),
                         ("notes et commentaires", un("select count(*) from notes"), ""),
                         ("sépultures", un("select count(*) from sepultures"), ""),
                         ("photos de sépultures", un("select count(*) from sepultures_fichiers"), "")])
            barres(c, "Écartés par genre", tous("select coalesce(genre,'(sans genre)'), count(*) from ecartes group by genre"), "ecartes", maxi=8)

            # --- le fichier (petite ligne en bas)
            chemin = getattr(app.base, "path", "")
            if chemin and os.path.exists(chemin):
                txt = (f"Fichier : {chemin} — {os.path.getsize(chemin) / 1048576:.1f} Mo — modifié le "
                       f"{datetime.datetime.fromtimestamp(os.path.getmtime(chemin)).strftime('%d/%m/%Y à %H:%M')} — "
                       f"{nb(un('select count(*) from journal'))} modifications notées dans le journal")
                tk.Label(dedans, text=txt, font=("Segoe UI", 9), fg=NOIR, bg=FOND, wraplength=1200, justify="left").grid(
                    row=99, column=0, columnspan=2, sticky="w", padx=12, pady=(4, 14))
            info.set("Compté le " + datetime.datetime.now().strftime("%d/%m/%Y à %H:%M"))
            placer(max(cv.winfo_width(), etat["largeur"] or 1300))

        app.on("data_changed", remplir)
        remplir()

    app.add_main_tab("ℹ À propos de la base", build, groupe="analyse")
