# -*- coding: utf-8 -*-
"""Saisie d'un lieu par niveaux :

    numéro | voie | hameau, lieu-dit, hôpital | arrondissement | commune | département | pays | continent

Un lieu a toujours une échelle, et on sait dans quoi il se trouve. La première fois, on remplit ce qui est à droite ;
ensuite, dès qu'un niveau est reconnu, tout ce qui est à droite se remplit tout seul.

- Niveaux : la logique (sans fenêtre) : lire un lieu par niveaux, compléter à droite, enregistrer ;
- FenetreLieu : la fenêtre ; ouvrir_lieu / verifier_lieu : à appeler depuis les autres formulaires.
"""
import re
import tkinter as tk
from tkinter import ttk, messagebox

from donnees import cle

Suggestions = None      # donnée par genealogie.py (la petite liste sous les cases)

NIVEAUX = [("numero", "Numéro", 8), ("voie", "Voie (rue, place…)", 25), ("precis", "Hameau, lieu-dit, hôpital", 23),
           ("subdivision", "Arrondissement", 21), ("commune", "Commune", 21), ("departement", "Département", 18),
           ("pays", "Pays", 13), ("continent", "Continent", 13)]
ORDRE = [n for n, _, _ in NIVEAUX]
RANG = {n: k for k, n in enumerate(ORDRE)}
NIVEAU_DE = {"numéro": "numero", "voie": "voie", "arrondissement": "subdivision", "commune": "commune",
             "département": "departement", "région": "departement", "district": "departement", "pays": "pays",
             "continent": "continent"}      # tout le reste (hameau, hôpital, cimetière, camp…) = « precis »
TYPE_DE = {"numero": "numéro", "voie": "voie", "subdivision": "arrondissement", "commune": "commune",
           "departement": "département", "pays": "pays", "continent": "continent"}
TYPES_PRECIS = ["hameau / lieu-dit", "hôpital", "cimetière", "établissement", "camp"]

DEPTS = [x.split(" ", 1) for x in """01 Ain|02 Aisne|03 Allier|04 Alpes-de-Haute-Provence|05 Hautes-Alpes|06 Alpes-Maritimes|07 Ardèche|08 Ardennes|09 Ariège|10 Aube|11 Aude|12 Aveyron|13 Bouches-du-Rhône|14 Calvados|15 Cantal|16 Charente|17 Charente-Maritime|18 Cher|19 Corrèze|2A Corse-du-Sud|2B Haute-Corse|21 Côte-d'Or|22 Côtes-d'Armor|23 Creuse|24 Dordogne|25 Doubs|26 Drôme|27 Eure|28 Eure-et-Loir|29 Finistère|30 Gard|31 Haute-Garonne|32 Gers|33 Gironde|34 Hérault|35 Ille-et-Vilaine|36 Indre|37 Indre-et-Loire|38 Isère|39 Jura|40 Landes|41 Loir-et-Cher|42 Loire|43 Haute-Loire|44 Loire-Atlantique|45 Loiret|46 Lot|47 Lot-et-Garonne|48 Lozère|49 Maine-et-Loire|50 Manche|51 Marne|52 Haute-Marne|53 Mayenne|54 Meurthe-et-Moselle|55 Meuse|56 Morbihan|57 Moselle|58 Nièvre|59 Nord|60 Oise|61 Orne|62 Pas-de-Calais|63 Puy-de-Dôme|64 Pyrénées-Atlantiques|65 Hautes-Pyrénées|66 Pyrénées-Orientales|67 Bas-Rhin|68 Haut-Rhin|69 Rhône|70 Haute-Saône|71 Saône-et-Loire|72 Sarthe|73 Savoie|74 Haute-Savoie|75 Paris|76 Seine-Maritime|77 Seine-et-Marne|78 Yvelines|79 Deux-Sèvres|80 Somme|81 Tarn|82 Tarn-et-Garonne|83 Var|84 Vaucluse|85 Vendée|86 Vienne|87 Haute-Vienne|88 Vosges|89 Yonne|90 Territoire de Belfort|91 Essonne|92 Hauts-de-Seine|93 Seine-Saint-Denis|94 Val-de-Marne|95 Val-d'Oise|971 Guadeloupe|972 Martinique|973 Guyane|974 La Réunion|976 Mayotte""".split("|")]
CODE_DEPT = {c.lower(): n for c, n in DEPTS}
NOM_DEPT = {cle(n): n for _, n in DEPTS}

