# -*- coding: utf-8 -*-
"""Extension « Événements » : bouton « ➕ Ajouter un événement » avec 60 événements (signalement, communion, diplôme, service
militaire, médailles, mort pour la France…). On choisit l'événement, seules ses cases apparaissent, avec l'autocomplétion
(lieux, métiers, personnes). Cases propres à chaque événement : table faits_details ; réglables par « ⚙ Cases… ».
Sans cette extension, l'appli garde son formulaire simple « Ajouter un renseignement »."""
import re, json
import saisie_lieux
import tkinter as tk
from tkinter import ttk, messagebox

EXTENSION = {
    "nom": "Événements (60 types, cases selon l'événement)",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Bouton « Ajouter un événement » : communion, diplôme, service militaire, médailles, mort pour la France… "
                   "Chaque événement a ses propres cases (le, à, parrain, régiment, convoi n°…), avec autocomplétion.",
}

# ===== événements : les cases de chaque type
# Une case = (clé, libellé, genre[, choix]).
# Clés « date », « lieu », « adresse », « detail », « age », « source » = colonnes de la table faits ;
# toute autre clé va dans la table faits_details (une ligne par case remplie).
# Genres : date, lieu, texte, long, metier, personne, personnes (plusieurs, séparées par « ; »), choix, ouinon.
# Une case « personne » qui désigne quelqu'un de la base crée une participation (rôle = ROLES_CASES ou le libellé).
COLONNES_FAIT = ("date", "lieu", "adresse", "detail", "age", "source")
ROLES_CASES = {"declarant": "déclarant", "parrain": "parrain", "marraine": "marraine", "temoins": "témoin",
               "officier": "officier de l'état civil"}
_LE, _A = ("date", "le", "date"), ("lieu", "à", "lieu")
_DE, _FIN = ("date", "du (début)", "date"), ("fin", "au (fin)", "date")
_ADR, _NOTAIRE = ("adresse", "adresse / précision", "texte"), ("notaire", "notaire", "texte")
_TEMOINS = ("temoins", "témoins", "personnes")
RELIGIONS = ["catholique", "protestante", "juive", "orthodoxe", "musulmane", "sans religion"]
MEDAILLES = ["Légion d'honneur", "Médaille militaire", "Croix de guerre 1914-1918", "Croix de guerre 1939-1945",
             "Croix du combattant", "Croix du combattant volontaire", "Médaille de la Résistance", "Médaille des évadés",
             "Médaille interalliée de la Victoire", "Médaille commémorative 1914-1918", "Médaille des blessés",
             "Médaille du travail", "Médaille de la famille française", "Palmes académiques", "Mérite agricole"]
