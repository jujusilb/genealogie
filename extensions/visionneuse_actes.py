# -*- coding: utf-8 -*-
"""
Extension : Visionneuse d'actes + transcriptions.

- Affiche un acte (image, TIFF multi-pages ou PDF) avec zoom à la molette, déplacement à la souris,
  rotation et renforcement du contraste. Le fichier d'origine n'est JAMAIS modifié.
- À côté : la transcription de l'acte. Elle est rangée dans un dossier à part (TRANSCRIPTIONS),
  qui reproduit l'arborescence du dossier des actes, avec le même nom que l'acte et l'extension .txt :
      SOURCE\\PRINCIPAL\\BRANCHE PAPA\\ACTES\\deces PESSET.jpg
      TRANSCRIPTIONS\\BRANCHE PAPA\\ACTES\\deces PESSET.txt
  (comme un .srt à côté d'un .avi, mais dans deux dossiers différents).
- Si le fichier de transcription change sur le disque (par ex. quand Claude l'écrit), la visionneuse
  le recharge toute seule, sauf si tu es en train de le modifier.

API pour les autres extensions :
    app.voir_acte(fichiers, index=0, titre="", transcription=True, boutons=None)
    app.transcription_de(fichier)  -> chemin du .txt (qu'il existe ou non)
    app.a_transcription(fichier)   -> True si la transcription existe et n'est pas vide
    app.add_bouton_visionneuse(libelle, fn)  -> bouton toujours présent dans la barre ;
                                    fn(fenetre, fichier, texte_de_la_transcription_affichée)

Textes en base (tables « actes » et « actes_fichiers ») : les fichiers .txt restent la référence (on les tape
ici ou ailleurs) ; la base en garde une copie à jour, au démarrage, à chaque enregistrement, et toutes les 30 s.
Un acte = un texte ; si le même texte est rangé à côté de plusieurs images (pages, copies), c'est UN acte avec
plusieurs fichiers. Chemins relatifs : images depuis le dossier des actes (SOURCE\\PRINCIPAL), textes depuis TRANSCRIPTIONS.
"""
import os, re, subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

EXTENSION = {
    "nom": "Visionneuse d'actes",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Affiche les actes (zoom, rotation, contraste) avec leur transcription dans un dossier séparé.",
}

try:
    from PIL import Image, ImageTk, ImageOps, ImageFilter
    Image.MAX_IMAGE_PIXELS = None
except Exception:
    Image = None
try:
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        import fitz  # PyMuPDF, pour les PDF
except Exception:
    fitz = None

IMG_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif", ".webp", ".jfif")
NOIR, BLANC = "#000000", "#ffffff"
APPLI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ chemins
class Chemins:
    def __init__(self, app):
        self.app = app

    def actes(self):
        inv = getattr(self.app, "inventaire", None)
        if inv:
            return inv.root()
        return os.path.normpath(self.app.setting("actes_dossier", os.path.join(APPLI, "..", "SOURCE", "PRINCIPAL")))

    def transcriptions(self):
        return os.path.normpath(self.app.setting("transcriptions_dossier", os.path.join(APPLI, "..", "TRANSCRIPTIONS")))

    def transcription_de(self, f):
        f = os.path.normpath(os.path.abspath(f))
        racine = self.actes()
        try:
            rel = os.path.relpath(f, racine)
        except ValueError:  # autre lecteur
            rel = ".."
        if rel.startswith(".."):  # à côté du dossier des actes (ex. SOURCE\ARCHIVES DE PARIS) : même chemin sous TRANSCRIPTIONS
            try:
                rel2 = os.path.relpath(f, os.path.dirname(racine))
            except ValueError:
                rel2 = ".."
            if not rel2.startswith(".."):
                rel = rel2
        if rel.startswith(".."):  # fichier hors du dossier des actes : rangé sous _AUTRES\<lecteur>\<chemin>
            d, p = os.path.splitdrive(f)
            rel = os.path.join("_AUTRES", d.replace(":", "").replace("\\", "_") or "_", p.lstrip("\\/"))
        return os.path.join(self.transcriptions(), os.path.splitext(rel)[0] + ".txt")

    def a_transcription(self, f):
        t = self.transcription_de(f)
        try:
            return os.path.getsize(t) > 0
        except OSError:
            return False


def lire_texte(p):
    for enc in ("utf-8-sig", "cp1252"):
        try:
            with open(p, encoding=enc) as fh:
                return fh.read()
        except UnicodeDecodeError:
            continue
        except OSError:
            return None
    return None


# ------------------------------------------------------------------ textes en base
EXT_ACTES = IMG_EXT + (".pdf",)


def _type_acte(rel):
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFD", rel.lower()) if unicodedata.category(c) != "Mn")
    nom = os.path.basename(t)
    for mot, typ in (("naissance", "naissance"), ("bapteme", "baptême"), ("mariage", "mariage"), ("deces", "décès"),
                     ("inhumation", "inhumation")):
        if nom.startswith(mot) or os.sep + mot in t.replace("/", os.sep):
            return typ
    for mot, typ in (("militaire", "militaire"), ("naturalisation", "naturalisation"), ("shoah", "déportation")):
        if mot in t:
            return typ
    return "autre"