CONTINENTS = {
    "Europe": "Allemagne|Autriche|Belgique|Bulgarie|Danemark|Espagne|Estonie|Finlande|France|Grèce|Hongrie|Irlande|Islande|"
              "Italie|Lettonie|Lituanie|Luxembourg|Malte|Moldavie|Monaco|Norvège|Pays-Bas|Hollande|Pologne|Portugal|"
              "Roumanie|Royaume-Uni|Angleterre|Écosse|Russie|Serbie|Croatie|Slovénie|Slovaquie|Suède|Suisse|"
              "Tchécoslovaquie|Tchéquie|République tchèque|Ukraine|Biélorussie|Yougoslavie|Albanie|Bosnie|Bessarabie|"
              "Galicie|Prusse|Autriche-Hongrie|Andorre|Liechtenstein",
    "Afrique": "Algérie|Maroc|Tunisie|Égypte|Libye|Sénégal|Mali|Côte d'Ivoire|Cameroun|Madagascar|Congo|Gabon|"
               "Niger|Tchad|Bénin|Togo|Guinée|Mauritanie|Burkina Faso|Haute-Volta|Djibouti|Afrique du Sud|Éthiopie",
    "Asie et Proche-Orient": "Chine|Japon|Inde|Indochine|Viêt Nam|Vietnam|Cambodge|Laos|Turquie|Empire ottoman|"
                             "Palestine|Israël|Liban|Syrie|Iran|Perse|Irak|Arménie|Géorgie|Corée|Thaïlande",
    "Amériques": "États-Unis|USA|Canada|Mexique|Brésil|Argentine|Chili|Uruguay|Pérou|Colombie|"
                 "Venezuela|Cuba|Haïti",
    "Océanie": "Australie|Nouvelle-Zélande",
}
CONTINENT_DE = {cle(p): c for c, ps in CONTINENTS.items() for p in ps.split("|")}
NOM_PAYS = {cle(p): p for ps in CONTINENTS.values() for p in ps.split("|")}
NOM_CONTINENT = {cle(c): c for c in CONTINENTS}
NOM_CONTINENT.update({"asie": "Asie et Proche-Orient", "proche orient": "Asie et Proche-Orient", "amerique": "Amériques",
                      "amerique du nord": "Amériques", "amerique du sud": "Amériques"})

ARR = {1: "Louvre", 2: "Bourse", 3: "Temple", 4: "Hôtel-de-Ville", 5: "Panthéon", 6: "Luxembourg", 7: "Palais-Bourbon",
       8: "Élysée", 9: "Opéra", 10: "Entrepôt", 11: "Popincourt", 12: "Reuilly", 13: "Gobelins", 14: "Observatoire",
       15: "Vaugirard", 16: "Passy", 17: "Batignolles-Monceau", 18: "Buttes-Montmartre", 19: "Buttes-Chaumont", 20: "Ménilmontant"}
ABREV = {"r": "rue", "bd": "boulevard", "bld": "boulevard", "boul": "boulevard", "av": "avenue", "ave": "avenue",
         "imp": "impasse", "pge": "passage", "pl": "place", "sq": "square", "fg": "faubourg", "fbg": "faubourg",
         "st": "saint", "ste": "sainte", "ch": "chemin"}
RE_VOIE = re.compile(r"(?i)^(rue|r\.|avenue|av\.?|boulevard|bd|place|pl\.|impasse|passage|quai|chemin|route|all[ée]e|"
                     r"villa|square|faubourg|cit[ée]|cour|ruelle|sentier)\s")
RE_NUM = re.compile(r"(?i)^(\d+(?:\s*-\s*\d+)?\s*(?:bis|ter|quater|b)?)\b[\s,]+(.+)$")


