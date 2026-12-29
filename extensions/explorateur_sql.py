# -*- coding: utf-8 -*-
"""Explorateur de la base, dans l'appli (comme phpMyAdmin) :
- à gauche, toutes les tables et vues avec leur nombre de lignes ;
- onglet « Contenu » : les lignes de la table (filtre, tri par en-tête). Les colonnes qui sont des clés étrangères
  sont marquées « → table » : double-clic sur une de ces cases = aller à la ligne pointée ;
- onglet « Structure » : colonnes, types, clé primaire, obligatoire, clé étrangère (vers quelle table, que se passe-t-il
  à la suppression), et qui pointe vers cette table ;
- onglet « Requête SQL » : taper une requête (sauvegarde faite avant toute modification) ; bouton « 💾 Enregistrer
  dans la bibliothèque… » pour la garder avec un nom ;
  (la bibliothèque elle-même est l'extension « Bibliothèque de requêtes » : page « 📚 Requêtes », rubrique ANALYSE).
"""
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import requetes

EXTENSION = {
    "nom": "Explorateur de la base",
    "version": "3.2",
    "auteur": "Claude",
    "description": "Outils > Explorer la base : tables, contenu, clés étrangères cliquables, structure, requêtes SQL.",
}
NOIR = "#000000"
MAX = 5000
SUPPRESSION = {"CASCADE": "supprimée aussi", "RESTRICT": "suppression refusée", "SET NULL": "case vidée",
               "NO ACTION": "suppression refusée"}