EVENEMENTS = [  # (rubrique, [(type, concerne_le_couple, cases)])
    ("Naissance et enfance", [
        ("Naissance", False, [_LE, _A, ("heure", "heure", "texte"), ("declarant", "déclarant", "personne"), _TEMOINS]),
        ("Baptême", False, [_LE, ("lieu", "à (église / paroisse)", "lieu"), ("parrain", "parrain", "personne"),
                            ("marraine", "marraine", "personne"), ("celebrant", "prêtre", "texte")]),
        ("Ondoiement", False, [_LE, _A, ("par", "ondoyé par", "texte")]),
        ("Reconnaissance", False, [_LE, _A, ("par", "reconnu par", "personne")]),
        ("Légitimation", False, [_LE, _A, ("mariage", "par le mariage de", "texte")]),
        ("Adoption", False, [_LE, _A, ("par", "adopté par", "personne"), ("jugement", "jugement / tribunal", "texte")]),
        ("Mise en nourrice", False, [_DE, _FIN, ("chez", "chez (nourrice)", "texte"), _A]),
        ("Enfant trouvé / abandonné", False, [_LE, _A, ("hospice", "hospice / hôpital", "texte"),
                                              ("matricule", "n° matricule", "texte")]),
    ]),
    ("Religion", [
        ("Première communion", False, [_LE, ("lieu", "à (paroisse)", "lieu")]),
        ("Confirmation", False, [_LE, _A, ("eveque", "par (évêque)", "texte"), ("parrain", "parrain / marraine", "personne")]),
        ("Bar / Bat mitzvah", False, [_LE, ("lieu", "à (synagogue)", "lieu")]),
        ("Circoncision", False, [_LE, _A, ("mohel", "par (mohel)", "texte")]),
        ("Entrée en religion / vœux", False, [_LE, _A, ("ordre", "ordre / congrégation", "texte"),
                                              ("nom_religion", "nom en religion", "texte")]),
        ("Conversion", False, [_LE, _A, ("de", "de (religion)", "choix", RELIGIONS), ("vers", "vers (religion)", "choix", RELIGIONS)]),
    ]),
    ("Études et métier", [
        ("Scolarité", False, [_DE, _FIN, ("ecole", "école", "texte"), _A]),
        ("Diplôme", False, [_LE, ("diplome", "diplôme", "choix", ["Certificat d'études", "Brevet", "Brevet supérieur", "CAP",
                                                                  "Baccalauréat", "Licence", "Doctorat"]),
                            _A, ("mention", "mention", "texte")]),
        ("Apprentissage", False, [_DE, _FIN, ("metier", "métier appris", "metier"), ("chez", "chez (maître)", "texte"), _A]),
        ("Métier", False, [("detail", "métier", "metier"), ("date", "au (date)", "date"), _A,
                           ("employeur", "employeur", "texte"), _ADR]),
        ("Changement de métier", False, [_LE, ("nouveau", "nouveau métier", "metier"), ("ancien", "ancien métier", "metier"), _A]),
        ("Fonction / mandat", False, [("fonction", "fonction", "choix", ["maire", "adjoint au maire", "officier de l'état civil",
                                                                          "conseiller municipal", "conseiller général", "député",
                                                                          "garde champêtre", "instituteur", "curé"]),
                                      _DE, _FIN, _A]),
        ("Retraite", False, [_LE, ("de", "de (quel métier)", "metier"), _A]),
    ]),
    ("Domicile et migrations", [
        ("Domicile", False, [_ADR, _A, ("date", "connu le / à partir du", "date"), _FIN]),
        ("Domicile du couple", True, [_ADR, _A, ("date", "connu le / à partir du", "date"), _FIN]),
        ("Recensement", False, [("date", "année", "date"), _A, _ADR, ("metier", "métier noté", "metier"),
                                ("foyer", "foyer (avec qui)", "long")]),
        ("Émigration", False, [_LE, ("lieu", "départ de", "lieu"), ("vers", "vers", "lieu"), ("navire", "navire / moyen", "texte")]),
        ("Arrivée", False, [_LE, _A, ("venant", "venant de", "lieu"), ("navire", "navire / moyen", "texte")]),
        ("Naturalisation", False, [_LE, ("decret", "décret n°", "texte"), ("jo", "Journal officiel du", "date"), _A]),
        ("Passeport / laissez-passer", False, [_LE, ("lieu", "délivré à", "lieu"), ("numero", "n°", "texte")]),
    ]),
    ("Couple", [
        ("Fiançailles", True, [_LE, _A]),
        ("Publication des bans", True, [_LE, _A]),
        ("Contrat de mariage", True, [_LE, _NOTAIRE, _A]),
        ("Mariage", True, [_LE, _A, ("officier", "officier de l'état civil", "personne"), _TEMOINS]),
        ("Mariage religieux", True, [_LE, ("lieu", "à (église / synagogue)", "lieu"), ("celebrant", "célébrant", "texte"), _TEMOINS]),
        ("Divorce", True, [_LE, ("lieu", "à (tribunal)", "lieu"), ("jugement", "jugement", "texte")]),
        ("Séparation de corps", True, [_LE, ("lieu", "à (tribunal)", "lieu")]),
        ("Veuvage", False, [_LE, ("conjoint", "conjoint décédé", "personne")]),
    ]),
    ("Armée et guerres", [
        ("Conscription", False, [("classe", "classe", "texte"), ("lieu", "bureau de recrutement", "lieu"),
                                 ("matricule", "n° matricule", "texte"), _LE]),
        ("Service militaire", False, [_DE, _FIN, ("regiment", "régiment", "texte"), ("grade", "grade", "texte"),
                                      ("matricule", "n° matricule", "texte")]),
        ("Militaire", False, [_LE, _A, ("regiment", "régiment / unité", "texte")]),
        ("Campagne / mobilisation", False, [_DE, _FIN, ("ou", "où (front, pays)", "texte"), ("regiment", "unité", "texte")]),
        ("Blessure", False, [_LE, _A, ("nature", "nature", "texte")]),
        ("Décoration / médaille", False, [("medaille", "laquelle", "choix", MEDAILLES), _LE, ("decret", "décret / JO", "texte")]),
        ("Médaille militaire", False, [_LE, ("decret", "décret / JO", "texte"), ("citation", "citation", "long")]),
        ("Croix de guerre", False, [_LE, ("guerre", "guerre", "choix", ["1914-1918", "1939-1945", "TOE"]),
                                    ("etoile", "étoile / palme", "choix", ["étoile de bronze", "étoile d'argent",
                                                                          "étoile de vermeil", "palme"]),
                                    ("citation", "citation", "long")]),
        ("Légion d'honneur", False, [_LE, ("grade", "grade", "choix", ["chevalier", "officier", "commandeur", "grand officier",
                                                                       "grand-croix"]),
                                     ("dossier", "dossier (base Léonore)", "texte")]),
        ("Prisonnier de guerre", False, [_DE, _FIN, ("camp", "camp", "texte"), _A]),
        ("Déportation", False, [_LE, ("lieu", "de (départ)", "lieu"), ("vers", "vers (camp)", "lieu"), ("convoi", "convoi n°", "texte")]),
        ("Résistance / internement", False, [_DE, _FIN, _A, ("reseau", "réseau / camp", "texte")]),
        ("Mort pour la France", False, [_LE, _A, ("mention", "mention (où elle est écrite)", "texte")]),
    ]),
    ("Fin de vie", [
        ("Décès", False, [_LE, _A, ("heure", "heure", "texte"), ("age", "âge", "texte"), ("cause", "cause", "texte"),
                          ("mpf", "mort pour la France", "ouinon"), ("declarant", "déclarant", "personne"), _TEMOINS]),
        ("Inhumation", False, [_LE, ("lieu", "cimetière (commune)", "lieu"), ("adresse", "carré / tombe", "texte")]),
        ("Crémation", False, [_LE, _A]),
        ("Testament", False, [_LE, _NOTAIRE, _A]),
        ("Succession / inventaire après décès", False, [_LE, _NOTAIRE, _A]),
    ]),
    ("Travail et vie civile", [
        ("Médaille du travail", False, [_LE, ("echelon", "échelon", "choix", ["argent (20 ans)", "vermeil (30 ans)", "or (35 ans)",
                                                                          "grand or (40 ans)"]),
                                        ("employeur", "entreprise", "texte")]),
        ("Achat / vente de bien", False, [_LE, ("bien", "bien", "texte"), ("prix", "prix", "texte"), _NOTAIRE, _A]),
        ("Procès / condamnation", False, [_LE, ("tribunal", "tribunal", "texte"), ("motif", "motif", "texte"), ("peine", "peine", "texte")]),
    ]),
    ("Autres", [
        ("Signalement", False, [("date", "le (date du document)", "date"),
                                ("document", "relevé sur", "choix", ["fiche matricule", "passeport", "carte d'identité",
                                                                     "laissez-passer", "registre d'écrou", "fiche de camp",
                                                                     "dossier de naturalisation"]),
                                ("taille", "taille", "texte"),
                                ("cheveux", "cheveux", "choix", ["noirs", "bruns", "châtains", "châtain foncé", "châtain clair",
                                                                 "blonds", "roux", "gris", "blancs"]),
                                ("sourcils", "sourcils", "texte"),
                                ("yeux", "yeux", "choix", ["noirs", "marrons", "bruns", "gris", "bleus", "verts", "roux"]),
                                ("front", "front", "texte"), ("nez", "nez", "texte"), ("bouche", "bouche", "texte"),
                                ("menton", "menton", "texte"), ("visage", "visage", "texte"), ("teint", "teint", "texte"),
                                ("marques", "marques particulières", "long")]),
        ("Événement", False, [_LE, _A, _ADR]),
        ("Note", False, []),
    ]),
]
CASES_FIN = [("detail", "note", "long"), ("age", "âge (sur l'acte)", "texte"), ("source", "source (où je l'ai trouvé)", "texte")]
GENRES_CASES = ("date", "lieu", "texte", "long", "metier", "personne", "personnes", "choix", "ouinon")
EV = {t: dict(rubrique=r, couple=c, cases=cs) for r, l in EVENEMENTS for t, c, cs in l}


