# -*- coding: utf-8 -*-
"""
Extension : Inventaire des actes.
Cherche dans ton dossier d'actes (lecture seule) les fichiers naissance / mariage / décès
de chaque personne et repère les captures d'écran (images trop petites) à re-télécharger.
"""
import os, re, difflib, threading, subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

EXTENSION = {
    "nom": "Inventaire des actes",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Retrouve les actes de naissance, mariage et décès dans le dossier d'actes et repère les captures à re-télécharger.",
}

IMG_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif", ".webp")
SKIP_DIRS = ("_ARBRES ET LOGICIELS", "_DOUBLONS")
ACT = {"N": "Naissance", "M": "Mariage", "D": "Décès"}
ICON = {"HD": "✔ HD", "capture": "⚠ capture", "document": "📄 doc", "manquant": "✘ manque", "—": "—"}

try:
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
except Exception:
    Image = None


def norm(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]", " ", s).split()


_eqc = {}


def eq(a, b):
    if a == b:
        return True
    k = (a, b)
    if k not in _eqc:
        r = False
        if not ((a.startswith(b) or b.startswith(a)) and abs(len(a) - len(b)) >= 2):
            r = len(a) >= 4 and len(b) >= 4 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8
        _eqc[k] = r
    return _eqc[k]


def year(d):
    m = re.search(r"\b(\d{4})\b", d or "")
    return int(m.group(1)) if m else None


_dim = {}


def img_size(f):
    if Image is None or not f.lower().endswith(IMG_EXT):
        return None
    if f not in _dim:
        try:
            with Image.open(f) as im:
                _dim[f] = im.size
        except Exception:
            _dim[f] = None
    return _dim[f]


def est_hd(f):
    """Le fichier est marqué « HD » dans son nom (ex. « naissance DUPONT Jean HD … ») : version haute résolution,
    quelle que soit sa taille (les originaux de certaines archives font moins de 2500 pixels)."""
    return "HD" in norm(os.path.splitext(os.path.basename(f))[0])


