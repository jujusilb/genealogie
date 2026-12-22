# -*- coding: utf-8 -*-
"""Générateur de carte KML (Google Earth, Google My Maps…).
Menu Exporter > « Carte des lieux (KML, Google Earth)… » : une fenêtre pour choisir
  1. les branches (les 4 branches des grands-parents…),
  2. les années (de … à …),
  3. les zones géographiques (départements, pays),
  4. les types d'événements.
Tout coché = tout. Chaque point porte le nom de la personne (ou du couple) et l'événement ; il est rangé dans le dossier
de sa branche, avec la date (curseur du temps dans Google Earth).
Aussi une page « 🗺 Carte » (barre de gauche) : les mêmes choix, et les lieux sur une carte OpenStreetMap dans l'appli.
Les adresses (rue, numéro) n'ont pas toujours de coordonnées : bouton « Localiser les adresses » (service public
adresse.data.gouv.fr, France seulement) ; sinon le point est mis sur la commune, et c'est écrit dans sa fiche.
"""
import os, re, json, datetime, urllib.parse, urllib.request
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from xml.sax.saxutils import escape

EXTENSION = {
    "nom": "Carte KML",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Carte des lieux de vie (KML) : filtres par branche, années, zone géographique et type d'événement.",
}
NOIR = "#000000"
# couleurs des branches (KML : aabbggrr)
COULEURS = ["ffd18b1f", "ff1f7fff", "ff2ca02c", "ff2827d6", "ffbd6794", "ff4b568c", "ffc277e3", "ff7f7f7f", "ff22bdbc", "ffcfbe17"]


def _cle(s):
    import unicodedata
    return unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()


class Lieux:
    """Lieux de la base : coordonnées (du lieu, sinon du lieu qui le contient) et zone (département ou pays)."""

    def __init__(self, base):
        self.L = {}
        for i, nom, typ, par, la, lo in base.con.execute(
                "select l.id, l.nom, t.libelle, l.parent_id, l.latitude, l.longitude from lieux l join types_lieux t on t.id=l.type_lieu_id"):
            self.L[i] = dict(nom=nom, type=typ, parent=par, lat=la, lon=lo)

    def chaine(self, i):
        vus = []
        while i and i in self.L and i not in vus:
            vus.append(i)
            i = self.L[i]["parent"]
        return vus

    def coord(self, i):
        """(lat, lon, exact, lieu qui porte les coordonnées) ou None"""
        for k, j in enumerate(self.chaine(i)):
            x = self.L[j]
            if x["lat"] is not None and x["lon"] is not None:
                return x["lat"], x["lon"], k == 0, x["nom"]
        return None

    def zone(self, i):
        ch = self.chaine(i)
        pays = next((self.L[j]["nom"] for j in ch if self.L[j]["type"] == "pays"), "")
        dep = next((self.L[j]["nom"] for j in ch if self.L[j]["type"] == "département"), "")
        if dep and pays in ("France", ""):
            return dep
        return pays or dep or "(zone inconnue)"


def points(app, lieux):
    """Tous les événements localisés -> liste de dict(qui, branches, type, annee, date, lieu_id, ...)"""
    m = app.m
    res = []
    for pid, p in m.P.items():
        for f in p["faits"]:
            if f.get("personne_id") != pid or not f.get("lieu_id"):
                continue
            res.append(dict(qui=m.nom(pid), branches={p["branche"]}, f=f))
    for f in m.F:
        if not f.get("union_id") or not f.get("lieu_id"):
            continue
        u = m.U.get(f["union_id"])
        if not u:
            continue
        gens = [x for x in (u["conjoint1_id"], u["conjoint2_id"]) if x in m.P]
        if gens:
            res.append(dict(qui="  ×  ".join(m.nom(x) for x in gens), branches={m.P[x]["branche"] for x in gens}, f=f))
    for r in res:
        f = r["f"]
        r["type"] = f["type"] or "Événement"
        r["annee"] = app.year(f["date"]) if f.get("date") else None
        r["lieu_id"] = int(f["lieu_id"])
        r["zone"] = lieux.zone(r["lieu_id"])
    return res


