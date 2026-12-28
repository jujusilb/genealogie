# -*- coding: utf-8 -*-
"""
Extension : Écartés.
Grand onglet « 🚫 Écartés » (rubrique RECHERCHES) : la liste de tout ce qui a été écarté de l'arbre (homonymes,
personnes citées, naissances / mariages / décès hors base…), avec à droite une petite fiche de ce qu'on sait :
- qui c'est (ce que dit le document), pourquoi c'est écarté, la date du document, la note ;
- la personne de la base concernée (bouton : y aller) ;
- l'acte d'où ça vient (bouton : voir l'image) et sa transcription ;
- les écartés liés : cités dans la raison ou la note (« voir écarté 68 »), du même acte, ou portant le même nom.
Lecture seule : l'extension ne modifie rien dans la base.
"""
import os
import re
import unicodedata
import tkinter as tk
from tkinter import ttk, messagebox

EXTENSION = {
    "nom": "Écartés",
    "version": "1.1",
    "auteur": "Claude",
    "description": "Liste des écartés (homonymes, personnes citées…) avec une fiche de ce qu'on sait d'eux.",
}
NOIR = "#000000"
BLANC = "#FFFFFF"
MOTS_VIDES = {"DE", "DU", "DES", "LA", "LE", "LES", "ET", "EN", "AU", "AUX", "NEE", "NE", "FILS", "FILLE", "VEUVE",
              "PARIS", "RUE", "ACTE", "FICHE", "SA", "SON", "SES", "CHEZ", "SUR", "PAR", "POUR", "AVEC"}


def sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")


def noms_en_capitales(texte):
    """Les mots en MAJUSCULES (3 lettres ou plus) : en principe les noms de famille."""
    mots = re.findall(r"\b[A-ZÀ-ÖØ-Þ][A-ZÀ-ÖØ-Þ'\-]{2,}\b", texte or "")
    return {sans_accent(m) for m in mots} - MOTS_VIDES


CATEGORIES = (("tout", "Tout"), ("personnes", "Personnes"), ("adresses", "Adresses"),
              ("documents", "Documents"), ("orthographe", "Orthographe"))
ZEBRE = "#E8EEF4"      # une ligne sur deux (texte noir : reste lisible)
BANDEAU = "#C9D6E3"    # fond des titres de bloc dans la fiche
FOND_ACTE = "#F3F1E6"  # fond de la transcription


def categorie(genre):
    g = sans_accent(genre or "").lower()
    if g.startswith("adresse"):
        return "adresses"
    if g in ("document", "fiche matricule"):
        return "documents"
    if g == "orthographe":
        return "orthographe"
    return "personnes"