# ------------------------------------------------------------------ moteur (sans interface)
class Inventaire:
    def __init__(self, root, people):
        """people : liste de dict(id, sn, pn, sosa, spouses_sn, yN, yD, yM)"""
        self.root = root
        self.people = [p for p in people if p["sn"] and p["pn"]]
        self.surnames = set(t for p in self.people for t in p["sn"])
        self.files = {p["id"]: {"N": [], "M": [], "D": []} for p in self.people}
        self.unassigned = []
        self.scan()
        self.match()
        for d in self.files.values():
            for l in d.values():
                for g in l:
                    for f in g["files"]:
                        img_size(f)

    def scan(self):
        KW = [("N", r"^(NAIS+ANCE|NAISANCE|NAISSANCES|BAPTEME|BAPTEMES|NAIS)$"),
              ("D", r"^(DECES|DECE|DECCES)$"),  # sépultures / inhumations : extension « Sépultures »
              ("M", r"^(MARIAGE|MARIAGES|MARRIAGE)$")]
        self.segs = {}
        for dp, dn, fn in os.walk(self.root):
            if any(s in dp for s in SKIP_DIRS):
                continue
            for f in fn:
                full = os.path.join(dp, f)
                parts = os.path.relpath(full, self.root).split(os.sep)
                for k, part in enumerate(parts):
                    t = norm(os.path.splitext(part)[0] if k == len(parts) - 1 else part)
                    if not t:
                        continue
                    if t[0] == "ACTE" and len(t) > 2 and t[1] == "DE":
                        t = t[2:]
                    typ = next((ty for ty, rx in KW if re.match(rx, t[0])), None)
                    if typ:
                        self.segs.setdefault((typ, tuple(t), os.path.join(self.root, *parts[:k + 1])), []).append(full)
                        break

    def score(self, p, toks, typ, yrs):
        sn = p["sn"][-1]
        idx = [k for k, t in enumerate(toks) if eq(t, sn) or (t.startswith(sn) and len(t) > len(sn) + 2)]
        if not idx:
            return None
        i = idx[0]
        after = [toks[i][len(sn):]] if (toks[i] != sn and toks[i].startswith(sn) and not eq(toks[i], sn)) else []
        for t in toks[i + 1:]:
            if t in self.surnames and not any(eq(t, x) for x in p["pn"]):
                break
            after.append(t)
        before = []
        for t in reversed(toks[:i]):
            if t in self.surnames and not any(eq(t, x) for x in p["pn"]):
                break
            before.append(t)
        ma = sum(1 for x in p["pn"] if any(eq(x, t) for t in after))
        mb = sum(1 for x in p["pn"] if any(eq(x, t) for t in before))
        rest = after if ma >= mb else before
        m = max(ma, mb)
        if not m:
            return None
        JUNK = ("ET", "A", "REVOIR", "TABLE", "LISTE", "DE", "DES", "LE", "LA", "BIS", "EXTRAIT", "COPIE")
        win = [t for t in rest if t.isalpha() and t not in JUNK and len(t) > 1]
        if rest is before:
            win.reverse()
        if not win:
            return None
        k = min(len(win), len(p["pn"]), 3)
        if not all(any(eq(t, x) for x in p["pn"]) for t in win[:k]):
            return None
        if len(win) > 1 and not eq(win[0], p["pn"][0]):
            return None
        extra = sum(1 for t in win[:len(p["pn"]) + 2] if len(t) > 2 and not any(eq(t, x) for x in p["pn"]))
        sp = 0
        if typ == "M":
            sp = 1 if any(eq(t, s) for t in toks for s in p["spouses_sn"]) else (-1 if p["spouses_sn"] else 0)
        ny = 0
        if yrs:
            ref = [p["yN"], p["yD"]] + (p["yM"] if typ == "M" else [])
            if any(ref):
                ny = 1 if any(r and abs(r - y) <= 1 for r in ref for y in yrs) else -1
        return (sp, m == len(p["pn"]), m, -extra, ny, bool(p["sosa"]))

    def match(self):
        assigned = set()
        for (typ, toks, sp), files in self.segs.items():
            t2 = list(toks[1:])
            yrs = [int(t) for t in t2 if t.isdigit() and len(t) == 4 and 1500 <= int(t) <= 2100]  # pas les cotes d archives (0005, 2245…)
            groups = {}
            for p in self.people:
                s = self.score(p, t2, typ, yrs)
                if s is not None:
                    groups.setdefault(p["sn"][-1], []).append((s, p))
            for l in groups.values():
                best = max(s for s, _ in l)
                win = [p for s, p in l if s == best]
                for p in win:
                    self.files[p["id"]][typ].append(dict(path=sp, files=files, doubt=len(win) > 1 or best[3] < 0))
                assigned.add(sp)
        self.unassigned = [(typ, sp, files) for (typ, toks, sp), files in self.segs.items() if sp not in assigned]