def synchroniser(app, ch, force=False):
    """Copie en base le texte des transcriptions (fichiers .txt). Ne touche jamais aux fichiers.
    Renvoie (actes, fichiers, changements)."""
    import hashlib
    racine_t, racine_a = ch.transcriptions(), ch.actes()
    if not os.path.isdir(racine_t):
        return None
    fichiers = []
    for d, dirs, fs in os.walk(racine_t):
        dirs[:] = [x for x in dirs if not x.startswith("_")]  # _ANCIENNES VERSIONS, _AUTRES… : pas en base
        for f in fs:
            if f.lower().endswith(".txt") and not f.startswith("_"):
                fichiers.append(os.path.join(d, f))
    if not fichiers:
        return None
    # état des fichiers : on ne refait le travail que si quelque chose a changé
    empreinte = sorted((os.path.relpath(f, racine_t), os.path.getmtime(f)) for f in fichiers)
    if not force and empreinte == getattr(ch, "_empreinte_actes", None):
        return None
    ch._empreinte_actes = empreinte

    def hid(*parts):
        return hashlib.md5("|".join(parts).lower().encode("utf-8")).hexdigest()[:10]

    groupes = {}  # texte normalisé -> [chemins relatifs des .txt]
    textes = {}
    for f in fichiers:
        t = lire_texte(f)
        if not t or not t.strip():
            continue
        cle = "\n".join(l.rstrip() for l in t.replace("\r\n", "\n").strip().split("\n"))
        rel = os.path.relpath(f, racine_t)
        groupes.setdefault(cle, []).append(rel)
        textes[cle] = t.strip()
    db = app.db
    sources = []  # le dossier ou fichier d'une source est noté dans sa note : « fichier : … »
    for r in db.lire("sources"):
        mt = re.search(r"fichier : ([^;]+)", r.get("note") or "")
        if mt:
            sources.append(dict(id=r["id"], fichier=mt.group(1).strip()))
    # une transcription (fichier .txt) = une ligne actes_fichiers ; on retrouve les lignes déjà là par leur fichier .txt
    avant_a = {r["fichier_texte"]: r for r in db.lire("actes") if r.get("fichier_texte")}
    avant_f = {r["fichier_texte"]: r for r in db.lire("actes_fichiers") if r.get("fichier_texte")}
    vus_a, vus_f, n = set(), set(), 0
    for cle, rels in groupes.items():
        rels.sort(key=lambda r: (len(r), r.lower()))
        images = {}
        for rel in rels:
            sans_ext = os.path.splitext(rel)[0]
            img = None
            if not rel.startswith("_AUTRES"):
                dossier = os.path.join(racine_a, os.path.dirname(sans_ext))
                base = os.path.basename(sans_ext).lower()
                try:
                    img = next((os.path.join(os.path.dirname(sans_ext), x) for x in sorted(os.listdir(dossier))
                                if os.path.splitext(x)[0].lower() == base and x.lower().endswith(EXT_ACTES)), None)
                except OSError:
                    img = None
            images[rel] = img
        src = None
        for img in filter(None, images.values()):
            m = [x["id"] for x in sources if x["fichier"] == img or img.startswith(x["fichier"].rstrip("\\") + "\\")]
            if len(set(m)) == 1:
                src = m[0]
                break
        titre = os.path.splitext(os.path.basename(rels[0]))[0]
        if re.fullmatch(r"(?i)(scan|img|image|page|p)?[\s_-]*\d+", titre.strip()):  # « SCAN1411 », « 07 » : on dit de quoi il s'agit
            titre = f"{os.path.basename(os.path.dirname(rels[0])) or titre} ({titre})"
        old = avant_a.get(rels[0]) or next((avant_a[r] for r in rels if r in avant_a), None)
        ligne = dict(type=_type_acte(rels[0]), titre=titre, texte=textes[cle], source_id=src)
        if old:
            aid = old["id"]
            if any(old.get(c) != v for c, v in ligne.items()):
                db.upsert("actes", dict(ligne, id=aid))
                n += 1
        else:
            aid = db.upsert("actes", ligne)
            n += 1
        vus_a.add(aid)
        for k, rel in enumerate(sorted(rels, key=str.lower), 1):
            lf = dict(acte_id=aid, fichier=images[rel], fichier_texte=rel, ordre=k)
            oldf = avant_f.get(rel)
            if oldf:
                vus_f.add(oldf["id"])
                if any(oldf.get(c) != v for c, v in lf.items()):
                    db.upsert("actes_fichiers", dict(lf, id=oldf["id"]))
                    n += 1
            else:
                vus_f.add(db.upsert("actes_fichiers", lf))
                n += 1
    # fichiers .txt disparus ou devenus vides : leurs lignes partent (seulement celles créées d'après les transcriptions)
    for r in avant_f.values():
        if r["id"] not in vus_f:
            db.delete("actes_fichiers", r["id"])
            n += 1
    for r in avant_a.values():
        if r["id"] not in vus_a and not db.un("select count(*) from actes_fichiers where acte_id=?", [r["id"]]):
            db.delete("actes", r["id"])
            n += 1
    return len(vus_a), len(vus_f), n