def ecrire_kml(chemin, choisis, lieux, app, titre, voulues=None):
    """voulues : branches cochées (un couple de deux branches va dans le dossier d'une branche cochée)."""
    voulues = set(voulues or {b for r in choisis for b in r["branches"]})
    dossier = lambda r: sorted(r["branches"] & voulues or r["branches"])[0]
    branches = sorted({dossier(r) for r in choisis}, key=lambda b: (" – " not in b, b))
    couleur = {b: COULEURS[k % len(COULEURS)] for k, b in enumerate(branches)}
    sortie = ['<?xml version="1.0" encoding="UTF-8"?>', '<kml xmlns="http://www.opengis.net/kml/2.2">', "<Document>",
              f"<name>{escape(titre)}</name>"]
    for b in branches:
        sid = "b%d" % branches.index(b)
        sortie.append(f'<Style id="{sid}"><IconStyle><color>{couleur[b]}</color><scale>1.1</scale><Icon>'
                      '<href>http://maps.google.com/mapfiles/kml/paddle/wht-circle.png</href></Icon></IconStyle>'
                      '<LabelStyle><scale>0.8</scale></LabelStyle></Style>')
    places, approx = 0, 0
    for b in branches:
        sortie.append(f"<Folder><name>{escape(b)}</name>")
        for r in sorted((r for r in choisis if dossier(r) == b), key=lambda r: (r["annee"] or 9999, r["qui"])):
            c = lieux.coord(r["lieu_id"])
            if not c:
                continue
            la, lo, exact, porteur = c
            f = r["f"]
            nom = f"{r['qui']} — {r['type']}" + (f" {r['annee']}" if r["annee"] else "")
            lignes = [f"<b>{escape(r['type'])}</b> : {escape(app.fdate(f['date']) if f.get('date') else 'date inconnue')}",
                      f"<b>Lieu</b> : {escape(f.get('lieu') or '')}" + (f" ({escape(f['adresse'])})" if f.get("adresse") else ""),
                      f"<b>Branche</b> : {escape(', '.join(sorted(r['branches'])))}"]
            if f.get("detail"):
                lignes.append(escape(f["detail"]))
            if f.get("source"):
                lignes.append(f"<i>Source : {escape(f['source'])}</i>")
            if not exact:
                lignes.append(f"<i>Position approximative : {escape(porteur)}</i>")
                approx += 1
            sortie.append(f"<Placemark><name>{escape(nom)}</name><styleUrl>#b{branches.index(b)}</styleUrl>"
                          + (f"<TimeStamp><when>{r['annee']}</when></TimeStamp>" if r["annee"] else "")
                          + f"<description><![CDATA[{'<br>'.join(lignes)}]]></description>"
                          f"<Point><coordinates>{lo:.6f},{la:.6f},0</coordinates></Point></Placemark>")
            places += 1
        sortie.append("</Folder>")
    sortie += ["</Document>", "</kml>"]
    with open(chemin, "w", encoding="utf-8") as fh:
        fh.write("\n".join(sortie))
    return places, approx


def localiser_adresses(base, lieux, avancer=None):
    """Rues et numéros français sans coordonnées -> adresse.data.gouv.fr. Renvoie (trouvés, cherchés)."""
    a_faire = [i for i, x in lieux.L.items() if x["type"] in ("numéro", "voie") and x["lat"] is None]
    trouves = 0
    for k, i in enumerate(a_faire):
        ch = lieux.chaine(i)
        noms = {lieux.L[j]["type"]: lieux.L[j]["nom"] for j in ch}
        if not any(lieux.L[j]["type"] == "pays" and lieux.L[j]["nom"] == "France" for j in ch):
            continue
        commune = noms.get("commune", "")
        arr = noms.get("arrondissement", "")
        ma = re.match(r"(Paris|Lyon|Marseille)\s+(\d+)", arr)
        if ma:
            cp = {"Paris": "750", "Lyon": "6900", "Marseille": "130"}[ma.group(1)] + "%02d" % int(ma.group(2))
            ville = f"{cp} {ma.group(1)}"
        else:
            ville = commune
        q = " ".join(x for x in (noms.get("numéro", ""), noms.get("voie", ""), ville) if x)
        if not ville:
            continue
        try:
            url = "https://api-adresse.data.gouv.fr/search/?" + urllib.parse.urlencode({"q": q, "limit": 1})
            req = urllib.request.Request(url, headers={"User-Agent": "genealogie-appli"})
            d = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
        except Exception:
            continue
        if avancer:
            avancer(f"{k + 1}/{len(a_faire)} : {q}")
        if not d.get("features"):
            continue
        ft = d["features"][0]
        pr = ft["properties"]
        attendu = "housenumber" if lieux.L[i]["type"] == "numéro" else "street"
        if pr.get("score", 0) < 0.5 or pr.get("type") not in (attendu, "street" if attendu == "housenumber" else attendu):
            continue
        if _cle(ville.split()[-1]) not in _cle(pr.get("city", "")) and not ma:
            continue
        lo, la = ft["geometry"]["coordinates"]
        base.upsert("lieux", dict(id=str(i), latitude=la, longitude=lo))
        lieux.L[i]["lat"], lieux.L[i]["lon"] = la, lo
        trouves += 1
    return trouves, len(a_faire)