def nom_arrondissement(t):
    """« paris 20 », « Paris 20e », « Paris 20 Ménilmontant » -> « Paris 20 Ménilmontant » (None si ce n'est pas ça)."""
    m = re.match(r"(?i)^\s*paris\s*0?(\d{1,2})\s*(?:e|er|è|eme|ème)?\b", t or "")
    n = int(m.group(1)) if m else 0
    return f"Paris {n:02d} {ARR[n]}" if n in ARR else None


def _cle_niv(niv, t):
    if niv == "voie":
        return " ".join(ABREV.get(m, m) for m in cle(re.sub(r"[.,]", " ", t or "")).split())
    if niv == "subdivision":
        t = nom_arrondissement(t) or t
    return cle(t)


def nom_propre(niv, t):
    """Le nom tel qu'il sera rangé : « 27 » -> « Eure », « paris 20 » -> « Paris 20 Ménilmontant »…"""
    t = re.sub(r"\s+", " ", t or "").strip(" ,;")
    if not t:
        return ""
    k = cle(t)
    if niv == "departement":
        t = CODE_DEPT.get(t.lower()) or NOM_DEPT.get(k) or t
    elif niv == "pays":
        t = NOM_PAYS.get(k) or t
    elif niv == "continent":
        t = NOM_CONTINENT.get(k) or t
    elif niv == "subdivision":
        t = nom_arrondissement(t) or t
    return t[:1].upper() + t[1:] if niv != "numero" else t


