# -*- coding: utf-8 -*-
"""Onglet « 💬 Commentaires » sur la fiche : tes remarques, pistes, doutes (table commentaires).
"""
import os, re, sys, csv, json, glob, shutil, sqlite3, zipfile, hashlib, datetime, traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

EXTENSION = {
    "nom": "Commentaires",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Onglet Commentaires sur la fiche : ajouter, modifier, supprimer tes remarques.",
}


class _Ext:
    """Fonctions sorties du moteur. « self » = cette extension ; ce qu'elle n'a pas elle-même
    (base, m, cur, status, data_changed, after…) est pris dans l'appli."""

    def __init__(self, app):
        self.app = app

    def __getattr__(self, k):
        return getattr(self.app, k)

    def _build_commentaires(self, fr):
        self._com_tab = fr
        bar = ttk.Frame(fr); bar.pack(fill="x", pady=(0, 4))
        ttk.Button(bar, text="➕ Ajouter un commentaire", command=self.ajouter_commentaire).pack(side="left")
        ttk.Button(bar, text="✏ Modifier", command=self.modifier_commentaire).pack(side="left", padx=4)
        ttk.Button(bar, text="🗑 Supprimer", command=self.supprimer_commentaire).pack(side="left")
        st = ttk.Style(self.app)
        st.configure("Com.Treeview", rowheight=24, foreground="#000000")
        self.ct = ttk.Treeview(fr, columns=("date", "texte"), show="headings", style="Com.Treeview")
        self.ct.heading("date", text="Date"); self.ct.column("date", width=95, stretch=False)
        self.ct.heading("texte", text="Commentaire"); self.ct.column("texte", width=600)
        self.ct.pack(fill="both", expand=True)
        self.ct.bind("<Double-1>", lambda e: self.modifier_commentaire())
        self.ct.bind("<<TreeviewSelect>>", lambda e: self._com_apercu())
        self.com_txt = tk.Text(fr, height=6, wrap="word", font=("Segoe UI", 10), foreground="#000000", relief="groove",
                               padx=8, pady=6)
        self.com_txt.pack(fill="x", pady=(4, 0))
        tk.Label(fr, fg="#000000", anchor="w", font=("Segoe UI", 9),
                 text="Tes remarques, pistes, doutes, à qui demander… (n'apparaissent pas dans le récit). Double-clic pour modifier.").pack(fill="x")
        return self.afficher_commentaires

    def afficher_commentaires(self, pid):
        self.ct.delete(*self.ct.get_children())
        coms = self.m.C.get(pid, [])
        for c in coms:
            self.ct.insert("", "end", iid=c["id"], values=(fdate_iso(c["modifie_le"]), (c["texte"] or "").replace("\n", "  ")))
        self.nb.tab(self._com_tab, text=f"💬 Commentaires ({len(coms)})" if coms else "💬 Commentaires")
        self.com_txt.config(state="normal"); self.com_txt.delete("1.0", "end"); self.com_txt.config(state="disabled")

    def _com_apercu(self):
        s = self.ct.selection()
        c = next((x for x in self.m.C.get(self.cur, []) if s and x["id"] == s[0]), None)
        self.com_txt.config(state="normal"); self.com_txt.delete("1.0", "end")
        if c:
            self.com_txt.insert("1.0", c["texte"] or "")
        self.com_txt.config(state="disabled")

    def _saisie_commentaire(self, texte=""):
        w = tk.Toplevel(self.app)
        w.title(f"Commentaire – {self.m.nom(self.cur)}")
        w.transient(self.app); w.grab_set()
        tk.Label(w, text=f"Commentaire sur {self.m.nom(self.cur)} :", fg="#000000", font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 2))
        t = tk.Text(w, width=70, height=12, wrap="word", font=("Segoe UI", 10), foreground="#000000")
        t.pack(fill="both", expand=True, padx=10)
        t.insert("1.0", texte)
        t.focus_set()
        res = {}
        def ok():
            res["t"] = t.get("1.0", "end-1c").strip()
            w.destroy()
        b = ttk.Frame(w); b.pack(fill="x", padx=10, pady=8)
        ttk.Button(b, text="Enregistrer", command=ok).pack(side="right")
        ttk.Button(b, text="Annuler", command=w.destroy).pack(side="right", padx=6)
        self.wait_window(w)
        return res.get("t")

    def ajouter_commentaire(self):
        if not self.cur:
            messagebox.showinfo("Commentaire", "Choisis d'abord une personne dans la liste.")
            return
        t = self._saisie_commentaire()
        if t:
            self.base.upsert("commentaires", dict(personne_id=self.cur, texte=t, origine="manuel"))
            self.data_changed()

    def modifier_commentaire(self):
        s = self.ct.selection()
        c = next((x for x in self.m.C.get(self.cur, []) if s and x["id"] == s[0]), None)
        if not c:
            self.rien_choisi("un commentaire dans la liste")
            return
        t = self._saisie_commentaire(c["texte"] or "")
        if t is not None and t != c["texte"]:
            if t:
                self.base.update("commentaires", c["id"], texte=t)
            else:
                self.base.delete("commentaires", c["id"])
            self.data_changed()

    def supprimer_commentaire(self):
        s = self.ct.selection()
        if not s:
            self.rien_choisi("un commentaire dans la liste")
            return
        if messagebox.askyesno("Supprimer", "Supprimer ce commentaire ?"):
            self.base.delete("commentaires", s[0])
            self.data_changed()



def setup(app):
    for k, v in vars(app.moteur).items():  # constantes et fonctions du moteur (TABLES, fdate, Formulaire…)
        if not k.startswith("__"):
            globals().setdefault(k, v)
    x = _Ext(app)
    app.add_person_tab("💬 Commentaires", x._build_commentaires, position=2)
