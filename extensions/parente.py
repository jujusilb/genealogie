# -*- coding: utf-8 -*-
"""
Extension : Parenté.
Choisis deux personnes, appuie sur « Parenté » : l'appli trouve le chemin le plus court entre elles
(liens de sang, mariages, parents d'un même enfant) et l'explique pas à pas, en français.
Ex. « Pierre est le frère de Marie. Marie est la 2x arrière-grand-mère de Léa. Paul est le mari de Léa. »
"""
import heapq
import re
import tkinter as tk
from tkinter import ttk, messagebox

EXTENSION = {
    "nom": "Parenté",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Explique le lien de parenté entre deux personnes (mère, oncle, cousin, 2x arrière-grand-père…).",
}

NOIR = "#000000"


# ===================================================================== le calcul (sans interface)
class Parente:
    def __init__(self, m):
        self.m = m

    def f(self, pid):
        return (self.m.P.get(pid) or {}).get("sexe") == "F"

    def nom(self, pid):
        p = self.m.P[pid]
        return f"{(p['prenoms'] or '').strip()} {(p['nom'] or '').strip().upper()}".strip()

    # ---- graphe : parent (monter), enfant (descendre), conjoint, co-parent (un enfant ensemble, sans mariage noté)
    def voisins(self, pid):
        m = self.m
        p = m.P[pid]
        for par in (p["pere_id"], p["mere_id"]):
            if par in m.P:
                yield par, "monte", 1.0
        for c in p["enfants"]:
            if c in m.P:
                yield c, "descend", 1.0
        conj = set()
        for _, o in p["unions"]:
            if o in m.P:
                conj.add(o)
                yield o, "conjoint", 1.9
        for c in p["enfants"]:
            for o in (m.P[c]["pere_id"], m.P[c]["mere_id"]):
                if o in m.P and o != pid and o not in conj:
                    conj.add(o)
                    yield o, "coparent", 1.9

    def chemin(self, a, b):
        """Plus court chemin (Dijkstra) : les liens de sang coûtent moins cher que les mariages."""
        dist, prev = {a: 0}, {}
        tas = [(0, a)]
        while tas:
            d, x = heapq.heappop(tas)
            if x == b:
                break
            if d > dist.get(x, 1e9):
                continue
            for y, t, c in self.voisins(x):
                nd = d + c
                if nd < dist.get(y, 1e9) - 1e-9:
                    dist[y], prev[y] = nd, (x, t)
                    heapq.heappush(tas, (nd, y))
        if b not in dist:
            return None
        l, x = [], b
        while x != a:
            px, t = prev[x]
            l.append((px, t, x))
            x = px
        return list(reversed(l))

    # ---- les mots
    def ascendant(self, n, fem):
        """X est le/la … de Y, X étant n générations au-dessus."""
        if n == 1:
            return "la mère" if fem else "le père"
        base = "grand-mère" if fem else "grand-père"
        if n == 2:
            return "la " + base if fem else "le " + base
        if n == 3:
            return ("l'arrière-" + base)
        if n == 4:
            return ("l'arrière-arrière-" + base) + " (2x arrière)"
        return f"{'la' if fem else 'le'} {n - 2}x arrière-{base}"

    def descendant(self, n, fem):
        if n == 1:
            return "la fille" if fem else "le fils"
        base = "petite-fille" if fem else "petit-fils"
        if n == 2:
            return ("la " if fem else "le ") + base
        if n == 3:
            return "l'arrière-" + base
        if n == 4:
            return "l'arrière-arrière-" + base + " (2x arrière)"
        return f"{'la' if fem else 'le'} {n - 2}x arrière-{base}"

    def collateral(self, u, d, fem, demi):
        """X monte de u générations jusqu'à l'ancêtre commun, Y en descend de d."""
        le = "la " if fem else "le "
        if u == 1 and d == 1:
            return le + ("demi-" if demi else "") + ("sœur" if fem else "frère")
        if u == 1:  # oncle / tante
            mot = "tante" if fem else "oncle"
            if d == 2:
                return le + mot
            if d == 3:
                return le + "grand-" + mot
            return f"{le}{d - 3}x arrière-grand-{mot}"
        if d == 1:  # neveu / nièce
            mot = "nièce" if fem else "neveu"
            if u == 2:
                return le + mot
            if u == 3:
                return le + ("petite-" if fem else "petit-") + mot
            return f"{le}{u - 3}x arrière-{'petite-' if fem else 'petit-'}{mot}"
        cous = "cousine" if fem else "cousin"
        g = min(u, d)
        if (u, d) == (3, 2):  # enfant d'un cousin germain du parent… vu d'en bas
            return le + ("petite-cousine" if fem else "petit-cousin") + f" ({'nièce' if fem else 'neveu'} à la mode de Bretagne)"
        if (u, d) == (2, 3):  # cousin germain d'un parent
            return le + ("grande-cousine" if fem else "grand-cousin") + f" ({'tante' if fem else 'oncle'} à la mode de Bretagne)"
        if u == d:
            if g == 2:
                return f"{le}{cous} germain{'e' if fem else ''} (1er degré)"
            if g == 3:
                return f"{le}{cous} issu{'e' if fem else ''} de germain (2e degré)"
            return f"{le}{cous} au {g - 1}e degré"
        ecart = abs(u - d)
        degre = "germain" + ("e" if fem else "") if g == 2 else f"au {g - 1}e degré"
        return f"{le}{cous} {degre}, à {ecart} génération{'s' if ecart > 1 else ''} d'écart"

    def conjoint(self, x, y):
        """mot pour « x est le … de y »"""
        if self.m.P[x]["sexe"] == "F":
            return "la femme"
        if self.m.P[x]["sexe"] == "H":
            return "le mari"
        return "le conjoint"

    @staticmethod
    def de(nom):
        return ("d'" if nom[:1].lower() in "aeiouyàâéèêëîïôöùûh" else "de ") + nom

    @staticmethod
    def elision(s):
        return re.sub(r"\b(le|la) (?=[aeiouyàâéèêîôûAEIOUYÉ])", "l'", s)

    def demi(self, a, b):
        pa, pb = self.m.P[a], self.m.P[b]
        commun = {pa["pere_id"], pa["mere_id"]} & {pb["pere_id"], pb["mere_id"]} - {None, ""}
        return len(commun) == 1

    # ---- l'explication
    def expliquer(self, a, b):
        if a == b:
            return ["C'est la même personne !"], None
        ch = self.chemin(a, b)
        if ch is None:
            return [f"Aucun lien trouvé entre {self.nom(a)} et {self.nom(b)} dans l'arbre."], None
        phrases = []
        # découpe en morceaux de sang (monte* descend*) séparés par les mariages
        morceaux, cur = [], []
        for (x, t, y) in ch:
            if t in ("conjoint", "coparent"):
                if cur:
                    morceaux.append(("sang", cur))
                    cur = []
                morceaux.append((t, [(x, t, y)]))
            else:
                if cur and cur[-1][1] == "descend" and t == "monte":
                    morceaux.append(("sang", cur))
                    cur = []
                cur.append((x, t, y))
        if cur:
            morceaux.append(("sang", cur))
        for genre, pas in morceaux:
            if genre == "conjoint":
                x, _, y = pas[0]
                phrases.append(f"{self.nom(y)} est {self.conjoint(y, x)} {self.de(self.nom(x))}.")
                continue
            if genre == "coparent":
                x, _, y = pas[0]
                enf = [c for c in self.m.P[x]["enfants"] if y in (self.m.P[c]["pere_id"], self.m.P[c]["mere_id"])]
                phrases.append(f"{self.nom(y)} et {self.nom(x)} ont eu ensemble "
                               + ("un enfant" if len(enf) == 1 else f"{len(enf)} enfants") + " (" + ", ".join(self.nom(c) for c in enf) + ").")
                continue
            x0, y0 = pas[0][0], pas[-1][2]
            u = sum(1 for p in pas if p[1] == "monte")
            d = len(pas) - u
            fx = self.f(x0)
            if d == 0:
                phrases.append(f"{self.nom(x0)} est {self.descendant(u, fx)} {self.de(self.nom(y0))}.")
            elif u == 0:
                phrases.append(f"{self.nom(x0)} est {self.ascendant(d, fx)} {self.de(self.nom(y0))}.")
            else:
                # à ta façon : on passe par le frère / la sœur de la lignée
                noeuds = [pas[0][0]] + [p[2] for p in pas]
                A = noeuds[u - 1]          # l'ancêtre de X juste sous l'ancêtre commun (ou X lui-même)
                S = noeuds[u + 1]          # l'enfant de l'ancêtre commun du côté de Y
                if u > 1:
                    phrases.append(f"{self.nom(x0)} est {self.descendant(u - 1, fx)} {self.de(self.nom(A))}.")
                phrases.append(f"{self.nom(A)} est {self.collateral(1, 1, self.f(A), self.demi(A, S))} {self.de(self.nom(S))}.")
                if d > 1:
                    phrases.append(f"{self.nom(S)} est {self.ascendant(d - 1, self.f(S))} {self.de(self.nom(y0))}.")
        # résumé (seulement s'il n'y a que du sang)
        resume = None
        if all(g == "sang" for g, _ in morceaux) and len(morceaux) == 1:
            pas = morceaux[0][1]
            u = sum(1 for p in pas if p[1] == "monte")
            d = len(pas) - u
            fa = self.f(a)
            if d == 0:
                mot = self.descendant(u, fa)
            elif u == 0:
                mot = self.ascendant(d, fa)
            else:
                mot = self.collateral(u, d, fa, u == 1 and d == 1 and self.demi(a, b))
            resume = f"{self.nom(a)} est {mot} {self.de(self.nom(b))}."
        else:  # belle-famille simple
            sig = tuple(t if t != "coparent" else "conjoint" for _, t, _ in ch)
            fa = self.f(a)
            mot = {("conjoint", "monte"): "la belle-fille" if fa else "le gendre",
                   ("descend", "conjoint"): "la belle-mère" if fa else "le beau-père",
                   ("conjoint", "monte", "descend"): "la belle-sœur" if fa else "le beau-frère",
                   ("monte", "descend", "conjoint"): "la belle-sœur" if fa else "le beau-frère",
                   ("conjoint", "monte", "monte"): "la petite-belle-fille" if fa else "le petit-gendre",
                   }.get(sig)
            if mot:
                resume = f"{self.nom(a)} est {mot} {self.de(self.nom(b))}."
        phrases = [self.elision(x) for x in phrases]
        return phrases, (self.elision(resume) if resume else None)


