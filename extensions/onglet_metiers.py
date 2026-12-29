# -*- coding: utf-8 -*-
"""
Extension : Métiers.
Page « 🔨 Métiers » (rubrique Références) : tous les métiers de la base (table « metiers »), avec le nombre de personnes.
Un métier est noté sur les renseignements (« Métier » et autres) et sur les personnes présentes aux actes (témoins…).
- Colonne « Graphies proches » : même métier écrit autrement (accents, majuscules, traits d'union).
- À droite : qui l'exerçait, où c'est noté, quand ; double-clic = aller sur la personne.
- Boutons : corriger l'orthographe (partout), remplacer un métier mal écrit par le bon (tous les liens sont redirigés,
  puis le mal écrit est supprimé), fusionner toutes les graphies proches, supprimer un métier inutilisé.
"""
import unicodedata
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

EXTENSION = {
    "nom": "Métiers",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Liste des métiers : qui les exerçait, graphies proches, corriger, remplacer, fusionner les doublons.",
}
NOIR = "#000000"


def cle(s):
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower()) if unicodedata.category(c) != "Mn").replace("-", " ").strip()


def setup(app):
    def build(cadre):
        haut = ttk.Frame(cadre, padding=6)
        haut.pack(fill="x")
        ttk.Label(haut, text="Chercher :").pack(side="left")
        q = tk.StringVar()
        ttk.Entry(haut, textvariable=q, width=25).pack(side="left", padx=4)
        proches_seul = tk.BooleanVar(value=False)
        ttk.Checkbutton(haut, text="Seulement ceux qui ont une graphie proche", variable=proches_seul).pack(side="left", padx=10)
        info = tk.StringVar()
        ttk.Label(haut, textvariable=info, foreground=NOIR).pack(side="left", padx=10)

        pane = ttk.PanedWindow(cadre, orient="horizontal")
        pane.pack(fill="both", expand=True)
        g, d = ttk.Frame(pane, padding=4), ttk.Frame(pane, padding=4)
        pane.add(g, weight=2)
        pane.add(d, weight=3)

        tv = ttk.Treeview(g, columns=("prenom", "n", "proches"), show="headings")
        for c, t, w in (("prenom", "Métier", 230), ("n", "Personnes", 80), ("proches", "Graphies proches", 200)):
            tv.heading(c, text=t)
            tv.column(c, width=w, anchor="center" if c == "n" else "w")
        sb = ttk.Scrollbar(g, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")

        ttk.Label(d, text="Qui exerçait ce métier (double-clic : aller sur la personne)").pack(anchor="w")
        pv = ttk.Treeview(d, columns=("qui", "pos", "usuel"), show="headings", height=14)
        for c, t, w in (("qui", "Personne", 260), ("pos", "Noté dans", 200), ("usuel", "Date", 100)):
            pv.heading(c, text=t)
            pv.column(c, width=w)
        pv.pack(fill="both", expand=True)
        bt = ttk.Frame(d)
        bt.pack(fill="x", pady=6)

        etat = {}

        def charger():
            db = app.db
            etat["P"] = {str(r["id"]): r for r in db.lire("metiers")}  # identifiants entiers, en texte pour la liste
            etat["L"] = db.q("""
                select 'f' || f.id id, cast(coalesce(f.personne_id, u.conjoint1_id) as text) personne_id,
                       cast(f.metier_id as text) prenom_id, 'renseignement « ' || t.libelle || ' »' type,
                       coalesce(d.annee, '') ordre
                from faits f join types_faits t on t.id=f.type_fait_id left join v_unions u on u.id=f.union_id
                left join dates d on d.id=f.date_id where f.metier_id is not null
                union all
                select 'p' || pa.id, cast(pa.personne_id as text), cast(pa.metier_id as text),
                       r.libelle || ' sur un acte (' || t.libelle || ')', coalesce(d.annee, '')
                from participations pa join roles r on r.id=pa.role_id join faits f on f.id=pa.fait_id
                join types_faits t on t.id=f.type_fait_id left join dates d on d.id=f.date_id
                where pa.metier_id is not null""")
            n = {}
            for x in etat["L"]:
                n[x["prenom_id"]] = n.get(x["prenom_id"], 0) + 1
            etat["n"] = n
            groupes = {}
            for i, r in etat["P"].items():
                groupes.setdefault(cle(r["libelle"]), []).append(i)
            etat["proches"] = {i: [etat["P"][j]["libelle"] for j in groupes[cle(r["libelle"])] if j != i] for i, r in etat["P"].items()}

        def remplir(*_):
            sel = tv.selection()
            tv.delete(*tv.get_children(""))
            f = cle(q.get())
            k = 0
            for i, r in sorted(etat["P"].items(), key=lambda x: cle(x[1]["libelle"])):
                if f and f not in cle(r["libelle"]):
                    continue
                if proches_seul.get() and not etat["proches"][i]:
                    continue
                tv.insert("", "end", iid=i, values=(r["libelle"], etat["n"].get(i, 0), ", ".join(etat["proches"][i])))
                k += 1
            if sel and tv.exists(sel[0]):
                tv.selection_set(sel[0])
                tv.see(sel[0])
            info.set(f"{k} métiers affichés sur {len(etat['P'])}")

        def montrer(*_):
            pv.delete(*pv.get_children(""))
            s = tv.selection()
            if not s:
                return
            for x in sorted((x for x in etat["L"] if x["prenom_id"] == s[0]), key=lambda x: app.m.nom(x["personne_id"])):
                if x["personne_id"] in app.m.P:
                    pv.insert("", "end", iid=x["personne_id"] + "|" + x["id"],
                              values=(app.m.nom(x["personne_id"]), x["type"], x["ordre"] or ""))

        def aller(*_):
            s = pv.selection()
            if s:
                app.goto_person(s[0].split("|")[0])

        def resync(personnes):
            """Plus rien à recopier : le métier est lu dans la table metiers (clé étrangère)."""

        def apres(personnes):
            resync(personnes)
            app.data_changed()

        def sel():
            s = tv.selection()
            if not s:
                messagebox.showinfo("Métiers", "Choisis d'abord un métier dans la liste.")
                return None
            return s[0]

        def corriger():
            i = sel()
            if not i:
                return
            old = etat["P"][i]["libelle"]
            new = simpledialog.askstring("Corriger l'orthographe", f"Nouvelle orthographe du métier « {old} »\n"
                                         f"(change pour les {etat['n'].get(i, 0)} mention(s)) :",
                                         initialvalue=old, parent=cadre)
            if not new or not new.strip() or new.strip() == old:
                return
            autre = next((j for j, r in etat["P"].items() if j != i and r["libelle"].lower() == new.strip().lower()), None)
            if autre:
                messagebox.showinfo("Métiers", f"« {new.strip()} » existe déjà : utilise plutôt « Fusionner ».")
                return
            app.db.update("metiers", i, libelle=new.strip())
            apres(x["personne_id"] for x in etat["L"] if x["prenom_id"] == i)

        def fusionner():
            i = sel()
            if not i:
                return
            P = etat["P"]
            noms = sorted((r["libelle"] for j, r in P.items() if j != i), key=cle)
            w = tk.Toplevel(cadre)
            w.title("Fusionner")
            w.transient(cadre.winfo_toplevel())
            ttk.Label(w, text=f"« {P[i]['libelle']} » est mal écrit : le remplacer partout par :", padding=8).pack(anchor="w")
            v = tk.StringVar(value=(etat["proches"][i] or [""])[0])
            cb = ttk.Combobox(w, textvariable=v, values=noms, width=30)
            cb.pack(padx=8)
            res = {}

            def ok():
                res["lib"] = v.get().strip()
                w.destroy()
            ttk.Button(w, text="OK", command=ok).pack(pady=8)
            w.grab_set()
            w.wait_window()
            cible = next((j for j, r in P.items() if j != i and r["libelle"] == res.get("lib")), None)
            if not cible:
                return
            if not messagebox.askyesno("Remplacer", f"Les {etat['n'].get(i, 0)} mention(s) de « {P[i]['libelle']} » auront "
                                       f"« {P[cible]['libelle']} », puis « {P[i]['libelle']} » sera supprimé.\nContinuer ?"):
                return
            touches = [x["personne_id"] for x in etat["L"] if x["prenom_id"] == i]
            app.db.rediriger("metiers", i, cible)
            apres(touches)

        def garder_qui(libs):
            """Dans un groupe de graphies, celle à garder : avec accents d'abord, puis la plus portée."""
            return max(libs, key=lambda j: (any(ord(ch) > 127 for ch in etat["P"][j]["libelle"]), etat["n"].get(j, 0)))

        def fusion_groupee():
            groupes = {}
            for j, r in etat["P"].items():
                groupes.setdefault(cle(r["libelle"]), []).append(j)
            paires = []   # (à supprimer, à garder)
            for ids in groupes.values():
                if len(ids) > 1:
                    k = garder_qui(ids)
                    paires += [(j, k) for j in ids if j != k]
            if not paires:
                messagebox.showinfo("Métiers", "Aucune graphie proche : rien à fusionner.")
                return
            w = tk.Toplevel(cadre)
            w.title("Fusionner les graphies proches")
            w.transient(cadre.winfo_toplevel())
            w.geometry("760x480")
            tk.Label(w, fg=NOIR, justify="left", anchor="w", font=("Segoe UI", 10), wraplength=720,
                     text="Pour chaque ligne cochée, toutes les personnes qui ont le métier de gauche auront celui de droite, "
                          "puis le métier de gauche est supprimé de la base.\n"
                          "Clic sur une ligne : cocher / décocher.  Double-clic : inverser (garder l'autre graphie).").pack(fill="x", padx=10, pady=8)
            pt = ttk.Treeview(w, columns=("ok", "mal", "nm", "bon", "nb"), show="headings")
            for c_, t_, wd in (("ok", "", 40), ("mal", "Supprimer", 180), ("nm", "Personnes", 80),
                               ("bon", "Remplacer par", 180), ("nb", "Personnes", 80)):
                pt.heading(c_, text=t_)
                pt.column(c_, width=wd, anchor="center" if c_ in ("ok", "nm", "nb") else "w")
            pt.pack(fill="both", expand=True, padx=10)
            lignes = {}

            def mettre(iid, mal, bon, coche="☑"):
                lignes[iid] = (mal, bon)
                pt.item(iid, values=(coche, etat["P"][mal]["libelle"], etat["n"].get(mal, 0),
                                     etat["P"][bon]["libelle"], etat["n"].get(bon, 0)))
            for k, (mal, bon) in enumerate(paires):
                pt.insert("", "end", iid=str(k))
                mettre(str(k), mal, bon)

            def clic(e):
                it = pt.identify_row(e.y)
                if it and pt.identify_region(e.x, e.y) == "cell":
                    v = list(pt.item(it, "values"))
                    mettre(it, *lignes[it], coche="☐" if v[0] == "☑" else "☑")

            def inverser(e):
                it = pt.identify_row(e.y)
                if it:
                    mal, bon = lignes[it]
                    mettre(it, bon, mal, pt.item(it, "values")[0])
            pt.bind("<ButtonRelease-1>", clic)
            pt.bind("<Double-1>", inverser)

            def go():
                faits_, touches = 0, []
                for it in pt.get_children():
                    if pt.item(it, "values")[0] != "☑":
                        continue
                    mal, bon = lignes[it]
                    if mal not in etat["P"] or bon not in etat["P"]:
                        continue
                    touches += [x["personne_id"] for x in etat["L"] if x["prenom_id"] == mal]
                    app.db.rediriger("metiers", mal, bon)
                    faits_ += 1
                w.destroy()
                apres(touches)
                messagebox.showinfo("Métiers", f"{faits_} métier(s) mal écrit(s) remplacé(s) et supprimé(s).")
            b_ = ttk.Frame(w)
            b_.pack(fill="x", padx=10, pady=8)
            ttk.Button(b_, text="Fusionner les lignes cochées", command=go).pack(side="right")
            ttk.Button(b_, text="Annuler", command=w.destroy).pack(side="right", padx=6)
            w.grab_set()

        def supprimer():
            i = sel()
            if not i:
                return
            if etat["n"].get(i):
                messagebox.showinfo("Métiers", "Ce métier est encore noté : corrige-le ou fusionne-le plutôt.")
                return
            app.db.delete("metiers", i)
            apres([])

        for t, fn in (("Corriger l'orthographe…", corriger), ("Remplacer par… (et supprimer celui-ci)", fusionner),
                      ("Fusionner toutes les graphies proches…", fusion_groupee), ("Supprimer", supprimer)):
            ttk.Button(bt, text=t, command=fn).pack(side="left", padx=2)

        tv.bind("<<TreeviewSelect>>", montrer)
        tv.bind("<Double-1>", lambda e: corriger())
        pv.bind("<Double-1>", aller)
        q.trace_add("write", remplir)
        proches_seul.trace_add("write", remplir)

        def rafraichir():
            charger()
            remplir()
            montrer()

        app.on("data_changed", rafraichir)
        rafraichir()

    app.add_main_tab("🔨 Métiers", build, groupe="references")
