# -*- coding: utf-8 -*-
"""Voyage / synchro : emporter l'appli et la base sur un autre ordinateur, puis rapporter les modifications (.genea).
"""
import os, re, sys, csv, json, glob, shutil, sqlite3, zipfile, hashlib, datetime, traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

EXTENSION = {
    "nom": "Voyage / synchro",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Paquet voyage (appli + base), export / import des modifications (.genea).",
}


class _Ext:
    """Fonctions sorties du moteur. « self » = cette extension ; ce qu'elle n'a pas elle-même
    (base, m, cur, status, data_changed, after…) est pris dans l'appli."""

    def __init__(self, app):
        self.app = app

    def __getattr__(self, k):
        return getattr(self.app, k)

    def paquet_voyage(self):
        p = filedialog.asksaveasfilename(title="Paquet voyage", defaultextension=".zip",
                                         initialfile="GENEALOGIE_VOYAGE_" + datetime.datetime.now().strftime("%Y%m%d") + ".zip",
                                         filetypes=[("Zip", "*.zip")])
        if not p:
            return
        os.makedirs(SAUVEGARDES, exist_ok=True)
        tmp = os.path.join(SAUVEGARDES, "_voyage_tmp.sqlite")
        self.base.copy_to(tmp)
        machine = "voyage-" + datetime.datetime.now().strftime("%Y%m%d-%H%M")
        c = sqlite3.connect(tmp)
        c.execute("insert or replace into reglages values ('machine', ?)", [machine])
        c.execute("insert or replace into reglages values ('paquet_cree_le', ?)", [now()])
        c.execute("delete from reglages where cle='dernier_export'")
        c.commit()
        c.close()
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            for root, dirs, files in os.walk(APPLI):
                dirs[:] = [d for d in dirs if d not in ("SAUVEGARDES", "donnees", "__pycache__", "A_IMPORTER")]
                for f in files:
                    full = os.path.join(root, f)
                    z.write(full, os.path.join("GENEALOGIE_VOYAGE", os.path.relpath(full, APPLI)))
            z.write(tmp, os.path.join("GENEALOGIE_VOYAGE", "donnees", "genealogie.sqlite"))
            z.writestr(os.path.join("GENEALOGIE_VOYAGE", "A_IMPORTER", "LISEZMOI.txt"), "Dépose ici les notes à importer.\n")
        os.remove(tmp)
        messagebox.showinfo("Paquet voyage",
                            f"Paquet créé :\n{p}\n\nSur l'autre ordinateur (Python nécessaire) :\n"
                            "1) dézippe, 2) lance « Lancer Genealogie.bat ».\n"
                            "Au retour : menu Voyage > Exporter mes modifications, puis importe le .genea ici "
                            "(ou dépose-le dans A_IMPORTER).")

    def exporter_modifs(self):
        machine = self.base.get_setting("machine")
        depuis = self.base.get_setting("dernier_export")
        tout = True
        if depuis:
            tout = not messagebox.askyesno("Exporter", f"Exporter seulement ce qui a changé depuis le dernier export ({depuis}) ?\n"
                                                       "(Non = tout ce qui a été fait sur cet ordinateur)")
        rows = self.base.q("select uuid, horodatage, machine, table_nom tbl, case operation when 'suppression' then 'delete' "
                           "else 'upsert' end op, ligne_code row_id, donnees from journal where machine=? "
                           + ("" if tout else "and horodatage > ?") + " order by horodatage", [machine] if tout else [machine, depuis])
        if not rows:
            messagebox.showinfo("Exporter", "Aucune modification à exporter.")
            return
        p = filedialog.asksaveasfilename(title="Modifications", defaultextension=".genea",
                                         initialfile=f"modifs_{machine}_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.genea",
                                         filetypes=[("Modifications généalogie", "*.genea")])
        if not p:
            return
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("journal.json", json.dumps(rows, ensure_ascii=False, indent=0))
            z.writestr("info.json", json.dumps({"machine": machine, "cree_le": now(), "nb": len(rows), "version": VERSION}))
        self.base.set_setting("dernier_export", now())
        messagebox.showinfo("Exporter", f"{len(rows)} modification(s) exportée(s) :\n{p}")

    def importer_modifs(self, path=None):
        path = path or filedialog.askopenfilename(title="Fichier de modifications", initialdir=A_IMPORTER,
                                                  filetypes=[("Modifications généalogie", "*.genea")])
        if not path:
            return
        with zipfile.ZipFile(path) as z:
            rows = json.loads(z.read("journal.json"))
            info = json.loads(z.read("info.json"))
        connus = set(r[0] for r in self.base.con.execute("select uuid from journal").fetchall())
        new = [r for r in rows if r["uuid"] not in connus]
        if not new:
            messagebox.showinfo("Importer", "Ces modifications sont déjà dans la base.")
            self._marquer_importe(path)
            return
        if not messagebox.askyesno("Importer", f"{len(new)} modification(s) faites sur « {info.get('machine')} ».\n"
                                               "Une sauvegarde est faite avant. Importer ?"):
            return
        self.sauvegarder_silencieux("avant_import")
        for r in sorted(new, key=lambda r: r["horodatage"]):
            data = json.loads(r["donnees"])
            if r["op"] == "delete":
                self.base.delete(r["tbl"], r["row_id"], log=False)
            else:
                self.base.upsert(r["tbl"], data, log=False)
            self.base._log(r["tbl"], r["op"], r["row_id"], data, machine=r["machine"], ts=r["horodatage"], uid=r["uuid"])
        self._marquer_importe(path)
        self.data_changed()
        messagebox.showinfo("Importer", f"{len(new)} modification(s) intégrée(s).")



def setup(app):
    for k, v in vars(app.moteur).items():  # constantes et fonctions du moteur (TABLES, fdate, Formulaire…)
        if not k.startswith("__"):
            globals().setdefault(k, v)
    x = _Ext(app)
    mv = app.add_menu("Voyage / synchro")
    mv.add_command(label="Préparer un paquet voyage (appli + base, sans les actes)…", command=x.paquet_voyage)
    mv.add_command(label="Exporter mes modifications (.genea)…", command=x.exporter_modifs)
    mv.add_command(label="Importer des modifications (.genea)…", command=x.importer_modifs)
    app.add_importeur((".genea",), x.importer_modifs)
