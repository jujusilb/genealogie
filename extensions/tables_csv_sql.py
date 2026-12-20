# -*- coding: utf-8 -*-
"""Import / export des tables : CSV, SQL, et fiches de tous les membres en texte (menu Fichier).
"""
import os, re, sys, csv, json, glob, shutil, sqlite3, zipfile, hashlib, datetime, traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

EXTENSION = {
    "nom": "Tables CSV / SQL",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Importer un CSV dans une table ; exporter les tables en CSV ou SQL ; exporter toutes les fiches en texte.",
}


class _Ext:
    """Fonctions sorties du moteur. « self » = cette extension ; ce qu'elle n'a pas elle-même
    (base, m, cur, status, data_changed, after…) est pris dans l'appli."""

    def __init__(self, app):
        self.app = app

    def __getattr__(self, k):
        return getattr(self.app, k)

    def exporter_csv(self):
        d = filedialog.askdirectory(title="Dossier où créer les CSV")
        if not d:
            return
        sub = os.path.join(d, "genealogie_csv_" + datetime.datetime.now().strftime("%Y%m%d_%H%M"))
        os.makedirs(sub, exist_ok=True)
        # 1) les vraies tables de la base (identifiants entiers, clés étrangères)
        for (t,) in self.base.con.execute("select name from sqlite_master where type='table' and name<>'sqlite_sequence'").fetchall():
            cur = self.base.con.execute(f'select * from "{t}" order by 1')
            with open(os.path.join(sub, f"{t}.csv"), "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.writer(fh, delimiter=";")
                w.writerow([c[0] for c in cur.description])
                for r in cur.fetchall():
                    w.writerow(["" if x is None else x for x in r])
        # 2) les mêmes données « à plat » (noms en clair, codes) : modèles pour l'import
        os.makedirs(os.path.join(sub, "a_plat"), exist_ok=True)
        for t, cols in TABLES.items():
            if not hasattr(self.base, "_lire_" + t):
                continue
            with open(os.path.join(sub, "a_plat", f"{t}.csv"), "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.writer(fh, delimiter=";")
                w.writerow(cols)
                for r in self.base.lire(t):
                    w.writerow(["" if r.get(c) is None else r.get(c) for c in cols])
        messagebox.showinfo("Export CSV", f"Tables exportées dans :\n{sub}")
        os.startfile(sub)

    def importer_csv(self):
        t = Formulaire(self.app, "Importer un CSV", [("table", "Table", "combo",
                                                      [x for x in TABLES if hasattr(self.base, "_ecrire_" + x)])],
                       extra="Le fichier doit avoir une ligne d'en-tête avec les noms de colonnes « à plat » "
                             "(exporte d'abord en CSV : dossier a_plat). Colonne id vide = nouvelle ligne ; "
                             "id existant (code) = mise à jour. Séparateur ; ou ,").result
        if not t:
            return
        path = filedialog.askopenfilename(title="Fichier CSV", filetypes=[("CSV", "*.csv"), ("Tous", "*.*")])
        if not path:
            return
        raw = open(path, "rb").read()
        txt = next(raw.decode(e) for e in ("utf-8-sig", "cp1252", "latin-1") if self._dec_ok(raw, e))
        sep = ";" if txt.splitlines()[0].count(";") >= txt.splitlines()[0].count(",") else ","
        rd = csv.DictReader(txt.splitlines(), delimiter=sep)
        n = 0
        cols = TABLES[t["table"]]
        for r in rd:
            row = {k.strip(): (v if v != "" else None) for k, v in r.items() if k and k.strip() in cols}
            if not row:
                continue
            if "sosa" in row and row["sosa"]:
                row["sosa"] = int(row["sosa"])
            if t["table"] == "faits" and row.get("type"):
                self._assure_type(row["type"])
            row.setdefault("origine", "csv")
            self.base.upsert(t["table"], row)
            n += 1
        self.data_changed()
        messagebox.showinfo("Import CSV", f"{n} ligne(s) importée(s) dans « {t['table']} ».")

    @staticmethod
    def _dec_ok(raw, e):
        try:
            raw.decode(e)
            return True
        except UnicodeDecodeError:
            return False

    def exporter_sql(self):
        p = filedialog.asksaveasfilename(title="Export SQL", defaultextension=".sql",
                                         initialfile="genealogie_" + datetime.datetime.now().strftime("%Y%m%d") + ".sql",
                                         filetypes=[("SQL", "*.sql")])
        if not p:
            return

        def lit(v):
            if v is None:
                return "NULL"
            if isinstance(v, (int, float)):
                return str(v)
            return "'" + str(v).replace("'", "''") + "'"
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(f"-- Export Généalogie {now()} (SQLite : schéma complet avec clés étrangères, puis les données)\n")
            fh.write("PRAGMA foreign_keys = OFF;\n")
            for ligne in self.base.con.iterdump():
                if 'INSERT INTO "journal"' not in ligne:
                    fh.write(ligne + "\n")
        messagebox.showinfo("Export SQL", f"Fichier créé :\n{p}")

    def exporter_fiches(self):
        p = filedialog.asksaveasfilename(title="Fiches des membres", defaultextension=".txt",
                                         initialfile="fiches_membres.txt", filetypes=[("Texte", "*.txt")])
        if not p:
            return
        ordre = sorted(self.m.P, key=lambda i: (["MOI", "PAPA", "MAMAN"].index(self.m.P[i]["branche"]) if self.m.P[i]["branche"] in ("MOI", "PAPA", "MAMAN") else 3,
                                               self.m.P[i]["branche"], self.m.P[i]["sosa"] or 10 ** 9, self.m.P[i]["nom"] or "", self.m.P[i]["prenoms"] or ""))
        with open(p, "w", encoding="utf-8-sig") as fh:
            br = None
            for i in ordre:
                if self.m.P[i]["branche"] != br:
                    br = self.m.P[i]["branche"]
                    fh.write("\n" + "=" * 70 + f"\n  BRANCHE : {br}\n" + "=" * 70 + "\n")
                fh.write("\n")
                for style, t in fiche(self.m, i, self._fiche_sections):
                    fh.write(t + "\n")
                fh.write("-" * 70 + "\n")
        os.startfile(p)



def setup(app):
    for k, v in vars(app.moteur).items():  # constantes et fonctions du moteur (TABLES, fdate, Formulaire…)
        if not k.startswith("__"):
            globals().setdefault(k, v)
    x = _Ext(app)
    app.add_menu_command("Importer un CSV dans une table…", x.importer_csv, menu="importer")
    app.add_menu_command("Exporter toutes les tables en CSV…", x.exporter_csv, menu="exporter")
    app.add_menu_command("Exporter en SQL…", x.exporter_sql, menu="exporter")
    app.add_menu_command("Exporter les fiches de tous les membres (texte)…", x.exporter_fiches, menu="exporter")
