# -*- coding: utf-8 -*-
"""
Extension : Fiche Famille (la famille « nucléaire » : le couple, ses événements et ses enfants).

Onglet « 👪 Famille » sur la fiche de chaque personne :
- on choisit le couple (chacune de ses unions, ou « ses parents ») ;
- en haut, la photo du couple ; s'il n'y en a pas, les portraits des deux parents ;
- les événements du couple (mariage, divorce, domicile du couple…) ;
- le père, la mère et les enfants du couple (clic sur un nom = aller à sa fiche).

Photos du couple, trouvées toutes seules (fichiers jamais modifiés) :
- une photo dont le nom de fichier nomme les deux conjoints (« DUPONT Jean et MARTIN Marie 1905.jpg ») ;
- une photo rangée dans un dossier « UNION » qui nomme un seul conjoint, s'il n'a qu'une union.
On peut aussi en ajouter une à la main (« ➕ Ajouter une photo du couple… »), choisir la photo principale (⭐)
ou en écarter une (✘). Ces choix sont gardés dans la base (réglage « unions_photos »).
"""
import os, json
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

EXTENSION = {
    "nom": "Fiche Famille",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Onglet « Famille » : le couple (photo du couple ou des deux parents), ses événements et ses enfants.",
}

try:
    from PIL import Image, ImageTk, ImageOps
except Exception:
    Image = None

NOIR, BLEU, FOND = "#000000", "#00308f", "#ffffff"
TYPES_COUPLE_D_ABORD = ("Fiançailles", "Publication des bans", "Contrat de mariage", "Mariage", "Mariage religieux")


