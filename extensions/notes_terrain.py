# -*- coding: utf-8 -*-
"""Notes de terrain : fichier CSV / texte (téléphone, cousin…) importé dans la base, ligne par ligne.

Menu Fichier > Importer des notes / Créer un modèle ; les fichiers déposés dans A_IMPORTER sont proposés au démarrage.
"""
import os, re, sys, csv, json, glob, shutil, sqlite3, zipfile, hashlib, datetime, traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

EXTENSION = {
    "nom": "Notes de terrain",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Importer des notes (CSV / texte) prises ailleurs, et créer le modèle à remplir.",
}


class _Ext:
    """Fonctions sorties du moteur. « self » = cette extension ; ce qu'elle n'a pas elle-même
    (base, m, cur, status, data_changed, after…) est pris dans l'appli."""

    def __init__(self, app):
        self.app = app

    def __getattr__(self, k):
        return getattr(self.app, k)

    def modele_notes(self):
        p = filedialog.asksaveasfilename(title="Modèle de notes", initialfile="notes_terrain.csv", defaultextension=".csv",
                                         filetypes=[("CSV", "*.csv")])
        if not p:
            return
        with open(p, "w", encoding="utf-8-sig", newline="") as fh:
            fh.write("nom;prenoms;type;date;lieu;adresse;detail;source\n")
            fh.write("DUPRAS;Jeannine;Domicile;1936;Paris;3 passage Sainte-Avoye;;cousin Marcel\n")
            fh.write("DUPRAS;Jeannine;Métier;;;;chapelière;cousin Marcel\n")
        messagebox.showinfo("Modèle", "Modèle créé.\n\nUne ligne = un renseignement, colonnes séparées par « ; ».\n"
                                      "Tu peux aussi écrire un simple fichier texte (.txt) avec les mêmes colonnes.\n\n"
                                      f"Le soir : dépose le fichier dans\n{A_IMPORTER}\net l'appli te propose de l'importer.")

    def _lire_notes(self, path):
        raw = open(path, "rb").read()
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                txt = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        sep = ";" if txt.count(";") >= txt.count(",") else ","
        rows = list(csv.reader(txt.splitlines(), delimiter=sep))
        cols = ["nom", "prenoms", "type", "date", "lieu", "adresse", "detail", "source"]
        if rows and [c.strip().lower() for c in rows[0]][:3] == cols[:3]:
            cols = [c.strip().lower() for c in rows[0]]
            rows = rows[1:]
        out = []
        for r in rows:
            if not any(x.strip() for x in r):
                continue
            d = {c: (r[i].strip() if i < len(r) else "") for i, c in enumerate(cols)}
            out.append(d)
        return out

    def _trouver(self, nom, prenoms):
        n, pr = norm(nom), norm(prenoms)
        sc = []
        for p in self.m.P.values():
            if n and norm(p["nom"]) == n:
                pp = norm(p["prenoms"])
                if not pr:
                    sc.append((0, p["id"]))
                elif pp and pr[0] == pp[0]:
                    s = sum(1 for x in pr if x in pp) + (10 if pr == pp else 0)
                    sc.append((s, p["id"]))
        if not sc:
            return []
        best = max(s for s, _ in sc)
        return [i for s, i in sc if s == best]

    def importer_notes(self, path=None):
        path = path or filedialog.askopenfilename(title="Fichier de notes", initialdir=A_IMPORTER,
                                                  filetypes=[("Notes", "*.csv *.txt"), ("Tous", "*.*")])
        if not path:
            return False
        try:
            rows = self._lire_notes(path)
        except Exception as e:
            messagebox.showerror("Notes", f"Lecture impossible : {e}")
            return False
        if not rows:
            messagebox.showinfo("Notes", "Fichier vide.")
            return False
        win = tk.Toplevel(self.app)
        win.title(f"Importer les notes – {os.path.basename(path)}")
        win.geometry("1100x500")
        ttk.Label(win, padding=6, text="Vérifie à qui chaque ligne est rattachée (double-clic pour changer), puis « Importer ».").pack(anchor="w")
        tv = ttk.Treeview(win, columns=("qui", "type", "date", "lieu", "adr", "det", "cible"), show="headings")
        for c, t, w in (("qui", "Noté", 170), ("type", "Type", 110), ("date", "Date", 90), ("lieu", "Lieu", 110),
                        ("adr", "Adresse", 150), ("det", "Détail", 180), ("cible", "→ Rattaché à", 230)):
            tv.heading(c, text=t); tv.column(c, width=w)
        tv.pack(fill="both", expand=True, padx=6)
        cible = {}
        for k, r in enumerate(rows):
            c = self._trouver(r.get("nom", ""), r.get("prenoms", ""))
            cible[k] = c[0] if len(c) == 1 else ("__nouveau__" if not c else None)
            lab = self.m.nom(cible[k]) if cible[k] not in (None, "__nouveau__") else ("➕ nouvelle personne" if cible[k] else "❓ à choisir (plusieurs)")
            tv.insert("", "end", iid=str(k), values=(f"{r.get('nom', '')} {r.get('prenoms', '')}", r.get("type"), r.get("date"),
                                                     r.get("lieu"), r.get("adresse"), r.get("detail"), lab))

        def changer(e=None):
            s = tv.selection()
            if not s:
                return
            k = int(s[0])
            ch = ChoixPersonne(win, self.m, "Rattacher à…").result
            if ch:
                cible[k] = ch
                tv.set(s[0], "cible", "➕ nouvelle personne" if ch == "__nouveau__" else self.m.nom(ch))

        def ignorer():
            for s in tv.selection():
                cible[int(s)] = "__ignorer__"
                tv.set(s, "cible", "— ignoré")

        def go():
            if any(v is None for v in cible.values()):
                messagebox.showwarning("Notes", "Certaines lignes ont plusieurs personnes possibles : double-clic pour choisir.", parent=win)
                return
            crees = {}
            n = 0
            for k, r in enumerate(rows):
                c = cible[k]
                if c == "__ignorer__":
                    continue
                if c == "__nouveau__":
                    key = (r.get("nom", "").upper(), r.get("prenoms", ""))
                    if key not in crees:
                        crees[key] = self.base.upsert("personnes", dict(nom=r.get("nom", ""), prenoms=r.get("prenoms", ""), origine="notes"))
                    c = crees[key]
                t = r.get("type") or "Note"
                self._assure_type(t)
                self.base.upsert("faits", dict(personne_id=c, type=t, date=r.get("date", ""), lieu=r.get("lieu", ""),
                                               adresse=r.get("adresse", ""), detail=r.get("detail", ""),
                                               source=r.get("source", "") or os.path.basename(path), origine="notes"))
                n += 1
            self._marquer_importe(path)
            win.destroy()
            self.data_changed()
            messagebox.showinfo("Notes", f"{n} renseignement(s) importé(s), {len(crees)} personne(s) créée(s).")

        tv.bind("<Double-1>", changer)
        b = ttk.Frame(win, padding=6); b.pack(fill="x")
        ttk.Button(b, text="Importer", command=go).pack(side="right")
        ttk.Button(b, text="Ignorer les lignes sélectionnées", command=ignorer).pack(side="left")
        ttk.Button(b, text="Changer la personne", command=changer).pack(side="left", padx=6)
        win.transient(self.app)
        win.grab_set()
        self.wait_window(win)
        return True



def setup(app):
    for k, v in vars(app.moteur).items():  # constantes et fonctions du moteur (TABLES, fdate, Formulaire…)
        if not k.startswith("__"):
            globals().setdefault(k, v)
    x = _Ext(app)
    app.add_menu_command("Importer des notes (téléphone, ami…)…", x.importer_notes, menu="importer")
    app.add_menu_command("Créer un modèle de notes à remplir…", x.modele_notes, menu="importer")
    app.add_importeur((".csv", ".txt"), x.importer_notes)
