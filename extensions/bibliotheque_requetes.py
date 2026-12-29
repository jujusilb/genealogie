# -*- coding: utf-8 -*-
"""
Extension : Bibliothèque de requêtes.
Grande page « 📚 Requêtes » (rubrique ANALYSE de la barre de gauche) : des requêtes SQL nommées, rangées par
rubrique, qu'on relance quand on veut.
- On choisit une requête à gauche, on remplit ses cases (nom, prénom…), ▶ Lancer. Case vide = n'importe quoi,
  un bout de mot suffit, ni les accents ni les majuscules ne comptent.
- « Voir le SQL » montre la requête ; « ✎ Ouvrir dans l'Explorateur » la recopie (avec les valeurs des cases) dans
  l'onglet « Requête SQL » de l'Explorateur de la base, pour la modifier.
- Les requêtes viennent de deux fichiers (voir requetes.py) :
    APPLI\\requetes.sql            celles fournies avec l'appli (code partagé, exemples inventés) ;
    APPLI\\donnees\\requetes_perso.sql   les tiennes (bouton « 💾 Enregistrer dans la bibliothèque… » de l'Explorateur).
Ces requêtes ne font que lire la base.
"""
import os
import sys
import tkinter as tk
from tkinter import ttk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import requetes

EXTENSION = {
    "nom": "Bibliothèque de requêtes",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Page « 📚 Requêtes » : requêtes SQL nommées (famille, couples, ascendance, contrôles…) à relancer.",
}
NOIR = "#000000"
BLANC = "#FFFFFF"
MAX = 5000


