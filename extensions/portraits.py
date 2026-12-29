# -*- coding: utf-8 -*-
"""
Extension : Portraits (médaillon) et photos des personnes.

Cherche, en lecture seule, les photos rangées dans les dossiers « photo / PHOTOS / Photos nommées… »
du dossier des actes, et les rattache aux personnes d'après le nom du fichier
(ex. « DUPONT Jean enfant.jpg », « MARTIN marie louise (2).jpg »).

- Un médaillon rond apparaît à côté du nom de la personne. Clic dessus : toutes ses photos.
- Dans la visionneuse : « ⭐ Prendre cette photo pour le médaillon », « 🎯 Cadrer le visage »
  (tu traces un carré autour de la tête), « ✘ Ce n'est pas cette personne ».
- Onglet « 📷 Photos » dans la fiche de chaque personne.
Les choix sont gardés dans les réglages de la base ; les photos ne sont jamais modifiées.
"""
import os, re, json, threading, difflib, unicodedata
import tkinter as tk
from tkinter import ttk, messagebox

EXTENSION = {
    "nom": "Portraits",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Médaillon avec la photo de la personne + onglet Photos (photos nommées du dossier des actes).",
}

try:
    from PIL import Image, ImageTk, ImageOps, ImageDraw
    Image.MAX_IMAGE_PIXELS = None
except Exception:
    Image = None

IMG_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif", ".webp", ".jfif")
SKIP = ("_DOUBLONS", "_ARBRES ET LOGICIELS")
TAILLE = 84
NOIR = "#000000"
# un dossier ou un fichier qui contient un de ces mots est un acte, pas une photo
ACTES_MOTS = {"ACTE", "ACTES", "NAISSANCE", "NAISSANCES", "MARIAGE", "MARIAGES", "DECES", "BAPTEME", "SEPULTURE",
              "SEPULTURES", "CIMETIERE", "TOMBE", "INHUMATION", "RECENSEMENT", "NATURALISATION", "MILITAIRE",
              "MATRICULE", "LIVRET", "ETATS", "DEPORTATION", "ITS", "ELECTION", "ELECTIION", "DOSSIER", "REGISTRE",
              "PASSEPORT", "JUGEMENT", "DIVORCE", "TESTAMENT", "CONTRAT", "CERTIFICAT", "EXTRAIT", "COPIE",
              "TRANSCRIPTION", "POMPE", "FUNEBRE", "ARCHIVES", "RECHERCHES", "CORRESPONDANCE", "SHOAH", "CNI",
              "IDENTITE", "PREFECTURE", "RECENCEMENT", "SUCCESSION", "LISTE", "ETAT", "SERVICES", "SEPTULTURE",
              "JUDICIAIRE", "CIVIL"}
# règle du premier mot (22/12/2026) : un fichier est un document, et non une photo, seulement si son nom
# COMMENCE par un de ces mots (naissance, baptême, mariage, décès, sépulture = actes ; recensement ;
# matricule militaire ; table décennale). Tout le reste est une photo.
# La liste des mots est dans APPLI/noms_de_fichiers.csv (colonnes : mot ; type de fichier ; variantes acceptées ;
# exemple), modifiable dans Excel. Si le fichier manque, on garde la liste ci-dessous.
DOCS_PREMIER_MOT = {"NAISSANCE", "NAISSANCES", "BAPTEME", "BAPTEMES", "MARIAGE", "MARIAGES", "DECES", "SEPULTURE",
                    "SEPULTURES", "INHUMATION", "RECENSEMENT", "RECENSEMENTS", "MATRICULE", "MATRICULES", "MILITAIRE",
                    "LIVRET", "LIVRETS", "TABLE", "TABLES", "ELECTION", "ELECTIONS", "LISTE", "LISTES", "SUCCESSION",
                    "SUCCESSIONS"}
FAUTES_CONNUES = {"SEPTULTURE", "RECENCEMENT", "RECENSSEMENT", "ELECTIION", "DACES"}  # fautes déjà dans les noms


def _charger_mots():
    f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "noms_de_fichiers.csv")
    try:
        with open(f, encoding="utf-8-sig") as fh:
            lignes = [l.rstrip("\n").split(";") for l in fh if l.strip()][1:]
    except OSError:
        return DOCS_PREMIER_MOT | FAUTES_CONNUES
    mots = set(FAUTES_CONNUES)
    for l in lignes:
        mots.update(norm(l[0]))
        if len(l) > 2:
            for v in l[2].split(","):
                mots.update(norm(v)[:1])
    return mots or (DOCS_PREMIER_MOT | FAUTES_CONNUES)