# ------------------------------------------------------------------ fenêtre
class Visionneuse(tk.Toplevel):
    def __init__(self, ext):
        super().__init__(ext.app)
        self.ext, self.app = ext, ext.app
        self.configure(background=BLANC)
        self.geometry(self.app.setting("visionneuse_geo", "1400x850"))
        try:
            self.state("zoomed") if self.app.setting("visionneuse_max", "1") == "1" else None
        except Exception:
            pass
        self.fichiers, self.i, self.page, self.npages = [], 0, 0, 1
        self.src = self.disp = None
        self.rot, self.contraste = 0, False
        self.s, self.x0, self.y0 = 1.0, 0.0, 0.0
        self._tk = None
        self._mtime = None
        self._t_charge = None
        self.boutons_extra = []
        self.selection_cb = None
        self.protocol("WM_DELETE_WINDOW", self.fermer)
        self._construire()
        self.after(2000, self._surveiller)

    # ---- interface
    def _construire(self):
        st = ttk.Style(self)
        st.configure("V.TLabel", foreground=NOIR)
        bar = ttk.Frame(self, padding=(6, 4)); bar.pack(fill="x")
        self.b_prec = ttk.Button(bar, text="◀ Précédent", command=lambda: self.aller(-1)); self.b_prec.pack(side="left")
        self.b_suiv = ttk.Button(bar, text="Suivant ▶", command=lambda: self.aller(1)); self.b_suiv.pack(side="left", padx=(4, 10))
        self.pg = ttk.Frame(bar); self.pg.pack(side="left")
        ttk.Button(self.pg, text="◁ page", command=lambda: self.changer_page(-1)).pack(side="left")
        self.pg_lbl = ttk.Label(self.pg, style="V.TLabel", width=10, anchor="center"); self.pg_lbl.pack(side="left")
        ttk.Button(self.pg, text="page ▷", command=lambda: self.changer_page(1)).pack(side="left", padx=(0, 10))
        ttk.Button(bar, text="⤢ Ajuster", command=self.ajuster).pack(side="left")
        ttk.Button(bar, text="100 %", command=self.taille_reelle).pack(side="left", padx=2)
        ttk.Button(bar, text="➕", width=3, command=lambda: self.zoom(1.25)).pack(side="left")
        ttk.Button(bar, text="➖", width=3, command=lambda: self.zoom(0.8)).pack(side="left", padx=(2, 8))
        ttk.Button(bar, text="⟲", width=3, command=lambda: self.tourner(90)).pack(side="left")
        ttk.Button(bar, text="⟳", width=3, command=lambda: self.tourner(-90)).pack(side="left", padx=(2, 8))
        self.v_contraste = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Contraste renforcé", variable=self.v_contraste, command=self.basculer_contraste).pack(side="left")
        self.extra = ttk.Frame(bar); self.extra.pack(side="left", padx=10)
        for lab, cb in self.ext.boutons_fixes:  # ajoutés par d'autres extensions (ex. export PDF)
            ttk.Button(bar, text=lab, command=lambda cb=cb: self.fichier() and cb(
                self, self.fichier(), self.txt.get("1.0", "end-1c") if self.mode_transcription else None)).pack(side="left", padx=2)
        ttk.Button(bar, text="Montrer dans l'explorateur", command=self.explorer).pack(side="right")
        ttk.Button(bar, text="Ouvrir avec Windows", command=self.ouvrir_windows).pack(side="right", padx=4)
        self.v_trans = tk.BooleanVar(value=True)
        self.cb_trans = ttk.Checkbutton(bar, text="Transcription", variable=self.v_trans, command=self.basculer_transcription)
        self.cb_trans.pack(side="right", padx=8)

        self.info = ttk.Label(self, style="V.TLabel", padding=(8, 0), font=("Segoe UI", 10, "bold"))
        self.info.pack(fill="x")

        self.pw = ttk.PanedWindow(self, orient="horizontal"); self.pw.pack(fill="both", expand=True)
        g = ttk.Frame(self.pw)
        self.cv = tk.Canvas(g, background="#3a3a3a", highlightthickness=0, cursor="fleur")
        self.cv.pack(fill="both", expand=True)
        self.aide = ttk.Label(g, style="V.TLabel", padding=(6, 2),
                              text="Molette : zoom   •   Glisser : déplacer   •   Double-clic : ajuster   •   ← → : acte précédent / suivant")
        self.aide.pack(fill="x")
        self.pw.add(g, weight=3)

        d = ttk.Frame(self.pw, padding=(6, 0))
        h = ttk.Frame(d); h.pack(fill="x")
        ttk.Label(h, text="Transcription", style="V.TLabel", font=("Segoe UI", 12, "bold")).pack(side="left")
        self.etat = ttk.Label(h, style="V.TLabel"); self.etat.pack(side="left", padx=10)
        self.txt = tk.Text(d, wrap="word", font=("Segoe UI", 12), foreground=NOIR, background=BLANC,
                           insertbackground=NOIR, selectforeground=BLANC, selectbackground="#1a4fa0",
                           padx=10, pady=8, undo=True, relief="solid", borderwidth=1)
        sb = ttk.Scrollbar(d, command=self.txt.yview); self.txt.configure(yscrollcommand=sb.set)
        b = ttk.Frame(d); b.pack(side="bottom", fill="x", pady=4)
        ttk.Button(b, text="💾 Enregistrer (Ctrl+S)", command=self.enregistrer).pack(side="left")
        ttk.Button(b, text="📂 Dossier de la transcription", command=self.dossier_transcription).pack(side="left", padx=4)
        self.chemin_lbl = ttk.Label(d, style="V.TLabel", wraplength=520, font=("Segoe UI", 9))
        self.chemin_lbl.pack(side="bottom", fill="x")
        self.txt.pack(side="left", fill="both", expand=True); sb.pack(side="left", fill="y")
        self.droite = d
        self.pw.add(d, weight=2)

        cv = self.cv
        cv.bind("<Configure>", lambda e: self._premier_ajustement())
        cv.bind("<MouseWheel>", self._molette)
        cv.bind("<ButtonPress-1>", self._press)
        cv.bind("<B1-Motion>", self._drag)
        cv.bind("<ButtonRelease-1>", self._release)
        cv.bind("<Double-1>", lambda e: self.ajuster())
        cv.bind("<Left>", lambda e: self.aller(-1))
        cv.bind("<Right>", lambda e: self.aller(1))
        cv.bind("<Enter>", lambda e: cv.focus_set())
        self.bind("<Control-s>", lambda e: (self.enregistrer(), "break")[1])
        self.bind("<Escape>", lambda e: self.selection_cb and self.annuler_selection())

    def basculer_transcription(self):
        if self.v_trans.get():
            if str(self.droite) not in self.pw.panes():
                self.pw.add(self.droite, weight=2)
        elif str(self.droite) in self.pw.panes():
            self.pw.forget(self.droite)
        self.after(50, self.ajuster)

    # ---- chargement
    def montrer(self, fichiers, index=0, titre="", transcription=True, boutons=None):
        if not self.quitter_transcription():
            return
        self.fichiers = [os.path.normpath(f) for f in fichiers]
        self.titre = titre
        self.mode_transcription = transcription
        self.v_trans.set(transcription)
        if transcription:  # pas de case grisée : on la cache pour les photos
            self.cb_trans.pack(side="right", padx=8)
        else:
            self.cb_trans.pack_forget()
        self.contraste = False
        self.v_contraste.set(False)
        self.basculer_transcription()
        for w in self.extra.winfo_children():
            w.destroy()
        self.boutons_extra = boutons or []
        for lab, cb in self.boutons_extra:
            ttk.Button(self.extra, text=lab, command=lambda cb=cb: cb(self, self.fichier())).pack(side="left", padx=2)
        self.charger(max(0, min(index, len(self.fichiers) - 1)))
        self.deiconify(); self.lift(); self.focus_force()

    def fichier(self):
        return self.fichiers[self.i] if self.fichiers else None

    def aller(self, d):
        if len(self.fichiers) > 1 and self.quitter_transcription():
            self.charger((self.i + d) % len(self.fichiers))

    def charger(self, i):
        self.i, self.page, self.rot = i, 0, 0
        f = self.fichier()
        n = len(self.fichiers)
        for b in (self.b_prec, self.b_suiv):
            b.state(["!disabled"] if n > 1 else ["disabled"])
        self.title(f"{self.titre + ' — ' if self.titre else ''}{os.path.basename(f)}")
        self.info.config(text=(f"{i + 1} / {n}   •   " if n > 1 else "") + self._rel(f))
        self.npages = 1
        ext = os.path.splitext(f)[1].lower()
        try:
            if ext == ".pdf" and fitz:
                with fitz.open(f) as doc:
                    self.npages = doc.page_count
            elif ext in IMG_EXT and Image:
                with Image.open(f) as im:
                    self.npages = getattr(im, "n_frames", 1)
        except Exception:
            pass
        self.charger_page()
        self.charger_transcription()

    def _rel(self, f):
        try:
            r = os.path.relpath(f, self.ext.ch.actes())
            return f if r.startswith("..") else r
        except ValueError:
            return f

    def charger_page(self):
        f = self.fichier()
        ext = os.path.splitext(f)[1].lower()
        self.src, msg = None, ""
        try:
            if not os.path.exists(f):
                msg = "Fichier introuvable."
            elif ext == ".pdf":
                if fitz:
                    with fitz.open(f) as doc:
                        pix = doc[self.page].get_pixmap(matrix=fitz.Matrix(2.5, 2.5))
                        self.src = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                else:
                    msg = "PDF : utilise « Ouvrir avec Windows »."
            elif ext in IMG_EXT and Image:
                with Image.open(f) as im:
                    if self.npages > 1:
                        im.seek(self.page)
                    im = ImageOps.exif_transpose(im) if self.npages == 1 else im
                    self.src = im.convert("L" if im.mode in ("1", "L", "I;16", "I") else "RGB")
            else:
                msg = "Ce type de fichier ne s'affiche pas ici : utilise « Ouvrir avec Windows »."
        except Exception as e:
            msg = f"Impossible d'afficher ce fichier : {e}"
        self.pg_lbl.config(text=f"{self.page + 1} / {self.npages}")
        if self.npages > 1:
            self.pg.pack(side="left", after=self.b_suiv)
        else:
            self.pg.pack_forget()
        self._preparer()
        self._msg = msg
        self.ajuster()

    def changer_page(self, d):
        if self.npages > 1:
            self.page = (self.page + d) % self.npages
            self.charger_page()

    def _preparer(self):
        im = self.src
        if im is None:
            self.disp = None
            return
        if self.contraste:
            g = im.convert("L")
            im = ImageOps.autocontrast(g, cutoff=1).filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=3))
        if self.rot:
            im = im.rotate(self.rot, expand=True)
        self.disp = im

    def basculer_contraste(self):
        self.contraste = self.v_contraste.get()
        self._preparer(); self.rendre()

    def tourner(self, a):
        self.rot = (self.rot + a) % 360
        self._preparer(); self.ajuster()

    # ---- zoom / déplacement
    def _premier_ajustement(self):
        self.ajuster()

    def ajuster(self):
        self.update_idletasks()
        W, H = max(self.cv.winfo_width(), 50), max(self.cv.winfo_height(), 50)
        if self.disp is not None:
            w, h = self.disp.size
            self.s = min(W / w, H / h)
            self.x0 = -(W / self.s - w) / 2
            self.y0 = -(H / self.s - h) / 2
        self.rendre()

    def taille_reelle(self):
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        cx, cy = self.x0 + W / 2 / self.s, self.y0 + H / 2 / self.s
        self.s = 1.0
        self.x0, self.y0 = cx - W / 2, cy - H / 2
        self.rendre()

    def zoom(self, k, mx=None, my=None):
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        mx = W / 2 if mx is None else mx
        my = H / 2 if my is None else my
        ix, iy = self.x0 + mx / self.s, self.y0 + my / self.s
        self.s = max(0.02, min(12.0, self.s * k))
        self.x0, self.y0 = ix - mx / self.s, iy - my / self.s
        self.rendre()

    def _molette(self, e):
        self.zoom(1.2 if e.delta > 0 else 1 / 1.2, e.x, e.y)

    def _press(self, e):
        self._p = (e.x, e.y)
        if self.selection_cb:
            self.cv.delete("sel")
            self.cv.create_rectangle(e.x, e.y, e.x, e.y, outline="#ffd400", width=3, tags="sel")

    def _drag(self, e):
        if self.selection_cb:
            x, y = self._p
            c = max(abs(e.x - x), abs(e.y - y))  # carré
            self.cv.coords("sel", x, y, x + c * (1 if e.x >= x else -1), y + c * (1 if e.y >= y else -1))
            return
        dx, dy = e.x - self._p[0], e.y - self._p[1]
        self._p = (e.x, e.y)
        self.x0 -= dx / self.s
        self.y0 -= dy / self.s
        self.rendre()

    def _release(self, e):
        if not self.selection_cb:
            return
        c = self.cv.coords("sel")
        if len(c) == 4 and abs(c[2] - c[0]) > 8:
            x1, y1 = min(c[0], c[2]), min(c[1], c[3])
            x2, y2 = max(c[0], c[2]), max(c[1], c[3])
            w, h = self.disp.size
            box = [(self.x0 + x1 / self.s) / w, (self.y0 + y1 / self.s) / h,
                   (self.x0 + x2 / self.s) / w, (self.y0 + y2 / self.s) / h]
            cb = self.selection_cb
            self.annuler_selection()
            cb(self.fichier(), [max(0.0, min(1.0, v)) for v in box])

    def choisir_zone(self, cb, consigne):
        """Fait tracer un carré à l'utilisateur ; cb(fichier, [x1,y1,x2,y2] en fractions de l'image)."""
        if self.rot:
            self.rot = 0; self._preparer(); self.ajuster()
        self.selection_cb = cb
        self.cv.config(cursor="crosshair")
        self.aide.config(text=consigne + "   (Échap pour annuler)", foreground="#8b0000")

    def annuler_selection(self):
        self.selection_cb = None
        self.cv.delete("sel")
        self.cv.config(cursor="fleur")
        self.aide.config(text="Molette : zoom   •   Glisser : déplacer   •   Double-clic : ajuster   •   ← → : acte précédent / suivant",
                         foreground=NOIR)

    def rendre(self):
        cv = self.cv
        cv.delete("img", "msg")
        W, H = cv.winfo_width(), cv.winfo_height()
        if self.disp is None:
            cv.create_text(W / 2, H / 2, text=getattr(self, "_msg", ""), fill=BLANC, font=("Segoe UI", 13, "bold"),
                           width=W - 40, tags="msg")
            return
        w, h = self.disp.size
        s = self.s
        cx0, cy0 = max(0, self.x0), max(0, self.y0)
        cx1, cy1 = min(w, self.x0 + W / s), min(h, self.y0 + H / s)
        if cx1 <= cx0 or cy1 <= cy0:
            return
        crop = self.disp.crop((int(cx0), int(cy0), int(cx1 + 1), int(cy1 + 1)))
        tw, th = max(1, round(crop.width * s)), max(1, round(crop.height * s))
        crop = crop.resize((tw, th), Image.LANCZOS if s < 1 and tw * th < 6e6 else Image.BILINEAR)
        self._tk = ImageTk.PhotoImage(crop)
        cv.create_image((int(cx0) - self.x0) * s, (int(cy0) - self.y0) * s, image=self._tk, anchor="nw", tags="img")
        cv.tag_raise("sel")

    # ---- transcription
    def chemin_transcription(self):
        return self.ext.ch.transcription_de(self.fichier())

    def charger_transcription(self):
        if not self.mode_transcription:
            return
        p = self.chemin_transcription()
        t = lire_texte(p) if os.path.exists(p) else None
        self.txt.delete("1.0", "end")
        if t:
            self.txt.insert("1.0", t)
            self.etat.config(text="✔ transcription trouvée", foreground="#1b5e20")
        else:
            self.etat.config(text="pas encore de transcription — tu peux la taper ici", foreground="#8b0000")
        self.txt.edit_modified(False)
        self.txt.edit_reset()
        self._mtime = os.path.getmtime(p) if os.path.exists(p) else None
        self.chemin_lbl.config(text=p)

    def enregistrer(self):
        if not self.fichiers or not self.mode_transcription:
            return True
        p = self.chemin_transcription()
        t = self.txt.get("1.0", "end-1c")
        try:
            if not t.strip() and not os.path.exists(p):
                self.txt.edit_modified(False)
                return True
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(t)
            self._mtime = os.path.getmtime(p)
            self.txt.edit_modified(False)
            self.etat.config(text="✔ enregistrée", foreground="#1b5e20")
            self.app.emit("transcription_changee", self.fichier())
            return True
        except Exception as e:
            messagebox.showerror("Transcription", f"Impossible d'enregistrer :\n{e}", parent=self)
            return False

    def quitter_transcription(self):
        """True si on peut changer d'acte (rien à sauver, ou sauvé, ou abandonné)."""
        if not self.fichiers or not getattr(self, "mode_transcription", False) or not self.txt.edit_modified():
            return True
        r = messagebox.askyesnocancel("Transcription", "Tu as modifié la transcription.\nL'enregistrer ?", parent=self)
        if r is None:
            return False
        return self.enregistrer() if r else True

    def _surveiller(self):
        try:
            if self.fichiers and self.mode_transcription and not self.txt.edit_modified():
                p = self.chemin_transcription()
                m = os.path.getmtime(p) if os.path.exists(p) else None
                if m != self._mtime:
                    self.charger_transcription()
                    if m:
                        self.etat.config(text="✔ transcription mise à jour", foreground="#1b5e20")
                    self.app.emit("transcription_changee", self.fichier())
        except Exception:
            pass
        if self.winfo_exists():
            self.after(2000, self._surveiller)

    def dossier_transcription(self):
        p = self.chemin_transcription()
        if os.path.exists(p):
            subprocess.Popen(["explorer", "/select,", p])
        else:
            d = os.path.dirname(p)
            while not os.path.isdir(d) and len(d) > 3:
                d = os.path.dirname(d)
            os.startfile(d)

    # ---- divers
    def ouvrir_windows(self):
        f = self.fichier()
        if f and os.path.exists(f):
            os.startfile(f)

    def explorer(self):
        f = self.fichier()
        if f:
            subprocess.Popen(["explorer", "/select,", f])

    def fermer(self):
        if not self.quitter_transcription():
            return
        try:
            mx = self.state() == "zoomed"
            self.app.set_setting("visionneuse_max", "1" if mx else "0")
            if not mx:
                self.app.set_setting("visionneuse_geo", self.geometry())
        except Exception:
            pass
        self.ext.win = None
        self.destroy()