def cases_du_type(t, perso=None):
    """Cases à afficher pour un type : définition propre (types_faits.champs) ou celle du code, puis note / âge / source."""
    cs = None
    if perso:
        try:
            cs = [tuple(x) for x in json.loads(perso)]
        except Exception:
            cs = None
    if cs and t in EV and all(len(c) >= 2 and c[1] == c[0] and (len(c) < 3 or c[2] == "texte") for c in cs):
        # cases créées toutes seules en enregistrant une valeur (libellé = clé) : ce n'est pas une définition faite
        # avec « ⚙ Cases… ». On garde les cases du code, plus celles de la base qu'il n'a pas.
        code = list(EV[t]["cases"])
        cles_code = {c[0] for c in code}
        cs = code + [c for c in cs if c[0] not in cles_code]
    if cs is None:
        cs = list(EV[t]["cases"]) if t in EV else [_LE, _A, _ADR]
    cles = {c[0] for c in cs}
    return cs + [c for c in CASES_FIN if c[0] not in cles]


def libelle_case(t, cle, perso=None):
    return next((c[1] for c in cases_du_type(t, perso) if c[0] == cle), cle.replace("_", " "))



class FormulaireEvenement(tk.Toplevel):
    """« Ajouter un événement » : on choisit l'événement, seules ses cases apparaissent, avec l'autocomplétion.
    pid = None (onglet Événements) : on choisit aussi QUI (la personne, ou les deux conjoints)."""

    def __init__(self, app, pid, fait=None):
        super().__init__(app)
        self.app, self.m, self.base, self.pid = app, app.m, app.base, pid
        self.neutre = pid is None
        self.fait = dict(fait or {})
        self.title(f"Événement – {self.m.nom(pid)}" if pid else "Événement")
        self.transient(app)
        self.configure(background="#ffffff")
        self.valeurs = {}  # ce qui est tapé, gardé quand on change d'événement
        self.vars = {}
        self.unions = {f"avec {self.m.nom(o) if o else 'conjoint inconnu'}": u for u, o in self.m.P[pid]["unions"]} if pid else {}
        f0 = self.fait
        if self.neutre:  # qui : pré-rempli depuis l'événement modifié
            et = lambda i: self.m.etiquette(i) if i in self.m.P else ""
            u = self.m.U.get(f0.get("union_id")) or {}
            self.valeurs.update(__qui=et(f0.get("personne_id")), __p1=et(u.get("conjoint1_id")), __p2=et(u.get("conjoint2_id")))
        if f0.get("id"):
            self.valeurs.update({k: f0.get(k) or "" for k in COLONNES_FAIT})
            self.valeurs.update(self.m.DET.get(f0["id"], {}))
            for cle, lab, genre, *o in cases_du_type(f0.get("type") or "", self.m.CASES.get(f0.get("type"))):
                if genre in ("personne", "personnes"):
                    noms = [self.m.etiquette(r["personne_id"]) for r in self.m.PF.get(f0["id"], [])
                            if r["role"] == ROLES_CASES.get(cle, lab) and r["personne_id"] in self.m.P]
                    txt = self.valeurs.get(cle) or ""
                    self.valeurs[cle] = "; ".join(noms + ([txt] if txt else []))
        self.lieux_avant = {}                           # cases « lieu » : texte de départ
        haut = tk.Frame(self, background="#ffffff", padx=12, pady=10)
        haut.pack(fill="x")
        tk.Label(haut, text="Événement :", font=("Segoe UI", 11, "bold"), background="#ffffff", foreground="#000000").pack(side="left")
        self.vtype = tk.StringVar(value=f0.get("type") or "")
        self.cb = ttk.Combobox(haut, textvariable=self.vtype, values=self._tous_types(), width=34, font=("Segoe UI", 11))
        self.cb.pack(side="left", padx=6)
        Suggestions(self.cb, self._tous_types)
        self.cb.bind("<<ComboboxSelected>>", lambda e: self._construire())
        self.cb.bind("<<Suggestion>>", lambda e: self._construire())
        self.cb.bind("<FocusOut>", lambda e: self._construire(), add="+")
        mb = ttk.Menubutton(haut, text="📂 Par rubrique")
        mm = tk.Menu(mb, tearoff=0)
        for rub, l in EVENEMENTS:
            sm = tk.Menu(mm, tearoff=0)
            for t, _, _ in l:
                sm.add_command(label=t, command=lambda t=t: (self.vtype.set(t), self._construire()))
            mm.add_cascade(label=rub, menu=sm)
        mb["menu"] = mm
        mb.pack(side="left")
        self.corps = tk.Frame(self, background="#ffffff", padx=12)
        self.corps.pack(fill="both", expand=True)
        self.aide = tk.Label(self, text="", background="#ffffff", foreground="#000000", justify="left", wraplength=560,
                             font=("Segoe UI", 9), padx=12)
        self.aide.pack(fill="x")
        b = tk.Frame(self, background="#ffffff", padx=12, pady=10)
        b.pack(fill="x")
        ttk.Button(b, text="💾 Enregistrer", command=self.ok).pack(side="right")
        ttk.Button(b, text="Annuler", command=self.destroy).pack(side="right", padx=6)
        ttk.Button(b, text="⚙ Cases de cet événement…", command=self.regler_cases).pack(side="left")
        self.bind("<Escape>", lambda e: self.destroy())
        self._type_affiche = None
        self._construire()
        (self.cb if not f0.get("type") else self).focus_set()
        self.grab_set()
        self.wait_window()

    # ---- listes pour l'autocomplétion
    def _tous_types(self):
        l = [t for _, ev in EVENEMENTS for t, _, _ in ev]
        return l + sorted(t for t in self.m.types if t not in EV)

    def _source(self, genre, opts):
        m = self.m
        if genre == "lieu":
            return lambda: m.liste_lieux()
        if genre == "metier":
            return lambda: m.liste_metiers()
        if genre in ("personne", "personnes"):
            return lambda: m.liste_personnes()
        if genre == "choix":
            return lambda: opts
        return None

    def _garder(self):
        for k, v in self.vars.items():
            self.valeurs[k] = v.get("1.0", "end").strip() if isinstance(v, tk.Text) else v.get()

    def _construire(self):
        t = self.vtype.get().strip()
        if t == self._type_affiche:
            return
        self._garder()
        self._type_affiche = t
        for w in self.corps.winfo_children():
            w.destroy()
        self.vars = {}
        if not t:
            tk.Label(self.corps, text="Choisis un événement dans la liste (tape quelques lettres : « comm » → Première communion),\n"
                                      "ou par rubrique avec le bouton 📂.", background="#ffffff", foreground="#000000",
                     justify="left", font=("Segoe UI", 10)).grid(row=0, column=0, sticky="w", pady=8)
            self.aide.config(text="")
            return
        ligne = 0

        def etiquette(txt):
            tk.Label(self.corps, text=txt, background="#ffffff", foreground="#000000", font=("Segoe UI", 10),
                     anchor="e").grid(row=ligne, column=0, sticky="ne", pady=4, padx=(0, 8))
        couple = EV.get(t, {}).get("couple") or bool(self.fait.get("union_id"))
        if self.neutre:  # qui ?
            for cle, lab in ((("__p1", "conjoint 1"), ("__p2", "conjoint 2")) if couple else (("__qui", "personne"),)):
                etiquette(lab)
                ligne_qui = tk.Frame(self.corps, background="#ffffff")
                ligne_qui.grid(row=ligne, column=1, sticky="ew", pady=4)
                w = ttk.Entry(ligne_qui, width=42, font=("Segoe UI", 10, "bold"))
                w.insert(0, self.valeurs.get(cle) or (self.valeurs.get("__qui", "") if cle == "__p1" else ""))
                w.pack(side="left", fill="x", expand=True)
                Suggestions(w, lambda: self.app.m.liste_personnes())
                ttk.Button(ligne_qui, text="➕ Nouvelle personne", command=lambda w=w: self._creer(w)).pack(side="left", padx=4)
                self.vars[cle] = w
                ligne += 1
        elif couple and self.unions:
            etiquette("avec qui")
            v = tk.StringVar(value=self.valeurs.get("__union") or next(
                (k for k, u in self.unions.items() if u == self.fait.get("union_id")), list(self.unions)[0]))
            w = ttk.Combobox(self.corps, textvariable=v, values=list(self.unions) + ["(lui / elle seul(e))"],
                             state="readonly", width=46, font=("Segoe UI", 10))
            w.grid(row=ligne, column=1, sticky="ew", pady=4)
            self.vars["__union"] = v
            ligne += 1
        premier = None
        for cle, lab, genre, *o in cases_du_type(t, self.m.CASES.get(t)):
            etiquette(lab)
            val = self.valeurs.get(cle) or ""
            if genre == "long":
                w = tk.Text(self.corps, height=3, width=48, wrap="word", font=("Segoe UI", 10), foreground="#000000")
                w.insert("1.0", val)
                self.vars[cle] = w
            elif genre == "ouinon":
                v = tk.StringVar(value=val)
                w = ttk.Combobox(self.corps, textvariable=v, values=["", "oui", "non"], state="readonly", width=10)
                self.vars[cle] = v
                w.grid(row=ligne, column=1, sticky="w", pady=4)
                ligne += 1
                continue
            else:
                src = self._source(genre, o[0] if o else [])
                if genre == "choix":
                    w = ttk.Combobox(self.corps, values=o[0] if o else [], width=48, font=("Segoe UI", 10))
                else:
                    w = ttk.Entry(self.corps, width=50, font=("Segoe UI", 10))
                w.insert(0, val)
                if genre == "lieu":
                    self.lieux_avant.setdefault(cle, val.strip())
                    saisie_lieux.bouton_lieu(self.corps, w, self.base).grid(row=ligne, column=2, sticky="w", padx=(6, 0), pady=4)
                if src:
                    Suggestions(w, src, "liste" if genre == "personnes" else "tout")
                self.vars[cle] = w
            w.grid(row=ligne, column=1, sticky="ew", pady=4)
            premier = premier or w
            ligne += 1
        self.corps.columnconfigure(1, weight=1)
        self.aide.config(text="Dates : comme tu veux (28/09/1870, 09/1870, 1870, vers 1870, avant 1901).  "
                              "Lieux, métiers, personnes : tape quelques lettres et choisis dans la liste "
                              "(un nom nouveau est accepté).  Plusieurs personnes : sépare-les par « ; ».")
        if premier is not None and self.focus_get() is not self.cb:
            premier.focus_set()

    def _creer(self, w):
        np = self.app.nouvelle_personne()
        if np:
            self.m = self.app.m  # modèle rechargé
            w.delete(0, "end")
            w.insert(0, self.m.etiquette(np))

    def _qui(self, couple):
        """-> (personne_id, union_id) ou None si quelqu'un n'est pas trouvé (message affiché)."""
        self.m = self.app.m
        idx = self.m.index_etiquettes()
        noms = [(self.valeurs.get(k) or "").strip() for k in (("__p1", "__p2") if couple else ("__qui",))]
        inconnus = [n for n in noms if n and n not in idx]
        if inconnus or not any(noms):
            messagebox.showinfo("Événement", ("Personne introuvable : « " + " », « ".join(inconnus) + " ».\n" if inconnus else
                                              "Indique qui est concerné.\n") +
                                "Tape quelques lettres et choisis dans la liste, ou crée-la avec « ➕ Nouvelle personne ».", parent=self)
            return None
        if not couple:
            return idx[noms[0]], None
        a, b = (idx.get(n) for n in noms)
        a, b = (a, b) if a else (b, None)
        for uid, o in self.m.P[a]["unions"]:  # couple déjà connu ?
            if o == b:
                return None, uid
        if self.fait.get("union_id") and not self.m.U.get(self.fait["union_id"], {}).get("conjoint2_id") and b is None:
            return None, self.fait["union_id"]
        return None, self.base.upsert("unions", dict(conjoint1_id=a, conjoint2_id=b, origine="manuel"))

    def regler_cases(self):
        t = self.vtype.get().strip()
        if not t:
            return messagebox.showinfo("Cases", "Choisis d'abord un événement.", parent=self)
        cs = [c for c in cases_du_type(t, self.m.CASES.get(t)) if c not in CASES_FIN]
        texte = "\n".join(f"{c[1]} | {c[2]}" + (f" | {', '.join(c[3])}" if len(c) > 3 else "") + f" | {c[0]}" for c in cs)
        r = Formulaire(self, f"Cases de « {t} »", [("cases", "Une case par ligne", "text", None)], {"cases": texte},
                       extra="Chaque ligne : libellé | genre | (choix séparés par des virgules, seulement pour « choix ») | clé\n"
                             f"Genres : {', '.join(GENRES_CASES)}.\n"
                             "Clés spéciales : date, lieu, adresse (colonnes du renseignement). Laisse la clé vide pour une case nouvelle.\n"
                             "Note, âge et source sont toujours ajoutés à la fin. Efface tout pour revenir aux cases d'origine.").result
        if r is None:
            return
        nouv = []
        for l in r["cases"].splitlines():
            x = [s.strip() for s in l.split("|")]
            if not x[0]:
                continue
            genre = x[1] if len(x) > 1 and x[1] in GENRES_CASES else "texte"
            if genre == "choix":  # libellé | choix | a, b, c | clé
                choix = [s.strip() for s in x[2].split(",") if s.strip()] if len(x) > 2 else []
                cle = x[3] if len(x) > 3 else ""
            else:  # libellé | genre | clé
                choix, cle = None, x[2] if len(x) > 2 else ""
            cle = cle or re.sub(r"[^a-z0-9]+", "_", sans_accent(x[0]).lower()).strip("_") or "case"
            nouv.append([cle, x[0], genre] + ([choix] if choix else []))
        self.app._assure_type(t)
        self.base.update("types_faits", t, champs=json.dumps(nouv, ensure_ascii=False) if nouv else None)
        self.m.CASES[t] = json.dumps(nouv, ensure_ascii=False) if nouv else None
        self._type_affiche = None
        self._construire()

    def ok(self):
        self._garder()
        t = self.vtype.get().strip()
        if not t:
            return messagebox.showinfo("Événement", "Choisis d'abord un événement.", parent=self)
        cases = cases_du_type(t, self.m.CASES.get(t))
        for k, lab, genre, *o in cases:                 # lieu nouveau : on demande où il est, avant d'enregistrer
            x = (self.valeurs.get(k) or "").strip()
            if genre == "lieu" and x != self.lieux_avant.get(k, ""):
                x = saisie_lieux.verifier_lieu(self, self.base, x)
                if x is None:
                    return
                self.valeurs[k] = x
                w = self.vars.get(k)
                if isinstance(w, ttk.Entry):
                    w.delete(0, "end")
                    w.insert(0, x)
        v = {k: (self.valeurs.get(k) or "").strip() for k, *_ in cases}
        uid, pid = None, self.pid
        if self.neutre:
            q = self._qui("__p1" in self.vars)
            if not q:
                return
            pid, uid = q
        elif "__union" in self.vars:
            uid = self.unions.get(self.valeurs.get("__union"))
        row = dict(id=self.fait.get("id"), type=t, personne_id=None if uid else pid, union_id=uid,
                   **{k: v.get(k, "") for k in COLONNES_FAIT if k in v})
        if self.fait.get("origine") == "heredis":
            row["origine"] = "heredis modifié"
        row["origine"] = row.get("origine") or self.fait.get("origine") or "manuel"
        self.app._assure_type(t)
        fid = self.base.upsert("faits", row)
        # cases particulières + personnes liées
        avant = {r["champ"]: r["id"] for r in self.base.lire("faits_details") if r["fait_id"] == fid}
        self.m = self.app.m
        idx = self.m.index_etiquettes()
        for cle, lab, genre, *o in cases:
            if cle in COLONNES_FAIT:
                continue
            val = v.get(cle, "")
            if genre in ("personne", "personnes"):
                role = ROLES_CASES.get(cle, lab)
                morceaux = [x.strip() for x in (val.split(";") if genre == "personnes" else [val]) if x.strip()]
                pids = [idx[x] for x in morceaux if x in idx]
                val = "; ".join(x for x in morceaux if x not in idx)  # les noms hors base restent en texte
                for r in [r for r in self.m.PF.get(fid, []) if r["role"] == role]:
                    if r["personne_id"] not in pids:
                        self.base.delete("participations", r["id"])
                deja = {r["personne_id"] for r in self.m.PF.get(fid, []) if r["role"] == role}
                for p2 in pids:
                    if p2 not in deja:
                        self.base.upsert("participations", dict(id=hid("PAEV", fid, role, p2), personne_id=p2, fait_id=fid,
                                                                role=role, origine="manuel"))
            if val:
                self.base.upsert("faits_details", dict(id=hid("FD", fid, cle), fait_id=fid, champ=cle, valeur=val, origine="manuel"))
                avant.pop(cle, None)
        for cle, i in avant.items():  # cases vidées (ou qui n'existent plus pour ce type)
            self.base.delete("faits_details", i)
        self.result = fid
        self.destroy()
        self.app.data_changed()