def est_document(nom_fichier):
    m = norm(os.path.splitext(os.path.basename(nom_fichier))[0])
    return bool(m) and m[0] in MOTS_DOCUMENTS


MOTS_VIDES = {"ET", "DE", "DU", "LA", "LE", "LES", "SON", "SA", "SES", "EN", "A", "AU", "FILS", "FILLE", "FRERE", "SOEUR",
              "PERE", "MERE", "ENFANT", "PHOTO", "GEMINI", "SI", "LOL", "C", "EST", "BIEN", "D", "L", "GRAND", "MAMAN", "PAPA"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]", " ", s).split()


def proche(a, b):
    if a == b:
        return True
    return len(a) >= 5 and len(b) >= 5 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.85


MOTS_DOCUMENTS = _charger_mots()


class Ext:
    def __init__(self, app):
        self.app = app
        self.photos = {}        # pid -> [dict(f, n, score)]
        self.pret = False
        self._img = None
        self._pid = None
        self._vignettes = {}

    # ---- réglages
    def racine(self):
        inv = getattr(self.app, "inventaire", None)
        if inv:
            return inv.root()
        return os.path.normpath(self.app.setting("actes_dossier", os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "SOURCE", "PRINCIPAL")))

    def _json(self, k):
        try:
            return json.loads(self.app.setting(k, "{}") or "{}")
        except Exception:
            return {}

    def _set_json(self, k, v):
        self.app.set_setting(k, json.dumps(v, ensure_ascii=False))

    def rel(self, f):
        try:
            return os.path.relpath(f, self.racine())
        except ValueError:
            return f

    def absolu(self, r):
        return r if os.path.isabs(r) else os.path.normpath(os.path.join(self.racine(), r))

    # ---- recherche des photos
    def lancer(self):
        root = self.racine()
        if not os.path.isdir(root):
            self.app.status.set(f"Photos : dossier introuvable ({root}).")
            return
        self.app.status.set("Recherche des photos en cours…")
        gens = []
        for p in self.app.m.P.values():
            sn = [t for t in norm(p["nom"]) if len(t) >= 2]
            pn = [t for t in norm(p["prenoms"]) if t.isalpha() and len(t) >= 2]
            if sn and pn:
                gens.append((p["id"], sn, pn))
        box = {}

        def qui(toks):
            """personnes nommées par ces mots -> [(pid, score)]"""
            trouves = []
            for pid, sn, pn in gens:
                if not any(proche(t, s) for t in toks for s in sn):
                    continue
                if pn[0] in toks:
                    sc = 10 + sum(1 for x in pn if x in toks)
                    if len(pn) > 1 and any(toks[k:k + 2] == pn[:2] for k in range(len(toks))):
                        sc += 0.5  # « anne marie » dans cet ordre : c'est Anne Marie, pas Marie Anne
                    trouves.append((pid, sc, tuple(sn)))
            # pour un même nom de famille, on garde celui (ceux) qui a le plus de prénoms en commun
            # (« Paul fils de Jean DUPONT » → Paul ; « Jean et Pierre DUPONT » → les deux)
            best = {}
            for pid, sc, sn in trouves:
                best.setdefault(sn, []).append((sc, pid))
            garde = []
            for k, l in best.items():
                m = max(sc for sc, _ in l)
                garde += [(pid, sc) for sc, pid in l if sc == m]
            return garde

        def mots(x):
            return [t for t in norm(x) if t.isalpha() and t not in MOTS_VIDES]

        def work():
            res = {}
            for dp, dn, fn in os.walk(root):
                if any(s in dp for s in SKIP):
                    continue
                rel = norm(os.path.relpath(dp, root))
                # dossiers « photo » : comme avant. Autres dossiers (ex. « abraham wolfman armée ») : seulement
                # les images dont le NOM DE FICHIER nomme la personne (« pierre durand.jpg »), pas les
                # scans numérotés (001.jpg, img017.jpg…) qui sont souvent des documents (cartes postales, CNI…).
                # Les dossiers d'actes sont ignorés.
                if not any(t.startswith("PHOTO") for t in rel) and any(t in ACTES_MOTS for t in rel):
                    continue
                for f in fn:
                    if not f.lower().endswith(IMG_EXT):
                        continue
                    if est_document(f):
                        continue
                    garde = qui(mots(os.path.splitext(f)[0]))
                    for pid, sc in garde:
                        res.setdefault(pid, []).append(dict(f=os.path.join(dp, f), n=len(garde), score=sc))
            box["res"] = res

        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll():
            if th.is_alive():
                self.app.after(300, poll)
            else:
                self.photos = box.get("res", {})
                self.pret = True
                if self.app.cur:
                    self.montrer(self.app.cur)
                    self.refresh_tab(self.app.cur)
        self.app.after(300, poll)

    def liste(self, pid):
        exclus = set(self._json("portraits_exclus").get(pid, []))
        l = [x for x in self.photos.get(pid, []) if self.rel(x["f"]) not in exclus]
        def cle(x):
            b = os.path.basename(x["f"]).lower()
            # la photo du dossier « photos / Photos nommées » d'abord : c'est le portrait officiel de la personne
            nommee = os.path.normcase(os.path.dirname(x["f"])) == os.path.normcase(
                os.path.join(self.racine(), "photos", "Photos nommées"))
            return (not nommee, x["n"] > 1, -x["score"], "gemini" in b, bool(re.search(r"\(\d+\)", b)), b)
        return sorted(l, key=cle)

    def choix(self, pid):
        c = self._json("portraits_choix").get(pid)
        if c and os.path.exists(self.absolu(c["f"])):
            return self.absolu(c["f"]), c.get("box")
        l = self.liste(pid)
        return (l[0]["f"], None) if l else (None, None)

    # ---- médaillon
    def construire_medaillon(self):
        hb = getattr(self.app, "hb", None)
        if hb is None:
            return False
        try:
            bg = ttk.Style().lookup("TFrame", "background") or "SystemButtonFace"
        except Exception:
            bg = "SystemButtonFace"
        self.cv = tk.Canvas(hb, width=TAILLE + 6, height=TAILLE + 6, highlightthickness=0, background=bg, cursor="hand2")
        self.cv.bind("<Button-1>", lambda e: self.galerie(self._pid))
        self.lbl_n = tk.Label(hb, foreground=NOIR, background=bg, font=("Segoe UI", 9), cursor="hand2")
        self.lbl_n.bind("<Button-1>", lambda e: self.galerie(self._pid))
        return True

    def rond(self, f, box):
        with Image.open(f) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
        w, h = im.size
        if box:
            x1, y1, x2, y2 = box[0] * w, box[1] * h, box[2] * w, box[3] * h
        else:
            c = min(w, h)
            x1 = (w - c) / 2
            y1 = (h - c) * (0.12 if h > w else 0.5)
            x2, y2 = x1 + c, y1 + c
        im = im.crop((int(x1), int(y1), int(x2), int(y2))).resize((TAILLE, TAILLE), Image.LANCZOS)
        masque = Image.new("L", (TAILLE * 4, TAILLE * 4), 0)
        ImageDraw.Draw(masque).ellipse((0, 0, TAILLE * 4 - 1, TAILLE * 4 - 1), fill=255)
        im.putalpha(masque.resize((TAILLE, TAILLE), Image.LANCZOS))
        return im

    def montrer(self, pid):
        self._pid = pid
        if Image is None or not hasattr(self, "cv"):
            return
        f, box = self.choix(pid)
        n = len(self.liste(pid))
        if not f:
            self.cv.pack_forget(); self.lbl_n.pack_forget()
            return
        try:
            self._img = ImageTk.PhotoImage(self.rond(f, box))
        except Exception:
            self.cv.pack_forget(); self.lbl_n.pack_forget()
            return
        self.cv.delete("all")
        c = (TAILLE + 6) / 2
        self.cv.create_image(c, c, image=self._img)
        self.cv.create_oval(2, 2, TAILLE + 4, TAILLE + 4, outline="#7a5c12", width=3)
        self.cv.pack(side="left", padx=(0, 10), pady=2, before=self.app.head_lbl)
        self.lbl_n.config(text=f"📷 {n} photo{'s' if n > 1 else ''}")
        self.lbl_n.pack(side="left", padx=(12, 0), after=self.app.head_lbl)

    # ---- galerie (visionneuse)
    def galerie(self, pid, index=0):
        if not pid:
            return
        l = self.liste(pid)
        voir = getattr(self.app, "voir_acte", None)
        if not l:
            return
        fichiers = [x["f"] for x in l]
        if not voir:
            os.startfile(fichiers[index])
            return
        nom = self.app.m.nom(pid)
        boutons = [("⭐ Prendre pour le médaillon", lambda w, f: self.prendre(pid, f, None)),
                   ("🎯 Cadrer le visage", lambda w, f: w.choisir_zone(
                       lambda f2, box: self.prendre(pid, f2, box), f"Trace un carré autour du visage de {nom}")),
                   ("✘ Pas une photo de cette personne", lambda w, f: self.exclure(pid, f, w))]
        voir(fichiers, index, f"Photos de {nom}", transcription=False, boutons=boutons)

    def prendre(self, pid, f, box):
        c = self._json("portraits_choix")
        c[pid] = {"f": self.rel(f), "box": box}
        self._set_json("portraits_choix", c)
        self.montrer(pid)
        self.refresh_tab(pid)

    def exclure(self, pid, f, win):
        e = self._json("portraits_exclus")
        e.setdefault(pid, []).append(self.rel(f))
        self._set_json("portraits_exclus", e)
        c = self._json("portraits_choix")
        if pid in c and self.absolu(c[pid]["f"]) == os.path.normpath(f):
            del c[pid]
            self._set_json("portraits_choix", c)
        self.montrer(pid)
        self.refresh_tab(pid)
        l = self.liste(pid)
        if l:
            self.galerie(pid, min(win.i, len(l) - 1))
        else:
            win.fermer()

    # ---- onglet Photos
    def build_tab(self, fr):
        st = ttk.Style()
        st.configure("Photos.Treeview", rowheight=78, foreground=NOIR)
        h = ttk.Frame(fr); h.pack(fill="x")
        self.info = ttk.Label(h, foreground=NOIR); self.info.pack(side="left")
        ttk.Button(h, text="🔄 Chercher à nouveau les photos", command=self.lancer).pack(side="right")
        self.tv = ttk.Treeview(fr, columns=("avec",), show="tree headings", style="Photos.Treeview")
        self.tv.heading("#0", text="Photo"); self.tv.heading("avec", text="Sur la photo aussi")
        self.tv.column("#0", width=520); self.tv.column("avec", width=300)
        sb = ttk.Scrollbar(fr, command=self.tv.yview); self.tv.configure(yscrollcommand=sb.set)
        b = ttk.Frame(fr); b.pack(side="bottom", fill="x", pady=4)
        ttk.Button(b, text="👁 Voir", command=self._voir_sel).pack(side="left")
        ttk.Button(b, text="⭐ Prendre pour le médaillon", command=lambda: self._sel_do(lambda f: self.prendre(self._pid, f, None))).pack(side="left", padx=4)
        ttk.Label(b, text="Double-clic : voir en grand (tu peux y cadrer le visage).", foreground=NOIR).pack(side="left", padx=10)
        self.tv.pack(side="left", fill="both", expand=True); sb.pack(side="left", fill="y")
        self.tv.bind("<Double-1>", lambda e: self._voir_sel())
        return self.refresh_tab

    def vignette(self, f):
        if f not in self._vignettes:
            try:
                with Image.open(f) as im:
                    im.draft("RGB", (160, 160))
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((100, 72))
                    self._vignettes[f] = ImageTk.PhotoImage(im)
            except Exception:
                self._vignettes[f] = None
        return self._vignettes[f]

    def refresh_tab(self, pid):
        self._pid = pid
        if not hasattr(self, "tv"):
            return
        self.tv.delete(*self.tv.get_children())
        if not self.pret:
            self.info.config(text="Recherche des photos en cours…")
            return
        l = self.liste(pid)
        f_med, _ = self.choix(pid)
        self.info.config(text=f"{len(l)} photo(s) trouvée(s) d'après le nom des fichiers."
                         if l else "Aucune photo nommée pour cette personne. "
                         "(Range-la dans un dossier « Photos nommées » avec NOM Prénom dans le nom du fichier.)")
        autres = {}
        for q, xs in self.photos.items():
            for x in xs:
                autres.setdefault(x["f"], []).append(q)
        for i, x in enumerate(l):
            avec = ", ".join(self.app.m.nom(q) for q in autres.get(x["f"], []) if q != pid and q in self.app.m.P)
            img = self.vignette(x["f"])
            txt = ("   ⭐ " if f_med and os.path.normpath(f_med) == os.path.normpath(x["f"]) else "   ") + self.rel(x["f"])
            kw = {"image": img} if img else {}
            self.tv.insert("", "end", iid=str(i), text=txt, values=(avec,), **kw)

    def _sel_do(self, fn):
        s = self.tv.selection()
        l = self.liste(self._pid)
        if s and l:
            fn(l[int(s[0])]["f"])
        else:
            self.app.rien_choisi("une photo dans la liste")

    def _voir_sel(self):
        s = self.tv.selection()
        if not self.liste(self._pid):
            messagebox.showinfo("Photos", "Aucune photo trouvée pour cette personne.")
            return
        self.galerie(self._pid, int(s[0]) if s else 0)


def setup(app):
    ext = Ext(app)
    app.portraits = ext
    ext.construire_medaillon()
    app.add_person_tab("📷 Photos", ext.build_tab)
    app.on("person_selected", ext.montrer)
    app.add_menu_command("Portraits : chercher à nouveau les photos", ext.lancer)
    app.after(800, ext.lancer)