# ------------------------------------------------------------------ liste de tous les actes
def _sans_accents(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


def _types_premier_mot():
    """noms_de_fichiers.csv : premier mot du nom de fichier -> type de document (naissance, matricule…)."""
    f = os.path.join(APPLI, "noms_de_fichiers.csv")
    types = {}
    try:
        with open(f, encoding="utf-8-sig") as fh:
            lignes = [l.rstrip("\n").split(";") for l in fh if l.strip()][1:]
    except OSError:
        lignes = []
    for l in lignes:
        if not l or not l[0].strip():
            continue
        typ = l[0].strip()  # le mot lui-même (naissance, matricule…) : court et lisible
        types[_sans_accents(l[0].strip())] = typ
        if len(l) > 2:
            for v in l[2].split(","):
                if v.strip():
                    types[_sans_accents(v.strip()).split()[0]] = typ
    return types


def _premier_mot(nom):
    m = re.split(r"[\s_\-.()]+", _sans_accents(os.path.splitext(nom)[0]).strip())
    return m[0] if m else ""


class ListeActes(tk.Toplevel):
    """Tous les actes disponibles (dossier des actes + Archives de Paris), tous types confondus :
    on filtre, on choisit, la visionneuse s'ouvre sur l'acte (les flèches passent aux actes de la liste)."""

    def __init__(self, ext):
        super().__init__(ext.app)
        self.ext = ext
        self.title("Ouvrir un acte dans la visionneuse")
        self.geometry("1150x700")
        self.configure(bg=BLANC)
        self.types = _types_premier_mot()
        haut = tk.Frame(self, bg=BLANC)
        haut.pack(fill="x", padx=8, pady=6)
        tk.Label(haut, text="Chercher :", bg=BLANC, fg=NOIR).pack(side="left")
        self.q = tk.StringVar()
        e = tk.Entry(haut, textvariable=self.q, width=40, fg=NOIR, bg=BLANC)
        e.pack(side="left", padx=4)
        e.focus_set()
        tk.Label(haut, text="  Type :", bg=BLANC, fg=NOIR).pack(side="left")
        self.typ = tk.StringVar(value="tous les actes")
        self.cb = ttk.Combobox(haut, textvariable=self.typ, state="readonly", width=28)
        self.cb.pack(side="left", padx=4)
        self.non_tr = tk.BooleanVar(value=False)
        tk.Checkbutton(haut, text="pas encore transcrits seulement", variable=self.non_tr, bg=BLANC, fg=NOIR,
                       selectcolor=BLANC, command=self.remplir).pack(side="left", padx=8)
        self.compte = tk.Label(haut, text="", bg=BLANC, fg=NOIR)
        self.compte.pack(side="right")
        cadre = tk.Frame(self)
        cadre.pack(fill="both", expand=True, padx=8)
        cols = ("type", "nom", "dossier", "tr")
        self.tv = ttk.Treeview(cadre, columns=cols, show="headings", selectmode="browse")
        self.titres = {"type": "Type", "nom": "Fichier", "dossier": "Dossier", "tr": "Transcrit"}
        for c, t, w in (("type", "Type", 150), ("nom", "Fichier", 430), ("dossier", "Dossier", 430), ("tr", "Transcrit", 80)):
            self.tv.heading(c, text=t, command=lambda c=c: self.trier(c))  # toutes les colonnes se trient
            self.tv.column(c, width=w, anchor="w" if c != "tr" else "center")
        sb = ttk.Scrollbar(cadre, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        bas = tk.Frame(self, bg=BLANC)
        bas.pack(fill="x", padx=8, pady=6)
        ttk.Button(bas, text="👁 Ouvrir dans la visionneuse", command=self.ouvrir).pack(side="left")
        ttk.Button(bas, text="📂 Montrer dans l'explorateur", command=self.explorer).pack(side="left", padx=6)
        ttk.Button(bas, text="Fermer", command=self.destroy).pack(side="right")
        self.tv.bind("<Double-1>", lambda e: self.ouvrir())
        self.tv.bind("<Return>", lambda e: self.ouvrir())
        self.q.trace_add("write", lambda *a: self.remplir())
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.remplir())
        self.tri = ("type", False)
        self.tv.heading("type", text="Type ▲")
        self.charger()

    def charger(self):
        racine = self.ext.ch.actes()
        racines = [racine]
        adp = os.path.join(os.path.dirname(racine), "ARCHIVES DE PARIS")
        if os.path.isdir(adp) and os.path.normcase(adp) != os.path.normcase(racine):
            racines.append(adp)
        self.lignes = []
        for r in racines:
            for d, dirs, fs in os.walk(r):
                dirs[:] = [x for x in dirs if not x.startswith("_") and "DOUBLON" not in x.upper()]
                for f in fs:
                    if not f.lower().endswith(EXT_ACTES):
                        continue
                    chemin = os.path.join(d, f)
                    if os.path.normcase(r) == os.path.normcase(adp if len(racines) > 1 else ""):
                        typ = "Archives de Paris"
                    else:
                        typ = self.types.get(_premier_mot(f)) or self.types.get(_premier_mot(os.path.basename(d))) or "photo / autre"
                    self.lignes.append(dict(f=chemin, type=typ, nom=f, dossier=os.path.relpath(d, os.path.dirname(racine)),
                                            tr="✓" if self.ext.ch.a_transcription(chemin) else ""))
        types = sorted({l["type"] for l in self.lignes} - {"photo / autre", "Archives de Paris"})
        self.cb["values"] = ["tous les actes"] + types + ["Archives de Paris", "photo / autre", "tout (photos comprises)"]
        self.remplir()

    def visibles(self):
        mots = _sans_accents(self.q.get()).split()
        t = self.typ.get()
        out = []
        for l in self.lignes:
            if t == "tous les actes" and l["type"] == "photo / autre":
                continue
            if t not in ("tous les actes", "tout (photos comprises)") and l["type"] != t:
                continue
            if self.non_tr.get() and l["tr"]:
                continue
            h = _sans_accents(l["nom"] + " " + l["dossier"] + " " + l["type"])
            if all(m in h for m in mots):
                out.append(l)
        c, inv = self.tri
        if c == "tr":  # « Transcrit » : les transcrits d'abord (au 1er clic), puis par type et nom
            cle = lambda l: ("0" if l["tr"] else "1", _sans_accents(l["type"]), _sans_accents(l["nom"]))
        else:
            cle = lambda l: (_sans_accents(l[c]), _sans_accents(l["nom"]))
        out.sort(key=cle, reverse=inv)
        return out

    def remplir(self):
        self.tv.delete(*self.tv.get_children())
        self.vis = self.visibles()
        for i, l in enumerate(self.vis):
            self.tv.insert("", "end", iid=str(i), values=(l["type"], l["nom"], l["dossier"], l["tr"]))
        n_tr = sum(1 for l in self.vis if l["tr"])
        self.compte.config(text=f"{len(self.vis)} fichier(s) — {n_tr} transcrit(s)")

    def trier(self, c):
        self.tri = (c, not self.tri[1]) if self.tri[0] == c else (c, False)
        for k, t in self.titres.items():  # flèche sur la colonne triée
            self.tv.heading(k, text=t + ((" ▼" if self.tri[1] else " ▲") if k == self.tri[0] else ""))
        self.remplir()

    def ouvrir(self):
        s = self.tv.selection()
        if not s:
            return
        i = int(s[0])
        self.ext.voir([l["f"] for l in self.vis], i, self.vis[i]["nom"])

    def explorer(self):
        s = self.tv.selection()
        if s:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self.vis[int(s[0])]["f"])])