class Niveaux:
    """Tous les lieux de la base, lus par niveaux."""

    def __init__(self, base):
        self.base = base
        self.recharger()

    def recharger(self):
        self.L = {str(r["id"]): r for r in self.base.lire("lieux")}
        self.N = {str(k): v for k, v in self.base.noms_lieux().items()}
        self.C = {i: self._chaine(i) for i in self.L}
        self.par_nom = {n: i for i, n in self.N.items()}
        alias = {}
        for r in self.base.lire("lieux_noms"):
            alias.setdefault(str(r["lieu_id"]), []).append(r["nom"])
        self.cles = {}                                  # (niveau, nom sans accents) -> lieux
        for i, r in self.L.items():
            niv = self.niveau(i)
            for n in {_cle_niv(niv, x) for x in [r["nom"]] + alias.get(i, []) if x}:
                self.cles.setdefault((niv, n), []).append(i)

    def niveau(self, i):
        return NIVEAU_DE.get(self.L[i]["type"], "precis")

    def _chaine(self, i):
        """{niveau: nom} du lieu et de tout ce qui le contient (le continent est déduit du pays)."""
        d, vus = {}, set()
        while i in self.L and i not in vus:
            vus.add(i)
            d.setdefault(self.niveau(i), self.L[i]["nom"])
            i = str(self.L[i]["parent_id"] or "")
        if "pays" in d and "continent" not in d and cle(d["pays"]) in CONTINENT_DE:
            d["continent"] = CONTINENT_DE[cle(d["pays"])]
        return d

    def court(self, i):
        """Où chercher : la subdivision ou la commune ; sinon le lieu lui-même (« Finistère », « Auschwitz »)."""
        c = self.C[i]
        return c.get("subdivision") or c.get("commune") or self.L[i]["nom"]

    # ------------------------------------------------------------ compléter à droite
    def completer(self, niv, texte, droite=None):
        """Ce qu'on sait à droite de ce niveau. Plusieurs lieux possibles : seulement ce qu'ils ont en commun."""
        if niv == "numero" or not (texte or "").strip():
            return {}
        droite = {k: v for k, v in (droite or {}).items() if v and RANG[k] > RANG[niv]}
        ch = [self.C[i] for i in self.cles.get((niv, _cle_niv(niv, nom_propre(niv, texte))), [])]
        ch = [c for c in ch if all(k not in c or _cle_niv(k, c[k]) == _cle_niv(k, v) for k, v in droite.items())]
        if not ch:
            ch = [self._connu(niv, nom_propre(niv, texte))]
        return {k: v for k, v in ch[0].items() if RANG[k] > RANG[niv] and all(c.get(k) == v for c in ch)}

    @staticmethod
    def _connu(niv, nom):
        """Ce que l'appli sait sans la base : arrondissements de Paris, départements français, pays."""
        if niv == "subdivision" and nom_arrondissement(nom):
            return {"subdivision": nom, "commune": "Paris", "departement": "Paris", "pays": "France", "continent": "Europe"}
        if niv == "departement" and cle(nom) in NOM_DEPT:
            return {"departement": nom, "pays": "France", "continent": "Europe"}
        if niv == "pays" and cle(nom) in CONTINENT_DE:
            return {"pays": nom, "continent": CONTINENT_DE[cle(nom)]}
        return {}

    def propositions(self, niv):
        """{texte proposé: {niveau: nom}} pour la liste sous la case."""
        res = {self.N[i]: self.C[i] for i in self.L if self.niveau(i) == niv}
        if niv == "subdivision":
            for k in ARR:
                c = self._connu(niv, nom_arrondissement(f"Paris {k}"))
                res.setdefault(f"{c['subdivision']}, Paris, France", c)
        elif niv == "departement":
            for n in NOM_DEPT.values():
                res.setdefault(f"{n}, France", self._connu(niv, n))
        elif niv == "pays":
            for n in NOM_PAYS.values():
                res.setdefault(n, self._connu(niv, n))
        elif niv == "continent":
            for n in CONTINENTS:
                res.setdefault(n, {"continent": n})
        return res

    # ------------------------------------------------------------ enregistrer
    def verifier(self, v, type_precis=None):
        """Message si le lieu n'est pas assez précisé, sinon None."""
        a = lambda n: bool(v.get(n))
        if not any(v.values()):
            return "Remplis au moins un niveau."
        if a("numero") and not a("voie"):
            return "Un numéro tout seul ne dit rien : dans quelle voie ?"
        camp = a("precis") and type_precis == "camp"
        for n, lib in (("voie", "Cette voie"), ("precis", "Ce lieu"), ("subdivision", "Cet arrondissement")):
            if a(n) and not a("commune") and not (camp and not a("voie") and not a("subdivision")):
                return f"{lib} (« {v[n]} ») est dans quelle commune ?"
        if a("commune") and not a("pays"):
            return f"« {v['commune']} » est dans quel département et quel pays ?"
        if a("commune") and cle(v["pays"]) == "france" and not a("departement"):
            return f"« {v['commune']} » est dans quel département ?"
        if a("departement") and not a("pays"):
            return f"« {v['departement']} » est dans quel pays ?"
        if a("pays") and cle(v["pays"]) not in CONTINENT_DE and not a("continent"):
            return f"« {v['pays']} » est sur quel continent ?"
        return None

    def plan(self, valeurs, type_precis=None):
        """-> [(niveau, nom, id ou None s'il faut le créer)], du plus grand au plus petit."""
        v = {n: nom_propre(n, valeurs.get(n)) for n in ORDRE}
        res, parent, neuf = [], None, False
        for n in reversed(ORDRE):
            if not v[n]:
                continue
            if n == "continent" and v["pays"] and cle(v["pays"]) in CONTINENT_DE:
                continue                                # déduit du pays : rien à ranger
            trouve = None
            if not neuf:
                cand = [i for i in self.cles.get((n, _cle_niv(n, v[n])), []) if str(self.L[i]["parent_id"] or "") == (parent or "")]
                if n == "precis" and type_precis:
                    cand.sort(key=lambda i: self.L[i]["type"] != type_precis)
                trouve = cand[0] if cand else None
            res.append((n, self.L[trouve]["nom"] if trouve else v[n], trouve))
            parent, neuf = trouve, neuf or trouve is None
        return res

    def enregistrer(self, valeurs, type_precis=None):
        """-> id du lieu le plus précis (les niveaux qui manquent sont créés)."""
        propres = {n: nom_propre(n, valeurs.get(n)) for n in ORDRE}
        pb = self.verifier(propres, type_precis)
        if pb:
            raise ValueError(pb)
        parent = None
        for n, nom, i in self.plan(valeurs, type_precis):
            parent = i or str(self.base.creer_lieu(nom, TYPE_DE.get(n) or type_precis or TYPES_PRECIS[0], parent))
        self.recharger()
        return parent

    # ------------------------------------------------------------ texte libre -> niveaux
    def depuis_texte(self, texte):
        """Range au mieux un texte tapé (« 9 rue X, Brest », « Avignon », « Europe ») dans les niveaux."""
        t = re.sub(r"\s+", " ", texte or "").strip(" ,;")
        t = re.sub(r"^(.+?)\s*\(([^)]*)\)$", r"\1, \2", t)
        v, reste = {}, [p.strip() for p in t.split(",") if p.strip()]
        for n, connus in (("continent", NOM_CONTINENT), ("pays", NOM_PAYS), ("departement", NOM_DEPT)):
            if not reste:
                break
            p, k = reste[-1], cle(reste[-1])
            connu = k in connus or bool(self.cles.get((n, k)))
            if n == "departement" and len(reste) > 1:
                connu = connu or p.lower() in CODE_DEPT
            if n == "departement" and len(reste) == 1 and self.cles.get(("commune", k)):
                connu = False                           # « Paris » seul : la commune
            if connu:
                v[n] = nom_propre(n, reste.pop())
        if len(reste) > 1:
            reste = [p for p in reste if not re.fullmatch(r"\d{5}", p)] or reste     # code postal
        if reste and nom_arrondissement(reste[-1]):
            v["subdivision"] = nom_arrondissement(reste.pop())
        elif reste and not RE_VOIE.match(reste[-1]) and not re.match(r"^\d", reste[-1]):
            v["commune"] = nom_propre("commune", reste.pop())
        if reste:
            r = " ".join(reste)
            m = RE_NUM.match(r)
            if m:
                v["numero"], r = m.group(1).strip(), m.group(2)
            n = "voie" if m or RE_VOIE.match(r) else "precis"
            v[n] = nom_propre(n, r)
        for n in ORDRE:                                 # ce que chaque niveau sait de sa droite
            if v.get(n):
                for k, x in self.completer(n, v[n], v).items():
                    v.setdefault(k, x)
        return v