class OngletEvenements:
    """Grande page « Événements » : tous les événements de la base, et on en crée un sans partir d'une personne."""

    def __init__(self, app, fr):
        self.app = app
        haut = ttk.Frame(fr)
        haut.pack(fill="x", pady=(0, 6))
        ttk.Label(haut, text="📅 Événements", font=("Segoe UI", 14, "bold"), foreground="#000000").pack(side="left", padx=(0, 16))
        ttk.Button(haut, text="➕ Nouvel événement", command=self.nouveau).pack(side="left")
        ttk.Button(haut, text="✏ Modifier", command=self.modifier).pack(side="left", padx=4)
        ttk.Button(haut, text="🗑 Supprimer", command=self.supprimer).pack(side="left")
        ttk.Button(haut, text="👤 Aller à la personne", command=self.aller).pack(side="left", padx=4)
        filtres = ttk.Frame(fr)
        filtres.pack(fill="x", pady=(0, 6))
        ttk.Label(filtres, text="🔎 Chercher :", foreground="#000000").pack(side="left")
        self.vq = tk.StringVar()
        e = ttk.Entry(filtres, textvariable=self.vq, width=30)
        e.pack(side="left", padx=(4, 14))
        ttk.Label(filtres, text="Événement :", foreground="#000000").pack(side="left")
        self.vt = tk.StringVar(value="Tous")
        self.ct = ttk.Combobox(filtres, textvariable=self.vt, width=30, state="readonly")
        self.ct.pack(side="left", padx=4)
        self.nb = ttk.Label(filtres, text="", foreground="#000000")
        self.nb.pack(side="left", padx=14)
        self.vq.trace_add("write", lambda *a: self.remplir())
        self.ct.bind("<<ComboboxSelected>>", lambda e: self.remplir())
        cadre = ttk.Frame(fr)
        cadre.pack(fill="both", expand=True)
        cols = (("date", "Date", 150), ("type", "Événement", 170), ("qui", "Qui", 280), ("lieu", "Lieu", 220),
                ("det", "Détails / personnes présentes", 420))
        self.tv = ttk.Treeview(cadre, columns=[c for c, _, _ in cols], show="headings")
        for c, t, w in cols:
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(cadre, command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tv.bind("<Double-1>", lambda e: self.modifier())
        ttk.Label(fr, text="Double-clic pour modifier. « Nouvel événement » : choisis l'événement, puis qui "
                           "(pour un mariage : les deux conjoints), le lieu, les témoins…", foreground="#000000").pack(anchor="w", pady=(6, 0))
        app.on("data_changed", self.remplir)
        self.remplir()

    def _qui(self, f):
        m = self.app.m
        if f.get("union_id") in m.U:
            u = m.U[f["union_id"]]
            return " × ".join(m.nom(i) if i in m.P else "conjoint inconnu" for i in (u["conjoint1_id"], u["conjoint2_id"]))
        return m.nom(f["personne_id"]) if f.get("personne_id") in m.P else "?"

    def remplir(self, *a):
        m = self.app.m
        types = sorted({f["type"] for f in m.F if f["type"]}, key=str.lower)
        self.ct["values"] = ["Tous"] + types
        q = sans_accent(self.vq.get()).lower().split()
        t = self.vt.get()
        self.tv.delete(*self.tv.get_children())
        n = 0
        for f in sorted(m.F, key=lambda f: (self.app.year(f["date"]) or 9999,
                                            f["date"] or "")):
            if t != "Tous" and f["type"] != t:
                continue
            pres = "; ".join(f"{r['role'] or 'présent'} : {m.nom(r['personne_id'])}" for r in m.PF.get(f["id"], [])
                             if r["personne_id"] in m.P)
            det = " ; ".join(x for x in (f.get("detail"), self.app.moteur.details_txt(f), pres) if x)
            vals = (fdate(f["date"]), f["type"] or "", self._qui(f), f["lieu"] or "", det)
            if q and not all(w in sans_accent(" ".join(vals)).lower() for w in q):
                continue
            self.tv.insert("", "end", iid=f["id"], values=vals)
            n += 1
        self.nb.config(text=f"{n} événement(s)")

    def _choisi(self):
        s = self.tv.selection()
        f = self.app.m.FI.get(s[0]) if s else None
        if not f:
            self.app.rien_choisi("un événement dans la liste")
        return f

    def nouveau(self):
        FormulaireEvenement(self.app, None, None)

    def modifier(self):
        f = self._choisi()
        if f:
            FormulaireEvenement(self.app, None, f)

    def supprimer(self):
        f = self._choisi()
        if not f:
            return
        lies = self.app.m.PF.get(f["id"], [])
        if not messagebox.askyesno("Supprimer", f"Supprimer « {f['type']} » de {self._qui(f)} ({fdate(f['date']) or 'sans date'}) ?"
                                   + (f"\n\nLes {len(lies)} personne(s) présente(s) restent dans la base." if lies else "")):
            return
        b = self.app.base
        for r in lies:
            b.delete("participations", r["id"])
        b.delete("faits", f["id"])
        self.app.data_changed()

    def aller(self):
        f = self._choisi()
        if not f:
            return
        m = self.app.m
        pid = f.get("personne_id") or (m.U.get(f.get("union_id")) or {}).get("conjoint1_id")
        if pid in m.P:
            self.app.goto_person(pid)
            self.app.show(pid)


def setup(app):
    M = app.moteur
    for k in ("Suggestions", "Formulaire", "sans_accent", "hid", "fdate"):
        globals()[k] = getattr(M, k)
    for t, d in EV.items():  # libellés lisibles sur la fiche
        M.LIBELLES_CASES[t] = {c[0]: c[1] for c in d["cases"]}
    connus = set(app.m.types)
    nouveaux = 0
    for i, (rub, l) in enumerate(EVENEMENTS):  # les événements sont proposés partout (listes, filtres)
        for j, (t, _, _) in enumerate(l):
            if t not in connus:
                app.base.upsert("types_faits", dict(id=t, categorie=rub, ordre=100 + i * 20 + j))
                nouveaux += 1
    if nouveaux:
        app.m.types = [r["id"] for r in app.base.lire("types_faits")]
    app.formulaire_fait = lambda pid, fait: FormulaireEvenement(app, pid, fait)
    b = getattr(app, "btn_ajout_fait", None)
    if b:
        b.config(text="➕ Ajouter un événement")
    app.add_main_tab("📅 Événements", lambda fr: OngletEvenements(app, fr), groupe="recherches")