def setup(app):
    def build(cadre):
        st = ttk.Style()
        st.configure("Ecartes.Treeview", rowheight=24, foreground=NOIR, background=BLANC, fieldbackground=BLANC)
        st.configure("Ecartes.Treeview.Heading", font=("Segoe UI", 9, "bold"), foreground=NOIR)

        # --- en haut : catégories, puis recherche et genre
        cats = ttk.Frame(cadre, padding=(6, 6, 6, 0))
        cats.pack(fill="x")
        cat = tk.StringVar(value="tout")
        boutons_cat = {}
        for c, t in CATEGORIES:
            b = ttk.Radiobutton(cats, text=t, value=c, variable=cat, style="Toolbutton", command=lambda: remplir())
            b.pack(side="left", padx=(0, 4), ipadx=6, ipady=2)
            boutons_cat[c] = (b, t)
        haut = ttk.Frame(cadre, padding=6)
        haut.pack(fill="x")
        ttk.Label(haut, text="Chercher :", foreground=NOIR).pack(side="left")
        q = tk.StringVar()
        ttk.Entry(haut, textvariable=q, width=28).pack(side="left", padx=4)
        ttk.Label(haut, text="Genre :", foreground=NOIR).pack(side="left", padx=(12, 2))
        genre = tk.StringVar(value="Tous")
        cb = ttk.Combobox(haut, textvariable=genre, state="readonly", width=24)
        cb.pack(side="left")
        info = tk.StringVar()
        ttk.Label(haut, textvariable=info, foreground=NOIR).pack(side="left", padx=12)
        ttk.Separator(cadre).pack(fill="x", padx=6)

        pane = ttk.PanedWindow(cadre, orient="horizontal")
        pane.pack(fill="both", expand=True, pady=(6, 0))
        g = ttk.LabelFrame(pane, text=" Liste des écartés ", padding=4)
        d = ttk.Frame(pane, padding=(8, 0, 0, 0))
        pane.add(g, weight=3)
        pane.add(d, weight=4)

        cols = (("n", "N°", 45), ("quoi", "Qui / quoi", 380), ("genre", "Genre", 150),
                ("date", "Date du document", 115), ("le", "Écarté le", 85))
        tv = ttk.Treeview(g, columns=[c for c, _, _ in cols], show="headings", style="Ecartes.Treeview")
        for c, t, w in cols:
            tv.heading(c, text=t)
            tv.column(c, width=w, minwidth=40, anchor="center" if c in ("n", "date", "le") else "w")
        tv.tag_configure("impair", background=ZEBRE, foreground=NOIR)
        tv.tag_configure("pair", background=BLANC, foreground=NOIR)
        sb = ttk.Scrollbar(g, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")

        # --- à droite : la fiche (blocs séparés), puis les écartés liés
        ff = ttk.LabelFrame(d, text=" Fiche ", padding=2)
        ff.pack(fill="both", expand=True)
        txt = tk.Text(ff, wrap="word", fg=NOIR, bg=BLANC, font=("Segoe UI", 10), padx=10, pady=8, height=18,
                      relief="flat", borderwidth=0, cursor="arrow")
        sbt = ttk.Scrollbar(ff, command=txt.yview)
        txt.configure(yscrollcommand=sbt.set)
        txt.pack(side="left", fill="both", expand=True)
        sbt.pack(side="left", fill="y")
        txt.tag_configure("titre", font=("Segoe UI", 14, "bold"), foreground=NOIR, spacing3=2)
        txt.tag_configure("sous_titre", font=("Segoe UI", 10, "italic"), foreground=NOIR, spacing3=4)
        txt.tag_configure("bandeau", font=("Segoe UI", 10, "bold"), foreground=NOIR, background=BANDEAU,
                          spacing1=14, spacing3=4, lmargin1=6, lmargin2=6)
        txt.tag_configure("corps", foreground=NOIR, lmargin1=14, lmargin2=14, rmargin=8, spacing1=4, spacing3=2)
        txt.tag_configure("etiq", font=("Segoe UI", 10, "bold"), foreground=NOIR, lmargin1=14, lmargin2=14, spacing1=3)
        txt.tag_configure("acte", font=("Consolas", 9), foreground=NOIR, background=FOND_ACTE,
                          lmargin1=14, lmargin2=14, rmargin=8, spacing1=1)

        fl = ttk.LabelFrame(d, text=" Écartés liés (double-clic : voir sa fiche) ", padding=4)
        fl.pack(fill="x", pady=(8, 0))
        lv = ttk.Treeview(fl, columns=("n", "quoi", "pourquoi"), show="headings", height=6, style="Ecartes.Treeview")
        for c, t, w in (("n", "N°", 45), ("quoi", "Qui / quoi", 330), ("pourquoi", "Lien", 170)):
            lv.heading(c, text=t)
            lv.column(c, width=w, minwidth=40, anchor="center" if c == "n" else "w")
        lv.tag_configure("impair", background=ZEBRE, foreground=NOIR)
        lv.tag_configure("pair", background=BLANC, foreground=NOIR)
        lv.pack(fill="x")

        etat = {"E": {}, "cur": None, "boutons": []}

        def zebrer(arbre):
            for k, it in enumerate(arbre.get_children("")):
                arbre.item(it, tags=("impair" if k % 2 else "pair",))

        # après un tri par clic sur l'en-tête, on refait l'alternance des couleurs
        for arbre in (tv, lv):
            arbre.bind("<ButtonRelease-1>", lambda e, a=arbre: a.after_idle(lambda: zebrer(a))
                       if a.identify_region(e.x, e.y) == "heading" else None, add="+")

        def racine_actes():
            if getattr(app, "visionneuse", None):
                try:
                    return app.visionneuse.ch.actes()
                except Exception:
                    pass
            return os.path.normpath(app.setting("actes_dossier", os.path.join(app.moteur.APPLI, "..", "SOURCE", "PRINCIPAL")))

        def charger():
            b = app.base
            E = {}
            for r in b.q("""select e.*, a.titre acte_titre, a.texte acte_texte, s.titre source_titre
                            from ecartes e left join actes a on a.id=e.acte_id left join sources s on s.id=e.source_id
                            order by e.id"""):
                r["noms"] = noms_en_capitales(r.get("quoi"))
                E[r["id"]] = r
            etat["E"] = E
            genres = sorted({r["genre"] or "" for r in E.values()} - {""}, key=sans_accent)
            cb["values"] = ["Tous"] + genres
            if genre.get() not in cb["values"]:
                genre.set("Tous")

        def remplir(*_):
            sel = tv.selection()
            tv.delete(*tv.get_children(""))
            f = sans_accent(q.get()).lower().strip()
            k = 0
            for i, r in etat["E"].items():
                if cat.get() != "tout" and categorie(r["genre"]) != cat.get():
                    continue
                if genre.get() != "Tous" and (r["genre"] or "") != genre.get():
                    continue
                if f and f not in sans_accent(" ".join(str(r.get(c) or "") for c in ("quoi", "raison", "note", "genre", "acte_titre"))).lower():
                    continue
                tv.insert("", "end", iid=str(i), values=(i, r["quoi"] or "", r["genre"] or "", r["date_doc"] or "", r["ecarte_le"] or ""))
                k += 1
            zebrer(tv)
            if sel and tv.exists(sel[0]):
                tv.selection_set(sel[0])
                tv.see(sel[0])
            info.set(f"{k} écarté(s) affiché(s) sur {len(etat['E'])}")
            for c, (b, t) in boutons_cat.items():
                n = len(etat["E"]) if c == "tout" else sum(1 for r in etat["E"].values() if categorie(r["genre"]) == c)
                b.configure(text=f"{t} ({n})")

        def personne_txt(pid):
            p = app.m.P.get(str(pid))
            if not p:
                return f"n° {pid} (introuvable)"
            vie = []
            for t, sig in ((("Naissance", "Baptême"), "°"), (("Décès", "Inhumation"), "†")):
                try:
                    fa = app.m.premier(str(pid), *t)
                except Exception:
                    fa = None
                if fa and fa.get("date"):
                    vie.append(f"{sig} {app.fdate(fa['date'])}")
            return app.m.nom(str(pid)) + (f"  ({', '.join(vie)})" if vie else "")

        def corps_acte(texte):
            """La transcription sans son en-tête (tout ce qui précède la ligne de tirets)."""
            texte = texte or ""
            m = re.search(r"^-{20,}\s*$", texte, re.M)
            return texte[m.end():].strip() if m else texte.strip()

        def lies(r):
            E, out = etat["E"], {}
            cites = set()
            for champ in ("raison", "note", "quoi"):
                for m in re.finditer(r"[ée]cart[ée]e?s?\s+((?:n°\s*)?\d+(?:\s*(?:,|et)\s*\d+)*)", r.get(champ) or "", re.I):
                    cites |= {int(x) for x in re.findall(r"\d+", m.group(1))}
            for i in sorted(cites):
                if i in E and i != r["id"]:
                    out[i] = "cité dans sa fiche"
            for i, x in E.items():   # ceux qui le citent
                if i == r["id"] or i in out:
                    continue
                txt_x = " ".join(x.get(c) or "" for c in ("raison", "note", "quoi"))
                if re.search(rf"[ée]cart[ée]e?s?\s+(?:n°\s*)?(?:\d+\s*(?:,|et)\s*)*{r['id']}\b", txt_x, re.I):
                    out[i] = "le cite"
            if r.get("acte_id"):
                for i, x in E.items():
                    if i != r["id"] and i not in out and x.get("acte_id") == r["acte_id"]:
                        out[i] = "même acte"
            if r["noms"]:
                for i, x in E.items():
                    if i != r["id"] and i not in out and r["noms"] & x["noms"]:
                        out[i] = "même nom : " + ", ".join(sorted(r["noms"] & x["noms"]))
            return out

        def montrer(*_):
            s = tv.selection()
            if not s:
                return
            r = etat["E"].get(int(s[0]))
            if not r:
                return
            etat["cur"] = r
            for b in etat["boutons"]:
                b.destroy()
            etat["boutons"] = []
            txt.configure(state="normal")
            txt.delete("1.0", "end")

            def bloc(titre):
                txt.insert("end", "  " + titre.upper() + "\n", "bandeau")

            def texte(val):
                txt.insert("end", str(val) + "\n", "corps")

            def champ(etiq, val):
                if val:
                    txt.insert("end", etiq + " : ", "etiq")
                    txt.insert("end", str(val) + "\n", "corps")

            def bouton(libelle, fn, actif=True):
                b = ttk.Button(txt, text=libelle, command=fn)
                if not actif:
                    b.state(["disabled"])
                etat["boutons"].append(b)
                txt.insert("end", " ", "corps")
                txt.window_create("end", window=b, padx=4, pady=4)

            txt.insert("end", f"Écarté n° {r['id']}\n", "titre")
            txt.insert("end", (r["genre"] or "sans genre") + "\n", "sous_titre")

            bloc("Ce qu'on sait")
            texte(r["quoi"] or "(rien)")
            if r["raison"]:
                bloc("Pourquoi il est écarté")
                texte(r["raison"])
            if r["note"]:
                bloc("Note")
                texte(r["note"])
            bloc("Repères")
            champ("Date du document", r["date_doc"] or "inconnue")
            champ("Écarté le", r["ecarte_le"] or "?")
            if r.get("personne_id"):
                bloc("Dans la base")
                champ("Personne concernée", personne_txt(r["personne_id"]))
                bouton("Aller sur cette personne", aller_personne, str(r["personne_id"]) in app.m.P)
                txt.insert("end", "\n", "corps")
            if r.get("acte_id") or r.get("fichier") or r.get("source_titre"):
                bloc("Le document")
                if r.get("acte_id"):
                    champ("Acte", f"{r['acte_titre'] or ''} (acte n° {r['acte_id']})")
                champ("Source", r.get("source_titre"))
                champ("Fichier", r["fichier"])
                if r.get("acte_id"):
                    bouton("Voir l'acte", voir_acte)
                if chemin_fichier(r):
                    bouton("Ouvrir le fichier", ouvrir_fichier)
                txt.insert("end", "\n", "corps")
                corps = corps_acte(r.get("acte_texte"))
                if corps:
                    bloc("Transcription de l'acte")
                    txt.insert("end", "\n" + corps + "\n\n", "acte")
            txt.configure(state="disabled")

            lv.delete(*lv.get_children(""))
            for i, pourquoi in lies(r).items():
                lv.insert("", "end", iid=str(i), values=(i, etat["E"][i]["quoi"] or "", pourquoi))
            zebrer(lv)

        def chemin_fichier(r):
            f = (r or {}).get("fichier")
            if not f:
                return None
            for p in (f, os.path.join(racine_actes(), f), os.path.join(os.path.dirname(racine_actes()), f)):
                if os.path.isfile(p):
                    return os.path.normpath(p)
            return None

        def aller_personne():
            r = etat["cur"]
            if r and r.get("personne_id"):
                app.goto_person(str(r["personne_id"]))

        def voir_acte():
            r = etat["cur"]
            if not r or not r.get("acte_id"):
                return
            fichiers = [x["fichier"] for x in app.base.q(
                "select fichier from actes_fichiers where acte_id=? and fichier is not null order by ordre", [r["acte_id"]])]
            if fichiers and getattr(app, "voir_acte", None):
                rac = racine_actes()
                app.voir_acte([os.path.join(rac, f) for f in fichiers], 0, r["acte_titre"] or "")
                return
            p = chemin_fichier(r)
            if p:
                os.startfile(p)
            else:
                messagebox.showinfo("Écartés", "Pas d'image trouvée pour cet acte : seule la transcription est dans la fiche.")

        def ouvrir_fichier():
            p = chemin_fichier(etat["cur"])
            if p:
                os.startfile(p)

        def aller_lie(*_):
            s = lv.selection()
            if not s:
                return
            if not tv.exists(s[0]):   # caché par le filtre : on l'enlève
                q.set("")
                genre.set("Tous")
                remplir()
            tv.selection_set(s[0])
            tv.see(s[0])

        def tout(*_):
            charger()
            remplir()
            montrer()

        tv.bind("<<TreeviewSelect>>", montrer)
        lv.bind("<Double-1>", aller_lie)
        q.trace_add("write", remplir)
        cb.bind("<<ComboboxSelected>>", remplir)
        app.on("data_changed", tout)
        tout()

    app.add_main_tab("🚫 Écartés", build, groupe="recherches")
