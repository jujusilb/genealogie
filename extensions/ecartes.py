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
    "version": "1.0",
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


def setup(app):
    def build(cadre):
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

        pane = ttk.PanedWindow(cadre, orient="horizontal")
        pane.pack(fill="both", expand=True)
        g, d = ttk.Frame(pane, padding=4), ttk.Frame(pane, padding=4)
        pane.add(g, weight=3)
        pane.add(d, weight=4)

        cols = (("n", "N°", 50), ("quoi", "Qui / quoi", 360), ("genre", "Genre", 150),
                ("date", "Date du document", 110), ("le", "Écarté le", 90))
        tv = ttk.Treeview(g, columns=[c for c, _, _ in cols], show="headings")
        for c, t, w in cols:
            tv.heading(c, text=t)
            tv.column(c, width=w, anchor="center" if c in ("n", "date", "le") else "w")
        sb = ttk.Scrollbar(g, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")

        # --- la fiche
        bt = ttk.Frame(d)
        bt.pack(fill="x", pady=(0, 4))
        b_pers = ttk.Button(bt, text="Aller sur la personne concernée", command=lambda: aller_personne())
        b_acte = ttk.Button(bt, text="Voir l'acte", command=lambda: voir_acte())
        b_fich = ttk.Button(bt, text="Ouvrir le fichier", command=lambda: ouvrir_fichier())
        for b in (b_pers, b_acte, b_fich):
            b.pack(side="left", padx=(0, 6))
        fr_txt = ttk.Frame(d)
        fr_txt.pack(fill="both", expand=True)
        txt = tk.Text(fr_txt, wrap="word", fg=NOIR, bg=BLANC, font=("Segoe UI", 10), padx=8, pady=6, height=18,
                      relief="solid", borderwidth=1)
        sbt = ttk.Scrollbar(fr_txt, command=txt.yview)
        txt.configure(yscrollcommand=sbt.set)
        txt.pack(side="left", fill="both", expand=True)
        sbt.pack(side="left", fill="y")
        txt.tag_configure("titre", font=("Segoe UI", 12, "bold"), foreground=NOIR, spacing3=6)
        txt.tag_configure("etiquette", font=("Segoe UI", 10, "bold"), foreground=NOIR)
        txt.tag_configure("texte", foreground=NOIR)
        txt.tag_configure("acte", font=("Consolas", 9), foreground=NOIR, lmargin1=10, lmargin2=10)

        ttk.Label(d, text="Écartés liés (double-clic : voir sa fiche)", foreground=NOIR).pack(anchor="w", pady=(6, 0))
        lv = ttk.Treeview(d, columns=("n", "quoi", "pourquoi"), show="headings", height=6)
        for c, t, w in (("n", "N°", 50), ("quoi", "Qui / quoi", 330), ("pourquoi", "Lien", 150)):
            lv.heading(c, text=t)
            lv.column(c, width=w, anchor="center" if c == "n" else "w")
        lv.pack(fill="x")

        etat = {"E": {}, "cur": None}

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
                if genre.get() != "Tous" and (r["genre"] or "") != genre.get():
                    continue
                if f and f not in sans_accent(" ".join(str(r.get(c) or "") for c in ("quoi", "raison", "note", "genre", "acte_titre"))).lower():
                    continue
                tv.insert("", "end", iid=str(i), values=(i, r["quoi"] or "", r["genre"] or "", r["date_doc"] or "", r["ecarte_le"] or ""))
                k += 1
            if sel and tv.exists(sel[0]):
                tv.selection_set(sel[0])
                tv.see(sel[0])
            info.set(f"{k} écarté(s) affiché(s) sur {len(etat['E'])}")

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
            txt.configure(state="normal")
            txt.delete("1.0", "end")

            def ligne(etiq, val):
                if val:
                    txt.insert("end", etiq + " : ", "etiquette")
                    txt.insert("end", str(val) + "\n", "texte")

            txt.insert("end", f"Écarté n° {r['id']}" + (f" — {r['genre']}" if r["genre"] else "") + "\n", "titre")
            ligne("Ce qu'on sait", r["quoi"])
            ligne("Pourquoi il est écarté", r["raison"])
            ligne("Date du document", r["date_doc"])
            ligne("Note", r["note"])
            ligne("Écarté le", r["ecarte_le"])
            if r.get("personne_id"):
                ligne("Personne de la base concernée", personne_txt(r["personne_id"]))
            if r.get("acte_id"):
                ligne("Acte", f"{r['acte_titre'] or ''} (acte n° {r['acte_id']})")
            if r.get("source_titre"):
                ligne("Source", r["source_titre"])
            ligne("Fichier", r["fichier"])
            corps = corps_acte(r.get("acte_texte"))
            if corps:
                txt.insert("end", "\nTranscription de l'acte :\n", "etiquette")
                txt.insert("end", corps + "\n", "acte")
            txt.configure(state="disabled")

            b_pers.state(["!disabled"] if r.get("personne_id") and str(r["personne_id"]) in app.m.P else ["disabled"])
            b_acte.state(["!disabled"] if r.get("acte_id") else ["disabled"])
            b_fich.state(["!disabled"] if chemin_fichier(r) else ["disabled"])

            lv.delete(*lv.get_children(""))
            for i, pourquoi in lies(r).items():
                lv.insert("", "end", iid=str(i), values=(i, etat["E"][i]["quoi"] or "", pourquoi))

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