def setup(app):
    def ouvrir(table=None, rowid=None, sql=None):
        con = app.base.con
        w = tk.Toplevel(app)
        w.title("Explorateur de la base")
        w.geometry("1300x780")
        etat = {"table": None, "cols": [], "fks": {}}

        pane = ttk.PanedWindow(w, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=6, pady=6)
        g = ttk.Frame(pane)
        d = ttk.Frame(pane)
        pane.add(g, weight=1)
        pane.add(d, weight=5)
        # sur certains écrans (zoom Windows à 125 % ou plus), la partie droite prend toute la place et la liste
        # des tables disparaît : on remet la séparation à une largeur lisible une fois la fenêtre affichée
        def placer_separation():
            try:
                if pane.sashpos(0) < 250:
                    pane.sashpos(0, 280)
            except tk.TclError:
                pass
        w.after(150, placer_separation)

        ttk.Label(g, text="Tables et vues", font=("Segoe UI", 10, "bold"), foreground=NOIR).pack(anchor="w")
        lt = ttk.Treeview(g, columns=("n",), show="tree headings", height=30)
        lt.heading("#0", text="Nom")
        lt.heading("n", text="Lignes")
        lt.column("#0", width=190)
        lt.column("n", width=60, anchor="e")
        lt.pack(fill="both", expand=True)
        noeud_t = lt.insert("", "end", text="Tables", open=True)
        noeud_v = lt.insert("", "end", text="Vues (calculées)", open=True)
        for nom, typ in con.execute("select name, type from sqlite_master where type in ('table','view') "
                                    "and name not like 'sqlite_%' order by type, name").fetchall():
            n = con.execute(f'select count(*) from "{nom}"').fetchone()[0]
            lt.insert(noeud_t if typ == "table" else noeud_v, "end", iid=nom, text=nom, values=(n,))

        nb = ttk.Notebook(d)
        nb.pack(fill="both", expand=True)
        # ---- contenu
        fc = ttk.Frame(nb, padding=4)
        nb.add(fc, text="Contenu")
        haut = ttk.Frame(fc)
        haut.pack(fill="x")
        titre = tk.StringVar(value="Choisis une table à gauche.")
        ttk.Label(haut, textvariable=titre, font=("Segoe UI", 11, "bold"), foreground=NOIR).pack(side="left")
        ttk.Label(haut, text="   Filtrer :", foreground=NOIR).pack(side="left")
        filtre = tk.StringVar()
        ttk.Entry(haut, textvariable=filtre, width=30).pack(side="left", padx=4)
        info = tk.StringVar()
        ttk.Label(haut, textvariable=info, foreground=NOIR).pack(side="left", padx=8)
        cadre = ttk.Frame(fc)
        cadre.pack(fill="both", expand=True, pady=4)
        tv = ttk.Treeview(cadre, show="headings")
        sy = ttk.Scrollbar(cadre, command=tv.yview)
        sx = ttk.Scrollbar(cadre, orient="horizontal", command=tv.xview)
        tv.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        tv.pack(fill="both", expand=True)
        ttk.Label(fc, foreground=NOIR, text="Clic sur un en-tête : trier.  Colonne « → table » = clé étrangère : "
                                            "double-clic sur la case pour aller à la ligne pointée.").pack(anchor="w")
        # ---- structure
        fs = ttk.Frame(nb, padding=4)
        nb.add(fs, text="Structure")
        st = ttk.Treeview(fs, columns=("col", "type", "pk", "nn", "fk", "sup"), show="headings", height=14)
        for c, t, wd in (("col", "Colonne", 160), ("type", "Type", 90), ("pk", "Clé primaire", 90), ("nn", "Obligatoire", 90),
                         ("fk", "Clé étrangère vers", 220), ("sup", "Si la ligne pointée est supprimée", 230)):
            st.heading(c, text=t)
            st.column(c, width=wd)
        st.pack(fill="x")
        ttk.Label(fs, text="Tables qui pointent vers celle-ci (double-clic : y aller)", font=("Segoe UI", 10, "bold"),
                  foreground=NOIR).pack(anchor="w", pady=(10, 2))
        inv = ttk.Treeview(fs, columns=("t", "c"), show="headings", height=8)
        inv.heading("t", text="Table")
        inv.heading("c", text="Colonne")
        inv.pack(fill="both", expand=True)
        # ---- requête
        fq = ttk.Frame(nb, padding=4)
        nb.add(fq, text="Requête SQL")
        ttk.Label(fq, text="Requête SQL (Ctrl+Entrée pour exécuter). Une sauvegarde est faite avant toute modification.",
                  foreground=NOIR).pack(anchor="w")
        txt = tk.Text(fq, height=6, font=("Consolas", 11), foreground=NOIR)
        txt.pack(fill="x")
        txt.insert("1.0", "select * from v_personnes limit 50")
        bq = ttk.Frame(fq)
        bq.pack(fill="x", pady=4)
        qinfo = tk.StringVar()
        cq = ttk.Frame(fq)
        cq.pack(fill="both", expand=True)
        rq = ttk.Treeview(cq, show="headings")
        rsy = ttk.Scrollbar(cq, command=rq.yview)
        rsx = ttk.Scrollbar(cq, orient="horizontal", command=rq.xview)
        rq.configure(yscrollcommand=rsy.set, xscrollcommand=rsx.set)
        rsy.pack(side="right", fill="y")
        rsx.pack(side="bottom", fill="x")
        rq.pack(fill="both", expand=True)

        def remplir_tv(arbre, cols, rows, entetes=None):
            arbre.delete(*arbre.get_children())
            arbre["columns"] = [f"c{i}" for i in range(len(cols))]
            for i, c in enumerate(cols):
                t = (entetes or cols)[i]
                arbre.heading(f"c{i}", text=t)
                arbre.column(f"c{i}", width=max(70, min(260, 8 * len(str(t)) + 24)), stretch=False)
            for k, r in enumerate(rows[:MAX]):
                arbre.insert("", "end", iid=str(k), values=["" if v is None else v for v in r])

        def montrer(nom, cible_id=None):
            etat["table"] = nom
            est_vue = con.execute("select type from sqlite_master where name=?", [nom]).fetchone()[0] == "view"
            cols = [r[1] for r in con.execute(f'pragma table_info("{nom}")')]
            fks = {r[3]: (r[2], r[4] or "id", r[6]) for r in con.execute(f'pragma foreign_key_list("{nom}")')}
            etat["cols"], etat["fks"] = cols, fks
            f = filtre.get().strip()
            sql = f'select * from "{nom}"'
            args = []
            if f:
                sql += " where " + " or ".join(f'cast("{c}" as text) like ?' for c in cols)
                args = [f"%{f}%"] * len(cols)
            rows = con.execute(sql + ("" if est_vue else " order by 1"), args).fetchall()
            entetes = [c + (f"  → {fks[c][0]}" if c in fks else "") for c in cols]
            remplir_tv(tv, cols, [tuple(r) for r in rows], entetes)
            titre.set(nom + ("  (vue)" if est_vue else ""))
            info.set(f"{len(rows)} ligne(s)" + (f", {MAX} affichées" if len(rows) > MAX else ""))
            st.delete(*st.get_children())
            for r in con.execute(f'pragma table_info("{nom}")'):
                fk = fks.get(r[1])
                st.insert("", "end", values=(r[1], r[2], "oui" if r[5] else "", "oui" if r[3] else "",
                                             f"{fk[0]}.{fk[1]}" if fk else "", SUPPRESSION.get(fk[2], fk[2]) if fk else ""))
            inv.delete(*inv.get_children())
            for (t,) in con.execute("select name from sqlite_master where type='table'").fetchall():
                for r in con.execute(f'pragma foreign_key_list("{t}")'):
                    if r[2] == nom:
                        inv.insert("", "end", values=(t, r[3]))
            if lt.exists(nom) and lt.selection() != (nom,):
                lt.selection_set(nom)
                lt.see(nom)
            if cible_id is not None and "id" in cols:
                k = cols.index("id")
                for it in tv.get_children():
                    if str(tv.item(it, "values")[k]) == str(cible_id):
                        tv.selection_set(it)
                        tv.see(it)
                        break
                else:
                    info.set(info.get() + f" — ligne id {cible_id} non affichée")

        def choisir_table(*_):
            s = lt.selection()
            if s and s[0] not in (noeud_t, noeud_v) and s[0] != etat["table"]:
                filtre.set("")
                montrer(s[0])
        lt.bind("<<TreeviewSelect>>", choisir_table)
        filtre.trace_add("write", lambda *a: etat["table"] and montrer(etat["table"]))

        def suivre_fk(e):
            it = tv.identify_row(e.y)
            col = tv.identify_column(e.x)
            if not it or not col or col == "#0":
                return
            k = int(col[1:]) - 1
            nom_col = etat["cols"][k]
            v = tv.item(it, "values")[k]
            if nom_col in etat["fks"] and str(v) != "":
                filtre.set("")
                montrer(etat["fks"][nom_col][0], v)
        tv.bind("<Double-1>", suivre_fk)

        def aller_inv(e):
            s = inv.selection()
            if s:
                filtre.set("")
                montrer(inv.item(s[0], "values")[0])
                nb.select(fc)
        inv.bind("<Double-1>", aller_inv)

        def executer(*_):
            sql = txt.get("1.0", "end").strip()
            if not sql:
                return "break"
            ecrit = not sql.lower().lstrip("( ").startswith(("select", "with", "pragma", "explain"))
            if ecrit:
                if not messagebox.askyesno("Requête SQL", "Cette requête modifie la base.\nUne sauvegarde est faite avant. "
                                                          "Ce que tu modifies ici n'est pas noté dans le journal (synchro).\n\nContinuer ?",
                                           parent=w):
                    return "break"
                app.sauvegarder_silencieux("avant_sql")
            avant = con.total_changes
            rq.delete(*rq.get_children())
            try:
                cur = con.execute(sql)
                rows = cur.fetchall()
                cols = [c[0] for c in cur.description] if cur.description else []
                if ecrit:
                    con.commit()
            except Exception as e:
                qinfo.set(f"Erreur : {e}")
                return "break"
            remplir_tv(rq, cols, [tuple(r) for r in rows])
            qinfo.set(f"{len(rows)} ligne(s)" + (f" ({MAX} affichées)" if len(rows) > MAX else "") +
                      (f" — {con.total_changes - avant} ligne(s) modifiée(s)" if ecrit else ""))
            if ecrit:
                app.data_changed()
            return "break"
        ttk.Button(bq, text="▶ Exécuter", command=executer).pack(side="left")
        ttk.Button(bq, text="💾 Enregistrer dans la bibliothèque…", command=lambda: enregistrer()).pack(side="left", padx=6)
        ttk.Label(bq, textvariable=qinfo, foreground=NOIR).pack(side="left", padx=10)
        txt.bind("<Control-Return>", executer)

        def enregistrer():
            sql = txt.get("1.0", "end").strip()
            if not sql:
                return
            if not requetes.lecture_seule(sql):
                return messagebox.showinfo("Bibliothèque", "Seules les requêtes qui lisent la base (SELECT ou WITH) "
                                                           "peuvent être enregistrées.", parent=w)
            nom = simpledialog.askstring("Enregistrer la requête", "Nom de la requête :", parent=w)
            if not nom:
                return
            rubs = sorted({r["rubrique"] for r in requetes.charger()})
            rub = simpledialog.askstring("Enregistrer la requête", "Rubrique (ex. " + ", ".join(rubs[:5]) + ") :",
                                         parent=w) or "Autres"
            desc = simpledialog.askstring("Enregistrer la requête", "Ce qu'elle fait (une phrase) :", parent=w) or ""
            try:
                requetes.ajouter(nom, rub, desc, sql)
            except Exception as e:
                return messagebox.showwarning("Bibliothèque", str(e), parent=w)
            if getattr(app, "bibliotheque_rafraichir", None):
                app.bibliotheque_rafraichir(nom)
            messagebox.showinfo("Bibliothèque", f"Requête « {nom} » enregistrée dans {requetes.PERSO}.\n"
                                                "Tu la retrouves dans « 📚 Requêtes » (barre de gauche, rubrique ANALYSE).", parent=w)

        w.update_idletasks()
        pane.sashpos(0, 300)   # liste des tables assez large pour voir le nombre de lignes
        if table:
            montrer(table, rowid)
        if sql:   # ouverte depuis la bibliothèque de requêtes : la requête prête à modifier
            txt.delete("1.0", "end")
            txt.insert("1.0", sql)
            nb.select(fq)
        return w

    app.explorer_base = ouvrir
    app.add_menu_command("🗄 Explorer la base (tables, contenu, clés étrangères, SQL)…", lambda: ouvrir(), menu="outils")
