# -*- coding: utf-8 -*-
"""
Extension : Arbres.
- Éventail d'ascendance sur 5 générations (demi-cercle) ou couché (de gauche à droite).
- Éventail de descendance (inversé) ou couché.
- Arbre complet : 5 générations au-dessus, 5 en dessous.
Clic = recentrer sur la personne · double-clic = ouvrir sa fiche · molette = zoom · glisser le fond = se déplacer.
"""
import math
import tkinter as tk
from tkinter import ttk

EXTENSION = {
    "nom": "Arbres (éventail, descendance, arbre complet)",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Éventail d'ascendance 5 générations, éventail de descendance, arbre complet ±5 générations, zoomable et navigable.",
}

GEN = 5
COUL = {"H": "#dbe9ff", "F": "#ffe1ec", "": "#eeeeee"}
COUL_MOI = "#fff3c4"
COUL_VIDE = "#f6f6f6"


class Arbres:
    def __init__(self, app):
        self.app = app
        self.m = app.m
        self.root = None
        self.hist, self.hpos = [], -1
        self.z = 1.0
        self.items = {}   # id canvas -> personne

    # ------------------------------------------------------------ données
    def court(self, lieu):
        return (lieu or "").split(",")[0].strip()

    def ligne(self, lettre, f):
        if not f or not (f.get("date") or f.get("lieu")):
            return None
        d = self.app.fdate(f.get("date"))
        l = self.court(f.get("lieu"))
        return f"{lettre}:{d}" + (f":{l}" if l else "")

    def infos(self, pid, contexte_conjoint=None):
        m = self.m
        p = m.P[pid]
        L = [f"{(p['nom'] or '').upper()} {p['prenoms'] or ''}".strip()]
        met = [f["detail"] for f in p["faits"] if f["type"] == "Métier" and f.get("detail")]
        if met:
            L.append(met[0])
        n = self.ligne("n", m.premier(pid, "Naissance", "Baptême"))
        if n:
            L.append(n)
        # mariage : de préférence avec l'autre parent de la branche
        mar = None
        for uid, o in p["unions"]:
            if contexte_conjoint and o != contexte_conjoint:
                continue
            fs = [f for f in m.F if f["union_id"] == uid and f["type"] == "Mariage"]
            if fs:
                mar = sorted(fs, key=lambda f: (not self.app.date_complete(f["date"]), not f["date"]))[0]
                break
        if not mar and contexte_conjoint:
            return self.infos(pid)  # pas trouvé avec ce conjoint : premier mariage connu
        mm = self.ligne("m", mar)
        if mm:
            L.append(mm)
        d = self.ligne("d", m.premier(pid, "Décès", "Inhumation"))
        if d:
            L.append(d)
        return L

    def parents(self, pid):
        p = self.m.P.get(pid)
        if not p:
            return None, None
        return (p["pere_id"] if p["pere_id"] in self.m.P else None, p["mere_id"] if p["mere_id"] in self.m.P else None)

    def enfants(self, pid):
        m = self.m
        return sorted(m.P[pid]["enfants"], key=lambda c: self.app.year((m.premier(c, "Naissance", "Baptême") or {}).get("date")) or 9999)

    # ------------------------------------------------------------ interface
    def build(self, fr):
        bar = ttk.Frame(fr)
        bar.pack(fill="x")
        bar2 = ttk.Frame(fr)       # deuxième rangée : rien n'est coupé, même fenêtre étroite
        bar2.pack(fill="x", pady=(4, 0))
        self._auto = True          # l'arbre s'ajuste tout seul à la fenêtre tant qu'on n'a pas zoomé à la main
        self.vue = tk.StringVar(value="Ascendance")
        for v in ("Ascendance", "Descendance", "Arbre complet (±5 générations)", "Famille avec fratries", "Toute la famille"):
            ttk.Radiobutton(bar, text=v, value=v, variable=self.vue,
                            command=lambda: self.dessiner(ajuster=True)).pack(side="left", padx=4)
        ttk.Label(bar, text="générations :").pack(side="left", padx=(6, 0))
        self.ngen = tk.IntVar(value=4)
        ttk.Spinbox(bar, from_=1, to=10, width=3, textvariable=self.ngen,
                    command=lambda: self.dessiner(ajuster=True)).pack(side="left")
        self.forme = tk.StringVar(value="Éventail")
        ttk.Label(bar2, text="Forme :").pack(side="left")
        for v in ("Éventail", "Couché"):
            ttk.Radiobutton(bar2, text=v, value=v, variable=self.forme,
                            command=lambda: self.dessiner(ajuster=True)).pack(side="left")
        ttk.Separator(bar2, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Button(bar2, text="◀ Précédent", command=lambda: self.histo(-1)).pack(side="left")
        ttk.Button(bar2, text="Suivant ▶", command=lambda: self.histo(1)).pack(side="left", padx=2)
        ttk.Button(bar2, text="Personne sélectionnée", command=lambda: self.app.cur and self.centrer(self.app.cur)).pack(side="left", padx=4)
        self.suivre = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar2, text="Suivre la sélection", variable=self.suivre).pack(side="left")
        ttk.Button(bar2, text="−", width=3, command=lambda: self.zoom(1 / 1.25)).pack(side="right")
        ttk.Button(bar2, text="Ajuster à la fenêtre", command=self.ajuster).pack(side="right", padx=2)
        ttk.Button(bar2, text="+", width=3, command=lambda: self.zoom(1.25)).pack(side="right")
        self.titre = tk.StringVar()
        ttk.Label(fr, textvariable=self.titre, foreground="#000000").pack(anchor="w", pady=(4, 0))
        box = ttk.Frame(fr)
        box.pack(fill="both", expand=True)
        self.cv = tk.Canvas(box, background="white", highlightthickness=0)
        hs = ttk.Scrollbar(box, orient="horizontal", command=self.cv.xview)
        vs = ttk.Scrollbar(box, orient="vertical", command=self.cv.yview)
        self.cv.configure(xscrollcommand=hs.set, yscrollcommand=vs.set)
        hs.pack(side="bottom", fill="x")
        vs.pack(side="right", fill="y")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<MouseWheel>", self.molette)
        self.cv.bind("<ButtonPress-1>", self.press)
        self.cv.bind("<B1-Motion>", lambda e: self.cv.scan_dragto(e.x, e.y, gain=1))
        self.cv.bind("<Configure>", lambda e: self._auto and e.width > 50 and self.app.after_idle(self.ajuster))
        ttk.Label(fr, foreground="#000000", text="Clic : recentrer sur la personne · Double-clic : ouvrir sa fiche · "
                                             "Molette : zoom · Glisser le fond : se déplacer · ? : personne inconnue").pack(anchor="w")
        self.app.on("person_selected", self.selection)
        self.app.on("data_changed", lambda: (setattr(self, "m", self.app.m), self.dessiner()))

    def selection(self, pid):
        if self.suivre.get() and pid != self.root:
            self.centrer(pid)

    def centrer(self, pid, histo=True):
        if pid not in self.m.P:
            return
        self.root = pid
        if histo:
            self.hist = self.hist[:self.hpos + 1] + [pid]
            self.hpos = len(self.hist) - 1
        self.dessiner(ajuster=True)

    def histo(self, d):
        k = self.hpos + d
        if 0 <= k < len(self.hist):
            self.hpos = k
            self.centrer(self.hist[k], histo=False)

    def press(self, e):
        self.cv.scan_mark(e.x, e.y)

    def molette(self, e):
        self.zoom(1.15 if e.delta > 0 else 1 / 1.15, e.x, e.y)

    def zoom(self, f, ex=None, ey=None):
        self._auto = False   # zoom à la main : on ne réajuste plus tout seul
        cv = self.cv
        if ex is None:
            ex, ey = cv.winfo_width() / 2, cv.winfo_height() / 2
        x0, y0 = cv.canvasx(ex), cv.canvasy(ey)
        nz = max(0.06, min(4.0, self.z * f))
        f = nz / self.z
        self.z = nz
        self.dessiner()
        self._vers(x0 * f - ex, y0 * f - ey)

    def _vers(self, left, top):
        sr = [float(v) for v in str(self.cv.cget("scrollregion")).split()] or [0, 0, 1, 1]
        w, h = max(1, sr[2] - sr[0]), max(1, sr[3] - sr[1])
        self.cv.xview_moveto(max(0, (left - sr[0]) / w))
        self.cv.yview_moveto(max(0, (top - sr[1]) / h))

    def ajuster(self):
        self._auto = True
        if self.cv.winfo_width() < 50:      # onglet pas encore affiché : on ajustera quand il le sera
            return
        self.z = 1.0
        self.dessiner()
        bb = self.cv.bbox("all")
        if not bb:
            return
        W, H = max(self.cv.winfo_width(), 200), max(self.cv.winfo_height(), 200)
        f = min(W / (bb[2] - bb[0] + 40), H / (bb[3] - bb[1] + 40), 1.6)
        self.z = max(0.06, f)
        self.dessiner()
        bb = self.cv.bbox("all")
        if bb:
            self._vers((bb[0] + bb[2]) / 2 - W / 2, (bb[1] + bb[3]) / 2 - H / 2)

    # ------------------------------------------------------------ dessin
    def police(self, base, gras=False):
        return ("Segoe UI", max(5, int(round(base * self.z))), "bold" if gras else "normal")

    def dessiner(self, ajuster=False):
        cv = self.cv
        cv.delete("all")
        self.items = {}
        if not self.root or self.root not in self.m.P:
            if self.app.cur in self.m.P:
                self.root = self.app.cur
            else:
                sosa1 = [i for i, p in self.m.P.items() if p["sosa"] == 1]
                self.root = sosa1[0] if sosa1 else next(iter(self.m.P), None)
            if not self.root:
                return
        v, f = self.vue.get(), self.forme.get()
        if v == "Toute la famille":
            self.titre.set(f"Toute la famille reliée à {self.m.nom(self.root)}")
        elif v == "Famille avec fratries":
            self.titre.set(f"{v} de {self.m.nom(self.root)}  –  {self.ngen.get()} générations au-dessus et en dessous")
        else:
            self.titre.set(f"{v} de {self.m.nom(self.root)}" + ("" if v.startswith("Arbre") else f"  –  {f.lower()}"))
        if v == "Ascendance":
            (self.eventail_asc if f == "Éventail" else self.couche_asc)()
        elif v == "Descendance":
            (self.eventail_desc if f == "Éventail" else self.couche_desc)()
        elif v == "Famille avec fratries":
            self.famille()
        elif v == "Toute la famille":
            self.toute_famille()
        else:
            self.complet()
        cv.tag_lower("trait")
        bb = cv.bbox("all")
        if bb:
            cv.configure(scrollregion=(bb[0] - 60, bb[1] - 60, bb[2] + 60, bb[3] + 60))
        if ajuster:
            self.app.after(10, self.ajuster)

    def _lier(self, ids, pid):
        for it in ids:
            self.cv.addtag_withtag("pers", it)
            self.cv.tag_bind(it, "<Button-1>", lambda e, p=pid: self.app.after(1, self.centrer, p))
            self.cv.tag_bind(it, "<Double-Button-1>", lambda e, p=pid: self.app.goto_person(p))
            self.cv.tag_bind(it, "<Enter>", lambda e: self.cv.config(cursor="hand2"))
            self.cv.tag_bind(it, "<Leave>", lambda e: self.cv.config(cursor=""))

    def couleur(self, pid):
        if pid is None:
            return COUL_VIDE
        if pid == self.root:
            return COUL_MOI
        return COUL.get(self.m.P[pid]["sexe"] or "", COUL[""])

    def texte(self, x, y, lignes, w, h, angle=0, base=8, gras_nom=True):
        """Écrit des lignes dans une boîte w×h (dans le repère du texte), en réduisant la police,
        puis en retirant les lignes du bas, puis en coupant les lignes trop longues. Renvoie les items."""
        if w < 6 or h < 6 or not lignes:
            return []
        f = base * self.z * 1.33          # pixels
        while f > 6 and len(lignes) * f * 1.3 > h:
            f -= 0.5
        if f < 6:
            f = 6
        k = int(h // (f * 1.3))
        if k < 1:
            return []
        lignes = lignes[:k]
        maxc = max(3, int(w / (f * 0.52)))
        lignes = [l if len(l) <= maxc else l[:maxc - 1] + "…" for l in lignes]
        ids = []
        if gras_nom and len(lignes) > 1:
            # nom en gras sur la 1re ligne, le reste dessous
            dy = f * 1.3 / 2 * (len(lignes) - 1)
            a = math.radians(angle)
            ox, oy = -dy * math.sin(a), -dy * math.cos(a)  # décalage vers le "haut" du texte
            ids.append(self.cv.create_text(x + ox, y + oy, text=lignes[0], angle=angle, font=("Segoe UI", -int(f), "bold"), fill="#000000"))
            dy2 = f * 1.3 / 2
            ox2, oy2 = dy2 * math.sin(a), dy2 * math.cos(a)
            ids.append(self.cv.create_text(x + ox2, y + oy2, text="\n".join(lignes[1:]), angle=angle, justify="center",
                                           font=("Segoe UI", -int(f)), fill="#000000"))
        else:
            ids.append(self.cv.create_text(x, y, text="\n".join(lignes), angle=angle, justify="center",
                                           font=("Segoe UI", -int(f), "bold" if gras_nom else "normal"), fill="#000000"))
        return ids

    # ---- secteurs (éventails)
    def secteur(self, cx, cy, r1, r2, a1, a2, pid, gen, conj=None, sens=1):
        """Secteur d'anneau entre les angles a1>a2 (degrés, 0 = droite, 180 = gauche). sens=1 : vers le haut."""
        pts = []
        n = max(2, int(abs(a1 - a2) / 2) + 1)
        for i in range(n + 1):
            a = math.radians(a1 + (a2 - a1) * i / n)
            pts += [cx + r2 * math.cos(a), cy - sens * r2 * math.sin(a)]
        for i in range(n + 1):
            a = math.radians(a2 + (a1 - a2) * i / n)
            pts += [cx + r1 * math.cos(a), cy - sens * r1 * math.sin(a)]
        poly = self.cv.create_polygon(pts, fill=self.couleur(pid), outline="#888", width=1)
        am = (a1 + a2) / 2
        rm = (r1 + r2) / 2
        tx, ty = cx + rm * math.cos(math.radians(am)), cy - sens * rm * math.sin(math.radians(am))
        if pid is None:
            t = self.cv.create_text(tx, ty, text="?", font=self.police(14, True), fill="#000000")
            return
        lignes = self.infos(pid, conj)
        epais = r2 - r1
        arc = math.radians(abs(a1 - a2)) * rm
        arc_in = math.radians(abs(a1 - a2)) * r1
        if gen == 0:
            ang, w, h = 0, r2 * 1.6, r2 * 0.9
            ty = cy - sens * r2 * 0.42
        elif gen <= 2 and arc >= epais * 0.9:      # le long de l'arc
            ang = (am - 90) if sens == 1 else (90 - am)
            w, h = arc * 0.92, epais * 0.9
        else:                                      # dans le sens du rayon
            ang = am if am <= 90 else am - 180
            if sens == -1:
                ang = -ang
            w, h = epais * 0.94, max(arc_in, 1) * 0.92
        base = 9 if gen <= 1 else 8 if gen == 2 else 7.5 if gen == 3 else 7
        ids = self.texte(tx, ty, lignes, w, h, ang, base)
        self._lier([poly] + ids, pid)

    def rayons(self):
        z = self.z
        return [0, 95 * z, 215 * z, 335 * z, 505 * z, 690 * z]

    def eventail_asc(self):
        R = self.rayons()
        cx, cy = R[-1] + 40, R[-1] + 40
        # n° sosa relatif : 1 = racine
        pos = {1: self.root}
        for g in range(GEN):
            span = 180 / 2 ** g
            for k in range(2 ** g):
                n = 2 ** g + k
                if (n // 2) >= 1 and n != 1 and pos.get(n // 2) is None:
                    continue  # branche finie plus tôt : rien au-dessus du "?"
                pid = pos.get(n)
                a1 = 180 - k * span
                conj = None
                if pid and n > 1:
                    pe, me = self.parents(pos.get(n // 2)) if pos.get(n // 2) else (None, None)
                    conj = me if n % 2 == 0 else pe
                self.secteur(cx, cy, R[g], R[g + 1], a1, a1 - span, pid, g, conj)
                if pid and g < GEN - 1:
                    pe, me = self.parents(pid)
                    pos[2 * n], pos[2 * n + 1] = pe, me
        self.cv.create_text(cx, cy + 24 * self.z, text="Ascendance – côté père à gauche, côté mère à droite",
                            font=self.police(9), fill="#000000")

    def _feuilles(self, pid, g):
        if g >= GEN - 1:
            return 1
        en = self.enfants(pid)
        return max(1, sum(self._feuilles(c, g + 1) for c in en)) if en else 1

    def eventail_desc(self):
        R = self.rayons()
        cx, cy = R[-1] + 40, 40

        def rec(pid, g, a1, a2, parent=None):
            self.secteur(cx, cy, R[g], R[g + 1], a1, a2, pid, g, None, sens=-1)
            if g >= GEN - 1:
                return
            en = self.enfants(pid)
            tot = sum(self._feuilles(c, g + 1) for c in en)
            a = a1
            for c in en:
                w = (a1 - a2) * self._feuilles(c, g + 1) / tot
                rec(c, g + 1, a, a - w, pid)
                a -= w
        rec(self.root, 0, 180, 0)
        if not self.enfants(self.root):
            self.cv.create_text(cx, cy + R[2], text="Aucun enfant connu", font=self.police(11), fill="#000000")

    # ---- cases (couché / complet)
    def case(self, x, y, pid, w, h, conj=None):
        """Case centrée en (x, y)."""
        r = self.cv.create_rectangle(x - w / 2, y - h / 2, x + w / 2, y + h / 2, fill=self.couleur(pid),
                                     outline="#e09b00" if pid == self.root else "#888", width=3 if pid == self.root else 1)
        if pid is None:
            self.cv.create_text(x, y, text="?", font=self.police(14, True), fill="#000000")
            return
        L = self.infos(pid, conj)
        ids = self.texte(x, y, L, w - 6 * self.z, h - 4 * self.z, 0, 8)
        self._lier([r] + ids, pid)

    def trait(self, x1, y1, x2, y2, vertical=False):
        if vertical:
            ym = (y1 + y2) / 2
            self.cv.create_line(x1, y1, x1, ym, x2, ym, x2, y2, fill="#333333", tags=("trait",))
        else:
            xm = (x1 + x2) / 2
            self.cv.create_line(x1, y1, xm, y1, xm, y2, x2, y2, fill="#333333", tags=("trait",))

    def couche_asc(self):
        z = self.z
        W, H, GX, GY = 190 * z, 74 * z, 60 * z, 10 * z
        tot = 2 ** (GEN - 1) * (H + GY)
        pos = {1: self.root}
        for g in range(GEN):
            for k in range(2 ** g):
                n = 2 ** g + k
                if n > 1 and pos.get(n // 2) is None:
                    continue
                pid = pos.get(n)
                x = 40 * z + W / 2 + g * (W + GX)
                y = 40 * z + (k + 0.5) * tot / 2 ** g
                if n > 1:
                    pg = n // 2
                    kp = pg - 2 ** (g - 1)
                    xp = 40 * z + W / 2 + (g - 1) * (W + GX)
                    yp = 40 * z + (kp + 0.5) * tot / 2 ** (g - 1)
                    self.trait(xp + W / 2, yp, x - W / 2, y)
                conj = None
                if pid and n > 1 and pos.get(n // 2):
                    pe, me = self.parents(pos[n // 2])
                    conj = me if n % 2 == 0 else pe
                self.case(x, y, pid, W, H, conj)
                if pid and g < GEN - 1:
                    pos[2 * n], pos[2 * n + 1] = self.parents(pid)

    def couche_desc(self):
        z = self.z
        W, H, GX, GY = 190 * z, 74 * z, 60 * z, 10 * z
        lig = [0]

        def rec(pid, g):
            en = self.enfants(pid) if g < GEN - 1 else []
            x = 40 * z + W / 2 + g * (W + GX)
            if not en:
                y = 40 * z + lig[0] * (H + GY) + H / 2
                lig[0] += 1
            else:
                ys = [rec(c, g + 1) for c in en]
                y = (ys[0] + ys[-1]) / 2
                for c_y in ys:
                    self.trait(x + W / 2, y, x + W / 2 + GX, c_y)
            self.case(x, y, pid, W, H)
            return y
        rec(self.root, 0)

    def complet(self):
        z = self.z
        W, H, GX, GY = 170 * z, 74 * z, 14 * z, 46 * z
        slot = W + GX
        # descendance : placement par feuilles
        col = [0]
        place = {}

        def rec(pid, g):
            en = self.enfants(pid) if g < GEN else []
            if not en:
                x = col[0] * slot
                col[0] += 1
            else:
                xs = [rec(c, g + 1) for c in en]
                x = (xs[0] + xs[-1]) / 2
            place[(pid, g)] = x
            return x
        x_root = rec(self.root, 0)
        y0 = 40 * z + GEN * (H + GY)  # ligne de la racine
        # ascendants au-dessus : la génération g a 2^g places sur la largeur TOT
        # largeur adaptée à la génération la plus haute réellement connue
        prof, fr = 0, [self.root]
        for g in range(1, GEN + 1):
            fr = [x for q in fr for x in self.parents(q) if x]
            if not fr:
                break
            prof = g
        TOT = 2 ** max(1, prof) * slot
        cx = max(TOT / 2, x_root) + 60 * z
        dx = cx - x_root
        X = lambda g, k: cx - TOT / 2 + (k + 0.5) * TOT / 2 ** g
        pos = {1: self.root}
        for g in range(1, GEN + 1):
            for k in range(2 ** g):
                n = 2 ** g + k
                if pos.get(n // 2) is None:
                    continue
                pe, me = self.parents(pos[n // 2])
                pid = pe if n % 2 == 0 else me
                pos[n] = pid
                x, y = X(g, k), y0 - g * (H + GY)
                xe, ye = X(g - 1, k // 2), y0 - (g - 1) * (H + GY)
                self.trait(x, y + H / 2, xe, ye - H / 2, vertical=True)
                self.case(x, y, pid, W, H, (me if n % 2 == 0 else pe) if pid else None)
        # racine et descendance
        for (pid, g), x in place.items():
            X, Y = x + dx, y0 + g * (H + GY)
            if g > 0:
                p = self.m.P[pid]
                par = p["pere_id"] if (p["pere_id"], g - 1) in place else p["mere_id"]
                if (par, g - 1) in place:
                    self.trait(place[(par, g - 1)] + dx, Y - GY - H / 2, X, Y - H / 2, vertical=True)
            self.case(X, Y, pid, W, H)

    # ---- famille avec fratries : N générations au-dessus et en dessous, chaque génération avec ses frères et sœurs
    def _naiss(self, c):
        return self.app.year((self.m.premier(c, "Naissance", "Baptême") or {}).get("date")) or 9999

    def famille(self):
        m, z = self.m, self.z
        try:
            N = max(1, min(10, int(self.ngen.get())))
        except (tk.TclError, ValueError):
            N = 4
        W, H, GX, GY = 160 * z, 70 * z, 12 * z, 50 * z
        slot = W + GX
        place = {}          # personne -> (colonne, rangée) ; rangée 0 = la personne affichée, négatif = au-dessus
        blocs = []          # (père, mère, [enfants], rangée) : pour tracer les traits
        vus = set()

        def fratrie_de(p):
            return sorted(set(m.fratrie(p)) | {p}, key=self._naiss)

        # 1) largeurs des ascendants (une colonne par personne de la fratrie la plus large)
        larg = {}

        def L(p, g):
            if (p, g) in larg:
                return larg[(p, g)]
            nb = len(fratrie_de(p))
            pe, me = self.parents(p)
            wp = 0
            if g < N:
                wp = (L(pe, g + 1) if pe else 0) + (L(me, g + 1) if me else 0)
            larg[(p, g)] = max(nb, wp, 1)
            return larg[(p, g)]

        def placer_asc(p, g, x0, cote):
            """p à la génération g (0 = racine), dans les colonnes [x0, x0 + largeur[."""
            w = L(p, g)
            pe, me = self.parents(p) if g < N else (None, None)
            xf = x0
            if pe and pe not in vus:
                placer_asc(pe, g + 1, xf, "pere")
                xf += L(pe, g + 1)
            if me and me not in vus:
                placer_asc(me, g + 1, xf, "mere")
            fr = [q for q in fratrie_de(p) if q not in vus]
            if cote == "pere":      # le père au bord droit de sa fratrie, la mère au bord gauche : le couple se touche
                fr = [q for q in fr if q != p] + [p]
            elif cote == "mere":
                fr = [p] + [q for q in fr if q != p]
            debut = x0 + (w - len(fr)) / 2
            for k, q in enumerate(fr):
                place[q] = (debut + k, -g)
                vus.add(q)
            if pe or me:
                blocs.append((pe, me, fr, -g))

        placer_asc(self.root, 0, 0, None)
        # 2) conjoints de la personne affichée, juste à sa droite (on décale le reste de la rangée)
        cx, _ = place[self.root]
        conj = [o for _, o in m.P[self.root]["unions"] if o in m.P and o not in vus]
        if conj:
            for q, (x, r) in list(place.items()):
                if r == 0 and x > cx:
                    place[q] = (x + len(conj), r)
            for k, o in enumerate(conj):
                place[o] = (cx + 1 + k, 0)
                vus.add(o)
        # 3) descendants (arbre bien rangé par feuilles), centrés sous la personne
        col = [0]
        dplace = {}

        def rec(p, g):
            en = [c for c in self.enfants(p) if c not in vus and c not in dplace] if g < N else []
            if not en:
                x = col[0]
                col[0] += 1
            else:
                for c in en:
                    dplace[c] = None
                xs = [rec(c, g + 1) for c in en]
                x = (xs[0] + xs[-1]) / 2
                blocs.append((p, None, en, g + 1))
            dplace[p] = (x, g)
            return x
        xr = rec(self.root, 0)
        dec = cx - xr
        for q, v in dplace.items():
            if q != self.root and v:
                place[q] = (v[0] + dec, v[1])
        # 4) dessin
        xmin = min(x for x, _ in place.values())
        X = lambda c: 40 * z + (c - xmin) * slot + W / 2
        Y = lambda r: 40 * z + (r + N) * (H + GY) + H / 2
        for pe, me, en, r in blocs:
            en = [c for c in en if c in place]
            if not en:
                continue
            haut = [q for q in (pe, me) if q in place]
            if not haut:
                continue
            if len(haut) == 2:
                xa, xb = X(place[haut[0]][0]), X(place[haut[1]][0])
                ya = Y(place[haut[0]][1])
                self.cv.create_line(xa, ya, xb, ya, fill="#c0392b", width=2, tags=("trait",))
                xj = (xa + xb) / 2
            else:
                xj = X(place[haut[0]][0])
            yp = Y(place[haut[0]][1]) + H / 2
            yb = Y(r) - H / 2 - GY / 2
            xs = [X(place[c][0]) for c in en]
            self.cv.create_line(xj, yp if len(haut) == 1 else Y(place[haut[0]][1]), xj, yb, fill="#333333", tags=("trait",))
            self.cv.create_line(min(xs + [xj]), yb, max(xs + [xj]), yb, fill="#333333", tags=("trait",))
            for x in xs:
                self.cv.create_line(x, yb, x, Y(r) - H / 2, fill="#333333", tags=("trait",))
        for o in conj:
            self.cv.create_line(X(cx) + W / 2, Y(0), X(place[o][0]) - W / 2, Y(0), fill="#c0392b", width=2, tags=("trait",))
        for q, (c, r) in place.items():
            self.case(X(c), Y(r), q, W, H)
        n_asc = sum(1 for _, r in place.values() if r < 0)
        n_desc = sum(1 for _, r in place.values() if r > 0)
        self.titre.set(self.titre.get() + f"  –  {len(place)} personnes ({n_asc} au-dessus, {n_desc} en dessous)")


    # ---- toute la famille : toutes les personnes reliées (parents, enfants, conjoints), rangées par génération
    def toute_famille(self):
        m, z = self.m, self.z
        P = m.P
        par = {i: [x for x in self.parents(i) if x] for i in P}
        enf = {i: [c for c in P[i]["enfants"] if c in P] for i in P}
        conj = {i: [o for _, o in P[i]["unions"] if o in P] for i in P}
        # 1) personnes reliées et génération (0 = personne affichée, -1 = parents, +1 = enfants, conjoint = même)
        gen = {self.root: 0}
        file = [self.root]
        while file:
            x = file.pop(0)
            for y, d in [(q, -1) for q in par[x]] + [(q, 1) for q in enf[x]] + [(q, 0) for q in conj[x]]:
                if y not in gen:
                    gen[y] = gen[x] + d
                    file.append(y)
        # 2) unités = une personne + ses conjoints de la même génération (côte à côte)
        unite_de, unites = {}, []
        for i in sorted(gen, key=lambda i: (P[i]["sexe"] != "H", self._naiss(i))):
            if i in unite_de:
                continue
            u = [i] + [o for o in conj[i] if o in gen and gen[o] == gen[i] and o not in unite_de]
            for q in u:
                unite_de[q] = len(unites)
            unites.append(u)
        rangs = {}
        for k, u in enumerate(unites):
            rangs.setdefault(gen[u[0]], []).append(k)
        G = sorted(rangs)
        pos = {}   # unité -> position (en colonnes)

        def bary(k, voisins):
            xs = [pos[unite_de[v]] + u_off(v) for q in unites[k] for v in voisins(q) if v in unite_de and unite_de[v] in pos]
            return sum(xs) / len(xs) if xs else None

        def u_off(q):
            return unites[unite_de[q]].index(q)

        def ranger(g, voisins):
            liste = rangs[g]
            cle = {}
            for k in liste:
                b = bary(k, voisins)
                cle[k] = (b if b is not None else pos.get(k, 1e9), min(self._naiss(q) for q in unites[k]))
            liste.sort(key=lambda k: cle[k])
            voulu = {}
            prec = 0
            for k in liste:
                voulu[k] = cle[k][0] - (len(unites[k]) - 1) / 2 if cle[k][0] < 1e8 else prec
                prec = voulu[k] + len(unites[k])
            # chaque unité au plus près de sa place idéale, sans chevauchement :
            # une passe vers la droite, une vers la gauche, puis la moyenne (évite que tout glisse d'un côté)
            ecart = lambda k: len(unites[k]) + 0.25
            d, x = {}, None
            for k in liste:
                x = voulu[k] if x is None else max(voulu[k], x)
                d[k] = x
                x += ecart(k)
            g, x = {}, None
            for k in reversed(liste):
                x = voulu[k] if x is None else min(voulu[k], x - ecart(k))
                g[k] = x
            x = None
            for k in liste:
                v = (d[k] + g[k]) / 2
                x = v if x is None else max(v, x)
                pos[k] = x
                x += ecart(k)
        # placement initial de haut en bas, puis allers-retours pour rapprocher parents et enfants
        for g in G:
            ranger(g, lambda q: par[q])
        for _ in range(4):
            for g in reversed(G):
                ranger(g, lambda q: enf[q])
            for g in G:
                ranger(g, lambda q: par[q])
        # 3) dessin
        W, H, GX, GY = 150 * z, 66 * z, 14 * z, 56 * z
        slot = W + GX
        col = {q: pos[unite_de[q]] + u_off(q) for q in gen}
        xmin = min(col.values())
        X = lambda q: 40 * z + (col[q] - xmin) * slot + W / 2
        Y = lambda q: 40 * z + (gen[q] - G[0]) * (H + GY) + H / 2
        cv = self.cv
        for u in unites:       # couples : trait rouge
            for a, b in zip(u, u[1:]):
                cv.create_line(X(a) + W / 2, Y(a), X(b) - W / 2, Y(b), fill="#c0392b", width=2, tags=("trait",))
        familles = {}
        for c in gen:          # enfants regroupés par couple de parents
            pp = tuple(sorted(q for q in par[c] if q in gen))
            if pp:
                familles.setdefault(pp, []).append(c)
        for pp, en in familles.items():
            if len(pp) == 2 and unite_de[pp[0]] == unite_de[pp[1]]:
                xj, yj = (X(pp[0]) + X(pp[1])) / 2, Y(pp[0])
            else:
                xj, yj = X(pp[0]), Y(pp[0]) + H / 2
                if len(pp) == 2:   # parents pas côte à côte : trait depuis chacun
                    cv.create_line(X(pp[1]), Y(pp[1]) + H / 2, xj, yj, fill="#444444", dash=(4, 3), tags=("trait",))
            haut = [c for c in en if gen[c] == gen[pp[0]] + 1]
            for c in en:
                if c not in haut:   # génération incohérente (mariage entre cousins…) : trait direct
                    cv.create_line(xj, yj, X(c), Y(c) - H / 2, fill="#444444", dash=(4, 3), tags=("trait",))
            if not haut:
                continue
            yb = Y(haut[0]) - H / 2 - GY / 2
            xs = [X(c) for c in haut]
            cv.create_line(xj, yj, xj, yb, fill="#333333", tags=("trait",))
            cv.create_line(min(xs + [xj]), yb, max(xs + [xj]), yb, fill="#333333", tags=("trait",))
            for x in xs:
                cv.create_line(x, yb, x, yb + GY / 2, fill="#333333", tags=("trait",))
        for q in gen:
            self.case(X(q), Y(q), q, W, H)
        seuls = len(P) - len(gen)
        self.titre.set(self.titre.get() + f"  –  {len(gen)} personnes sur {len(G)} générations"
                       + (f"  ({seuls} personnes de la base sans lien familial ne sont pas affichées)" if seuls else ""))


def setup(app):
    a = Arbres(app)
    app.add_main_tab("🌳 Arbres", a.build, groupe="arbre")
    app.after(300, lambda: a.dessiner(ajuster=True))
