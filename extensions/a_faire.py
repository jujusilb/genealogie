# -*- coding: utf-8 -*-
"""
Extension : À faire (manquant).
Trois listes de travail :
 1) Actes à re-télécharger : captures d'écran / actes découpés en plusieurs morceaux.
 2) Actes manquants : on connaît l'événement (date) mais on n'a pas l'acte.
 3) Informations manquantes : date ou lieu inconnus, date incomplète, parent inconnu.
"""
import os, re, csv, shutil, subprocess, datetime, time, unicodedata
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

EXTENSION = {
    "nom": "À faire (manquant)",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Liste uniquement le travail à faire : actes à re-télécharger, actes manquants, informations manquantes.",
}

ACT = {"N": "Naissance", "M": "Mariage", "D": "Décès"}
ORDRE_ACTE = {"Naissance": 0, "Mariage": 1, "Décès": 2}
from saisie_lieux import DEPTS
ANCIENS = {"SEINE ET OISE": "78", "SEINE INFERIEURE": "76", "COTES DU NORD": "22", "LOIRE INFERIEURE": "44",
           "BASSES PYRENEES": "64", "BASSES ALPES": "04", "SEINE": "75"}
TYPES = {"N": ("Naissance", "Baptême"), "M": ("Mariage",), "D": ("Décès", "Inhumation")}
IMG = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif", ".webp")