# ------------------------------------------------------------------ branchement dans l'appli
class Ext:
    def root(self):
        default = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "SOURCE", "PRINCIPAL")
        return os.path.normpath(self.app.setting("actes_dossier", default))

    def choisir_dossier(self):
        d = filedialog.askdirectory(title="Dossier des actes (lecture seule)", initialdir=self.root())
        if d:
            self.app.set_setting("actes_dossier", d)
            self.lancer()

    # ---- analyse
    def people(self):
        m = self.app.m
        out = []
        for p in m.P.values():
            sps = set()
            for u, o in p["unions"]:
                if o in m.P:
                    sps |= set(norm(m.P[o]["nom"]))
            yM = [year(f["date"]) for f in p["faits"] if f["type"] == "Mariage" and year(f["date"])]
            out.append(dict(id=p["id"], sn=norm(p["nom"]), pn=[x for x in norm(p["prenoms"]) if x.isalpha()],
                            sosa=p["sosa"], spouses_sn=sps, yM=yM,
                            yN=year((m.premier(p["id"], "Naissance", "Baptême") or {}).get("date")),
                            yD=year((m.premier(p["id"], "Décès", "Inhumation") or {}).get("date"))))
        return out

    def lancer(self):
        root = self.root()
        if not os.path.isdir(root):
            self.introuvable = root
            self.msg.set(f"Dossier des actes introuvable : {root}  (menu Outils > Inventaire des actes > choisir le dossier). "
                         "Normal si tu es en voyage sans le gros dossier.")
            self.app.status.set("Inventaire des actes : dossier des actes introuvable.")
            if self.app.cur:
                self.refresh_person(self.app.cur)
            return
        self.introuvable = None
        self.msg.set("Analyse des dossiers d'actes en cours… (lecture seule)")
        self.app.status.set("Analyse des dossiers d'actes en cours…")
        people = self.people()

        box = {}

        def work():
            try:
                box["inv"] = Inventaire(root, people)
            except Exception as e:
                box["err"] = str(e)

        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll():
            if th.is_alive():
                self.app.after(300, poll)
            elif "inv" in box:
                self.fini(box["inv"])
            else:
                self.msg.set(f"Erreur d'analyse : {box.get('err')}")
        self.app.after(300, poll)

    def fini(self, inv):
        self.inv = inv
        self.app.emit("inventaire_pret", self)
        n = sum(1 for d in inv.files.values() if any(d.values()))
        self.msg.set(f"Dossier : {inv.root}   |   {len(inv.segs)} actes nommés, {len(inv.unassigned)} non rattachés   |   "
                     f"{n} personnes avec au moins un acte")
        self.app.status.set(f"Analyse des actes terminée : {len(inv.segs)} actes nommés, {n} personnes avec au moins un acte.")
        self.refresh_main()
        if self.app.cur:
            self.app.show(self.app.cur)

    # ---- statut
    def needed(self, pid, t):
        m = self.app.m
        if t == "N":
            return True
        if t == "M":
            return bool(m.P[pid]["unions"])
        if m.faits(pid, "Décès", "Inhumation"):
            return True
        by = year((m.premier(pid, "Naissance", "Baptême") or {}).get("date"))
        return not (by and by >= 1935)

    def status(self, pid, t):
        if not self.inv or pid not in self.inv.files:
            return "?"
        groups = self.inv.files[pid][t]
        if not groups:
            return "manquant" if self.needed(pid, t) else "—"
        dims = [max(d) for g in groups for f in g["files"] for d in [img_size(f)] if d]
        try:
            hd = int(self.hd.get())
        except Exception:
            hd = 2500
        if (dims and max(dims) >= hd) or any(est_hd(f) for g in groups for f in g["files"]):
            return "HD"
        return "capture" if dims else "document"

    def fiche_lines(self, pid):
        if not self.inv:
            return []
        return ["   ".join(f"{ACT[t]} : {ICON.get(self.status(pid, t), '?')}" for t in "NMD")]

    # ---- onglet personne
    def build_person_tab(self, fr):
        self.lists = {}
        for t in "NMD":
            lf = ttk.LabelFrame(fr, text=ACT[t], padding=4)
            lf.pack(fill="both", expand=True, pady=2)
            st = tk.Label(lf, anchor="w", font=("Segoe UI", 10, "bold"))
            st.pack(fill="x")
            lb = ttk.Treeview(lf, columns=("f", "t", "q", "tr"), show="headings", height=3)
            lb.heading("f", text="Fichier"); lb.heading("t", text="Taille"); lb.heading("q", text="Qualité")
            lb.heading("tr", text="Transcription")
            lb.column("f", width=520); lb.column("t", width=100, anchor="center"); lb.column("q", width=90, anchor="center")
            lb.column("tr", width=110, anchor="center")
            lb.pack(fill="both", expand=True)
            lb.bind("<Double-1>", lambda e, lb=lb: self.voir(lb))
            b = ttk.Frame(lf); b.pack(fill="x")
            ttk.Button(b, text="👁 Voir l'acte et sa transcription", command=lambda lb=lb: self.voir(lb)).pack(side="left")
            ttk.Button(b, text="Ouvrir avec Windows", command=lambda lb=lb: self.ouvrir(lb)).pack(side="left", padx=4)
            ttk.Button(b, text="Montrer dans l'explorateur", command=lambda lb=lb: self.ouvrir(lb, True)).pack(side="left", padx=4)
            self.lists[t] = (st, lb)
        return self.refresh_person

    def refresh_person(self, pid):
        COL = {"HD": "#1b7f3b", "capture": "#7a4000", "document": "#2b5fa8", "manquant": "#8b0000", "—": "#000000", "?": "#000000"}
        for t, (st, lb) in self.lists.items():
            lb.delete(*lb.get_children())
            s = self.status(pid, t)
            st.config(text=(("Dossier des actes introuvable (Outils > Inventaire des actes > choisir le dossier)"
                             if getattr(self, "introuvable", None) else "Analyse en cours…") if s == "?" else ICON[s]), fg=COL[s])
            if not self.inv or pid not in self.inv.files:
                continue
            for g in self.inv.files[pid][t]:
                for f in g["files"]:
                    d = img_size(f)
                    q = "document" if not d else ("HD" if max(d) >= int(self.hd.get() or 2500) or est_hd(f) else "capture ?")
                    lb.insert("", "end", values=(os.path.relpath(f, self.inv.root) + ("   (à vérifier)" if g["doubt"] else ""),
                                                 f"{d[0]}×{d[1]}" if d else "", q,
                                                 "📝 oui" if getattr(self.app, "a_transcription", lambda f: False)(f) else ""),
                                     tags=(f,))

    def voir(self, lb):
        s = lb.selection()
        items = lb.get_children()
        if not items:
            messagebox.showinfo("Actes", "Aucun acte trouvé dans tes dossiers pour cette partie.")
            return
        fichiers = [lb.item(i, "tags")[0] for i in items]
        idx = items.index(s[0]) if s else 0
        voir = getattr(self.app, "voir_acte", None)
        if voir:
            titre = {lb2: ACT[t] for t, (st, lb2) in self.lists.items()}.get(lb, "")
            voir(fichiers, idx, f"{titre} de {self.app.m.nom(self.app.cur)}" if self.app.cur else titre)
        else:
            os.startfile(fichiers[idx])

    def ouvrir(self, lb, explorer=False):
        s = lb.selection()
        if not s:
            self.app.rien_choisi("un fichier dans la liste")
            return
        f = lb.item(s[0], "tags")[0]
        if explorer:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(f)])
        else:
            os.startfile(f)

    # ---- onglet principal
    def build_main_tab(self, fr):
        self.msg = tk.StringVar(value="")
        ttk.Label(fr, textvariable=self.msg, foreground="#000000").pack(anchor="w")
        f = ttk.Frame(fr); f.pack(fill="x", pady=4)
        ttk.Label(f, text="Afficher :").pack(side="left")
        self.flt = tk.StringVar(value="Manque ou capture (à rechercher)")
        cb = ttk.Combobox(f, textvariable=self.flt, state="readonly", width=34, values=[
            "Tout le monde", "Il manque au moins un acte", "Captures à re-télécharger",
            "Manque ou capture (à rechercher)", "Les 3 actes en HD"])
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.refresh_main())
        self.direct = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Ancêtres directs seulement", variable=self.direct, command=self.refresh_main).pack(side="left", padx=8)
        ttk.Label(f, text="Seuil HD (px) :").pack(side="left")
        sp = ttk.Spinbox(f, from_=800, to=8000, increment=100, textvariable=self.hd, width=6, command=self.seuil)
        sp.pack(side="left")
        sp.bind("<Return>", lambda e: self.seuil())
        ttk.Button(f, text="Relancer l'analyse", command=self.lancer).pack(side="right")
        nb = ttk.Notebook(fr)
        nb.pack(fill="both", expand=True)
        a = ttk.Frame(nb); nb.add(a, text="Par personne")
        self.tv = ttk.Treeview(a, columns=("sosa", "br", "nom", "N", "M", "D"), show="headings")
        for c, t, w in (("sosa", "Sosa", 50), ("br", "Branche", 170), ("nom", "Personne", 280), ("N", "Naissance", 100),
                        ("M", "Mariage", 100), ("D", "Décès", 100)):
            self.tv.heading(c, text=t); self.tv.column(c, width=w, anchor="w" if c in ("br", "nom") else "center")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<Double-1>", lambda e: self.tv.selection() and self.app.goto_person(self.tv.selection()[0]))
        ttk.Label(a, text="Double-clic : ouvrir la fiche de la personne.", foreground="#000000").pack(anchor="w")
        b = ttk.Frame(nb); nb.add(b, text="Actes non rattachés")
        self.un = ttk.Treeview(b, columns=("t", "p", "n"), show="headings")
        for c, t, w in (("t", "Type", 90), ("p", "Dossier / fichier", 850), ("n", "Fichiers", 70)):
            self.un.heading(c, text=t); self.un.column(c, width=w)
        self.un.pack(fill="both", expand=True)
        self.un.bind("<Double-1>", lambda e: self.un.selection() and subprocess.Popen(
            ["explorer", "/select,", os.path.normpath(self.un.item(self.un.selection()[0], "tags")[0])]))
        c = ttk.Frame(nb); nb.add(c, text="Résumé par branche")
        self.res = ttk.Treeview(c, columns=("br", "n", "nh", "nc", "nm", "mh", "mc", "mm", "dh", "dc", "dm"), show="headings")
        for k, t, w in (("br", "Branche", 200), ("n", "Pers.", 60), ("nh", "Naiss. OK", 75), ("nc", "Naiss. capt.", 80),
                        ("nm", "Naiss. manque", 90), ("mh", "Mar. OK", 70), ("mc", "Mar. capt.", 75), ("mm", "Mar. manque", 85),
                        ("dh", "Déc. OK", 70), ("dc", "Déc. capt.", 75), ("dm", "Déc. manque", 85)):
            self.res.heading(k, text=t); self.res.column(k, width=w, anchor="w" if k == "br" else "center")
        self.res.pack(fill="both", expand=True)

        def voir_branche(e=None):
            s = self.res.selection()
            if not s:
                return
            br = self.res.set(s[0], "br")
            lignes = [i for i in self.tv.get_children() if self.tv.set(i, "br") == br]
            nb.select(a)
            if lignes:
                self.tv.selection_set(lignes)
                self.tv.see(lignes[0])
        self.res.bind("<Double-1>", voir_branche)
        ttk.Label(c, text="Ancêtres directs (Sosa). OK = HD ou document.  Double-clic : voir les personnes de la branche.",
                  foreground="#000000").pack(anchor="w")

    def seuil(self):
        self.app.set_setting("actes_seuil_hd", self.hd.get())
        self.refresh_main()

    def refresh_main(self):
        if not self.inv:
            return
        m = self.app.m
        self.tv.delete(*self.tv.get_children())
        rows = []
        for pid, p in m.P.items():
            if pid not in self.inv.files or (self.direct.get() and not p["sosa"]):
                continue
            st = {t: self.status(pid, t) for t in "NMD"}
            f = self.flt.get()
            v = set(st.values())
            if f == "Il manque au moins un acte" and "manquant" not in v: continue
            if f == "Captures à re-télécharger" and "capture" not in v: continue
            if f == "Manque ou capture (à rechercher)" and not (v & {"manquant", "capture"}): continue
            if f == "Les 3 actes en HD" and not v <= {"HD", "—", "document"}: continue
            rows.append((p, st))
        rows.sort(key=lambda r: (r[0]["sosa"] or 10 ** 9, r[0]["nom"] or ""))
        for p, st in rows:
            self.tv.insert("", "end", iid=p["id"], values=(p["sosa"] or "", p["branche"], m.nom(p["id"]),
                                                           ICON[st["N"]], ICON[st["M"]], ICON[st["D"]]))
        self.un.delete(*self.un.get_children())
        for typ, sp, files in sorted(self.inv.unassigned, key=lambda x: x[1]):
            self.un.insert("", "end", values=(ACT[typ], os.path.relpath(sp, self.inv.root), len(files)), tags=(sp,))
        self.res.delete(*self.res.get_children())
        agg = {}
        for pid, p in m.P.items():
            if not p["sosa"] or pid not in self.inv.files:
                continue
            a = agg.setdefault(p["branche"], [0] * 10)
            a[0] += 1
            for i, t in enumerate("NMD"):
                s = self.status(pid, t)
                if s in ("HD", "document"): a[1 + 3 * i] += 1
                elif s == "capture": a[2 + 3 * i] += 1
                elif s == "manquant": a[3 + 3 * i] += 1
        for b in sorted(agg):
            self.res.insert("", "end", values=(b, *agg[b]))


def setup(app):
    # l'onglet principal crée self.msg : on construit dans le bon ordre
    ext = Ext.__new__(Ext)
    ext.app = app
    ext.inv = None
    ext.hd = tk.IntVar(value=int(float(app.setting("actes_seuil_hd", 2500))))
    app.add_main_tab("📁 Inventaire des actes", ext.build_main_tab, groupe="recherches")
    app.add_person_tab("Actes (fichiers)", ext.build_person_tab)
    app.add_fiche_section("Actes dans tes dossiers", ext.fiche_lines)
    app.add_menu_command("Inventaire des actes : choisir le dossier des actes…", ext.choisir_dossier)
    app.add_menu_command("Inventaire des actes : relancer l'analyse", ext.lancer)
    app.on("data_changed", ext.refresh_main)
    app.on("transcription_changee", lambda f: app.cur and ext.refresh_person(app.cur))
    ext.img_size = img_size
    app.inventaire = ext  # partagé avec les autres extensions (ex. « À faire »)
    ext.lancer()