class Famille:
    def __init__(self, app):
        self.app = app
        self.pid = None
        self.choix_union = {}   # pid -> clé choisie dans la liste (garde le choix en revenant sur la fiche)
        self._imgs = []

    # ------------------------------------------------------------ outils
    @property
    def m(self):
        return self.app.m

    def fdate(self, d):
        M = getattr(self.app, "moteur", None)
        try:
            return M.fdate(d) if M else (d or "")
        except Exception:
            return d or ""

    def reglage(self):
        try:
            return json.loads(self.app.setting("unions_photos", "{}") or "{}")
        except Exception:
            return {}

    def sauver(self, r):
        self.app.set_setting("unions_photos", json.dumps(r, ensure_ascii=False))

    def port(self):
        return getattr(self.app, "portraits", None)

    def rel(self, f):
        p = self.port()
        return p.rel(f) if p else f

    def absolu(self, r):
        p = self.port()
        return p.absolu(r) if p else r

    # ------------------------------------------------------------ couples
    def couples(self, pid):
        """[(clé, libellé, union_id ou None, père, mère)] pour la liste de choix."""
        p = self.m.P.get(pid)
        if not p:
            return []
        out = []
        for uid, o in p["unions"]:
            u = self.m.U.get(uid) or {}
            a, b = u.get("conjoint1_id"), u.get("conjoint2_id")
            pere, mere = self.ordonner(a, b)
            out.append((f"u{uid}", f"Avec {self.m.nom(o) if o in self.m.P else 'conjoint inconnu'}", uid, pere, mere))
        if p["pere_id"] in self.m.P or p["mere_id"] in self.m.P:
            uid = self.union_de(p["pere_id"], p["mere_id"])
            out.append(("parents", "Ses parents (famille où il/elle est né(e))", uid, p["pere_id"], p["mere_id"]))
        return out

    def ordonner(self, a, b):
        """Met l'homme en « père » quand on sait le sexe."""
        sa = (self.m.P.get(a) or {}).get("sexe")
        sb = (self.m.P.get(b) or {}).get("sexe")
        if sa == "F" or sb == "H":
            return b, a
        return a, b

    def union_de(self, a, b):
        for uid, u in self.m.U.items():
            if {u.get("conjoint1_id"), u.get("conjoint2_id")} == {a, b}:
                return uid
        return None

    def enfants(self, pere, mere):
        if pere in self.m.P and mere in self.m.P:
            ids = [e for e in self.m.P[pere]["enfants"] if self.m.P.get(e, {}).get("mere_id") == mere]
        elif pere in self.m.P:
            ids = [e for e in self.m.P[pere]["enfants"] if self.m.P.get(e, {}).get("mere_id") not in self.m.P]
        elif mere in self.m.P:
            ids = [e for e in self.m.P[mere]["enfants"] if self.m.P.get(e, {}).get("pere_id") not in self.m.P]
        else:
            ids = []

        def cle(e):
            try:
                n = self.m.premier(e, "Naissance", "Baptême")
            except Exception:
                n = None
            return (str((n or {}).get("tri") or "9999"), self.m.nom(e))
        return sorted(set(ids), key=cle)

    # ------------------------------------------------------------ photos du couple
    def photos_couple(self, uid, pere, mere):
        port = self.port()
        r = self.reglage().get(str(uid), {}) if uid else {}
        exclus = set(r.get("exclus", []))
        out = []
        if port and port.pret:
            lp = {os.path.normpath(x["f"]) for x in port.photos.get(pere, [])}
            lm = {os.path.normpath(x["f"]) for x in port.photos.get(mere, [])}
            out += sorted(lp & lm)
            for q, autres in ((pere, lm), (mere, lp)):
                if q in self.m.P and len(self.m.P[q]["unions"]) == 1:
                    for x in port.photos.get(q, []):
                        f = os.path.normpath(x["f"])
                        dossiers = [d.upper() for d in os.path.dirname(f).split(os.sep)]
                        if "UNION" in dossiers and f not in out:
                            out.append(f)
        for a in r.get("ajouts", []):
            f = os.path.normpath(self.absolu(a))
            if os.path.exists(f) and f not in out:
                out.append(f)
        out = [f for f in out if self.rel(f) not in exclus]
        ch = r.get("choix")
        if ch:
            fc = os.path.normpath(self.absolu(ch))
            if fc in out:
                out.remove(fc)
                out.insert(0, fc)
        return out

    def modifier(self, uid, fn):
        r = self.reglage()
        d = r.setdefault(str(uid), {})
        fn(d)
        self.sauver(r)
        self.refresh(self.pid)

    def prendre(self, uid, f):
        self.modifier(uid, lambda d: d.update(choix=self.rel(f)))

    def ecarter(self, uid, f, win=None):
        def go(d):
            d.setdefault("exclus", []).append(self.rel(f))
            if d.get("choix") == self.rel(f):
                d.pop("choix")
            d["ajouts"] = [a for a in d.get("ajouts", []) if a != self.rel(f)]
        self.modifier(uid, go)
        if win:
            win.fermer()

    def ajouter(self, uid):
        port = self.port()
        f = filedialog.askopenfilename(parent=self.app, title="Photo du couple",
                                       initialdir=port.racine() if port else None,
                                       filetypes=[("Images", "*.jpg *.jpeg *.png *.tif *.tiff *.bmp *.gif *.webp *.jfif"),
                                                  ("Tous les fichiers", "*.*")])
        if f:
            f = os.path.normpath(f)
            self.modifier(uid, lambda d: (d.setdefault("ajouts", []).append(self.rel(f)),
                                          d.update(exclus=[x for x in d.get("exclus", []) if x != self.rel(f)]),
                                          d.setdefault("choix", self.rel(f))))

    def galerie(self, uid, fichiers, i=0):
        voir = getattr(self.app, "voir_acte", None)
        if not fichiers:
            return
        if not voir:
            os.startfile(fichiers[i])
            return
        boutons = [("⭐ Photo principale du couple", lambda w, f: self.prendre(uid, f)),
                   ("✘ Pas une photo de ce couple", lambda w, f: self.ecarter(uid, f, w))]
        voir(fichiers, i, "Photos du couple", transcription=False, boutons=boutons)

    # ------------------------------------------------------------ images
    def image(self, f, w, h):
        if Image is None:
            return None
        try:
            with Image.open(f) as im:
                im.draft("RGB", (w * 2, h * 2))
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((w, h))
                tki = ImageTk.PhotoImage(im)
        except Exception:
            return None
        self._imgs.append(tki)
        return tki

    def medaillon(self, pid):
        port = self.port()
        if not (port and port.pret and pid in self.m.P and Image is not None):
            return None
        f, box = port.choix(pid)
        if not f:
            return None
        try:
            tki = ImageTk.PhotoImage(port.rond(f, box))
        except Exception:
            return None
        self._imgs.append(tki)
        return tki

    # ------------------------------------------------------------ onglet
    def build(self, fr):
        h = ttk.Frame(fr)
        h.pack(fill="x")
        ttk.Label(h, text="Couple :", foreground=NOIR).pack(side="left")
        self.cb = ttk.Combobox(h, state="readonly", width=60)
        self.cb.pack(side="left", padx=6)
        self.cb.bind("<<ComboboxSelected>>", lambda e: self._choisi())
        cv = tk.Canvas(fr, background=FOND, highlightthickness=0)
        sb = ttk.Scrollbar(fr, command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True, pady=(6, 0))
        self.corps = tk.Frame(cv, background=FOND)
        win = cv.create_window(0, 0, window=self.corps, anchor="nw")
        self.corps.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
        cv.bind_all("<MouseWheel>", lambda e: cv.yview_scroll(-int(e.delta / 120), "units")
                    if str(e.widget).startswith(str(cv)) else None, add="+")
        self.cv = cv
        return self.refresh

    def _choisi(self):
        i = self.cb.current()
        if self.pid and 0 <= i < len(self._couples):
            self.choix_union[self.pid] = self._couples[i][0]
            self.dessiner(self._couples[i])

    def refresh(self, pid):
        self.pid = pid
        self._couples = self.couples(pid)
        self.cb["values"] = [c[1] for c in self._couples]
        for w in self.corps.winfo_children():
            w.destroy()
        if not self._couples:
            self.cb.set("")
            tk.Label(self.corps, text="Aucun couple connu pour cette personne (ni union, ni parents).",
                     background=FOND, foreground=NOIR, font=("Segoe UI", 11)).pack(anchor="w", padx=10, pady=10)
            return
        cles = [c[0] for c in self._couples]
        k = self.choix_union.get(pid)
        i = cles.index(k) if k in cles else 0
        self.cb.current(i)
        self.dessiner(self._couples[i])

    def lien(self, parent, pid, police=("Segoe UI", 11, "underline")):
        if pid not in self.m.P:
            return tk.Label(parent, text="inconnu(e)", background=FOND, foreground=NOIR, font=("Segoe UI", 11))
        l = tk.Label(parent, text=self.m.nom(pid), background=FOND, foreground=BLEU, font=police, cursor="hand2")
        l.bind("<Button-1>", lambda e: self.aller(pid))
        return l

    def aller(self, pid):
        self.app.goto_person(pid)
        self.app.show(pid)

    def dessiner(self, couple):
        _, _, uid, pere, mere = couple
        for w in self.corps.winfo_children():
            w.destroy()
        self._imgs = []
        c = self.corps
        titre = f"FAMILLE  {self.m.nom(pere) if pere in self.m.P else '?'}  ×  {self.m.nom(mere) if mere in self.m.P else '?'}"
        tk.Label(c, text=titre, background=FOND, foreground=NOIR, font=("Segoe UI", 15, "bold")).pack(anchor="w", padx=10, pady=(8, 6))

        # --- photo du couple, ou les deux parents
        ph = tk.Frame(c, background=FOND)
        ph.pack(anchor="w", padx=10)
        photos = self.photos_couple(uid, pere, mere)
        if photos:
            img = self.image(photos[0], 460, 340)
            lab = tk.Label(ph, image=img, background=FOND, cursor="hand2") if img else \
                tk.Label(ph, text=os.path.basename(photos[0]), background=FOND, foreground=NOIR)
            lab.pack(side="left")
            lab.bind("<Button-1>", lambda e: self.galerie(uid, photos, 0))
            tk.Label(ph, text=f"  📷 {len(photos)} photo{'s' if len(photos) > 1 else ''} du couple\n  (clic sur la photo : "
                              "les voir, choisir la principale ⭐ ou en écarter une ✘)",
                     background=FOND, foreground=NOIR, justify="left", font=("Segoe UI", 9)).pack(side="left", anchor="n")
        else:
            for q in (pere, mere):
                b = tk.Frame(ph, background=FOND)
                b.pack(side="left", padx=(0, 30))
                img = self.medaillon(q)
                if img:
                    tk.Label(b, image=img, background=FOND).pack()
                else:
                    tk.Label(b, text="(pas de photo)", background=FOND, foreground=NOIR, width=14, height=5,
                             relief="groove").pack()
                self.lien(b, q).pack()
        if uid:
            ttk.Button(c, text="➕ Ajouter une photo du couple…", command=lambda: self.ajouter(uid)).pack(anchor="w", padx=10, pady=6)

        # --- événements du couple
        tk.Label(c, text="LE COUPLE", background=FOND, foreground=NOIR, font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(10, 2))
        fs = [f for f in self.m.F if uid and f["union_id"] == uid]
        fs.sort(key=lambda f: (f["type"] not in TYPES_COUPLE_D_ABORD, str(f.get("tri") or f.get("date") or "")))
        if not uid:
            tk.Label(c, text="Pas d'union enregistrée entre ces deux personnes.", background=FOND, foreground=NOIR,
                     font=("Segoe UI", 11)).pack(anchor="w", padx=20)
        elif not fs:
            tk.Label(c, text="Aucun événement du couple (mariage, divorce…) n'est encore noté.", background=FOND,
                     foreground=NOIR, font=("Segoe UI", 11)).pack(anchor="w", padx=20)
        for f in fs:
            t = f"{f['type']} : {self.fdate(f['date']) or 'sans date'}"
            if f.get("lieu"):
                t += f" à {self.m.LN.get(f['lieu'], f['lieu']) if hasattr(self.m, 'LN') else f['lieu']}"
            if f.get("adresse"):
                t += f" ({f['adresse']})"
            tk.Label(c, text=t, background=FOND, foreground=NOIR, font=("Segoe UI", 11), wraplength=900,
                     justify="left").pack(anchor="w", padx=20)

        # --- parents
        tk.Label(c, text="LES PARENTS", background=FOND, foreground=NOIR, font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(12, 2))
        for role, q in (("Père", pere), ("Mère", mere)):
            l = tk.Frame(c, background=FOND)
            l.pack(anchor="w", padx=20)
            tk.Label(l, text=f"{role} : ", background=FOND, foreground=NOIR, font=("Segoe UI", 11)).pack(side="left")
            self.lien(l, q).pack(side="left")
            if q in self.m.P and self.m.vie(q):
                tk.Label(l, text=f"  ({self.m.vie(q)})", background=FOND, foreground=NOIR, font=("Segoe UI", 11)).pack(side="left")

        # --- enfants
        ens = self.enfants(pere, mere)
        tk.Label(c, text=f"LES ENFANTS ({len(ens)})", background=FOND, foreground=NOIR,
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(12, 2))
        if not ens:
            tk.Label(c, text="Aucun enfant connu de ce couple.", background=FOND, foreground=NOIR,
                     font=("Segoe UI", 11)).pack(anchor="w", padx=20)
        for e in ens:
            l = tk.Frame(c, background=FOND)
            l.pack(anchor="w", padx=20, pady=1)
            img = self.medaillon(e)
            if img:
                petit = img  # médaillon réduit
                try:
                    port = self.port()
                    f, box = port.choix(e)
                    petit = ImageTk.PhotoImage(port.rond(f, box).resize((40, 40)))
                    self._imgs.append(petit)
                except Exception:
                    pass
                tk.Label(l, image=petit, background=FOND).pack(side="left", padx=(0, 6))
            self.lien(l, e).pack(side="left")
            if self.m.vie(e):
                tk.Label(l, text=f"  ({self.m.vie(e)})", background=FOND, foreground=NOIR, font=("Segoe UI", 11)).pack(side="left")
            nu = len(self.m.P[e]["unions"])
            if nu:
                tk.Label(l, text=f"  — {nu} union{'s' if nu > 1 else ''}", background=FOND, foreground=NOIR,
                         font=("Segoe UI", 10)).pack(side="left")
        self.cv.yview_moveto(0)


def setup(app):
    fam = Famille(app)
    app.fiche_famille = fam
    app.add_person_tab("👪 Famille", fam.build, position=1)
    # quand l'extension Portraits a fini de chercher les photos, on redessine l'onglet
    # (elle se charge après celle-ci : on la cherche au moment voulu)
    def attendre(n=0):
        port = getattr(app, "portraits", None)
        if port and port.pret:
            if app.cur:
                fam.refresh(app.cur)
        elif n < 300:
            app.after(1000, lambda: attendre(n + 1))
    app.after(1500, attendre)
