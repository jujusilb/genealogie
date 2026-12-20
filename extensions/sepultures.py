# -*- coding: utf-8 -*-
"""
Extension : Sépultures.
- Onglet « 🪦 Sépulture » sur chaque personne : cimetière, division, ligne, numéro, concession, photos / relevés.
- Onglet principal « Sépultures » : toutes les tombes rangées par cimetière (pratique pour aller sur place),
  avec les plans de cimetière trouvés dans tes dossiers.
- Bouton « Chercher mes fichiers de sépulture » : retrouve les photos / relevés de registres dans le dossier
  des actes (LECTURE SEULE : rien n'est copié, déplacé ni renommé) et les rattache aux personnes.
"""
import os, re, csv, difflib, datetime, subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

EXTENSION = {
    "nom": "Sépultures",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Tombes et cimetières : emplacement, concession, photos et relevés de registres, liste par cimetière.",
}

SKIP_DIRS = ("_ARBRES ET LOGICIELS", "_DOUBLONS")
MOTS = ("SEPULTURE", "SEPULTURES", "SEPULTRE", "CIMETIERE", "CIMETIERES", "TOMBE", "TOMBES", "INHUMATION",
        "INHUMATIONS", "CONCESSION", "CAVEAU", "SEPULTURE")
# mots du nom de fichier -> (cimetière, commune)
CIMETIERES = [
    (("BAGNEUX", "BAGNEU", "BAGNEX"), "Cimetière parisien de Bagneux", "Bagneux (Hauts-de-Seine)"),
    (("PANTIN",), "Cimetière parisien de Pantin", "Pantin (Seine-Saint-Denis)"),
    (("OUEN",), "Cimetière parisien de Saint-Ouen", "Saint-Ouen (Seine-Saint-Denis)"),
    (("THIAIS",), "Cimetière parisien de Thiais", "Thiais (Val-de-Marne)"),
    (("IVRY",), "Cimetière parisien d'Ivry", "Ivry-sur-Seine (Val-de-Marne)"),
    (("LACHAISE",), "Cimetière du Père-Lachaise", "Paris 20"),
    (("MONTPARNASSE",), "Cimetière du Montparnasse", "Paris 14"),
    (("MONTMARTRE",), "Cimetière de Montmartre", "Paris 18"),
    (("BATIGNOLLES",), "Cimetière des Batignolles", "Paris 17"),
    (("JONCHEROLLES",), "Cimetière intercommunal des Joncherolles", "Villetaneuse (Seine-Saint-Denis)"),
    (("GUERRE",), "Sépulture de guerre (nécropole militaire)", ""),
]
ETATS = ["tombe retrouvée", "cimetière connu, tombe à trouver", "tombe disparue / concession reprise",
         "incinéré(e) (urne, columbarium ou cendres dispersées)", "incinéré(e), cendres dispersées sur place", "à vérifier"]
JUNK = {"ANNUEL", "ANNUELS", "JOURNALIER", "JOURNALIERES", "JOURNALIERS", "REGISTRE", "ARCHIVES", "PLAN", "DE", "DU",
        "LA", "LE", "DES", "ST", "SAINT", "NEE", "NE", "ET", "A", "PNG", "JPG", "JPEG", "PDF", "RECEIVED"}


def norm(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]", " ", s).split()


def eq(a, b, seuil=0.8):
    if a == b:
        return True
    return len(a) >= 4 and len(b) >= 4 and difflib.SequenceMatcher(None, a, b).ratio() >= seuil


def lire_gps(t):
    """« 48,89869, 2,31529 » / « 48.89869 2.31529 » / « 48°48'32", 2°18'31" » -> (lat, lon) ou (None, None)."""
    t = (t or "").strip()
    if not t:
        return None, None
    dms = re.findall(r"(\d+)\s*°\s*(\d+)\s*['’]\s*(\d+(?:[.,]\d+)?)?", t)
    if len(dms) >= 2:
        v = [int(d) + int(m_) / 60 + float((s_ or "0").replace(",", ".")) / 3600 for d, m_, s_ in dms[:2]]
        return round(v[0], 6), round(v[1], 6)
    nb = re.findall(r"-?\d+(?:[.,]\d+)?", t)
    if len(nb) >= 2:
        if len(nb) >= 4 and all("," not in x and "." not in x for x in nb[:4]):  # « 48,89869, 2,31529 »
            nb = [nb[0] + "." + nb[1], nb[2] + "." + nb[3]]
        try:
            return round(float(nb[0].replace(",", ".")), 6), round(float(nb[1].replace(",", ".")), 6)
        except ValueError:
            pass
    return None, None