# ------------------------------------------------------------------ branchement
class Ext:
    def __init__(self, app):
        self.app = app
        self.ch = Chemins(app)
        self.win = None
        self.boutons_fixes = []

    def voir(self, fichiers, index=0, titre="", transcription=True, boutons=None):
        if isinstance(fichiers, str):
            fichiers = [fichiers]
        if not fichiers:
            return None
        if Image is None:
            os.startfile(fichiers[index])
            return None
        if self.win is None or not self.win.winfo_exists():
            self.win = Visionneuse(self)
        self.win.montrer(fichiers, index, titre, transcription, boutons)
        return self.win

    def liste(self):
        """Fenêtre de choix parmi tous les actes disponibles."""
        if getattr(self, "fen_liste", None) is not None and self.fen_liste.winfo_exists():
            self.fen_liste.lift()
            return
        self.fen_liste = ListeActes(self)

    def ouvrir_un(self):
        f = filedialog.askopenfilenames(title="Afficher un ou plusieurs actes", initialdir=self.ch.actes())
        if f:
            self.voir(list(f))

    def dossier(self):
        d = self.ch.transcriptions()
        os.makedirs(d, exist_ok=True)
        os.startfile(d)

    def choisir_dossier(self):
        d = filedialog.askdirectory(title="Dossier des transcriptions", initialdir=self.ch.transcriptions())
        if d:
            self.app.set_setting("transcriptions_dossier", os.path.normpath(d))