# ===================================================================== l'onglet
class Ext:
    def __init__(self, app):
        self.app = app
        self.ids = [None, None]

    def build(self, fr):
        fr.configure(padding=10)
        tk.Label(fr, text="Lien de parenté entre deux personnes", font=("Segoe UI", 14, "bold"), fg=NOIR).pack(anchor="w")
        self.lab = []
        for i in range(2):
            l = ttk.Frame(fr)
            l.pack(fill="x", pady=4)
            tk.Label(l, text=f"Personne {i + 1} :", font=("Segoe UI", 11, "bold"), fg=NOIR, width=11, anchor="w").pack(side="left")
            v = tk.StringVar(value="(personne non choisie)")
            tk.Label(l, textvariable=v, font=("Segoe UI", 11), fg=NOIR, width=46, anchor="w", relief="groove", padx=6).pack(side="left")
            ttk.Button(l, text="Choisir…", command=lambda i=i: self.choisir(i)).pack(side="left", padx=4)
            ttk.Button(l, text="← celle affichée dans « Personnes »", command=lambda i=i: self.prendre(i)).pack(side="left")
            self.lab.append(v)
        b = ttk.Frame(fr)
        b.pack(fill="x", pady=8)
        tk.Button(b, text="🔗  Parenté", font=("Segoe UI", 12, "bold"), fg=NOIR, bg="#dfe9f7", activebackground="#c5d8f2",
                  padx=16, command=self.calculer).pack(side="left")
        ttk.Button(b, text="⇄ Inverser", command=self.inverser).pack(side="left", padx=8)
        ttk.Button(b, text="🔊 Lire à voix haute", command=self.lire).pack(side="left")
        self.txt = tk.Text(fr, wrap="word", font=("Georgia", 13), fg=NOIR, bg="#fffdf6", padx=14, pady=10, spacing1=4, spacing3=4)
        self.txt.pack(fill="both", expand=True)
        self.txt.tag_configure("resume", font=("Georgia", 14, "bold"), foreground=NOIR)
        self.txt.tag_configure("etape", foreground=NOIR)
        self.txt.tag_configure("petit", font=("Segoe UI", 10), foreground=NOIR)
        # personne 1 = celle affichée dans « Personnes » (tant qu'on n'en a pas choisi une autre)
        if self.app.cur in self.app.m.P:
            self.poser(0, self.app.cur)
        self.app.on("person_selected", lambda pid: (self.ids[1] is None and pid in self.app.m.P) and self.poser(0, pid))

    def choisir(self, i):
        r = self.app.ChoixPersonne(self.app, self.app.m, f"Personne {i + 1}", nouveau=False).result
        if r and r in self.app.m.P:
            self.poser(i, r)

    def prendre(self, i):
        if self.app.cur in self.app.m.P:
            self.poser(i, self.app.cur)
        else:
            self.app.rien_choisi("une personne dans la page « Personnes »")

    def poser(self, i, pid):
        self.ids[i] = pid
        self.lab[i].set(f"{self.app.m.nom(pid)}  ({self.app.m.vie(pid) or '?'})")

    def inverser(self):
        a, b = self.ids
        for i, pid in enumerate((b, a)):
            if pid:
                self.poser(i, pid)
        self.calculer()

    def calculer(self):
        a, b = self.ids
        if not (a and b):
            messagebox.showinfo("Parenté", "Choisis d'abord les deux personnes.")
            return
        phrases, resume = Parente(self.app.m).expliquer(a, b)
        self.txt.delete("1.0", "end")
        if resume:
            self.txt.insert("end", "En résumé : " + resume + "\n\n", "resume")
        if len(phrases) > 1 or not resume:
            self.txt.insert("end", "Le chemin, étape par étape :\n" if resume else "", "petit")
            for k, s in enumerate(phrases, 1):
                self.txt.insert("end", f"{k}. {s}\n", "etape")

    def lire(self):
        t = self.txt.get("1.0", "end").strip()
        v = getattr(self.app, "voix", None)
        if not t:
            messagebox.showinfo("Parenté", "Cherche d'abord la parenté (bouton « Parenté ») : c'est ce texte qui sera lu.")
            return
        if t and v:
            import re
            t = re.sub(r"\(2x arrière\)", "", t)
            t = re.sub(r"(\d+)x arrière", r"\1 fois arrière", t)
            v.parler(t, getattr(self.app, "vitesse", tk.IntVar(value=0)).get())


def setup(app):
    ext = Ext(app)
    app.add_main_tab("🔗 Parenté", ext.build, groupe="arbre")
    app.parente = ext