# ===================================================================== fenêtre
class FenetreLieu(tk.Toplevel):
    """Après fermeture : self.result = id du lieu, ou None si annulé."""
    NOIR, FOND = "#000000", "#ffffff"

    def __init__(self, parent, base, texte="", lieu_id=None, message=""):
        super().__init__(parent)
        self.title("Où est-ce ?")
        self.transient(parent)
        self.configure(background=self.FOND)
        self.result, self.niv, self.base = None, Niveaux(base), base
        self.auto = {}              # niveau rempli tout seul -> niveau qui l'a rempli
        self.e, self.vu, self.props, self.sug = {}, {}, {}, {}
        self.pret = False           # pas de liste ouverte toute seule à l'ouverture de la fenêtre
        lieu_id = str(lieu_id) if lieu_id else (base.trouver_lieu(texte) if texte else None)
        connu = lieu_id in self.niv.L
        v = dict(self.niv.C[lieu_id]) if connu else self.niv.depuis_texte(texte)
        typ = self.niv.L[lieu_id]["type"] if connu and self.niv.niveau(lieu_id) == "precis" else TYPES_PRECIS[0]

        lab = lambda p, t, **k: tk.Label(p, text=t, background=self.FOND, foreground=self.NOIR, justify="left", anchor="w",
                                         font=("Segoe UI", 10), **k)
        if message:
            m = lab(self, message, wraplength=1050)
            m.configure(font=("Segoe UI", 11, "bold"))
            m.pack(fill="x", padx=12, pady=(10, 0))
        lab(self, "Remplis ce que tu sais, du plus précis (à gauche) au plus grand (à droite). Dès qu'un niveau est reconnu, "
                  "tout ce qui est à droite se remplit tout seul.", wraplength=1050).pack(fill="x", padx=12, pady=(8, 4))
        g = tk.Frame(self, background=self.FOND)
        g.pack(fill="x", padx=12, pady=4)
        for k, (n, titre, larg) in enumerate(NIVEAUX):
            lab(g, titre).grid(row=0, column=k, sticky="w", padx=2)
            w = ttk.Entry(g, width=larg, font=("Segoe UI", 10))
            w.insert(0, v.get(n) or "")
            w.grid(row=1, column=k, sticky="ew", padx=2)
            g.columnconfigure(k, weight=larg)
            self.e[n], self.vu[n], self.props[n] = w, v.get(n) or "", self.niv.propositions(n)
            if n != "numero":                           # le numéro se tape, il n'est jamais proposé
                self.sug[n] = Suggestions(w, lambda n=n: self._propose(n), largeur=420)
            w.bind("<FocusIn>", lambda e, n=n: self._entre(n), add="+")
            w.bind("<<Suggestion>>", lambda e, n=n: self._choisi(n), add="+")
            w.bind("<FocusOut>", lambda e, n=n: self._quitte(n), add="+")
            w.bind("<KeyRelease>", lambda e: self._apercu(), add="+")
        self.typ = tk.StringVar(value=typ)
        lab(g, "c'est un :").grid(row=2, column=1, sticky="e", padx=2, pady=(4, 0))
        self.ctyp = ttk.Combobox(g, textvariable=self.typ, values=TYPES_PRECIS + ([typ] if typ not in TYPES_PRECIS else []),
                                 state="readonly", width=17)
        self.ctyp.grid(row=2, column=2, sticky="ew", padx=2, pady=(4, 0))
        self.ctyp.bind("<<ComboboxSelected>>", lambda e: self._apercu())
        # niveaux déjà déduits à l'ouverture : ils suivront si on corrige leur gauche
        rempli = [n for n in ORDRE if v.get(n)]
        for n in rempli:
            for k in self.niv.completer(n, v[n]):
                if v.get(k):
                    self.auto.setdefault(k, n)

        self.apercu = tk.StringVar()
        a = lab(self, "", wraplength=1050, textvariable=self.apercu)
        a.configure(font=("Segoe UI", 11))
        a.pack(fill="x", padx=12, pady=8)
        b = tk.Frame(self, background=self.FOND)
        b.pack(fill="x", padx=12, pady=(0, 12))
        ttk.Button(b, text="Enregistrer ce lieu", command=self.ok).pack(side="right")
        ttk.Button(b, text="Annuler", command=self.destroy).pack(side="right", padx=6)
        ttk.Button(b, text="Je ne sais pas où c'est", command=self.non_situe).pack(side="left")
        self.bind("<Return>", lambda e: self.ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self._apercu()
        # curseur sur le premier niveau à remplir, à droite de ce qui est connu
        vide = next((n for n in ("commune", "departement", "pays", "continent") if rempli and not v.get(n)
                     and RANG[n] > RANG[rempli[0]]), rempli[0] if rempli else "commune")
        self.e[vide].focus_set()
        self.after(400, lambda: setattr(self, "pret", True))

    # ---- remplissage
    def valeurs(self):
        return {n: w.get().strip() for n, w in self.e.items()}

    def _propose(self, n):
        """Les lieux connus de ce niveau qui vont avec ce qui est déjà écrit à droite."""
        v = self.valeurs()
        droite = {k: _cle_niv(k, v[k]) for k in ORDRE[RANG[n] + 1:] if v[k] and k not in self.auto}
        res = [t for t, c in self.props[n].items() if all(k not in c or _cle_niv(k, c[k]) == x for k, x in droite.items())]
        res.sort(key=cle)
        return res

    def _entre(self, n):
        """On arrive dans une case vide : la liste s'ouvre toute seule, comme dans un formulaire."""
        if self.pret and n in ("voie", "commune", "departement", "pays", "continent") and not self.e[n].get().strip():
            res = self._propose(n)[:40]
            if res:
                self.sug[n]._montrer(res)

    def _mettre(self, n, t):
        self.e[n].delete(0, "end")
        self.e[n].insert(0, t or "")
        self.vu[n] = t or ""

    def _choisi(self, n):
        """Un lieu pris dans la liste : son nom ici, et tout ce qui le contient à droite."""
        c = self.props[n].get(self.e[n].get().strip())
        if c:
            self._mettre(n, c.get(n))
            self.auto.pop(n, None)
            for k in ORDRE[RANG[n] + 1:]:
                self._mettre(k, c.get(k))
                self.auto[k] = n
            if n == "precis":
                i = next((i for i, x in self.niv.C.items() if x is c), None)
                if i:
                    self.typ.set(self.niv.L[i]["type"])
        self._apercu()

    def _quitte(self, n):
        t = self.e[n].get().strip()
        if t == self.vu[n]:
            return
        self._mettre(n, nom_propre(n, t))
        self.auto.pop(n, None)
        # ce qui avait été rempli par ce niveau (ou un plus précis) est à refaire
        suit = {k for k in ORDRE[RANG[n] + 1:] if k in self.auto and RANG[self.auto[k]] <= RANG[n]}
        v = self.valeurs()
        su = self.niv.completer(n, t, {k: x for k, x in v.items() if k not in suit}) if n != "numero" else {}
        if n != "numero":
            for k in ORDRE[RANG[n] + 1:]:
                if k in su and (k in suit or not v[k]):
                    self._mettre(k, su[k])
                    self.auto[k] = n
                elif k in suit and t:
                    self._mettre(k, "")
                    self.auto.pop(k, None)
        self._apercu()

    def _apercu(self):
        v = self.valeurs()
        if not any(v.values()):
            return self.apercu.set("")
        pb = self.niv.verifier({n: nom_propre(n, x) for n, x in v.items()}, self.typ.get())
        if pb:
            return self.apercu.set("➜  " + pb)
        p = self.niv.plan(v, self.typ.get())
        neufs = [nom for _, nom, i in p if not i]
        noms = [nom for n, nom, _ in reversed(p) if not (n == "commune" and v["subdivision"])]   # « Paris 20 » suffit
        self.apercu.set("➜  " + ", ".join(noms) + "\n" +
                        ("     nouveau, sera ajouté : " + ", ".join(reversed(neufs)) if neufs else "     déjà dans la base"))

    # ---- fin
    def ok(self):
        for n in reversed(ORDRE):                       # la case où est encore le curseur
            self._quitte(n)
        try:
            self.result = self.niv.enregistrer(self.valeurs(), self.typ.get())
        except ValueError as e:
            return messagebox.showinfo("Il manque quelque chose", str(e), parent=self)
        self.destroy()

    def non_situe(self):
        v = self.valeurs()
        nom = next((v[n] for n in ORDRE if v[n]), "")
        if not nom:
            return messagebox.showinfo("Lieu", "Écris au moins le nom.", parent=self)
        if messagebox.askyesno("Lieu non situé", f"Garder « {nom} » dans les « lieux non situés » ?\n\n"
                               "Tu pourras le situer plus tard : onglet Lieux, bouton « Situer… ».", parent=self):
            self.result = str(self.base.creer_lieu(nom, "lieu non situé"))
            self.destroy()


def ouvrir_lieu(parent, base, texte="", lieu_id=None, message=""):
    """Ouvre la fenêtre et attend -> id du lieu ou None."""
    parent = parent.winfo_toplevel()
    f = FenetreLieu(parent, base, texte, lieu_id, message)
    f.grab_set()
    f.wait_window()
    if isinstance(parent, tk.Toplevel) and parent.winfo_exists():
        parent.grab_set()                               # la fenêtre du dessous reprend la main
    return f.result


def nom_complet(base, lieu_id):
    return {str(k): v for k, v in base.noms_lieux().items()}.get(str(lieu_id), "")


def verifier_lieu(parent, base, texte):
    """Texte d'une case « lieu » au moment d'enregistrer -> nom complet du lieu, ou None si on a annulé.
    Lieu connu : rien à demander. Lieu inconnu : on demande où il se trouve, au lieu de le créer sans rien savoir."""
    if not (texte or "").strip("? "):
        return texte or ""
    i = base.trouver_lieu(texte) or ouvrir_lieu(parent, base, texte, message=f"« {texte} » n'est pas encore connu : où est-ce ?")
    return nom_complet(base, i) if i else None


def bouton_lieu(parent, entree, base):
    """Petit bouton à côté d'une case « lieu » : ouvre la fenêtre par niveaux."""
    def go():
        i = ouvrir_lieu(entree, base, entree.get().strip())
        if i:
            entree.delete(0, "end")
            entree.insert(0, nom_complet(base, i))
    return ttk.Button(parent, text="📍 Préciser…", command=go)
