# -*- coding: utf-8 -*-
"""Page « 📬 Adresses à valider » (rubrique Recherches).
Claude dépose dans A_IMPORTER\\ADRESSES un fichier par commune (paris.json…) : les adresses trouvées dans les
transcriptions et absentes de la base, avec la personne (si elle a pu être reconnue), la date et l'extrait du document.
Ici : on vérifie (extrait, document), on corrige si besoin, on coche, puis « Mettre en base » crée la rue, le numéro
et l'événement « Domicile » de la personne. Rien n'entre en base sans avoir été coché.
"""
import os, re, json, glob, unicodedata
import tkinter as tk
from tkinter import ttk, messagebox

EXTENSION = {
    "nom": "Adresses à valider",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Adresses trouvées dans les transcriptions : vérifier, corriger, cocher, mettre en base (domiciles).",
}
NOIR = "#000000"
STATUTS = ("à valider", "Toutes", "en base", "rejetée")


def cle(t):
    """« Rue Marcel-Sembat » = « rue marcel sembat » : sans accents, majuscules ni ponctuation."""
    t = unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def setup(app):
    M = app.moteur
    dossier = os.path.join(M.A_IMPORTER, "ADRESSES")

    def build(cadre):
        etat = {"fichier": None, "data": None, "coches": set()}
        haut = ttk.Frame(cadre, padding=(0, 0, 0, 6))
        haut.pack(fill="x")
        ttk.Label(haut, text="📬 Adresses à valider", font=("Segoe UI", 14, "bold"), foreground=NOIR).pack(side="left", padx=(0, 14))
        ttk.Label(haut, text="Commune :", foreground=NOIR).pack(side="left")
        vf = tk.StringVar()
        cbf = ttk.Combobox(haut, textvariable=vf, state="readonly", width=18)
        cbf.pack(side="left", padx=4)
        ttk.Label(haut, text="  Afficher :", foreground=NOIR).pack(side="left")
        vs = tk.StringVar(value="à valider")
        cbs = ttk.Combobox(haut, textvariable=vs, state="readonly", width=12, values=STATUTS)
        cbs.pack(side="left", padx=4)
        avec = tk.BooleanVar(value=False)
        ttk.Checkbutton(haut, text="seulement celles avec une personne", variable=avec, command=lambda: remplir()).pack(side="left", padx=8)
        ttk.Label(haut, text="Chercher :", foreground=NOIR).pack(side="left")
        q = tk.StringVar()
        ttk.Entry(haut, textvariable=q, width=18).pack(side="left", padx=4)
        info = tk.StringVar()
        ttk.Label(cadre, textvariable=info, foreground=NOIR).pack(anchor="w")
        ttk.Label(cadre, foreground=NOIR, wraplength=1100, justify="left",
                  text="Clic sur une ligne : voir l'extrait du document en bas.  Clic sur la case ☐ : cocher.  "
                       "Corrige la personne, le numéro, la rue ou l'arrondissement si besoin, puis « Mettre en base les lignes "
                       "cochées » : la rue, le numéro et le domicile de la personne sont créés.").pack(anchor="w", pady=(0, 4))

        pane = ttk.PanedWindow(cadre, orient="vertical")
        pane.pack(fill="both", expand=True)
        h = ttk.Frame(pane)
        b = ttk.Frame(pane)
        pane.add(h, weight=3)
        pane.add(b, weight=1)
        cols = (("ok", "", 34), ("pers", "Personne", 230), ("num", "N°", 60), ("voie", "Rue", 240), ("arr", "Commune / arr.", 150),
                ("date", "Date", 70), ("statut", "État", 80), ("doc", "Document", 380))
        tv = ttk.Treeview(h, columns=[c for c, _, _ in cols], show="headings", selectmode="browse")
        for c, t, w in cols:
            tv.heading(c, text=t)
            tv.column(c, width=w, anchor="center" if c in ("ok", "num", "arr", "date") else "w", stretch=c == "doc")
        sy = ttk.Scrollbar(h, command=tv.yview)
        tv.configure(yscrollcommand=sy.set)
        sy.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)

        ttk.Label(b, text="Extrait du document (l'adresse est entre 【 】) :", foreground=NOIR,
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ex = tk.Text(b, height=5, wrap="word", font=("Segoe UI", 11), foreground=NOIR, background="#fffdf6")
        ex.pack(fill="both", expand=True)
        bt = ttk.Frame(b)
        bt.pack(fill="x", pady=4)

        def lignes():
            return (etat["data"] or {}).get("lignes", [])

        def par_id(i):
            return next((r for r in lignes() if str(r["id"]) == str(i)), None)

        def sauver():
            json.dump(etat["data"], open(etat["fichier"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)

        def charger(*_):
            fs = sorted(glob.glob(os.path.join(dossier, "*.json")))
            noms = [os.path.splitext(os.path.basename(f))[0] for f in fs]
            cbf["values"] = noms
            if not noms:
                info.set(f"Aucune liste pour l'instant (dossier {dossier}).")
                return
            if vf.get() not in noms:
                vf.set(noms[0])
            etat["fichier"] = os.path.join(dossier, vf.get() + ".json")
            etat["data"] = json.load(open(etat["fichier"], encoding="utf-8"))
            etat["coches"] = set()
            remplir()

        def arr_txt(r):
            if r.get("commune"):
                return r["commune"]
            a = r.get("arrondissement")
            return f"Paris {a}e" if a else "Paris (?)"

        def remplir(*_):
            tv.delete(*tv.get_children())
            f = cle(q.get())
            n = 0
            for r in lignes():
                if vs.get() != "Toutes" and r.get("statut", "à valider") != vs.get():
                    continue
                if avec.get() and not r.get("personne_id"):
                    continue
                if f and f not in cle(" ".join(str(r.get(k, "")) for k in ("personne", "voie", "fichier", "extrait"))):
                    continue
                tv.insert("", "end", iid=str(r["id"]), values=("☑" if str(r["id"]) in etat["coches"] else "☐",
                                                             r.get("personne") or "(personne à choisir)", r["numero"], r["voie"],
                                                             arr_txt(r), r.get("date") or "", r.get("statut", "à valider"),
                                                             r["fichier"]))
                n += 1
            tout = lignes()
            info.set(f"{n} ligne(s) affichée(s) — {sum(1 for r in tout if r.get('statut', 'à valider') == 'à valider')} à valider, "
                     f"{sum(1 for r in tout if r.get('statut') == 'en base')} mises en base, "
                     f"{sum(1 for r in tout if r.get('statut') == 'rejetée')} rejetées — {len(etat['coches'])} cochée(s)")

        def montrer(*_):
            s = tv.selection()
            ex.delete("1.0", "end")
            r = par_id(s[0]) if s else None
            if r:
                ex.insert("end", r.get("extrait", "") + "\n\nDocument : " + "\n           ".join(r.get("sources") or [r["fichier"]]))

        def clic(e):
            it = tv.identify_row(e.y)
            if it and tv.identify_column(e.x) == "#1":
                etat["coches"].symmetric_difference_update({it})
                tv.set(it, "ok", "☑" if it in etat["coches"] else "☐")
                info.set(re.sub(r"\d+ cochée\(s\)$", f"{len(etat['coches'])} cochée(s)", info.get()))

        def choisie():
            s = tv.selection()
            if not s:
                app.rien_choisi("une adresse dans la liste")
                return None
            return par_id(s[0])

        def ouvrir_doc():
            r = choisie()
            if not r:
                return
            rel = r["fichier"]
            ligne = app.base.un("select fichier from actes_fichiers where fichier_texte=? and fichier is not null", [rel])
            voir = getattr(app, "voir_acte", None)
            racine = os.path.normpath(app.setting("actes_dossier", os.path.join(M.APPLI, "..", "SOURCE", "PRINCIPAL")))
            if ligne and voir:
                voir([os.path.join(racine, ligne)], 0, r.get("personne") or rel)
            else:
                trans = os.path.normpath(app.setting("transcriptions_dossier", os.path.join(M.APPLI, "..", "TRANSCRIPTIONS")))
                p = os.path.join(trans, rel)
                if os.path.exists(p):
                    os.startfile(p)
                else:
                    messagebox.showinfo("Document", f"Fichier introuvable :\n{p}")

        def corriger():
            r = choisie()
            if not r:
                return
            w = tk.Toplevel(cadre)
            w.title("Corriger l'adresse")
            w.transient(cadre.winfo_toplevel())
            fr = ttk.Frame(w, padding=10)
            fr.pack(fill="both", expand=True)
            vp = tk.StringVar(value=r.get("personne") or "(personne à choisir)")
            pid = {"v": r.get("personne_id")}
            ttk.Label(fr, text="Personne :", foreground=NOIR).grid(row=0, column=0, sticky="w")
            ttk.Label(fr, textvariable=vp, foreground=NOIR, width=40).grid(row=0, column=1, sticky="w")

            def choisir():
                ch = app.ChoixPersonne(app, app.m, "Qui habitait à cette adresse ?").result
                if ch:
                    pid["v"] = ch
                    vp.set(app.m.nom(ch))
            ttk.Button(fr, text="Choisir…", command=choisir).grid(row=0, column=2, padx=4)
            champs = {}
            for k, (cle_, lab) in enumerate((("numero", "Numéro"), ("voie", "Rue"), ("date", "Date (ex. 1925, 03/1925)")), 1):
                ttk.Label(fr, text=lab + " :", foreground=NOIR).grid(row=k, column=0, sticky="w", pady=2)
                v = tk.StringVar(value=str(r.get(cle_) or ""))
                ttk.Entry(fr, textvariable=v, width=44).grid(row=k, column=1, columnspan=2, sticky="w")
                champs[cle_] = v
            va = tk.StringVar(value=str(r.get("arrondissement") or "?"))
            vc = tk.StringVar(value=r.get("commune") or "")
            if r.get("commune"):
                ttk.Label(fr, text="Commune :", foreground=NOIR).grid(row=4, column=0, sticky="w", pady=2)
                ttk.Entry(fr, textvariable=vc, width=30).grid(row=4, column=1, sticky="w")
            else:
                ttk.Label(fr, text="Arrondissement :", foreground=NOIR).grid(row=4, column=0, sticky="w", pady=2)
                ttk.Combobox(fr, textvariable=va, state="readonly", width=8,
                             values=["?"] + [str(i) for i in range(1, 21)]).grid(row=4, column=1, sticky="w")

            def ok():
                r["personne_id"] = pid["v"]
                r["personne"] = app.m.nom(pid["v"]) if pid["v"] in app.m.P else r.get("personne", "")
                for k_, v in champs.items():
                    r[k_] = v.get().strip()
                r["arrondissement"] = int(va.get()) if va.get().isdigit() else None
                if r.get("commune") and vc.get().strip() and vc.get().strip() != r["commune"]:
                    r["commune"], r["commune_id"] = vc.get().strip(), None
                sauver()
                w.destroy()
                remplir()
                if tv.exists(str(r["id"])):
                    tv.selection_set(str(r["id"]))
            bb = ttk.Frame(fr)
            bb.grid(row=5, column=0, columnspan=3, sticky="e", pady=(10, 0))
            ttk.Button(bb, text="Annuler", command=w.destroy).pack(side="right")
            ttk.Button(bb, text="Enregistrer", command=ok).pack(side="right", padx=6)
            w.grab_set()

        def rejeter():
            r = choisie()
            if not r:
                return
            r["statut"] = "à valider" if r.get("statut") == "rejetée" else "rejetée"
            etat["coches"].discard(str(r["id"]))
            sauver()
            remplir()

        def mettre_en_base():
            ids = [i for i in etat["coches"] if par_id(i) and par_id(i).get("statut", "à valider") == "à valider"]
            if not ids:
                messagebox.showinfo("Adresses", "Coche d'abord les lignes à mettre en base (clic sur la case ☐).")
                return
            sans = [i for i in ids if not par_id(i).get("personne_id")]
            if sans:
                messagebox.showinfo("Adresses", f"{len(sans)} ligne(s) cochée(s) n'ont pas de personne : « Corriger la ligne… » "
                                                "pour la choisir. Les autres vont être mises en base.")
            ids = [i for i in ids if i not in sans]
            if not ids or not messagebox.askyesno("Adresses", f"Mettre en base {len(ids)} domicile(s) ?"):
                return
            base, data = app.base, etat["data"]
            paris_ids = [str(v) for v in (data.get("arrondissements") or {}).values()] + [str(data.get("paris_id"))]

            def lieu_existant(nom, typ, parents):
                """Lieu déjà en base sous un de ces parents, au nom près (accents, majuscules, traits d'union)."""
                for r_ in base.lire("lieux"):
                    if r_["type"] == typ and str(r_["parent_id"]) in parents and cle(r_["nom"]) == cle(nom):
                        return r_["id"]
                return None
            n = 0
            for i in ids:
                r = par_id(i)
                arr = r.get("arrondissement")
                if r.get("commune"):
                    parent = str(r.get("commune_id") or "") or lieu_existant(r["commune"], "commune", [str(r.get("departement_id"))]) \
                        or base.creer_lieu(r["commune"], "commune", str(r.get("departement_id")))
                    r["commune_id"] = parent
                else:
                    arrs = data.get("arrondissements") or {}
                    parent = str(arrs.get(str(arr)) or "") if arr else ""
                    parent = parent or str(data.get("paris_id"))
                voie = (lieu_existant(r["voie"], "voie", [parent]) or (None if arr or r.get("commune") else lieu_existant(r["voie"], "voie", paris_ids))
                        or base.creer_lieu(r["voie"].strip(), "voie", parent))
                lieu = voie
                if r.get("numero"):
                    lieu = lieu_existant(r["numero"], "numéro", [str(voie)]) or base.creer_lieu(r["numero"].strip(), "numéro", voie)
                titre = os.path.splitext(os.path.basename(r["fichier"]))[0]
                base.upsert("faits", dict(personne_id=r["personne_id"], type="Domicile", lieu_id=lieu, date=r.get("date") or "",
                                          source=f"Transcription : {titre}"))
                r["statut"] = "en base"
                n += 1
            base.commit()
            etat["coches"] -= set(ids)
            sauver()
            app.data_changed()
            remplir()
            messagebox.showinfo("Adresses", f"{n} domicile(s) mis en base.")

        for t, fn in (("👁 Ouvrir le document", ouvrir_doc), ("✏ Corriger la ligne…", corriger),
                      ("✖ Rejeter / remettre", rejeter), ("✔ Mettre en base les lignes cochées", mettre_en_base)):
            ttk.Button(bt, text=t, command=fn).pack(side="left", padx=(0, 6))

        tv.bind("<<TreeviewSelect>>", montrer)
        tv.bind("<ButtonRelease-1>", clic)
        tv.bind("<Double-1>", lambda e: tv.identify_column(e.x) != "#1" and corriger())
        cbf.bind("<<ComboboxSelected>>", charger)
        cbs.bind("<<ComboboxSelected>>", remplir)
        q.trace_add("write", remplir)
        charger()

    app.add_main_tab("📬 Adresses à valider", build, groupe="recherches")