def setup(app):
    def build(fr):
        con = app.base.con
        pr = ttk.PanedWindow(fr, orient="horizontal")
        pr.pack(fill="both", expand=True)
        rg = ttk.Frame(pr)
        rd = ttk.Frame(pr, padding=(8, 0, 0, 0))
        pr.add(rg, weight=1)
        pr.add(rd, weight=3)
        ttk.Label(rg, text="Bibliothèque (clic : choisir)", font=("Segoe UI", 10, "bold"), foreground=NOIR).pack(anchor="w")
        lr = ttk.Treeview(rg, show="tree", height=24)
        lr.column("#0", width=330)
        lr.pack(fill="both", expand=True)
        ttk.Label(rg, text=f"Requêtes de l'appli : {requetes.FICHIER}\nMes requêtes : {requetes.PERSO}",
                  foreground=NOIR, wraplength=330).pack(anchor="w", pady=(4, 0))
        rnom = tk.StringVar()
        ttk.Label(rd, textvariable=rnom, font=("Segoe UI", 13, "bold"), foreground=NOIR).pack(anchor="w")
        rdesc = tk.StringVar()
        ttk.Label(rd, textvariable=rdesc, foreground=NOIR, wraplength=820, justify="left").pack(anchor="w", pady=(2, 6))
        fpar = ttk.Frame(rd)
        fpar.pack(fill="x")
        br = ttk.Frame(rd)
        br.pack(fill="x", pady=6)
        rinfo = tk.StringVar()
        voir_sql = tk.BooleanVar(value=False)
        sqltxt = tk.Text(rd, height=8, font=("Consolas", 10), foreground=NOIR, background=BLANC)
        cr = ttk.Frame(rd)
        cr.pack(fill="both", expand=True)
        rr = ttk.Treeview(cr, show="headings")
        rry = ttk.Scrollbar(cr, command=rr.yview)
        rrx = ttk.Scrollbar(cr, orient="horizontal", command=rr.xview)
        rr.configure(yscrollcommand=rry.set, xscrollcommand=rrx.set)
        rry.pack(side="right", fill="y")
        rrx.pack(side="bottom", fill="x")
        rr.pack(fill="both", expand=True)
        etat = {"liste": [], "cur": None, "cases": {}}

        def remplir(cols, rows):
            rr.delete(*rr.get_children())
            rr["columns"] = [f"c{i}" for i in range(len(cols))]
            for i, c in enumerate(cols):
                rr.heading(f"c{i}", text=c)   # en-tête cliquable : tri (fourni par l'appli)
                rr.column(f"c{i}", width=max(70, min(320, 8 * len(str(c)) + 30)), stretch=False)
            for r in rows[:MAX]:
                rr.insert("", "end", values=["" if v is None else v for v in r])

        def charger(choisir=None):
            lr.delete(*lr.get_children())
            etat["liste"] = requetes.charger()
            rubs = {}
            for k, r in enumerate(etat["liste"]):
                rb = r["rubrique"] or "Autres"
                if rb not in rubs:
                    rubs[rb] = lr.insert("", "end", text=rb, open=True)
                lr.insert(rubs[rb], "end", iid=f"r{k}", text=r["nom"] + ("   (à moi)" if r.get("perso") else ""))
                if choisir and r["nom"] == choisir:
                    lr.selection_set(f"r{k}")
                    lr.see(f"r{k}")

        def choisir(*_):
            s = lr.selection()
            if not s or not s[0].startswith("r"):
                return
            r = etat["liste"][int(s[0][1:])]
            etat["cur"] = r
            rnom.set(r["nom"])
            rdesc.set(r["description"] or "")
            for wdg in fpar.winfo_children():
                wdg.destroy()
            etat["cases"] = {}
            for k, (n, d) in enumerate(r["parametres"]):
                ttk.Label(fpar, text=n.replace("_", " ") + " :", foreground=NOIR).grid(row=k // 3, column=2 * (k % 3),
                                                                                    sticky="e", padx=(0, 4), pady=2)
                e = ttk.Entry(fpar, width=24)
                e.insert(0, d)
                e.grid(row=k // 3, column=2 * (k % 3) + 1, sticky="w", padx=(0, 16), pady=2)
                e.bind("<Return>", lambda ev: lancer())
                etat["cases"][n] = e
            sqltxt.configure(state="normal")
            sqltxt.delete("1.0", "end")
            sqltxt.insert("1.0", r["sql"])
            sqltxt.configure(state="disabled")
            rr.delete(*rr.get_children())
            rinfo.set("Remplis les cases puis ▶ Lancer : case vide = n'importe quoi, un bout de mot suffit, sans souci des accents."
                      if r["parametres"] else "▶ Lancer pour voir le résultat.")

        def lancer(*_):
            r = etat["cur"]
            if not r:
                return
            vals = {n: e.get() for n, e in etat["cases"].items()}
            try:
                cols, rows = requetes.lancer(con, r, vals)
            except Exception as e:
                rinfo.set(f"Erreur : {e}")
                return
            remplir(cols, [tuple(x) for x in rows])
            rinfo.set(f"{len(rows)} ligne(s)" + (f" ({MAX} affichées)" if len(rows) > MAX else "") + "   — clic sur un en-tête : trier")

        def bascule_sql():
            if voir_sql.get():
                sqltxt.pack(before=cr, fill="x", pady=(0, 6))
            else:
                sqltxt.pack_forget()

        def vers_explorateur():
            r = etat["cur"]
            if not r:
                return
            sql = r["sql"]
            for n, e in etat["cases"].items():   # les :paramètres remplacés par les valeurs des cases
                sql = sql.replace(":" + n, "'" + e.get().replace("'", "''") + "'")
            if getattr(app, "explorer_base", None):
                app.explorer_base(sql=sql)

        ttk.Button(br, text="▶ Lancer", command=lancer).pack(side="left")
        ttk.Checkbutton(br, text="Voir le SQL", variable=voir_sql, command=bascule_sql).pack(side="left", padx=10)
        ttk.Button(br, text="✎ Ouvrir dans l'Explorateur (pour la modifier)", command=vers_explorateur).pack(side="left")
        ttk.Button(br, text="↻ Relire les fichiers", command=lambda: charger()).pack(side="left", padx=10)
        ttk.Label(br, textvariable=rinfo, foreground=NOIR).pack(side="left", padx=10)
        lr.bind("<<TreeviewSelect>>", choisir)
        app.bibliotheque_rafraichir = charger   # l'Explorateur l'appelle après « 💾 Enregistrer dans la bibliothèque »
        charger()

    app.add_main_tab("📚 Requêtes", build, groupe="analyse")