def cimetiere_de(toks):
    for mots, cim, com in CIMETIERES:
        if any(t in mots for t in toks):
            return cim, com
    return "", ""


class Ext:
    def __init__(self, app):
        self.app = app
        self.trouves = []     # propositions : dict(pid, cim, com, fichiers)
        self.plans = {}       # cimetière -> fichiers sans personne (plans, notes…)
        self.orphelins = []   # fichiers de sépulture sans personne reconnue

    # ------------------------------------------------------------ outils
    def root(self):
        inv = getattr(self.app, "inventaire", None)
        if inv:
            return inv.root()
        d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "SOURCE", "PRINCIPAL")
        return os.path.normpath(self.app.setting("actes_dossier", d))

    def chemin(self, f):
        return f if os.path.isabs(f) else os.path.join(self.root(), f)

    def relatif(self, f):
        try:
            r = os.path.relpath(f, self.root())
            return f if r.startswith("..") else r
        except ValueError:
            return f

    @staticmethod
    def fichiers(row):
        return [x for x in (row.get("fichiers") or "").split("\n") if x.strip()]

    @staticmethod
    def emplacement(r):
        l = []
        if r.get("division"):
            l.append(f"division {r['division']}")
        if r.get("allee"):
            l.append(str(r["allee"]))
        if r.get("ligne"):
            l.append(f"ligne {r['ligne']}")
        if r.get("colonne"):
            l.append(f"colonne {r['colonne']}")
        if r.get("numero"):
            l.append(f"tombe n° {r['numero']}")
        if r.get("case_urne"):
            l.append(f"case {r['case_urne']}")
        return ", ".join(l)

    @staticmethod
    def gps(r):
        """« 48.89869, 2.31529 » ou "" ; lien carte : https://www.openstreetmap.org/?mlat=…&mlon=…"""
        if r.get("latitude") is None or r.get("longitude") is None:
            return ""
        return f"{float(r['latitude']):.5f}, {float(r['longitude']):.5f}"

    def lieu_txt(self, r):
        s = r.get("cimetiere") or "cimetière ?"
        if r.get("commune") and (r["commune"].split(" (")[0].lower() not in s.lower()):
            s += f", {r['commune']}"
        return s

    # ------------------------------------------------------------ recherche des fichiers (lecture seule)
    def chercher(self):
        root = self.root()
        m = self.app.m
        gens = []
        for p in m.P.values():
            sn, pn = norm(p["nom"]), [x for x in norm(p["prenoms"]) if x.isalpha()]
            if sn and pn:
                gens.append((p, sn[-1], pn))
        prop = {}
        self.plans, self.orphelins = {}, []
        for dp, dn, fn in os.walk(root):
            if any(s in dp for s in SKIP_DIRS):
                continue
            for f in fn:
                full = os.path.join(dp, f)
                parts = os.path.relpath(full, root).split(os.sep)
                k = next((i for i, part in enumerate(parts)
                          if any(t in MOTS for t in norm(os.path.splitext(part)[0] if i == len(parts) - 1 else part))), None)
                if k is None:
                    continue
                toks = []
                for i, part in enumerate(parts[k:], k):
                    toks += norm(os.path.splitext(part)[0] if i == len(parts) - 1 else part)
                cim, com = cimetiere_de(toks)
                # personne : nom + au moins un prénom juste après
                best, score = None, 0
                tous = []  # aussi les mots AVANT le mot-clé (ex. « jean pierre dupont sepulture de guerre »)
                for i, part in enumerate(parts):
                    tous += norm(os.path.splitext(part)[0] if i == len(parts) - 1 else part)
                for p, sn, pn in gens:
                    idx = [i for i, t in enumerate(tous) if eq(t, sn, 0.75 if len(sn) >= 7 else 0.8)]
                    if not idx:
                        continue
                    i0 = idx[-1]
                    apres = tous[i0 + 1: i0 + 1 + len(pn) + 1]
                    avant = tous[max(0, i0 - len(pn) - 1): i0]
                    nb = max(sum(1 for x in pn if any(eq(x, t) for t in apres)) if apres and any(eq(apres[0], x) for x in pn) else 0,
                             sum(1 for x in pn if any(eq(x, t) for t in avant)) if avant and any(eq(avant[-1], x) for x in pn) else 0)
                    if not nb:
                        continue
                    sc = nb * 10 + (5 if p["sosa"] else 0) + (3 if nb == len(pn) else 0)
                    if sc > score:
                        best, score = p, sc
                if best:
                    cle = (best["id"], cim)
                    d = prop.setdefault(cle, dict(pid=best["id"], cim=cim, com=com, fichiers=[]))
                    d["fichiers"].append(self.relatif(full))
                elif cim:
                    self.plans.setdefault(cim, []).append(self.relatif(full))
                else:
                    self.orphelins.append(self.relatif(full))
        # fichier sans cimetière reconnu : rangé avec l'autre sépulture de la même personne s'il n'y en a qu'une
        for (pid, cim), d in list(prop.items()):
            if cim:
                continue
            autres = [k for k in prop if k[0] == pid and k[1]]
            if len(autres) == 1:
                prop[autres[0]]["fichiers"] += d["fichiers"]
                del prop[(pid, cim)]
        for d in prop.values():  # même fichier rangé dans deux dossiers : une seule fois
            vus, l = set(), []
            for f in d["fichiers"]:
                if os.path.basename(f).lower() not in vus:
                    vus.add(os.path.basename(f).lower())
                    l.append(f)
            d["fichiers"] = l
        # ne proposer que ce qui n'est pas déjà enregistré
        deja = {f for rows in m.S.values() for r in rows for f in self.fichiers(r)}
        self.trouves = []
        for d in prop.values():
            d["fichiers"] = sorted(f for f in d["fichiers"] if f not in deja)
            if d["fichiers"]:
                self.trouves.append(d)
        self.trouves.sort(key=lambda d: (d["cim"], m.nom(d["pid"])))

    def ajouter_proposition(self, d):
        m = self.app.m
        ex = next((r for r in m.S.get(d["pid"], []) if (r["cimetiere"] or "") == d["cim"]), None)
        if ex:
            fs = self.fichiers(ex) + [f for f in d["fichiers"] if f not in self.fichiers(ex)]
            self.app.base.update("sepultures", ex["id"], fichiers="\n".join(fs))
        else:
            self.app.base.upsert("sepultures", dict(personne_id=d["pid"], cimetiere=d["cim"], commune=d["com"],
                                                    etat="tombe retrouvée" if d["cim"] else "à vérifier",
                                                    fichiers="\n".join(d["fichiers"]), origine="fichiers"))

    def rattacher_auto(self):
        """Au démarrage : les fichiers de sépulture reconnus sont rattachés tout seuls (rien n'est copié ni déplacé).
        Un fichier que tu as retiré d'une sépulture n'est pas remis."""
        if not self.trouves:
            return
        retires = set((self.app.setting("sepultures_retires") or "").split("\n"))
        n = 0
        for d in self.trouves:
            d = dict(d, fichiers=[f for f in d["fichiers"] if f not in retires])
            if d["fichiers"]:
                self.ajouter_proposition(d)
                n += 1
        if n:
            self.app.m.reload()
            self.trouves = []
            self.app.after(1500, lambda: self.app.status.set(
                f"Sépultures : {n} sépulture(s) rattachée(s) automatiquement à partir de tes fichiers (onglet Sépultures)."))

    def proposer(self):
        self.chercher()
        if not self.trouves:
            messagebox.showinfo("Sépultures", "Aucun nouveau fichier de sépulture à rattacher.\n"
                                              f"(dossier cherché : {self.root()})" +
                                ("\n\n" + f"{len(self.orphelins)} fichier(s) sans personne reconnue : voir l'onglet Sépultures."
                                 if self.orphelins else ""))
            self.refresh_main()
            return
        m = self.app.m
        w = tk.Toplevel(self.app)
        w.title("Fichiers de sépulture trouvés")
        w.transient(self.app)
        w.geometry("1000x560")
        tk.Label(w, fg="#000000", justify="left", anchor="w", font=("Segoe UI", 10),
                 text="Voici les photos et relevés trouvés dans tes dossiers (rien n'est copié ni déplacé).\n"
                      "Clique sur une ligne pour la cocher / décocher, puis « Ajouter les lignes cochées ». "
                      "Tu pourras ensuite compléter division, ligne, numéro…").pack(fill="x", padx=10, pady=8)
        tv = ttk.Treeview(w, columns=("ok", "qui", "cim", "f"), show="headings")
        for c, t, wd in (("ok", "", 40), ("qui", "Personne", 260), ("cim", "Cimetière deviné", 260), ("f", "Fichiers", 400)):
            tv.heading(c, text=t); tv.column(c, width=wd, anchor="center" if c == "ok" else "w")
        tv.pack(fill="both", expand=True, padx=10)
        for i, d in enumerate(self.trouves):
            tv.insert("", "end", iid=str(i), values=("☑", m.nom(d["pid"]), d["cim"] or "(à préciser)",
                                                     " | ".join(os.path.basename(f) for f in d["fichiers"])))

        def bascule(e):
            it = tv.identify_row(e.y)
            if it:
                v = list(tv.item(it, "values"))
                v[0] = "☐" if v[0] == "☑" else "☑"
                tv.item(it, values=v)
        tv.bind("<ButtonRelease-1>", bascule)

        def ok():
            n = 0
            for it in tv.get_children():
                if tv.item(it, "values")[0] != "☑":
                    continue
                self.ajouter_proposition(self.trouves[int(it)])
                n += 1
            w.destroy()
            self.app.data_changed()
            messagebox.showinfo("Sépultures", f"{n} sépulture(s) ajoutée(s) ou complétée(s).")
        b = ttk.Frame(w); b.pack(fill="x", padx=10, pady=8)
        ttk.Button(b, text="Ajouter les lignes cochées", command=ok).pack(side="right")
        ttk.Button(b, text="Annuler", command=w.destroy).pack(side="right", padx=6)
        w.grab_set()

    # ------------------------------------------------------------ onglet personne
    def build_person_tab(self, fr):
        self.tab = fr
        bar = ttk.Frame(fr); bar.pack(fill="x", pady=(0, 4))
        ttk.Button(bar, text="➕ Ajouter une sépulture", command=self.ajouter).pack(side="left")
        ttk.Button(bar, text="✏ Modifier", command=self.modifier).pack(side="left", padx=4)
        ttk.Button(bar, text="🗑 Supprimer", command=self.supprimer).pack(side="left")
        ttk.Button(bar, text="👪 Dans la même tombe que…", command=self.meme_tombe_que).pack(side="left", padx=(12, 0))
        ttk.Button(bar, text="🔍 Chercher mes fichiers de sépulture", command=self.proposer).pack(side="right")
        self.st = ttk.Treeview(fr, columns=("cim", "emp", "conc", "date", "etat"), show="headings", height=4)
        for c, t, wd in (("cim", "Cimetière", 260), ("emp", "Emplacement", 210), ("conc", "Concession", 110),
                         ("date", "Inhumation", 100), ("etat", "État", 170)):
            self.st.heading(c, text=t); self.st.column(c, width=wd)
        self.st.pack(fill="x")
        self.st.bind("<<TreeviewSelect>>", lambda e: self.voir_fichiers())
        self.st.bind("<Double-1>", lambda e: self.modifier())
        self.info = tk.Text(fr, height=5, wrap="word", font=("Segoe UI", 10), foreground="#000000", relief="flat",
                            background=fr.winfo_toplevel().cget("background"))
        self.info.pack(fill="x", pady=4)
        lf = ttk.LabelFrame(fr, text="Photos et relevés de cette sépulture (double-clic pour ouvrir)", padding=4)
        lf.pack(fill="both", expand=True)
        self.fl = ttk.Treeview(lf, columns=("f",), show="headings", height=5)
        self.fl.heading("f", text="Fichier"); self.fl.column("f", width=700)
        self.fl.pack(fill="both", expand=True)
        self.fl.bind("<Double-1>", lambda e: self.ouvrir())
        b = ttk.Frame(lf); b.pack(fill="x", pady=(4, 0))
        ttk.Button(b, text="Ouvrir", command=self.ouvrir).pack(side="left")
        ttk.Button(b, text="Montrer dans l'explorateur", command=lambda: self.ouvrir(True)).pack(side="left", padx=4)
        ttk.Button(b, text="📎 Rattacher un fichier…", command=self.rattacher).pack(side="left", padx=(14, 4))
        ttk.Button(b, text="Retirer de la liste", command=self.retirer).pack(side="left")
        return self.refresh_person

    def refresh_person(self, pid):
        m = self.app.m
        self.pid = pid
        self.st.delete(*self.st.get_children())
        rows = m.S.get(pid, [])
        for r in rows:
            conc = r["concession"] or ""
            self.st.insert("", "end", iid=r["id"], values=(self.lieu_txt(r), self.emplacement(r) or "—", conc or "—",
                                                          self.app.fdate(r["date_inhumation"]) or "—", r["etat"] or ""))
        self.app.nb.tab(self.tab, text=f"🪦 Sépulture ({len(rows)})" if rows else "🪦 Sépulture")
        if rows:
            self.st.selection_set(rows[0]["id"])
        self.voir_fichiers()

    def ligne(self):
        s = self.st.selection()
        return next((r for r in self.app.m.S.get(self.pid, []) if s and r["id"] == s[0]), None)

    def voir_fichiers(self):
        m = self.app.m
        r = self.ligne()
        self.fl.delete(*self.fl.get_children())
        self.info.config(state="normal"); self.info.delete("1.0", "end")
        l = []
        inh = [f for f in m.P[self.pid]["faits"] if f["type"] == "Inhumation"] if self.pid in m.P else []
        for f in inh:
            l.append(f"Inhumation notée dans la fiche : {self.app.fdate(f['date']) or 'date ?'}"
                     + (f" à {f['lieu']}" if f["lieu"] else "") + (f" ({f['adresse']})" if f["adresse"] else ""))
        if r:
            if r["note"]:
                l.append(f"Note : {r['note']}")
            meme = self.meme_tombe(r)
            if meme:
                l.append("Dans la même tombe : " + ", ".join(m.nom(x) for x in meme))
            for i, f in enumerate(self.fichiers(r)):
                ok = os.path.exists(self.chemin(f))
                self.fl.insert("", "end", iid=str(i), values=(f + ("" if ok else "   ✘ fichier introuvable"),))
        elif not inh:
            l.append("Aucune sépulture notée. « ➕ Ajouter une sépulture » ou « 🔍 Chercher mes fichiers de sépulture ».")
        self.info.insert("1.0", "\n".join(l))
        self.info.config(state="disabled")

    def meme_tombe(self, r):
        m = self.app.m
        avec = [x for x in (r.get("avec") or "").split("\n") if x in m.P]
        avec += [x["personne_id"] for rows in m.S.values() for x in rows  # liens notés chez l'autre personne
                 if r["personne_id"] in (x.get("avec") or "").split("\n") and x["personne_id"] not in avec]
        if not (r.get("cimetiere") and (r.get("numero") or r.get("concession"))):
            return avec
        cle = lambda x: (norm(x.get("cimetiere")), (x.get("division") or "").strip(), (x.get("ligne") or "").strip(),
                         (x.get("numero") or "").strip(), (x.get("concession") or "").strip())
        return avec + [x["personne_id"] for rows in self.app.m.S.values() for x in rows
                       if x["id"] != r["id"] and cle(x) == cle(r) and x["personne_id"] in self.app.m.P
                       and x["personne_id"] not in avec]

    def formulaire(self, vals):
        m = self.app.m
        vals = dict(vals)
        vals["gps"] = self.gps(vals)
        cims = sorted(set([c for _, c, _ in CIMETIERES] + [r["cimetiere"] for rows in m.S.values() for r in rows if r["cimetiere"]]))
        r = self.app.Formulaire(self.app, f"Sépulture – {m.nom(self.pid)}", [
            ("cimetiere", "Cimetière", "combo_libre", cims),
            ("commune", "Commune", "entry", None),
            ("division", "Division / section / carré", "entry", None),
            ("allee", "Allée / avenue", "entry", None),
            ("ligne", "Ligne / rang", "entry", None),
            ("colonne", "Colonne", "entry", None),
            ("numero", "Numéro de tombe", "entry", None),
            ("case_urne", "Case (columbarium)", "entry", None),
            ("gps", "GPS de la tombe (ex. 48.89869, 2.31529)", "entry", None),
            ("reperes", "Repères pour la retrouver", "text", None),
            ("concession", "Concession (n°, type, année)", "entry", None),
            ("date_inhumation", "Date d'inhumation", "entry", None),
            ("etat", "État", "combo", ETATS),
            ("note", "Note (qui est avec, inscription…)", "text", None)], vals,
            extra="Concession : ex. « 41 CT 1946 » (CT = trentenaire, CP = perpétuelle, TR = temporaire…).\n"
                  "GPS : copie les deux nombres affichés sur ta photo (48,89869 ; 2,31529 ou 48°48'32\" ; 2°18'31\").").result
        if r is not None:
            g = r.pop("gps", "")
            lat, lon = lire_gps(g)
            if g.strip() and lat is None:
                messagebox.showwarning("GPS", f"Je n'ai pas compris le GPS « {g} » : il n'est pas enregistré.")
            r["latitude"], r["longitude"] = lat, lon
        if r and not r.get("commune"):
            r["commune"] = next((com for _, c, com in CIMETIERES if c == r.get("cimetiere")), "")
        return r

    def ajouter(self):
        if not getattr(self, "pid", None):
            return
        r = self.formulaire({"etat": ETATS[0]})
        if r:
            self.app.base.upsert("sepultures", dict(personne_id=self.pid, origine="manuel", **r))
            self.app.data_changed()

    def modifier(self):
        x = self.ligne()
        if not x:
            self.app.rien_choisi("une sépulture dans la liste")
            return
        r = self.formulaire(x)
        if r:
            self.app.base.update("sepultures", x["id"], **r)
            self.app.data_changed()

    def supprimer(self):
        x = self.ligne()
        if not x:
            self.app.rien_choisi("une sépulture dans la liste")
            return
        if messagebox.askyesno("Supprimer", "Retirer cette sépulture de l'appli ?\n(Les fichiers photos ne sont pas touchés.)"):
            self.oublier(self.fichiers(x))
            self.app.base.delete("sepultures", x["id"])
            self.app.data_changed()

    def ouvrir(self, explorer=False):
        x = self.ligne()
        s = self.fl.selection()
        if not x or not s:
            self.app.rien_choisi("une sépulture, puis un fichier dans la liste du bas")
            return
        f = self.chemin(self.fichiers(x)[int(s[0])])
        if not os.path.exists(f):
            messagebox.showwarning("Sépulture", f"Fichier introuvable :\n{f}")
        elif explorer:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(f)])
        elif getattr(self.app, "voir_acte", None):
            tous = [self.chemin(x) for x in self.fichiers(x)]
            self.app.voir_acte(tous, int(s[0]), f"Sépulture de {self.app.m.nom(self.pid)}")
        else:
            os.startfile(f)

    def lier(self, r, autre):
        """Note que la personne « autre » est dans la même tombe que la sépulture r (et lui crée la sépulture si besoin)."""
        m = self.app.m
        l = [x for x in (r.get("avec") or "").split("\n") if x]
        if autre not in l:
            l.append(autre)
            self.app.base.update("sepultures", r["id"], avec="\n".join(l))
        ex = next((x for x in m.S.get(autre, []) if (x["cimetiere"] or "") == (r["cimetiere"] or "")), None)
        if not ex:
            self.app.base.upsert("sepultures", dict(personne_id=autre, cimetiere=r["cimetiere"], commune=r["commune"],
                                                    division=r["division"], ligne=r["ligne"], numero=r["numero"],
                                                    concession=r["concession"], etat=r["etat"], avec=r["personne_id"],
                                                    origine="manuel"))

    def meme_tombe_que(self):
        x = self.ligne()
        if not x:
            messagebox.showinfo("Sépulture", "Ajoute ou choisis d'abord une sépulture.")
            return
        c = self.app.ChoixPersonne(self.app, self.app.m, "Qui est dans la même tombe ?", nouveau=False).result
        if c and c != self.pid:
            self.lier(x, c)
            self.app.data_changed()

    def oublier(self, fichiers):
        l = set(x for x in (self.app.setting("sepultures_retires") or "").split("\n") if x) | set(fichiers)
        self.app.set_setting("sepultures_retires", "\n".join(sorted(l)))

    def rattacher(self):
        x = self.ligne()
        if not x:
            messagebox.showinfo("Sépulture", "Ajoute ou choisis d'abord une sépulture.")
            return
        fs = filedialog.askopenfilenames(title="Photos / relevés de la sépulture", initialdir=self.root())
        if fs:
            l = self.fichiers(x) + [self.relatif(f) for f in fs if self.relatif(f) not in self.fichiers(x)]
            self.app.base.update("sepultures", x["id"], fichiers="\n".join(l))
            self.app.data_changed()

    def retirer(self):
        x = self.ligne()
        s = self.fl.selection()
        if not x or not s:
            self.app.rien_choisi("une sépulture, puis un fichier dans la liste du bas")
        if x and s:
            l = self.fichiers(x)
            self.oublier([l.pop(int(s[0]))])
            self.app.base.update("sepultures", x["id"], fichiers="\n".join(l))
            self.app.data_changed()

    # ------------------------------------------------------------ onglet principal
    def build_main_tab(self, fr):
        bar = ttk.Frame(fr); bar.pack(fill="x")
        ttk.Button(bar, text="🔍 Chercher mes fichiers de sépulture", command=self.proposer).pack(side="left")
        ttk.Button(bar, text="📤 Exporter la liste (pour aller sur place)…", command=self.exporter).pack(side="left", padx=6)
        self.msg = tk.StringVar()
        tk.Label(fr, textvariable=self.msg, fg="#000000", anchor="w", font=("Segoe UI", 10)).pack(fill="x", pady=4)
        z = ttk.Frame(fr); z.pack(fill="both", expand=True)
        self.tv = ttk.Treeview(z, columns=("emp", "conc", "date", "etat", "nf"), show="tree headings")
        self.tv.heading("#0", text="Cimetière / personne"); self.tv.column("#0", width=440, stretch=False)
        for c, t, wd in (("emp", "Emplacement", 230), ("conc", "Concession", 100), ("date", "Inhumation", 95),
                         ("etat", "État", 330), ("nf", "Fichiers", 65)):
            self.tv.heading(c, text=t); self.tv.column(c, width=wd, anchor="center" if c == "nf" else "w", stretch=False)
        sb = ttk.Scrollbar(z, command=self.tv.yview)
        sbx = ttk.Scrollbar(fr, orient="horizontal", command=self.tv.xview)
        sbx.pack(fill="x", after=z)
        self.tv.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tv.bind("<Double-1>", self.double_clic)
        tk.Label(fr, fg="#000000", anchor="w", font=("Segoe UI", 9),
                 text="Double-clic sur une personne : ouvre sa fiche.  Double-clic sur un document : l'ouvre.").pack(fill="x")
        self.refresh_main()

    def refresh_main(self):
        if not hasattr(self, "tv"):
            return
        m = self.app.m
        self.tv.delete(*self.tv.get_children())
        groupes = {}
        for pid, rows in m.S.items():
            if pid not in m.P:
                continue
            for r in rows:
                groupes.setdefault(self.lieu_txt(r), []).append(r)
        cims = set(groupes) | set(self.plans)
        n = 0
        for g in sorted(cims, key=lambda x: (x.startswith("cimetière ?"), x)):
            rows = sorted(groupes.get(g, []), key=lambda r: (norm(r["division"] or "") or ["~"], m.nom(r["personne_id"])))
            node = self.tv.insert("", "end", text=f"{g}   ({len(rows)})", open=True)
            for r in rows:
                n += 1
                self.tv.insert(node, "end", iid="p:" + r["id"], text="   " + m.nom(r["personne_id"]) + f"  ({m.vie(r['personne_id'])})",
                               values=(self.emplacement(r) or "—", r["concession"] or "—",
                                       self.app.fdate(r["date_inhumation"]) or "—", r["etat"] or "", len(self.fichiers(r))))
            for f in self.plans.get(g, []):
                self.tv.insert(node, "end", iid="f:" + f, text="   📄 " + os.path.basename(f), values=("document du cimetière", "", "", "", ""))
        if self.orphelins:
            node = self.tv.insert("", "end", text=f"Fichiers de sépulture sans personne reconnue   ({len(self.orphelins)})", open=False)
            for f in self.orphelins:
                self.tv.insert(node, "end", iid="f:" + f, text="   📄 " + f, values=("", "", "", "à rattacher à la main", ""))
        deja = {f for rows in m.S.values() for r in rows for f in self.fichiers(r)}
        self.trouves = [d for d in self.trouves if any(f not in deja for f in d["fichiers"])]
        a_trouver = sum(1 for rows in m.S.values() for r in rows if r["etat"] and "à trouver" in r["etat"])
        self.msg.set(f"{n} sépulture(s) notée(s) dans {len(groupes)} cimetière(s)"
                     + (f"   •   {a_trouver} tombe(s) à trouver" if a_trouver else "")
                     + (f"   •   {len(self.trouves)} proposition(s) de fichiers en attente : clique sur « Chercher… »" if self.trouves else ""))

    def double_clic(self, e):
        it = self.tv.identify_row(e.y)
        if it.startswith("p:"):
            r = next((x for rows in self.app.m.S.values() for x in rows if x["id"] == it[2:]), None)
            if r:
                self.app.goto_person(r["personne_id"])
                self.app.nb.select(self.tab)
        elif it.startswith("f:"):
            f = self.chemin(it[2:])
            if os.path.exists(f):
                os.startfile(f)

    def exporter(self):
        p = filedialog.asksaveasfilename(title="Liste des sépultures", defaultextension=".csv",
                                         initialfile="sepultures_" + datetime.date.today().strftime("%Y%m%d") + ".csv",
                                         filetypes=[("CSV (Excel)", "*.csv")])
        if not p:
            return
        m = self.app.m
        with open(p, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["Cimetière", "Commune", "Division", "Ligne", "Numéro", "Concession", "Personne", "Vie",
                        "Inhumation", "État", "Note"])
            for rows in m.S.values():
                for r in rows:
                    if r["personne_id"] in m.P:
                        w.writerow([r["cimetiere"], r["commune"], r["division"], r["ligne"], r["numero"], r["concession"],
                                    m.nom(r["personne_id"]), m.vie(r["personne_id"]), self.app.fdate(r["date_inhumation"]),
                                    r["etat"], r["note"]])
        messagebox.showinfo("Sépultures", f"Liste créée :\n{p}")

    # ------------------------------------------------------------ fiche
    def fiche_lines(self, pid):
        out = []
        for r in self.app.m.S.get(pid, []):
            s = self.lieu_txt(r)
            if self.emplacement(r):
                s += f" – {self.emplacement(r)}"
            if r["concession"]:
                s += f" – concession {r['concession']}"
            if self.gps(r):
                s += f" – GPS {self.gps(r)}"
            if r.get("reperes"):
                s += f" – repères : {r['reperes']}"
            if r["etat"]:
                s += f"  [{r['etat']}]"
            n = len(self.fichiers(r))
            if n:
                s += f"  ({n} photo(s) / relevé(s))"
            out.append(s)
        return out


def setup(app):
    ext = Ext(app)
    app.add_main_tab("🪦 Sépultures", ext.build_main_tab, groupe="recherches")
    app.add_person_tab("🪦 Sépulture", ext.build_person_tab)
    app.add_fiche_section("Sépulture", ext.fiche_lines)
    app.add_menu_command("Sépultures : chercher mes fichiers de sépulture…", ext.proposer)
    app.on("data_changed", ext.refresh_main)
    app.sepultures = ext
    try:
        ext.chercher()  # rapide : ne lit que les noms de fichiers
        ext.rattacher_auto()
    except Exception:
        import traceback
        traceback.print_exc()
    ext.refresh_main()