class AFaire:
    def __init__(self, app):
        self.app = app

    # ------------------------------------------------------------ lieux
    def preparer_lieux(self):
        n = self.app.norm
        self._dept_nom = {" ".join(n(nom)): (code, nom) for code, nom in DEPTS}
        for k, code in ANCIENS.items():
            self._dept_nom.setdefault(k, (code, dict(DEPTS)[code]))
        self._dept_code = {code: (code, nom) for code, nom in DEPTS}
        # commune -> département appris sur les lieux complets de l'arbre
        self._commune_dept = {}
        for f in self.app.m.F:
            c, d, _ = self._analyse(f.get("lieu") or "", apprendre=False, brut=True)
            if c and d:
                self._commune_dept.setdefault(" ".join(n(c)), d)

    def _analyse(self, lieu, apprendre=True, brut=False):
        """'Montours, 35460, Ille-et-Vilaine, Bretagne, FRANCE' -> ('Montours', '35 – Ille-et-Vilaine', None)"""
        n = self.app.norm
        niv = self.app.m.NIV
        i = niv.par_nom.get(lieu or "")
        if i:       # lieu de la base : on lit ses niveaux (une rue n'est jamais prise pour une commune)
            c = niv.C[i]
            commune = c.get("subdivision") or c.get("commune")
            mp = re.match(r"(?i)^paris\s*0?(\d{1,2})\b", commune or "")
            if mp:
                commune = f"Paris {int(mp.group(1)):02d}"
            if not commune and not c.get("departement") and not c.get("pays"):
                commune = c.get("precis")               # camp, lieu non situé
            dept = self._dept_nom.get(" ".join(n(c.get("departement") or "")))
            if brut:
                return commune, dept, None
            pays = c.get("pays") if c.get("pays") != "France" else None
            return commune, (f"{dept[0]} – {dept[1]}" if dept else f"Étranger – {pays}" if pays else None), pays
        parts = [p.strip() for p in (lieu or "").split(",") if p.strip()]
        if not parts:
            return None, None, None
        commune = parts[0]
        m = re.match(r"(?i)^paris\s*0?(\d{1,2})\b", commune)
        if m:
            commune = f"Paris {int(m.group(1)):02d}"
        elif re.match(r"^\d", commune):     # c'est une adresse, pas une commune
            commune = None
        else:
            commune = commune[:1].upper() + commune[1:]
        dept = None
        for p in parts[1:] + ([parts[0]] if commune and commune.startswith("Paris") else []):
            k = " ".join(n(p))
            if k in self._dept_nom:
                dept = self._dept_nom[k]
                break
            mc = re.fullmatch(r"(\d{2})\d{3}", p) or re.fullmatch(r"(\d{2})", p)
            if mc and mc.group(1) in self._dept_code:
                dept = self._dept_code[mc.group(1)]
                break
        if commune and commune.startswith("Paris"):
            dept = self._dept_code["75"]
        if not dept and commune and apprendre:
            dept = self._commune_dept.get(" ".join(n(commune)))
        if brut:
            return commune, dept, None
        pays = None
        if not dept and len(parts) > 1 and " ".join(n(parts[-1])) not in ("FRANCE",):
            pays = parts[-1].strip().capitalize()
            pays = {"Romania": "Roumanie", "Russia": "Russie", "Poland": "Pologne", "Germany": "Allemagne",
                    "Ukraine": "Ukraine", "Moldova": "Moldavie"}.get(pays, pays)
        dlab = f"{dept[0]} – {dept[1]}" if dept else (f"Étranger – {pays}" if pays else None)
        return commune, dlab, pays

    def lieu_probable(self, pid, t):
        """Lieu où chercher : celui de l'événement, sinon le plus probable."""
        m = self.app.m
        p = m.P[pid]

        def lieu(f):
            return f["lieu"] if f and f.get("lieu") else None
        if t == "N":
            for f in (m.premier(pid, "Naissance"), m.premier(pid, "Baptême")):
                if lieu(f):
                    return lieu(f), ""
            par = [u for u, o in (m.P[p["pere_id"]]["unions"] if p["pere_id"] in m.P else []) if o == p["mere_id"]]
            mf = next((f for f in m.F if f["union_id"] in par and f["type"] == "Mariage" and f["lieu"]), None)
            if mf:
                return mf["lieu"], "lieu du mariage des parents"
        elif t == "M":
            f = self.lieu_date(pid, "M")
            if lieu(f):
                return lieu(f), ""
            for u, o in p["unions"]:
                if o in m.P and m.P[o]["sexe"] == "F":
                    fn = m.premier(o, "Naissance", "Baptême")
                    if lieu(fn):
                        return lieu(fn), "commune de naissance de l'épouse"
            if p["sexe"] == "F" and lieu(m.premier(pid, "Naissance", "Baptême")):
                return lieu(m.premier(pid, "Naissance", "Baptême")), "commune de naissance de l'épouse"
        else:
            for f in (m.premier(pid, "Décès"), m.premier(pid, "Inhumation")):
                if lieu(f):
                    return lieu(f), ""
            dom = [f for f in p["faits"] if f["type"] in ("Domicile", "Domicile du couple", "Recensement") and f["lieu"]]
            if dom:
                return dom[-1]["lieu"], "dernier domicile connu"
        f = m.premier(pid, "Naissance", "Baptême")
        if lieu(f):
            return lieu(f), "lieu de naissance"
        return None, ""

    def archive(self, r):
        """Ajoute à la ligne : département, commune, année (pour regrouper par registre)."""
        t = r.get("t")
        lieu, pourquoi = (r.get("lieu"), "") if r.get("lieu") else (self.lieu_probable(r["pid"], t) if t else (None, ""))
        commune, dept, _ = self._analyse(lieu or "")
        f = self.lieu_date(r["pid"], t) if t else None
        an = self.app.year(f["date"]) if f and f.get("date") else None
        r["dept"] = dept or "Département inconnu"
        r["commune"] = commune or "Commune inconnue"
        r["annee"] = str(an) if an else "année inconnue"
        r["lieu_pourquoi"] = pourquoi
        return r

    # ------------------------------------------------------------ calcul
    def inv(self):
        e = getattr(self.app, "inventaire", None)
        return e if e and e.inv else None

    def lieu_date(self, pid, t):
        m = self.app.m
        if t == "M":
            fs = [f for f in m.F if f["type"] == "Mariage" and f["union_id"] in [u for u, _ in m.P[pid]["unions"]]]
            fs.sort(key=lambda f: (not self.app.date_complete(f["date"]), not f["date"]))
            f = fs[0] if fs else None
        else:
            f = m.premier(pid, *TYPES[t])
        return f

    @staticmethod
    def _mots(nom):
        return re.sub(r"[^A-Z0-9 ]", " ", unicodedata.normalize("NFKD", os.path.splitext(os.path.basename(nom))[0])
                      .encode("ascii", "ignore").decode().upper()).split()

    def hd_a_cote(self, imgs, dossiers):
        """Un fichier « … HD … » posé dans le même dossier qu'une capture, et dont le nom commence pareil
        (même type, même nom, même prénom : « deces DUPOND Jean HD » pour « deces DUPOND Jean 1 »), compte comme sa version HD."""
        bases = []
        for f in imgs:
            m = self._mots(f)
            while m and (m[-1].isdigit() or m[-1] in ("RECOLLE", "BIS")):
                m.pop()
            if len(m) >= 3:
                bases.append(m)
        for d in dossiers:
            try:
                noms = os.listdir(d)
            except OSError:
                continue
            for n in noms:
                if not n.lower().endswith(IMG):
                    continue
                m = self._mots(n)
                if "HD" not in m:
                    continue
                avant = m[:m.index("HD")]
                if len(avant) < 3:
                    continue
                for b in bases:
                    k = min(len(b), len(avant))
                    if k >= 3 and b[:k] == avant[:k]:
                        return True
        return False

    def liste_captures(self):
        e = self.inv()
        if not e:
            return None
        out = []
        try:
            hd = int(e.hd.get())
        except Exception:
            hd = 2500
        size = getattr(e, "img_size", None)
        for pid, d in e.inv.files.items():
            if pid not in self.app.m.P:
                continue
            for t in "NMD":
                imgs, dossiers = [], set()
                for g in d[t]:
                    for f in g["files"]:
                        if f.lower().endswith(IMG):
                            imgs.append(f)
                            dossiers.add(os.path.dirname(f))
                if not imgs:
                    continue
                dims = [size(f) for f in imgs] if size else []
                dims = [x for x in dims if x]
                mx = max((max(x) for x in dims), default=0)
                marque = any("HD" in re.sub(r"[^A-Z0-9 ]", " ", unicodedata.normalize("NFKD", os.path.splitext(os.path.basename(f))[0])
                                             .encode("ascii", "ignore").decode().upper()).split() for f in imgs)
                if mx >= hd or marque or self.hd_a_cote(imgs, dossiers):
                    continue  # on a déjà une version en haute résolution (assez grande, ou marquée « HD » dans son nom)
                f = self.lieu_date(pid, t)
                quand = " ".join(x for x in (self.app.fdate(f["date"]) if f else "", ("à " + self.app.m.lieu_court(f["lieu"])) if f and f["lieu"] else "") if x)
                out.append(dict(pid=pid, t=t, acte=ACT[t], parties=len(imgs), taille=mx, quand=quand, lieu=f["lieu"] if f else "",
                                dossier=sorted(dossiers)[0] if dossiers else "",
                                pourquoi=("découpé en %d morceaux" % len(imgs)) if len(imgs) > 1 else "capture d'écran"))
        return out

    def liste_actes_manquants(self):
        e = self.inv()
        if not e:
            return None
        out = []
        for pid in self.app.m.P:
            if pid not in e.inv.files:
                continue
            for t in "NMD":
                if e.inv.files[pid][t] or not e.needed(pid, t):
                    continue
                f = self.lieu_date(pid, t)
                if f and f["date"]:
                    out.append(dict(pid=pid, t=t, acte=ACT[t], date=self.app.fdate(f["date"]), lieu=f["lieu"] or "",
                                    source=f.get("source") or "", complete=self.app.date_complete(f["date"])))
        return out

    def liste_infos(self):
        out = []
        for pid in self.app.m.P:
            lignes = self.app.fiche(pid, extra=False)
            indices = {}
            for style, t in lignes:
                if style == "manque" and "(indice :" in t:
                    k = t.split(" : ")[0].strip()          # ex. "NAISSANCE" ou "MARIAGE avec DUPONT Marie"
                    indices[k] = t[t.index("(indice :") + 10:].rstrip(")")
            dans = False
            for style, t in lignes:
                if t == "CE QUE L'ON NE SAIT PAS":
                    dans = True
                    continue
                if dans:
                    if not t.strip():
                        break
                    if t.strip().startswith("•"):
                        quoi = t.strip()[1:].strip()
                        k = "NAISSANCE" if "naissance" in quoi else "DÉCÈS" if "décès" in quoi else ""
                        if "mariage" in quoi and " avec " in quoi:
                            k = "MARIAGE avec " + quoi.split(" avec ", 1)[1].split(" (")[0]
                        cat = "Parents" if quoi in ("le père", "la mère") else (
                            "Date incomplète" if quoi.startswith("date exacte") else "Lieu inconnu" if quoi.startswith("lieu") else "Inconnu")
                        t = "N" if "naissance" in quoi else "D" if "décès" in quoi else "M" if "mariage" in quoi else None
                        out.append(dict(pid=pid, t=t, quoi=quoi, cat=cat, indice=indices.get(k, "")))
        return out

    # ------------------------------------------------------------ interface
    def build(self, fr):
        top = ttk.Frame(fr)
        top.pack(fill="x")
        ttk.Label(top, text="Branche :").pack(side="left")
        self.br = tk.StringVar(value="Toutes")
        self.br_cb = ttk.Combobox(top, textvariable=self.br, state="readonly", width=26)
        self.br_cb.pack(side="left", padx=4)
        self.br_cb.bind("<<ComboboxSelected>>", lambda e: self.remplir())
        self.direct = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Ancêtres directs seulement", variable=self.direct, command=self.remplir).pack(side="left", padx=8)
        ttk.Label(top, text="Chercher :").pack(side="left")
        self.q = tk.StringVar()
        ttk.Entry(top, textvariable=self.q, width=22).pack(side="left", padx=4)
        self.q.trace_add("write", lambda *a: self.remplir())
        ttk.Label(top, text="   Regrouper par :").pack(side="left")
        self.grp = tk.StringVar(value="Archives : département › commune › année")
        cbg = ttk.Combobox(top, textvariable=self.grp, state="readonly", width=40,
                           values=["Archives : département › commune › année", "Personne (Sosa)"])
        cbg.pack(side="left", padx=4)
        cbg.bind("<<ComboboxSelected>>", lambda e: self.remplir())
        top2 = ttk.Frame(top.master)
        top2.pack(fill="x", after=top, pady=(4, 0))
        ttk.Button(top2, text="📤 Exporter les listes (Excel / CSV)…", command=self.exporter).pack(side="left")
        ttk.Button(top2, text="Actualiser", command=self.remplir).pack(side="left", padx=4)
        self.msg = tk.StringVar()
        ttk.Label(fr, textvariable=self.msg, foreground="#000000").pack(anchor="w", pady=2)
        self.nb = ttk.Notebook(fr)
        self.nb.pack(fill="both", expand=True)
        self.vues = {}
        self._vue("capt", "1) Actes à re-télécharger",
                  [("sosa", "Sosa", 50), ("pers", "Personne", 230), ("acte", "Acte", 90), ("pourquoi", "Pourquoi", 160),
                   ("quand", "Date et lieu (pour la recherche)", 220), ("taille", "Plus grande image", 110), ("dossier", "Dossier", 420)],
                  "Actes en capture d'écran ou découpés en morceaux : à re-télécharger en page entière haute résolution. "
                  "Double-clic : ouvrir le dossier.")
        self._vue("manq", "2) Actes manquants (info connue)",
                  [("sosa", "Sosa", 50), ("pers", "Personne", 240), ("acte", "Acte à trouver", 110), ("date", "Date connue", 140),
                   ("lieu", "Lieu connu", 260), ("source", "Connu grâce à", 300)],
                  "On sait quand et où, mais on n'a pas l'acte dans les dossiers. Double-clic : ouvrir la fiche.")
        self._vue("info", "3) Informations manquantes",
                  [("sosa", "Sosa", 50), ("pers", "Personne", 240), ("cat", "Type", 110), ("quoi", "Ce qui manque", 330),
                   ("indice", "Indice pour chercher", 420)],
                  "Ce qu'on ne sait pas encore. Double-clic : ouvrir la fiche.")
        self.app.on("data_changed", self.remplir)
        self.app.on("inventaire_pret", lambda e: self.remplir())
        self.app.after(500, self.remplir)
        # quand on revient dans l'appli (après avoir rangé des fichiers à la main), on relance l'analyse des actes
        self._derniere = time.time()
        self.app.bind("<FocusIn>", self.retour, add="+")

    def retour(self, ev):
        if ev.widget is not self.app or time.time() - self._derniere < 60:
            return
        self._derniere = time.time()
        e = getattr(self.app, "inventaire", None)
        if e and e.inv:
            e.lancer()

    def _vue(self, cle, titre, cols, aide):
        f = ttk.Frame(self.nb, padding=4)
        self.nb.add(f, text=titre)
        ttk.Label(f, text=aide, foreground="#000000", wraplength=1100, justify="left").pack(anchor="w")
        tv = ttk.Treeview(f, columns=[c for c, _, _ in cols], show="tree headings")
        tv.heading("#0", text="Archives")
        tv.column("#0", width=260, stretch=False)
        tv.tag_configure("dept", font=("Segoe UI", 10, "bold"), background="#e8eef8")
        tv.tag_configure("commune", font=("Segoe UI", 9, "bold"))
        tv.tag_configure("annee", foreground="#000000")
        for c, t, w in cols:
            tv.heading(c, text=t, command=lambda c=c, tv=tv: self.trier(tv, c))
            tv.column(c, width=w, anchor="center" if c in ("sosa", "taille") else "w")
        vs = ttk.Scrollbar(f, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vs.set)
        tv.pack(side="left", fill="both", expand=True)
        vs.pack(side="left", fill="y")
        tv.bind("<Double-1>", lambda e, cle=cle: self.double(cle))
        self.vues[cle] = dict(frame=f, tv=tv, titre=titre, cols=cols, rows={})
        bb = ttk.Frame(f)
        bb.pack(side="bottom", fill="x", before=tv)
        if cle in ("capt", "manq"):
            ttk.Button(bb, text="📥 J'ai l'acte… (choisir le fichier téléchargé)", command=lambda c=cle: self.jai_acte(c)).pack(side="left")
            ttk.Button(bb, text="📂 Ouvrir le dossier", command=lambda c=cle: self.ouvrir_dossier(c)).pack(side="left", padx=4)
        ttk.Button(bb, text="✏ Ajouter / corriger l'info…", command=lambda c=cle: self.ajouter_info(c)).pack(side="left", padx=4)
        ttk.Button(bb, text="👤 Ouvrir la fiche", command=lambda c=cle: self.fiche(c)).pack(side="left")

    def trier(self, tv, c):
        items = [(tv.set(i, c), i) for i in tv.get_children()]
        rev = getattr(tv, "_rev", False)
        try:
            items.sort(key=lambda x: (float(x[0]) if x[0] else 1e12, x[1]), reverse=rev)
        except ValueError:
            items.sort(key=lambda x: x[0].lower(), reverse=rev)
        for k, (_, i) in enumerate(items):
            tv.move(i, "", k)
        tv._rev = not rev

    def garder(self, pid):
        p = self.app.m.P.get(pid)
        if not p:
            return False
        if self.direct.get() and not p["sosa"]:
            return False
        if self.br.get() != "Toutes" and p["branche"] != self.br.get():
            return False
        q = self.app.norm(self.q.get())
        if q:
            mots = self.app.norm(f"{p['nom']} {p['prenoms']}")
            if not all(any(w.startswith(t) for w in mots) for t in q):
                return False
        return True

    def remplir(self):
        m = self.app.m
        self.preparer_lieux()
        brs = sorted(set(p["branche"] for p in m.P.values()))
        self.br_cb["values"] = ["Toutes"] + brs
        cle_tri = lambda r: (m.P[r["pid"]]["sosa"] or 10 ** 9, m.nom(r["pid"]))
        nom = lambda pid: m.nom(pid)
        donnees = {
            "capt": self.liste_captures(),
            "manq": self.liste_actes_manquants(),
            "info": self.liste_infos(),
        }
        total = {}
        for cle, rows in donnees.items():
            v = self.vues[cle]
            tv = v["tv"]
            tv.delete(*tv.get_children())
            v["rows"] = {}
            if rows is None:
                e_ = getattr(self.app, "inventaire", None)
                tv.insert("", "end", values=("", ("Dossier des actes introuvable : Outils > Inventaire des actes > choisir le dossier"
                                                  if e_ and getattr(e_, "introuvable", None) else "Analyse des dossiers d'actes en cours…")))
                self.nb.tab(v["frame"], text=f"{v['titre']} (…)")
                continue
            rows = [r for r in rows if self.garder(r["pid"])]
            par_archives = self.grp.get().startswith("Archives")
            if par_archives:
                rows = [self.archive(r) for r in rows]
                inconnu = lambda x: x.endswith("inconnu") or x.endswith("inconnue")
                rows.sort(key=lambda r: (r["dept"].startswith("Département inconnu"), r["dept"].startswith("Étranger"), r["dept"],
                                         inconnu(r["commune"]), r["commune"].lower(), r["annee"] == "année inconnue", r["annee"],
                                         ORDRE_ACTE.get(r.get("acte") or ACT.get(r.get("t") or "", ""), 3), m.nom(r["pid"])))
                tv.column("#0", width=260)
            else:
                rows.sort(key=cle_tri)
                tv.column("#0", width=0)
            noeuds = {}

            def parent_de(r):
                if not par_archives:
                    return ""
                kd = ("d", r["dept"])
                if kd not in noeuds:
                    noeuds[kd] = tv.insert("", "end", text=r["dept"], open=True, tags=("dept",))
                kc = ("c", r["dept"], r["commune"])
                if kc not in noeuds:
                    noeuds[kc] = tv.insert(noeuds[kd], "end", text=r["commune"], open=True, tags=("commune",))
                ka = ("a", r["dept"], r["commune"], r["annee"])
                if ka not in noeuds:
                    noeuds[ka] = tv.insert(noeuds[kc], "end", text=r["annee"], open=True, tags=("annee",))
                return noeuds[ka]
            compte = {}
            for k, r in enumerate(rows):
                p = m.P[r["pid"]]
                if cle == "capt":
                    vals = (p["sosa"] or "", nom(r["pid"]), r["acte"], r["pourquoi"], r["quand"], f"{r['taille']} px", r["dossier"])
                elif cle == "manq":
                    vals = (p["sosa"] or "", nom(r["pid"]), r["acte"], r["date"] + ("" if r["complete"] else " (incomplète)"),
                            r["lieu"], r["source"])
                else:
                    vals = (p["sosa"] or "", nom(r["pid"]), r["cat"], r["quoi"], r["indice"])
                iid = f"{cle}{k}"
                par = parent_de(r)
                if par_archives and r.get("lieu_pourquoi"):
                    vals = vals[:-1] + (f"{vals[-1]}   [lieu probable : {r['lieu_pourquoi']}]",)
                tv.insert(par, "end", iid=iid, values=vals)
                v["rows"][iid] = r
                for nd in (noeuds.get(("d", r.get("dept"))), noeuds.get(("c", r.get("dept"), r.get("commune"))),
                           noeuds.get(("a", r.get("dept"), r.get("commune"), r.get("annee")))):
                    if nd:
                        compte[nd] = compte.get(nd, 0) + 1
            for nd, n in compte.items():
                tv.item(nd, text=f"{tv.item(nd, 'text')}   ({n})")
            total[cle] = len(rows)
            self.nb.tab(v["frame"], text=f"{v['titre']} ({len(rows)})")
        self.msg.set("Travail à faire : " + "  ·  ".join(f"{self.vues[k]['titre'][3:]} : {n}" for k, n in total.items())
                     + ("" if self.inv() else "   (les listes 1 et 2 attendent l'analyse des dossiers d'actes)"))

    def double(self, cle):
        v = self.vues[cle]
        s = v["tv"].selection()
        if not s or s[0] not in v["rows"]:
            return
        r = v["rows"][s[0]]
        if cle == "capt" and r.get("dossier"):
            os.startfile(r["dossier"])
        else:
            self.app.goto_person(r["pid"])

    # ------------------------------------------------------------ actions
    def selection(self, cle):
        v = self.vues[cle]
        s = v["tv"].selection()
        if not s or s[0] not in v["rows"]:
            messagebox.showinfo("À faire", "Choisis d'abord une ligne dans la liste.")
            return None
        return v["rows"][s[0]]

    def fiche(self, cle):
        r = self.selection(cle)
        if r:
            self.app.goto_person(r["pid"])

    def _sans_accents(self, t):
        return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()

    def dossier_pour(self, r):
        """Dossier où ranger l'acte : celui de l'acte existant, sinon un dossier d'acte de la personne,
        sinon un dossier au nom de famille dans les actes, sinon on demande."""
        if r.get("dossier") and os.path.isdir(r["dossier"]):
            return r["dossier"]
        e = self.inv()
        if e:
            for t in "NMD":
                for g in e.inv.files.get(r["pid"], {}).get(t, []):
                    for f in g["files"]:
                        return os.path.dirname(f)
            nom = self.app.norm(self.app.m.P[r["pid"]]["nom"])
            if nom:
                for dp, dn, fn in os.walk(e.inv.root):
                    if "_DOUBLONS" in dp or "_ARBRES" in dp:
                        dn[:] = []
                        continue
                    for d in dn:
                        if self.app.norm(d) == nom:
                            return os.path.join(dp, d)
        return filedialog.askdirectory(title="Dans quel dossier ranger cet acte ?", initialdir=e.inv.root if e else None) or None

    def nom_fichier(self, r, ext, hd):
        m = self.app.m
        p = m.P[r["pid"]]
        base = f"{ {'N': 'naissance', 'M': 'mariage', 'D': 'deces'}[r['t']] } {(p['nom'] or '').upper()} {p['prenoms'] or ''}".strip()
        if r["t"] == "M":
            conj = [o for u, o in p["unions"] if o in m.P]
            if conj:
                c = m.P[conj[0]]
                base += f" {(c['nom'] or '').upper()} {c['prenoms'] or ''}".rstrip()
        if hd:
            base += " HD"
        base = re.sub(r'[\\/:*?"<>|]', " ", base)
        base = re.sub(r"\s+", " ", base).strip()
        return base + ext.lower()

    def jai_acte(self, cle):
        r = self.selection(cle)
        if not r:
            return
        e = self.inv()
        if not e:
            messagebox.showwarning("À faire", "L'analyse des dossiers d'actes n'est pas disponible (dossier introuvable ?).")
            return
        srcs = filedialog.askopenfilenames(title=f"Fichier(s) de l'acte de {r['acte'].lower()} de {self.app.m.nom(r['pid'])}",
                                           initialdir=os.path.join(os.path.expanduser("~"), "Downloads"),
                                           filetypes=[("Images et PDF", "*.jpg *.jpeg *.png *.tif *.tiff *.pdf"), ("Tous", "*.*")])
        if not srcs:
            return
        dossier = self.dossier_pour(r)
        if not dossier:
            return
        plan = []
        for k, src in enumerate(srcs):
            nom = self.nom_fichier(r, os.path.splitext(src)[1], hd=(cle == "capt"))
            if len(srcs) > 1:
                b, x = os.path.splitext(nom)
                nom = f"{b} {k + 1}{x}"
            dst = os.path.join(dossier, nom)
            n = 2
            while os.path.exists(dst):
                b, x = os.path.splitext(nom)
                dst = os.path.join(dossier, f"{b} ({n}){x}")
                n += 1
            plan.append((src, dst))
        txt = "\n\n".join(f"{os.path.basename(a)}\n  → {b}" for a, b in plan)
        if not messagebox.askyesno("Ranger l'acte", f"Copier dans tes dossiers d'actes :\n\n{txt}\n\n"
                                                    "(le fichier téléchargé est copié, pas déplacé ; rien n'est écrasé)"):
            return
        for a, b in plan:
            shutil.copy2(a, b)
        messagebox.showinfo("Ranger l'acte", f"{len(plan)} fichier(s) rangé(s). L'analyse des actes est relancée.")
        e.lancer()

    def ouvrir_dossier(self, cle):
        r = self.selection(cle)
        if r:
            d = self.dossier_pour(r)
            if d:
                os.startfile(d)

    def ajouter_info(self, cle):
        r = self.selection(cle)
        if not r:
            return
        app, m = self.app, self.app.m
        pid = r["pid"]
        app.goto_person(pid)
        app.show(pid)  # la fiche devient la personne courante tout de suite
        quoi = r.get("quoi", "")
        if quoi == "le père":
            return app.ajouter_proche("pere")
        if quoi == "la mère":
            return app.ajouter_proche("mere")
        t = r.get("t") or ("N" if "naissance" in quoi else "D" if "décès" in quoi else "M" if "mariage" in quoi else None)
        if not t:
            return app.ajouter_fait()
        if t == "M":
            uid = None
            if " avec " in quoi:
                qui = quoi.split(" avec ", 1)[1].split(" (")[0].strip()
                uid = next((u for u, o in m.P[pid]["unions"] if m.nom(o) == qui), None)
            uid = uid or next((u for u, o in m.P[pid]["unions"]), None)
            exist = next((f for f in m.F if f["union_id"] == uid and f["type"] == "Mariage"), None) if uid else None
            return app.ajouter_fait(exist or dict(type="Mariage", union_id=uid))
        exist = m.premier(pid, *TYPES[t])
        app.ajouter_fait(exist or dict(type=TYPES[t][0]))

    def _lignes(self, cle):
        """(en-têtes, lignes) d'une liste, dans l'ordre affiché."""
        v = self.vues[cle]

        def feuilles(n):
            for i in v["tv"].get_children(n):
                if i in v["rows"]:
                    yield i
                else:
                    yield from feuilles(i)
        entetes = ["Département", "Commune", "Année"] + [t for _, t, _ in v["cols"]]
        lignes = []
        for i in feuilles(""):
            r = v["rows"][i]
            lignes.append([r.get("dept", ""), r.get("commune", ""), r.get("annee", "")] + list(v["tv"].item(i, "values")))
        return entetes, lignes

    def exporter(self):
        """CSV : la liste affichée.  Excel : les 3 listes, une par feuille (celle affichée en premier)."""
        cle = ["capt", "manq", "info"][self.nb.index(self.nb.select())]
        p = filedialog.asksaveasfilename(title="Exporter la liste (Excel ou CSV)", defaultextension=".xlsx",
                                         initialfile=f"a_faire_{datetime.date.today():%Y%m%d}.xlsx",
                                         filetypes=[("Excel (les 3 listes)", "*.xlsx"), ("CSV (la liste affichée)", "*.csv")])
        if not p:
            return
        try:
            if p.lower().endswith(".csv"):
                entetes, lignes = self._lignes(cle)
                with open(p, "w", encoding="utf-8-sig", newline="") as fh:
                    w = csv.writer(fh, delimiter=";")
                    w.writerow(entetes)
                    w.writerows(lignes)
                bilan = f"{len(lignes)} ligne(s) : {self.vues[cle]['titre']}"
            else:
                from openpyxl import Workbook
                from openpyxl.styles import Font, PatternFill
                wb = Workbook()
                wb.remove(wb.active)
                bilan = []
                for k in [cle] + [c for c in ("capt", "manq", "info") if c != cle]:
                    entetes, lignes = self._lignes(k)
                    titre = self.vues[k]["titre"]
                    ws = wb.create_sheet({"capt": "Actes à re-télécharger", "manq": "Actes manquants", "info": "Infos manquantes"}[k])
                    ws.append(entetes)
                    for c in ws[1]:
                        c.font, c.fill = Font(bold=True, color="000000"), PatternFill("solid", fgColor="DCE6F2")
                    for r in lignes:
                        ws.append(r)
                    ws.freeze_panes = "A2"
                    if lignes:
                        ws.auto_filter.ref = ws.dimensions
                    for j, h in enumerate(entetes, 1):
                        w = max([len(str(h))] + [len(str(r[j - 1] or "")) for r in lignes[:300]])
                        ws.column_dimensions[ws.cell(row=1, column=j).column_letter].width = min(max(w + 2, 8), 60)
                    bilan.append(f"{titre} : {len(lignes)} ligne(s)")
                wb.save(p)
                bilan = "\n".join(bilan)
        except PermissionError:
            messagebox.showerror("Export", "Le fichier est sans doute ouvert dans Excel : ferme-le et recommence.")
            return
        if messagebox.askyesno("Export", f"Liste exportée :\n{p}\n\n{bilan}\n\nL'ouvrir maintenant ?"):
            os.startfile(p)

def setup(app):
    a = AFaire(app)
    app.add_main_tab("✅ À faire", a.build, groupe="recherches")
