# -*- coding: utf-8 -*-
"""Onglet « Mini-arbre » sur la fiche : grands-parents, parents, fratrie, conjoints, enfants ; clic = aller sur la personne.
"""
import os, re, sys, csv, json, glob, shutil, sqlite3, zipfile, hashlib, datetime, traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

EXTENSION = {
    "nom": "Mini-arbre",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Onglet Mini-arbre sur la fiche (3 générations autour de la personne).",
}


class _Ext:
    """Fonctions sorties du moteur. « self » = cette extension ; ce qu'elle n'a pas elle-même
    (base, m, cur, status, data_changed, after…) est pris dans l'appli."""

    def __init__(self, app):
        self.app = app

    def __getattr__(self, k):
        return getattr(self.app, k)

    def dessiner_arbre(self, pid):
        cv = self.cv
        cv.delete("all")
        m = self.m
        p = m.P.get(pid)
        if not p:
            return
        W = max(cv.winfo_width(), 700)
        BW, BH, GAP = 150, 54, 14
        pos = {}

        def box(x, y, i, role, hl=False):
            if i and i in m.P:
                q = m.P[i]
                col = "#fff3c4" if hl else ("#dbe9ff" if q["sexe"] == "H" else "#ffe1ec" if q["sexe"] == "F" else "#eeeeee")
                r = cv.create_rectangle(x, y, x + BW, y + BH, fill=col, outline="#e09b00" if hl else "#888", width=3 if hl else 1)
                t = cv.create_text(x + BW / 2, y + BH / 2, width=BW - 8, font=("Segoe UI", 8, "bold" if hl else "normal"),
                                   text=f"{(q['nom'] or '').upper()}\n{(q['prenoms'] or '')[:26]}\n{m.vie(i)}")
                for it in (r, t):
                    cv.tag_bind(it, "<Button-1>", lambda e, i=i: self.goto_person(i))
                    cv.tag_bind(it, "<Enter>", lambda e: cv.config(cursor="hand2"))
                    cv.tag_bind(it, "<Leave>", lambda e: cv.config(cursor=""))
            else:
                ajout = ajouts.get(role, {}).get(x)   # (enfant, "pere"/"mere") si on peut ajouter ici
                r = cv.create_rectangle(x, y, x + BW, y + BH, fill="#ffffff", outline="#1f4e9c" if ajout else "#555555",
                                        width=2 if ajout else 1, dash=(4, 2))
                t = cv.create_text(x + BW / 2, y + BH / 2, fill="#1f4e9c" if ajout else "#000000",
                                   font=("Segoe UI", 8, "bold" if ajout else "normal"),
                                   text=f"{role}\ninconnu" + ("\n＋ cliquer pour ajouter" if ajout else ""))
                if ajout:
                    for it in (r, t):
                        cv.tag_bind(it, "<Button-1>", lambda e, a=ajout: self.ajouter_parent(*a))
                        cv.tag_bind(it, "<Enter>", lambda e: cv.config(cursor="hand2"))
                        cv.tag_bind(it, "<Leave>", lambda e: cv.config(cursor=""))
            pos[(role, i)] = (x + BW / 2, y, y + BH)
            return x + BW / 2

        ajouts = {}  # rôle -> {x de la case : (enfant, "pere"/"mere")}

        def line(a, b):
            cv.create_line(a[0], a[1], a[0], (a[1] + b[1]) / 2, b[0], (a[1] + b[1]) / 2, b[0], b[1], fill="#333333", smooth=False)

        Y = [10, 100, 200, 300]
        pere, mere = p["pere_id"], p["mere_id"]
        gp = [(m.P[pere]["pere_id"] if pere in m.P else None, "grand-père"), (m.P[pere]["mere_id"] if pere in m.P else None, "grand-mère"),
              (m.P[mere]["pere_id"] if mere in m.P else None, "grand-père"), (m.P[mere]["mere_id"] if mere in m.P else None, "grand-mère")]
        fr = m.fratrie(pid)
        conj = [o for _, o in p["unions"]]
        # frères et sœurs dans l'ordre des naissances, la personne à sa place, son (ses) conjoint(s) juste à côté
        an = lambda c: year((m.premier(c, "Naissance", "Baptême") or {}).get("date")) or 9999
        ordre = sorted(list(fr) + [pid], key=an)
        row2 = []
        for c in ordre:
            row2.append(("moi", pid) if c == pid else ("frère/sœur", c))
            if c == pid:
                row2 += [("conjoint", o) for o in conj]
        # enfants rangés par union (dans l'ordre des noces), puis par naissance ; enfants d'autre parent inconnu à la fin
        rang_conj = {o: k for k, o in enumerate(conj)}
        def autre_parent(c):
            q = m.P[c]
            return next((o for o in (q["pere_id"], q["mere_id"]) if o and o != pid), None)
        enfants = sorted(p["enfants"], key=lambda c: (rang_conj.get(autre_parent(c), len(conj)),
                                                      year((m.premier(c, "Naissance", "Baptême") or {}).get("date")) or 9999))
        n = max(4, len(row2), len(enfants))
        if n > 6:                      # beaucoup de cases : un peu plus étroites
            BW, GAP = 128, 10
        tw = n * (BW + GAP)
        cx = max(W, tw + 40) / 2
        # grands-parents
        xs = [cx - 2 * (BW + GAP) + k * (BW + GAP) for k in range(4)]
        # cases inconnues cliquables : grands-parents seulement si le parent est connu
        for k, (par, rel, cote) in enumerate(((pere, "pere", "pere"), (pere, "mere", "pere"),
                                             (mere, "pere", "mere"), (mere, "mere", "mere"))):
            if par in m.P:
                ajouts.setdefault(gp[k][1], {})[xs[k]] = (par, rel)
            else:   # parent inconnu : on crée un parent « ? » pour y rattacher le grand-parent
                ajouts.setdefault(gp[k][1], {})[xs[k]] = (None, rel, pid, cote)
        xp, xm = (xs[0] + xs[1]) / 2 + BW / 2 - BW / 2, (xs[2] + xs[3]) / 2 + BW / 2 - BW / 2
        ajouts.setdefault("père", {})[xp] = (pid, "pere")
        ajouts.setdefault("mère", {})[xm] = (pid, "mere")
        g = [box(xs[k], Y[0], gp[k][0], gp[k][1]) for k in range(4)]
        pp = box(xp, Y[1], pere, "père")
        mp = box(xm, Y[1], mere, "mère")
        line((g[0], Y[0] + BH), (pp, Y[1])); line((g[1], Y[0] + BH), (pp, Y[1]))
        line((g[2], Y[0] + BH), (mp, Y[1])); line((g[3], Y[0] + BH), (mp, Y[1]))
        x0 = cx - len(row2) * (BW + GAP) / 2
        centre = None
        xconj = {}   # conjoint -> centre de sa case
        for k, (role, i) in enumerate(row2):
            c = box(x0 + k * (BW + GAP), Y[2], i, role, hl=(i == pid))
            if role in ("moi", "frère/sœur"):
                for par in (pp, mp):
                    line((par, Y[1] + BH), (c, Y[2]))
            if i == pid:
                centre = c
            if role == "conjoint":
                xconj[i] = c
        # trait d'union entre la personne et CHAQUE conjoint (au-dessus des cases, un étage par union)
        for k, (uid, o) in enumerate(p["unions"]):
            c = xconj.get(o)
            if c is None or centre is None:
                continue
            if k == 0 and abs(c - centre) <= BW + GAP + 1:   # conjoint juste à côté : trait au milieu des cases
                cv.create_line(min(c, centre) + BW / 2, Y[2] + BH / 2, max(c, centre) - BW / 2, Y[2] + BH / 2, fill="#c0392b", width=2)
                ylab = Y[2] - 6   # étiquette au-dessus des cases, pas dessus
                xlab = (c + centre) / 2
            else:
                yh = Y[2] - 8 - 7 * k
                cv.create_line(centre + 20, Y[2], centre + 20, yh, c, yh, c, Y[2], fill="#c0392b", width=2)
                ylab, xlab = yh - 7, (centre + c) / 2
            mar = next((f for f in m.F if f.get("union_id") == uid and f["type"] == "Mariage"), None)
            rg = m.rang(pid, uid) if hasattr(m, "rang") else None
            lab = (f"{'1re' if rg == 1 else f'{rg}e'} noce " if rg else "") + "×" + (f" {year(mar['date'])}" if mar and year(mar.get("date")) else "")
            cv.create_text(xlab, ylab, text=lab, fill="#000000", font=("Segoe UI", 8, "bold"))
        x0 = cx - len(enfants) * (BW + GAP) / 2
        for k, c in enumerate(enfants):
            e = box(x0 + k * (BW + GAP), Y[3], c, "enfant")
            o = autre_parent(c)
            if o in xconj and centre is not None:   # l'enfant descend du couple : trait depuis le milieu des deux
                yb = Y[2] + BH + 30 + 5 * rang_conj.get(o, 0)
                cv.create_line(centre, Y[2] + BH, centre, yb, fill="#333333")
                cv.create_line(xconj[o], Y[2] + BH, xconj[o], yb, fill="#333333")
                cv.create_line(min(centre, xconj[o]), yb, max(centre, xconj[o]), yb, fill="#333333")
                line(((centre + xconj[o]) / 2, yb), (e, Y[3]))
            else:                                   # autre parent inconnu : trait depuis la personne seule
                line((centre, Y[2] + BH), (e, Y[3]))
        if not enfants:
            cv.create_text(cx, Y[3] + 20, text="aucun enfant connu", fill="#000000")
        # « + » sous la personne affichée : ajouter un enfant
        if centre is not None:
            cy, R = Y[2] + BH + 14, 10
            o = cv.create_oval(centre - R, cy - R, centre + R, cy + R, fill="#2e7d32", outline="#1b5e20")
            t = cv.create_text(centre, cy, text="+", fill="#ffffff", font=("Segoe UI", 11, "bold"))
            lab = cv.create_text(centre + R + 4, cy, anchor="w", text="ajouter un enfant", fill="#000000",
                                 font=("Segoe UI", 8, "underline"))
            for it in (o, t, lab):
                cv.tag_bind(it, "<Button-1>", lambda e: self.ajouter_enfant(pid))
                cv.tag_bind(it, "<Enter>", lambda e: cv.config(cursor="hand2"))
                cv.tag_bind(it, "<Leave>", lambda e: cv.config(cursor=""))
        cv.create_text(centre if centre is not None else cx, Y[3] + BH + 30, anchor="center", fill="#000000",
                       text="Clic sur une case pour aller sur la personne ; sur une case « inconnu » pour l'ajouter.  "
                            "Bleu = homme, rose = femme, jaune = personne affichée.")
        total = max(W, tw + 40)
        cv.configure(scrollregion=(0, 0, total, Y[3] + BH + 50))
        if centre is not None and total > W:   # la personne affichée au milieu de l'écran
            cv.xview_moveto(max(0.0, min(1.0, (centre - W / 2) / total)))
        else:
            cv.xview_moveto(0)

    def ajouter_parent(self, enfant, rel, petit_enfant=None, cote=None):
        """Choisir (ou créer) le père / la mère de « enfant ».
        Si enfant est None : on ajoute un grand-parent alors que le parent (côté « cote ») est inconnu ;
        un parent « ? » est alors créé entre les deux (ex. grand-père témoin d'un acte, père jamais nommé)."""
        m = self.m
        if enfant is None:
            pe = m.P[petit_enfant]
            lib_gp = ("le grand-père" if rel == "pere" else "la grand-mère") + (" paternel" if cote == "pere" else " maternel")
            lib_gp = lib_gp.replace("grand-mère paternel", "grand-mère paternelle").replace("grand-mère maternel", "grand-mère maternelle")
            ch = ChoixPersonne(self.app, m, f"Ajouter {lib_gp} de {m.nom(petit_enfant)}").result
            if not ch:
                return
            if ch == "__nouveau__":
                nom = pe["nom"] if (cote == "pere" and rel == "pere") else ""
                ch = self.app.nouvelle_personne({"nom": nom, "sexe": "H" if rel == "pere" else "F"})
                if not ch:
                    return
            # parent intermédiaire « ? » (nom connu si c'est le père : celui de l'enfant)
            nom_par = pe["nom"] if cote == "pere" else (m.P[ch]["nom"] if rel == "pere" else "")
            par = self.base.upsert("personnes", dict(nom=nom_par or "?", prenoms="?", sexe="H" if cote == "pere" else "F",
                                                     note="Parent ajouté pour rattacher un grand-parent ; prénom inconnu.",
                                                     origine="manuel"))
            self.base.update("personnes", petit_enfant, **({"pere_id": par} if cote == "pere" else {"mere_id": par}))
            self.base.update("personnes", par, **({"pere_id": ch} if rel == "pere" else {"mere_id": ch}))
            self.data_changed()
            return
        if enfant not in m.P:
            return
        e = m.P[enfant]
        lib = "le père" if rel == "pere" else "la mère"
        ch = ChoixPersonne(self.app, m, f"Ajouter {lib} de {m.nom(enfant)}").result
        if not ch:
            return
        if ch == "__nouveau__":
            ch = self.app.nouvelle_personne({"nom": e["nom"], "sexe": "H"} if rel == "pere" else {"sexe": "F"})
            if not ch:
                return
        if ch == enfant:
            messagebox.showinfo("Mini-arbre", "Une personne ne peut pas être son propre parent.")
            return
        self.base.update("personnes", enfant, **({"pere_id": ch} if rel == "pere" else {"mere_id": ch}))
        self.data_changed()

    def ajouter_enfant(self, parent):
        """Choisir (ou créer) un enfant de « parent » ; propose l'autre parent si un seul conjoint est connu."""
        m = self.m
        p = m.P[parent]
        sexe = p["sexe"]
        if sexe not in ("H", "F"):
            sexe = "H" if messagebox.askyesno("Parent", f"{m.nom(parent)} est-il le PÈRE ?\n(Non = la mère)") else "F"
        ch = ChoixPersonne(self.app, m, f"Ajouter un enfant de {m.nom(parent)}").result
        if not ch:
            return
        if ch == "__nouveau__":
            ch = self.app.nouvelle_personne({"nom": p["nom"]} if sexe == "H" else {})
            if not ch:
                return
        if ch == parent:
            return
        champs = {"pere_id": parent} if sexe == "H" else {"mere_id": parent}
        conj = [o for _, o in p["unions"] if o in m.P]
        if len(conj) == 1:
            autre = "mere_id" if sexe == "H" else "pere_id"
            if not m.P[ch].get(autre) and messagebox.askyesno(
                    "Autre parent", f"{m.nom(conj[0])} est-il aussi parent de cet enfant ?"):
                champs[autre] = conj[0]
        self.base.update("personnes", ch, **champs)
        self.data_changed()

    def construire(self, t2):
        self.cv = tk.Canvas(t2, background="#fafafa", highlightthickness=0)
        hs = ttk.Scrollbar(t2, orient="horizontal", command=self.cv.xview)
        self.cv.configure(xscrollcommand=hs.set)
        hs.pack(side="bottom", fill="x")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self.cur and self.dessiner_arbre(self.cur))
        return self.dessiner_arbre



def setup(app):
    for k, v in vars(app.moteur).items():  # constantes et fonctions du moteur (TABLES, fdate, Formulaire…)
        if not k.startswith("__"):
            globals().setdefault(k, v)
    x = _Ext(app)
    app.add_person_tab("Mini-arbre", x.construire, position=3)