def setup(app):
    ext = Ext(app)
    app.visionneuse = ext
    app.voir_acte = ext.voir
    app.transcription_de = ext.ch.transcription_de
    app.a_transcription = ext.ch.a_transcription
    app.add_bouton_visionneuse = lambda lab, cb: ext.boutons_fixes.append((lab, cb))

    def synchro(force=False, dire=False):
        try:
            r = synchroniser(app, ext.ch, force)
        except Exception as e:
            if dire:
                messagebox.showerror("Transcriptions", f"Mise en base impossible :\n{e}")
            return
        if r and r[2]:
            app.status.set(f"Transcriptions en base : {r[0]} actes ({r[1]} fichiers), {r[2]} changement(s).")
        if dire:
            messagebox.showinfo("Transcriptions", f"{r[0]} actes en base ({r[1]} fichiers texte), {r[2]} changement(s)." if r
                                else "Rien de nouveau : la base est déjà à jour.")
    compteur = {"n": 0}

    def tic():
        compteur["n"] += 1
        if compteur["n"] % 10 == 0:  # toutes les 30 s
            synchro()
    app.after(1500, synchro)
    app.on("tic", tic)
    app.on("transcription_changee", lambda f: synchro(force=True))
    app.synchroniser_transcriptions = lambda: synchro(force=True, dire=True)
    app.synchroniser_transcriptions_silencieux = lambda: synchro(force=True)
    app.add_menu_command("Visionneuse : ouvrir la visionneuse (tous les actes)…", ext.liste)
    app.add_menu_command("Visionneuse : remettre les transcriptions en base", app.synchroniser_transcriptions)
    app.add_menu_command("Visionneuse : afficher un acte…", ext.ouvrir_un)
    app.add_menu_command("Visionneuse : ouvrir le dossier des transcriptions", ext.dossier)
    app.add_menu_command("Visionneuse : choisir le dossier des transcriptions…", ext.choisir_dossier)