class Coches(ttk.LabelFrame):
    """Liste de cases à cocher avec « Tout » / « Rien »."""

    def __init__(self, master, titre, valeurs, rappel, hauteur=12):
        super().__init__(master, text=titre, padding=6)
        self.v = {}
        bb = ttk.Frame(self)
        bb.pack(fill="x")
        ttk.Button(bb, text="Tout", width=6, command=lambda: self.tout(True)).pack(side="left")
        ttk.Button(bb, text="Rien", width=6, command=lambda: self.tout(False)).pack(side="left", padx=4)
        zone = ttk.Frame(self)
        zone.pack(fill="both", expand=True, pady=(4, 0))
        cv = tk.Canvas(zone, height=hauteur * 22, width=230, highlightthickness=0, background="white")
        sb = ttk.Scrollbar(zone, command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        inner = tk.Frame(cv, background="white")
        cv.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.rappel = rappel
        for val, lib in valeurs:
            var = tk.BooleanVar(value=True)
            tk.Checkbutton(inner, text=lib, variable=var, command=rappel, anchor="w", background="white", foreground=NOIR,
                           activebackground="white", font=("Segoe UI", 10)).pack(fill="x", anchor="w")
            self.v[val] = var

    def tout(self, oui):
        for var in self.v.values():
            var.set(oui)
        self.rappel()

    def choisis(self):
        return {k for k, var in self.v.items() if var.get()}



# ====================================================================== carte OpenStreetMap dans l'appli
import math, threading, queue, io
try:
    from PIL import Image, ImageTk
except Exception:
    Image = None

TUILE = 256
URL_TUILE = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
UA = "genealogie-appli/1.0 (application de genealogie personnelle)"


def monde(lat, lon, z):
    """lat/lon -> pixels du monde (Web Mercator) au zoom z"""
    n = TUILE * 2 ** z
    lat = max(-85.0, min(85.0, lat))
    x = (lon + 180.0) / 360.0 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def latlon(x, y, z):
    n = TUILE * 2 ** z
    lon = x / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    return lat, lon


class CarteOSM(tk.Frame):
    """Carte OpenStreetMap : glisser pour se déplacer, molette pour zoomer, clic sur un point pour ouvrir sa bulle
    (ce qui s'y est passé, chaque nom est un lien vers la fiche).
    Les tuiles téléchargées sont gardées dans donnees/tuiles (on ne retélécharge pas)."""

    def __init__(self, master, cache, au_clic=None, au_lien=None):
        super().__init__(master, background="#dcdcdc")
        self.cache, self.au_clic, self.au_lien = cache, au_clic, au_lien
        self.bulle = self.point_ouvert = None
        self.cv = tk.Canvas(self, background="#e8e4dc", highlightthickness=0, cursor="fleur")
        self.cv.pack(fill="both", expand=True)
        self.z, self.cx, self.cy = 5, *monde(46.6, 2.4, 5)      # France au départ
        self.images = {}          # (z, x, y) -> PhotoImage
        self.demandees = set()
        self.file = queue.Queue()
        self.points = []          # dict(lat, lon, couleur, n, titre, lignes, bulle)
        for _ in range(2):        # 2 téléchargements à la fois au plus (règles d'OpenStreetMap)
            threading.Thread(target=self._telecharger, daemon=True).start()
        self.cv.bind("<Configure>", lambda e: self.dessiner())
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._drag)
        self.cv.bind("<ButtonRelease-1>", self._release)
        self.cv.bind("<MouseWheel>", lambda e: self.zoomer(1 if e.delta > 0 else -1, e.x, e.y))
        bz = tk.Frame(self, background="white", bd=1, relief="solid")
        bz.place(x=10, y=10)
        for t, d in (("+", 1), ("−", -1)):
            tk.Button(bz, text=t, width=3, font=("Segoe UI", 12, "bold"), fg=NOIR, bg="white", relief="flat",
                      command=lambda d=d: self.zoomer(d)).pack()
        tk.Label(self, text="© les contributeurs d'OpenStreetMap", background="white", foreground=NOIR,
                 font=("Segoe UI", 8)).place(relx=1.0, rely=1.0, anchor="se")
        self._glisse = None
        self.after(150, self._suivre)

    # ---- tuiles
    def _fichier(self, z, x, y):
        return os.path.join(self.cache, str(z), str(x), f"{y}.png")

    def _telecharger(self):
        while True:
            z, x, y = self.file.get()
            f = self._fichier(z, x, y)
            try:
                if not os.path.exists(f):
                    req = urllib.request.Request(URL_TUILE.format(z=z, x=x, y=y), headers={"User-Agent": UA})
                    data = urllib.request.urlopen(req, timeout=20).read()
                    os.makedirs(os.path.dirname(f), exist_ok=True)
                    with open(f + ".tmp", "wb") as fh:
                        fh.write(data)
                    os.replace(f + ".tmp", f)
                self._pretes = True
            except Exception:
                self.demandees.discard((z, x, y))   # sera redemandée au prochain dessin

    def _suivre(self):
        if getattr(self, "_pretes", False):
            self._pretes = False
            self.dessiner()
        self.after(250, self._suivre)

    def _image(self, z, x, y):
        k = (z, x, y)
        if k in self.images:
            return self.images[k]
        f = self._fichier(z, x, y)
        if os.path.exists(f):
            try:
                im = ImageTk.PhotoImage(Image.open(f))
            except Exception:
                return None
            if len(self.images) > 400:
                self.images.clear()
            self.images[k] = im
            return im
        if k not in self.demandees:
            self.demandees.add(k)
            self.file.put(k)
        return None

    # ---- dessin
    def dessiner(self):
        cv = self.cv
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 5 or Image is None:
            return
        cv.delete("all")
        x0, y0 = self.cx - w / 2, self.cy - h / 2
        n = 2 ** self.z
        for ty in range(int(y0 // TUILE), int((y0 + h) // TUILE) + 1):
            if ty < 0 or ty >= n:
                continue
            for tx in range(int(x0 // TUILE), int((x0 + w) // TUILE) + 1):
                im = self._image(self.z, tx % n, ty)
                px, py = tx * TUILE - x0, ty * TUILE - y0
                if im:
                    cv.create_image(px, py, image=im, anchor="nw")
                else:
                    cv.create_rectangle(px, py, px + TUILE, py + TUILE, fill="#e8e4dc", outline="#d8d4cc")
        for k, p in enumerate(self.points):
            mx, my = monde(p["lat"], p["lon"], self.z)
            sx, sy = mx - x0, my - y0
            if -20 < sx < w + 20 and -20 < sy < h + 20:
                r = self._rayon(p)
                tag = f"pt{k}"
                if p is self.point_ouvert:
                    cv.create_oval(sx - r - 4, sy - r - 4, sx + r + 4, sy + r + 4, outline=NOIR, width=2)
                cv.create_oval(sx - r, sy - r, sx + r, sy + r, fill=p["couleur"], outline="white", width=2, tags=("pt", tag))
                if p["n"] > 1:
                    cv.create_text(sx, sy, text=str(p["n"]), fill="white", font=("Segoe UI", 8, "bold"), tags=("pt", tag))
                cv.tag_bind(tag, "<ButtonRelease-1>", lambda e, p=p: self._clic_point(p))
                cv.tag_bind(tag, "<Enter>", lambda e: cv.config(cursor="hand2"))
                cv.tag_bind(tag, "<Leave>", lambda e: cv.config(cursor="fleur"))
        self._placer_bulle()

    @staticmethod
    def _rayon(p):
        return 7 if p["n"] == 1 else min(16, 8 + int(math.log2(p["n"]) * 2))

    # ---- bulle du point cliqué
    def fermer_bulle(self):
        if self.bulle:
            self.bulle.destroy()
        self.bulle = self.point_ouvert = None

    def ouvrir_bulle(self, p):
        """p["bulle"] : une ligne par événement, chaque ligne = [(texte, id de la personne ou None), …]"""
        from tkinter import font as tkfont
        self.fermer_bulle()
        self.point_ouvert = p
        b = self.bulle = tk.Frame(self, background="white", highlightthickness=2, highlightbackground=NOIR)
        haut = tk.Frame(b, background="white")
        haut.pack(fill="x")
        tk.Button(haut, text="✕", command=lambda: (self.fermer_bulle(), self.dessiner()), relief="flat", background="white",
                  foreground=NOIR, font=("Segoe UI", 10, "bold"), padx=6, pady=0, cursor="hand2").pack(side="right", anchor="n")
        tk.Label(haut, text="📍 " + p["titre"], background="white", foreground=NOIR, font=("Segoe UI", 10, "bold"),
                 anchor="w", justify="left", wraplength=380).pack(side="left", fill="x", expand=True, padx=(6, 0), pady=(3, 0))
        police = tkfont.Font(family="Segoe UI", size=10)
        lignes = p.get("bulle") or [[(txt, pid)] for txt, pid in p["lignes"]]
        larg = max(police.measure("".join(x for x, _ in l)) for l in lignes) // max(1, police.measure("0")) + 3
        larg = max(24, min(62, larg))
        n = sum(1 + police.measure("".join(x for x, _ in l)) // (larg * police.measure("0")) for l in lignes)
        corps = tk.Frame(b, background="white")
        corps.pack(fill="both", expand=True, padx=6, pady=(2, 6))
        tx = tk.Text(corps, width=larg, height=min(n, 10), wrap="word", font=police, foreground=NOIR, background="white",
                     relief="flat", borderwidth=0, highlightthickness=0, cursor="arrow", spacing1=1, spacing3=1)
        if n > 10:
            sb = ttk.Scrollbar(corps, command=tx.yview)
            tx.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
        tx.pack(side="left", fill="both", expand=True)
        for i, l in enumerate(lignes):
            if i:
                tx.insert("end", "\n")
            for j, (x, pid) in enumerate(l):
                if not pid:
                    tx.insert("end", x)
                    continue
                tag = f"lien{i}_{j}"
                tx.insert("end", x, tag)
                tx.tag_configure(tag, foreground="#00308f", underline=True)
                tx.tag_bind(tag, "<Button-1>", lambda e, pid=pid: self.au_lien and self.au_lien(pid))
                tx.tag_bind(tag, "<Enter>", lambda e: tx.configure(cursor="hand2"))
                tx.tag_bind(tag, "<Leave>", lambda e: tx.configure(cursor="arrow"))
        tx.configure(state="disabled")
        b.update_idletasks()
        self.dessiner()

    def _placer_bulle(self):
        """La bulle suit son point : au-dessus s'il y a la place, sinon en dessous ; cachée si le point sort de la carte."""
        if not self.bulle:
            return
        p, w, h = self.point_ouvert, self.cv.winfo_width(), self.cv.winfo_height()
        mx, my = monde(p["lat"], p["lon"], self.z)
        sx, sy = mx - self.cx + w / 2, my - self.cy + h / 2
        if not (0 <= sx <= w and 0 <= sy <= h):
            self.bulle.place_forget()
            return
        bw, bh, ecart = self.bulle.winfo_reqwidth(), self.bulle.winfo_reqheight(), self._rayon(p) + 8
        x = max(4, min(w - bw - 4, sx - bw / 2))
        if sy - ecart - bh >= 4:
            y = sy - ecart - bh
        elif sy + ecart + bh <= h - 4:
            y = sy + ecart
        else:                       # pas la place : à côté du point
            y = max(4, min(h - bh - 4, sy - bh / 2))
            x = sx + ecart if sx + ecart + bw <= w - 4 else max(4, sx - ecart - bw)
        self.bulle.place(x=int(x), y=int(y))
        self.bulle.lift()

    def _clic_point(self, p):
        if self._glisse and self._glisse.get("bouge"):
            return
        self._sur_point = True
        self.ouvrir_bulle(p)
        if self.au_clic:
            self.au_clic(p)

    def zoomer(self, d, mx=None, my=None):
        nz = max(2, min(19, self.z + d))
        if nz == self.z:
            return
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        mx = w / 2 if mx is None else mx
        my = h / 2 if my is None else my
        lat, lon = latlon(self.cx - w / 2 + mx, self.cy - h / 2 + my, self.z)    # le point sous la souris reste en place
        px, py = monde(lat, lon, nz)
        self.z, self.cx, self.cy = nz, px - mx + w / 2, py - my + h / 2
        self.dessiner()

    def _press(self, e):
        self._glisse = dict(x=e.x, y=e.y, cx=self.cx, cy=self.cy, bouge=False)

    def _drag(self, e):
        g = self._glisse
        if not g:
            return
        if abs(e.x - g["x"]) + abs(e.y - g["y"]) > 3:
            g["bouge"] = True
        self.cx, self.cy = g["cx"] - (e.x - g["x"]), g["cy"] - (e.y - g["y"])
        self.dessiner()

    def _release(self, e):
        # clic sur la carte, à côté des points : la bulle se ferme
        if self._glisse and not self._glisse["bouge"] and not getattr(self, "_sur_point", False) and self.bulle:
            self.fermer_bulle()
            self.dessiner()
        self._sur_point = False
        self.after(10, lambda: setattr(self, "_glisse", None))

    def montrer(self, points, cadrer=True):
        self.fermer_bulle()
        self.points = points
        if cadrer and points:
            self.update_idletasks()
            w, h = max(self.cv.winfo_width(), 400), max(self.cv.winfo_height(), 300)
            for z in range(16, 1, -1):          # le plus grand zoom qui montre tous les points
                xs, ys = zip(*(monde(p["lat"], p["lon"], z) for p in points))
                if max(xs) - min(xs) < w - 80 and max(ys) - min(ys) < h - 80:
                    break
            self.z = z
            self.cx, self.cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        self.dessiner()


def _hex(kml):
    """couleur KML aabbggrr -> #rrggbb"""
    return "#" + kml[6:8] + kml[4:6] + kml[2:4]


class Filtres(ttk.Frame):
    """Les 4 choix de l'exportateur KML, les uns sous les autres (branches, années, zones, événements)."""

    def __init__(self, master, tous, rappel):
        super().__init__(master)
        self.tous = tous
        brs = sorted({b for r in tous for b in r["branches"]}, key=lambda b: (" – " not in b, b))
        self.br = Coches(self, "1. Branches", [(b, b) for b in brs], rappel, hauteur=5)
        self.br.pack(fill="x")
        ans = [r["annee"] for r in tous if r["annee"]]
        a_min, a_max = (min(ans), max(ans)) if ans else (1700, datetime.date.today().year)
        fa = ttk.LabelFrame(self, text="2. Années", padding=6)
        fa.pack(fill="x", pady=4)
        self.de, self.a, self.sans = tk.IntVar(value=a_min), tk.IntVar(value=a_max), tk.BooleanVar(value=True)
        for lab, var in (("de", self.de), ("à", self.a)):
            ttk.Label(fa, text=lab, foreground=NOIR, font=("Segoe UI", 9, "bold")).pack(anchor="w")
            tk.Scale(fa, from_=a_min, to=a_max, orient="horizontal", variable=var, length=230, fg=NOIR,
                     command=lambda v: rappel()).pack(fill="x")
        tk.Checkbutton(fa, text="garder les événements sans date", variable=self.sans, command=rappel, foreground=NOIR,
                       font=("Segoe UI", 9)).pack(anchor="w")
        zones = sorted({r["zone"] for r in tous}, key=lambda z: (z == "(zone inconnue)", _cle(z)))
        self.zo = Coches(self, "3. Zones géographiques", [(z, f"{z}  ({sum(1 for r in tous if r['zone'] == z)})") for z in zones],
                         rappel, hauteur=5)
        self.zo.pack(fill="x")
        typs = sorted({r["type"] for r in tous}, key=_cle)
        self.ty = Coches(self, "4. Événements", [(t, f"{t}  ({sum(1 for r in tous if r['type'] == t)})") for t in typs],
                         rappel, hauteur=5)
        self.ty.pack(fill="x", pady=(4, 0))

    def filtrer(self):
        b, z, t = self.br.choisis(), self.zo.choisis(), self.ty.choisis()
        lo, hi = sorted((self.de.get(), self.a.get()))
        return [r for r in self.tous if r["branches"] & b and r["zone"] in z and r["type"] in t
                and ((r["annee"] is None and self.sans.get()) or (r["annee"] is not None and lo <= r["annee"] <= hi))]


def page_carte(app, cadre):
    """Grande page « 🗺 Carte » : filtres à gauche, carte OpenStreetMap à droite, détail du point cliqué en bas."""
    if Image is None:
        ttk.Label(cadre, text="Il manque le module « pillow » (pip install pillow).", foreground=NOIR).pack()
        return
    etat = {"lieux": None, "tous": [], "filtres": None}
    gauche = ttk.Frame(cadre, width=290)
    gauche.pack(side="left", fill="y", padx=(0, 8))
    gauche.pack_propagate(False)
    droite = ttk.Frame(cadre)
    droite.pack(side="left", fill="both", expand=True)
    ttk.Label(gauche, text="🗺 Carte des lieux de vie", font=("Segoe UI", 13, "bold"), foreground=NOIR).pack(anchor="w")
    compte = tk.StringVar()
    tk.Label(gauche, textvariable=compte, foreground=NOIR, font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", pady=(2, 4))
    bb = ttk.Frame(gauche)
    bb.pack(side="bottom", fill="x", pady=(6, 0))
    zone_f = ttk.Frame(gauche)
    zone_f.pack(fill="both", expand=True)
    pane = ttk.PanedWindow(droite, orient="vertical")
    pane.pack(fill="both", expand=True)
    carte = CarteOSM(pane, os.path.join(app.moteur.DONNEES, "tuiles"), au_clic=lambda p: detail(p),
                     au_lien=lambda pid: fiche(pid))
    bas = ttk.Frame(pane)
    pane.add(carte, weight=5)
    pane.add(bas, weight=1)
    ttk.Label(bas, text="Clic sur un point : ce qui s'y est passé. Clic sur un nom dans la bulle, ou double-clic sur une ligne ici : "
                              "aller à la fiche.",
              foreground=NOIR, font=("Segoe UI", 9, "bold")).pack(anchor="w")
    lb = tk.Listbox(bas, height=6, foreground=NOIR, font=("Segoe UI", 10), activestyle="none")
    lb.pack(fill="both", expand=True)
    etat["pids"] = []

    def detail(p):
        lb.delete(0, "end")
        etat["pids"] = []
        lb.insert("end", f"📍 {p['titre']}")
        etat["pids"].append(None)
        for txt, pid in p["lignes"]:
            lb.insert("end", "   " + txt)
            etat["pids"].append(pid)

    def fiche(pid):
        app.top.select(0)
        app.goto_person(pid)

    def aller(_):
        s = lb.curselection()
        if s and etat["pids"][s[0]]:
            fiche(etat["pids"][s[0]])
    lb.bind("<Double-1>", aller)

    def grouper(choisis):
        lieux = etat["lieux"]
        brs = sorted({b for r in etat["tous"] for b in r["branches"]}, key=lambda b: (" – " not in b, b))
        coul = {b: _hex(COULEURS[k % len(COULEURS)]) for k, b in enumerate(brs)}
        voulues = etat["filtres"].br.choisis()
        groupes = {}
        for r in choisis:
            c = lieux.coord(r["lieu_id"])
            if not c:
                continue
            la, lo, exact, porteur = c
            g = groupes.setdefault((round(la, 5), round(lo, 5)), dict(lat=la, lon=lo, rs=[], porteur=porteur, exact=exact))
            g["rs"].append(r)
        pts = []
        for g in groupes.values():
            rs = sorted(g["rs"], key=lambda r: (r["annee"] or 9999, r["qui"]))
            b = sorted(rs[0]["branches"] & voulues or rs[0]["branches"])[0]
            lieu = rs[0]["f"].get("lieu") or g["porteur"]
            lignes, bulle = [], []
            for r in rs:
                f = r["f"]
                u = app.m.U.get(f.get("union_id") or "") or {}
                gens = [f["personne_id"]] if f.get("personne_id") else [x for x in (u.get("conjoint1_id"), u.get("conjoint2_id")) if x in app.m.P]
                ligne = [(r["type"] + " ", None)]
                for k, x in enumerate(gens):
                    ligne += [("  ×  ", None)] * (k > 0) + [(app.m.nom(x), x)]
                bulle.append(ligne + [(f"  {r['annee']}" if r["annee"] else "  (sans date)", None)])
                pid = f.get("personne_id") or (app.m.U.get(f.get("union_id") or "", {}) or {}).get("conjoint1_id")
                lignes.append((f"{r['qui']} — {r['type']} " + (app.fdate(f["date"]) if f.get("date") else "(sans date)")
                               + (f" — {f['detail']}" if f.get("detail") and r["type"] != "Domicile" else ""), pid))
            titre = lieu if g["exact"] else f"{lieu}   (position approximative : {g['porteur']})"
            pts.append(dict(lat=g["lat"], lon=g["lon"], couleur=coul.get(b, "#555555"), n=len(rs), titre=titre, lignes=lignes, bulle=bulle))
        return pts

    def maj(cadrer=False):
        if not etat["filtres"]:
            return
        ch = etat["filtres"].filtrer()
        pts = grouper(ch)
        compte.set(f"{len(ch)} événement(s), {len(pts)} lieu(x) sur la carte")
        carte.montrer(pts, cadrer)

    attente = {"id": None}

    def maj_differee():
        if attente["id"]:
            app.after_cancel(attente["id"])
        attente["id"] = app.after(250, maj)

    def charger():
        for wdg in zone_f.winfo_children():
            wdg.destroy()
        etat["lieux"] = Lieux(app.base)
        etat["tous"] = points(app, etat["lieux"])
        cvs = tk.Canvas(zone_f, highlightthickness=0, width=270)
        sb = ttk.Scrollbar(zone_f, command=cvs.yview)
        cvs.configure(yscrollcommand=sb.set)
        cvs.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        # légende des couleurs, en bas à gauche de la carte
        if etat.get("legende"):
            etat["legende"].destroy()
        brs = sorted({b for r in etat["tous"] for b in r["branches"]}, key=lambda b: (" – " not in b, b))
        lg = etat["legende"] = tk.Frame(carte, background="white", bd=1, relief="solid", padx=6, pady=4)
        for k, b in enumerate(brs):
            tk.Label(lg, text="●", foreground=_hex(COULEURS[k % len(COULEURS)]), background="white",
                     font=("Segoe UI", 12)).grid(row=k, column=0)
            tk.Label(lg, text=b, foreground=NOIR, background="white", font=("Segoe UI", 9)).grid(row=k, column=1, sticky="w")
        lg.place(x=10, rely=1.0, y=-24, anchor="sw")
        etat["filtres"] = f = Filtres(cvs, etat["tous"], maj_differee)
        cvs.create_window(0, 0, window=f, anchor="nw")
        f.bind("<Configure>", lambda e: cvs.configure(scrollregion=cvs.bbox("all")))
        maj(cadrer=True)

    ttk.Button(bb, text="🎯 Recentrer sur les points", command=lambda: maj(cadrer=True)).pack(fill="x")
    ttk.Button(bb, text="↻ Relire la base", command=charger).pack(fill="x", pady=2)
    ttk.Button(bb, text="💾 Exporter ces points en KML…", command=lambda: exporter()).pack(fill="x")

    def exporter():
        ch = etat["filtres"].filtrer() if etat["filtres"] else []
        if not ch:
            messagebox.showinfo("Carte", "Aucun point avec ces choix.")
            return
        p = filedialog.asksaveasfilename(title="Enregistrer la carte", defaultextension=".kml",
                                         initialdir=os.path.dirname(app.moteur.APPLI),
                                         initialfile=datetime.datetime.now().strftime("%Y%m%d") + "_carte.kml",
                                         filetypes=[("KML (Google Earth)", "*.kml")])
        if p:
            lo, hi = sorted((etat["filtres"].de.get(), etat["filtres"].a.get()))
            n, approx = ecrire_kml(p, ch, etat["lieux"], app, f"Généalogie — {lo}-{hi}", etat["filtres"].br.choisis())
            messagebox.showinfo("Carte", f"Carte KML créée : {n} point(s).\n{p}")

    etat["charge"] = False

    def premiere_fois(*_):
        if not etat["charge"] and str(cadre) == app.top.select():
            etat["charge"] = True
            charger()
    app.top.bind("<<NotebookTabChanged>>", premiere_fois, add="+")
    app.on("data_changed", lambda *a: etat["charge"] and app.after(500, charger))


def setup(app):
    def fenetre():
        lieux = Lieux(app.base)
        tous = points(app, lieux)
        if not tous:
            messagebox.showinfo("Carte KML", "Aucun événement avec un lieu dans la base.")
            return
        w = tk.Toplevel(app)
        w.title("Carte des lieux (KML)")
        w.transient(app)
        fr = ttk.Frame(w, padding=12)
        fr.pack(fill="both", expand=True)
        ttk.Label(fr, text="🗺 Carte des lieux de vie", font=("Segoe UI", 15, "bold"), foreground=NOIR).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(fr, foreground=NOIR, text="Coche ce que tu veux voir. Tout coché = tout. Chaque point : la personne (ou le couple) "
                                            "et l'événement.").grid(row=1, column=0, columnspan=4, sticky="w", pady=(2, 10))
        compte = tk.StringVar()

        def maj(*_):
            n = len(filtrer())
            compte.set(f"{n} point(s) sur la carte")

        # 1. branches : les 4 branches des grands-parents d'abord
        brs = sorted({b for r in tous for b in r["branches"]}, key=lambda b: (" – " not in b, b))
        cb_br = Coches(fr, "1. Branches", [(b, b) for b in brs], maj)
        cb_br.grid(row=2, column=0, sticky="nsew", padx=(0, 8))
        # 2. années
        ans = [r["annee"] for r in tous if r["annee"]]
        a_min, a_max = (min(ans), max(ans)) if ans else (1700, datetime.date.today().year)
        fa = ttk.LabelFrame(fr, text="2. Années", padding=8)
        fa.grid(row=2, column=1, sticky="nsew", padx=(0, 8))
        de, a = tk.IntVar(value=a_min), tk.IntVar(value=a_max)
        sans = tk.BooleanVar(value=True)
        for k, (lab, var) in enumerate((("de", de), ("à", a))):
            ttk.Label(fa, text=lab, foreground=NOIR, font=("Segoe UI", 10, "bold")).grid(row=k * 2, column=0, sticky="w")
            tk.Scale(fa, from_=a_min, to=a_max, orient="horizontal", variable=var, length=210, fg=NOIR,
                     command=lambda v: maj()).grid(row=k * 2 + 1, column=0, sticky="we")
        tk.Checkbutton(fa, text="garder les événements sans date", variable=sans, command=maj, foreground=NOIR,
                       font=("Segoe UI", 10)).grid(row=4, column=0, sticky="w", pady=(8, 0))
        # 3. zones
        zones = sorted({r["zone"] for r in tous}, key=lambda z: (z == "(zone inconnue)", _cle(z)))
        nb_z = {z: sum(1 for r in tous if r["zone"] == z) for z in zones}
        cb_z = Coches(fr, "3. Zones géographiques", [(z, f"{z}  ({nb_z[z]})") for z in zones], maj)
        cb_z.grid(row=2, column=2, sticky="nsew", padx=(0, 8))
        # 4. événements
        typs = sorted({r["type"] for r in tous}, key=_cle)
        nb_t = {t: sum(1 for r in tous if r["type"] == t) for t in typs}
        cb_t = Coches(fr, "4. Événements", [(t, f"{t}  ({nb_t[t]})") for t in typs], maj)
        cb_t.grid(row=2, column=3, sticky="nsew")

        def filtrer():
            b, z, t = cb_br.choisis(), cb_z.choisis(), cb_t.choisis()
            lo, hi = sorted((de.get(), a.get()))
            return [r for r in tous if r["branches"] & b and r["zone"] in z and r["type"] in t
                    and ((r["annee"] is None and sans.get()) or (r["annee"] is not None and lo <= r["annee"] <= hi))]

        bas = ttk.Frame(fr)
        bas.grid(row=3, column=0, columnspan=4, sticky="we", pady=(12, 0))
        tk.Label(bas, textvariable=compte, foreground=NOIR, font=("Segoe UI", 11, "bold")).pack(side="left")
        sans_coord = sum(1 for x in lieux.L.values() if x["type"] in ("numéro", "voie") and x["lat"] is None)

        def localiser():
            if not messagebox.askyesno("Localiser les adresses",
                                       f"{sans_coord} rues / numéros n'ont pas encore de coordonnées : sur la carte, ils sont "
                                       "mis au centre de leur commune.\n\nLes chercher sur le service public adresse.data.gouv.fr "
                                       "(internet ; seule l'adresse est envoyée, France seulement) et les enregistrer dans la base ?",
                                       parent=w):
                return
            w.config(cursor="watch")
            trouves, cherches = localiser_adresses(app.base, lieux, lambda t: (app.status.set("Localisation : " + t), w.update()))
            w.config(cursor="")
            app.data_changed()
            messagebox.showinfo("Localiser les adresses", f"{trouves} adresse(s) localisée(s) sur {cherches}.\n"
                                                          "Les autres restent au centre de leur commune.", parent=w)

        def creer():
            ch = filtrer()
            if not ch:
                messagebox.showinfo("Carte KML", "Aucun point avec ces choix.", parent=w)
                return
            nom = datetime.datetime.now().strftime("%Y%m%d") + "_carte"
            if len(cb_br.choisis()) < len(cb_br.v):
                nom += "_" + "_".join(re.sub(r"\W+", "", b.split("–")[-1]) for b in sorted(cb_br.choisis()))[:60]
            p = filedialog.asksaveasfilename(parent=w, title="Enregistrer la carte", defaultextension=".kml",
                                             initialdir=os.path.dirname(app.moteur.APPLI), initialfile=nom + ".kml",
                                             filetypes=[("KML (Google Earth)", "*.kml")])
            if not p:
                return
            lo, hi = sorted((de.get(), a.get()))
            placés, approx = ecrire_kml(p, ch, lieux, app, f"Généalogie — {lo}-{hi}", cb_br.choisis())
            if messagebox.askyesno("Carte KML", f"Carte créée : {placés} point(s)" +
                                   (f", dont {approx} placé(s) au centre de leur commune (adresse non localisée)" if approx else "") +
                                   f".\n\n{p}\n\nL'ouvrir maintenant (Google Earth) ?", parent=w):
                try:
                    os.startfile(p)
                except OSError:
                    messagebox.showinfo("Carte KML", "Aucun programme n'ouvre les .kml sur cet ordinateur : installe Google Earth, "
                                                     "ou importe le fichier dans Google My Maps (mymaps.google.com).", parent=w)

        ttk.Button(bas, text="✔ Créer la carte KML…", command=creer).pack(side="right")
        ttk.Button(bas, text="📍 Localiser les adresses (internet)…" + (f"  [{sans_coord}]" if sans_coord else ""),
                   command=localiser).pack(side="right", padx=8)
        maj()
        w.update_idletasks()
        w.geometry(f"+{app.winfo_rootx() + 60}+{app.winfo_rooty() + 60}")

    app.carte_kml = fenetre
    app.add_menu_command("Carte des lieux (KML, Google Earth)…", fenetre, menu="exporter")
    app.add_main_tab("🗺 Carte", lambda cadre: page_carte(app, cadre), groupe="arbre")
