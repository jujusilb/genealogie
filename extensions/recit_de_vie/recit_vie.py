# -*- coding: utf-8 -*-
"""Récit de vie : un texte en français qui résume qui est qui, écrit à partir des renseignements.
+ lecture à voix haute (voix Windows, en français si elle est installée)."""
import re
import datetime

MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
           "novembre", "décembre"]
NOMBRES = {1: "une", 2: "deux", 3: "trois", 4: "quatre", 5: "cinq", 6: "six", 7: "sept", 8: "huit", 9: "neuf", 10: "dix"}
FOIS = {1: "La première fois", 2: "La deuxième fois", 3: "La troisième fois", 4: "La quatrième fois", 5: "La cinquième fois"}
VIE = ("Naissance", "Baptême", "Mariage", "Décès", "Inhumation", "Divorce")


class Recit:
    def __init__(self, m, fdate, year, date_complete):
        self.m, self.fdate, self.year, self.date_complete = m, fdate, year, date_complete

    # ------------------------------------------------------------ petits outils de phrase
    def quand(self, d, avec_le=True):
        """'le 12 mars 1850', 'en mars 1850', 'en 1850', 'vers 1850'…"""
        s = self.fdate(d)
        if not s:
            return ""
        m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{3,4})", s)
        if m and 1 <= int(m.group(2)) <= 12:
            j = int(m.group(1))
            return f"{'le ' if avec_le else ''}{'1er' if j == 1 else j} {MOIS_FR[int(m.group(2)) - 1]} {m.group(3)}"
        m = re.fullmatch(r"(\d{2})/(\d{3,4})", s)
        if m and 1 <= int(m.group(1)) <= 12:
            return f"en {MOIS_FR[int(m.group(1)) - 1]} {m.group(2)}"
        if re.fullmatch(r"\d{3,4}", s):
            return f"en {s}"
        s = re.sub(r"(\d{2})/(\d{2})/(\d{3,4})",
                   lambda x: f"{int(x.group(1))} {MOIS_FR[int(x.group(2)) - 1]} {x.group(3)}" if 1 <= int(x.group(2)) <= 12 else x.group(0), s)
        if re.match(r"^\d", s):
            return ("le " if avec_le else "") + s
        return s

    @staticmethod
    def ou(f):
        lieu = (f.get("lieu") or "").strip()
        adr = (f.get("adresse") or "").strip()
        parts = [x.strip() for x in lieu.split(",") if x.strip() and x.strip() not in ("?", "??")]
        if len(parts) > 1 and parts[-1].lower() == "france":
            parts = parts[:-1]  # la France va de soi
        if len(parts) > 1 and re.fullmatch(r"(?i)\d+\s*(bis|ter|quater)?|\d+-\d+", parts[0]):
            parts = [f"{parts[0]} {parts[1][:1].lower() + parts[1][1:]}"] + parts[2:]   # "79, Rue …" -> "79 rue …"
        if len(parts) > 1 and parts[0].lower().startswith(parts[1].lower()):
            parts.pop(1)  # "Paris 17, Paris" -> "Paris 17"
        s = ""
        if parts:
            s = f" à {parts[0]}" + (f" ({', '.join(parts[1:])})" if len(parts) > 1 else "")
        elif lieu:
            s = f" ({', '.join(x.strip() for x in lieu.split(',') if x.strip())})"
        if adr and adr.lower() not in lieu.lower():
            s += f", {adr}"
        return s

    @staticmethod
    def de(nom):
        """'de André' -> 'd'André'"""
        return ("d'" if nom[:1].lower() in "aeiouyàâéèêëîïôöùû" else "de ") + nom

    def nom(self, pid, court=False):
        p = self.m.P.get(pid)
        if not p:
            return "une personne inconnue"
        pre, nom = (p["prenoms"] or "").strip(), (p["nom"] or "").strip().upper()
        if court and pre:
            return pre
        return f"{pre} {nom}".strip() or "?"

    def e(self, pid):
        """terminaison au féminin"""
        return "e" if (self.m.P.get(pid) or {}).get("sexe") == "F" else ""

    def il(self, pid, maj=True):
        f = (self.m.P.get(pid) or {}).get("sexe") == "F"
        s = "elle" if f else "il"
        return s.capitalize() if maj else s

    def naissance(self, pid):
        return self.m.premier(pid, "Naissance", "Baptême")

    def ne_le(self, pid):
        """', né le 3 mai 1880 à Brest'"""
        n = self.naissance(pid)
        if not n or not (n["date"] or n["lieu"]):
            return ""
        verbe = "baptisé" if n["type"] == "Baptême" else "né"
        return f", {verbe}{self.e(pid)} {self.quand(n['date'])}{self.ou(n)}".replace("  ", " ").rstrip()

    def age(self, n, d):
        """âge entre deux dates (exact si les deux dates sont complètes)"""
        if not n or not d:
            return None
        a, b = self.fdate(n["date"]), self.fdate(d["date"])
        ma, mb = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", a), re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", b)
        if ma and mb:
            ans = int(mb.group(3)) - int(ma.group(3)) - ((int(mb.group(2)), int(mb.group(1))) < (int(ma.group(2)), int(ma.group(1))))
            return f"{ans} ans"
        ya, yb = self.year(n["date"]), self.year(d["date"])
        if ya and yb and yb >= ya:
            return f"environ {yb - ya} ans"
        return None

    def lien(self, pid, autre):
        """'son mari Jean DUPONT', 'sa fille Marie DURAND'…"""
        m = self.m
        p, o = m.P[pid], m.P[autre]
        f = o["sexe"] == "F"
        if any(x == autre for _, x in p["unions"]):
            mot = "sa femme" if f else "son mari"
        elif autre in p["enfants"]:
            mot = "sa fille" if f else "son fils"
        elif autre in (p["pere_id"], p["mere_id"]):
            mot = "sa mère" if f else "son père"
        elif any(autre == x for c in p["enfants"] if c in m.P for _, x in m.P[c]["unions"]):
            mot = "sa belle-fille" if f else "son gendre"
        elif any(autre in (m.P[x]["pere_id"], m.P[x]["mere_id"]) for _, x in p["unions"] if x in m.P):
            mot = "sa belle-mère" if f else "son beau-père"
        elif any(autre in m.P[c]["enfants"] for c in p["enfants"] if c in m.P):
            mot = "sa petite-fille" if f else "son petit-fils"
        elif any(autre in (m.P[x]["pere_id"], m.P[x]["mere_id"]) for x in (p["pere_id"], p["mere_id"]) if x in m.P):
            mot = "sa grand-mère" if f else "son grand-père"
        else:
            mot = ""
        return f"{mot} {self.nom(autre)}".strip()

    def avec(self, pid, r):
        m = self.m
        ids = [x for x in (r.get("avec") or "").split("\n") if x in m.P]
        ids += [x["personne_id"] for rows in getattr(m, "S", {}).values() for x in rows
                if pid in (x.get("avec") or "").split("\n") and x["personne_id"] in m.P and x["personne_id"] not in ids]
        return self.liste([self.lien(pid, x) for x in ids if x != pid])

    @staticmethod
    def liste(mots):
        mots = [x for x in mots if x]
        if len(mots) <= 1:
            return "".join(mots)
        return ", ".join(mots[:-1]) + " et " + mots[-1]

    # ------------------------------------------------------------ autres événements en phrases
    PARTICIPES = ("engagé", "arrivé", "réformé", "rayé", "incorporé", "mobilisé", "libéré", "démobilisé", "blessé",
                  "fait", "nommé", "affecté", "cité", "décoré", "passé", "renvoyé", "rappelé", "versé", "classé",
                  "ajourné", "exempté", "réintégré", "évacué", "hospitalisé", "porté", "mort", "tué", "disparu",
                  "recensé", "inscrit", "promu", "muté", "détaché", "condamné", "naturalisé", "déporté", "interné")

    def cle_date(self, d):
        s = self.fdate(d) or ""
        m = re.search(r"(?:(\d{1,2})/)?(?:(\d{1,2})/)?(\d{4})", s)
        if not m:
            return (9999, 0, 0)
        a, b, y = m.groups()
        if a and b:
            return (int(y), int(b), int(a))
        return (int(y), int(a or 0), 0)

    def accorde(self, pid, x):
        """'engagé volontaire…' -> 'engagée volontaire…' pour une femme (premier mot seulement)"""
        if not self.e(pid):
            return x
        mots = x.split(" ", 1)
        if mots[0].endswith(("é", "i", "u", "t", "s")) and mots[0].lower() not in ("fait",):
            mots[0] += "e"
        return " ".join(mots)

    def evenement(self, pid, f):
        t = f["type"] or ""
        il = self.il(pid, False)
        e = self.e(pid)
        q = self.quand(f["date"])
        lieu = self.ou(dict(lieu=f.get("lieu"), adresse="")).strip()
        adr = (f.get("adresse") or "").strip()
        d = (f["detail"] or "").strip().rstrip(".")
        debut = " ".join(x for x in (q, lieu) if x)
        if adr:
            debut += f", {adr}" if debut else adr
        debut = debut[:1].upper() + debut[1:] + ", " if debut else ""
        premier = d.split(" ", 1)[0].lower() if d else ""
        PRESENT = {"arrivé": "arrive", "passé": "passe", "parti": "part", "rentré": "rentre", "revenu": "revient"}
        if premier in PRESENT and d:
            reste = d.split(" ", 1)[1] if " " in d else ""
            corps = f"{il} {PRESENT[premier]}" + (f" {reste}" if reste else "")
        elif t == "Militaire":
            if premier in self.PARTICIPES:
                corps = f"{il} est {self.accorde(pid, d)}"
            elif d:
                corps = f"{il} est sous les drapeaux : {d}"
            else:
                corps = f"{il} est sous les drapeaux"
        elif t == "Naturalisation":
            corps = f"{il} est naturalisé{e} français{'e' if e else ''}" + (f" ({d})" if d else "")
        elif t == "Déportation":
            corps = f"{il} est déporté{e}" + (f" depuis {lieu[2:]}" if lieu.startswith("à ") else "") + (f" ({d})" if d else "")
            debut = (q[:1].upper() + q[1:] + ", ") if q else ""
        elif t == "Arrivée":
            corps = f"{il} arrive" + (f" {lieu}" if lieu else "") + (f" ({d})" if d else "")
            debut = (q[:1].upper() + q[1:] + ", ") if q else ""
        elif t == "Première communion":
            corps = f"{il} fait sa première communion" + (f" ({d})" if d else "")
        elif premier in self.PARTICIPES:
            corps = f"{il} est {self.accorde(pid, d)}"
        else:
            corps = f"{t.lower()}" + (f" : {d}" if d else "")
            if not debut:
                corps = corps[:1].upper() + corps[1:]
        s = debut + corps
        if not debut:
            s = s[:1].upper() + s[1:]
        return s.strip() + "."

    # ------------------------------------------------------------ le récit
    def texte(self, pid):
        m = self.m
        p = m.P[pid]
        e = self.e(pid)
        il = self.il(pid)
        qui = self.nom(pid)
        if p["surnom"]:
            qui += f", dit{e} « {p['surnom']} »"
        par = []

        # ---- naissance + parents
        n = self.naissance(pid)
        s = qui
        if n and (n["date"] or n["lieu"]):
            if n["type"] == "Baptême":
                s += f" a été baptisé{e} {self.quand(n['date'])}{self.ou(n)}"
            else:
                s += f" est né{e} {self.quand(n['date'])}{self.ou(n)}"
        else:
            s += f" est né{e} à une date et dans un lieu que l'on ne connaît pas encore"
        pe, me = p["pere_id"] if p["pere_id"] in m.P else None, p["mere_id"] if p["mere_id"] in m.P else None
        enfant_de = "fille" if p["sexe"] == "F" else "fils"
        if pe and me:
            s += f". {il} est {'la' if e else 'le'} {enfant_de} {self.de(self.nom(pe))} et {self.de(self.nom(me))}"
        elif pe or me:
            s += f". {il} est {'la' if e else 'le'} {enfant_de} {self.de(self.nom(pe or me))}"
        s = s.replace("  ", " ").strip() + "."
        b = m.premier(pid, "Baptême")
        if n and n["type"] == "Naissance" and b and (b["date"] or b["lieu"]):
            s += f" {il} a été baptisé{e} {self.quand(b['date'])}{self.ou(b)}."
        par.append(s)

        # ---- frères et sœurs
        fr = m.fratrie(pid)
        plein = [x for x in fr if pe and me and m.P[x]["pere_id"] == pe and m.P[x]["mere_id"] == me]
        demi = [x for x in fr if x not in plein]
        for groupe, demi_ in ((plein, ""), (demi, "demi-")):
            if not groupe:
                continue
            noms = [self.nom(x) for x in groupe]
            if len(groupe) == 1:
                fs = f"{'une ' + demi_ + 'sœur' if m.P[groupe[0]]['sexe'] == 'F' else 'un ' + demi_ + 'frère'}"
                par.append(f"On lui connaît {fs} : {noms[0]}.")
            else:
                n_ = NOMBRES.get(len(groupe), str(len(groupe))).replace("une", "un")
                par.append(f"{il} a {n_} {demi_}frères et {demi_}sœurs connus : {self.liste(noms)}.")

        # ---- vie : métiers, domiciles, autres événements (dans l'ordre des dates)
        vie = []
        metiers = [f for f in p["faits"] if f["type"] == "Métier" and f["detail"]]
        if metiers:
            l, vus = [], set()
            for f in metiers:
                x = f["detail"].strip()
                if x[:1].isupper() and x[1:2].islower():
                    x = x[0].lower() + x[1:]
                if any(v.startswith(x.lower()) for v in vus) and not f["date"]:
                    continue
                vus.add(x.lower())
                c = " ".join(y for y in (self.quand(f["date"]), self.ou(f).strip()) if y)
                l.append(x + (f" ({c})" if c else ""))
            vie.append(f"Côté métier, {self.il(pid, False)} a été {self.liste(l)}.")
        dom = [f for f in p["faits"] if f["type"] in ("Domicile", "Domicile du couple", "Recensement") and (f["lieu"] or f["adresse"])]
        if dom:
            l = []
            vus = set()
            for f in dom:
                k = ((f["lieu"] or "") + (f["adresse"] or "")).lower()
                if k in vus:
                    continue
                vus.add(k)
                o = self.ou(f).strip()
                o = o[2:].strip() if o.startswith("à ") else o.strip("() ")
                if o:
                    l.append(o + (f" ({self.quand(f['date'])})" if f["date"] else ""))
            if l:
                vie.append(f"{il} a habité {'successivement ' if len(l) > 1 else ''}à {self.liste(l)}.")
        if vie:
            par.append(" ".join(vie))
        # ---- autres événements, racontés en phrases et dans l'ordre des dates
        evts, notes = [], []
        for f in sorted(p["faits"], key=lambda f: self.cle_date(f["date"])):
            t = f["type"] or ""
            if t in VIE or t in ("Métier", "Domicile", "Domicile du couple", "Recensement"):
                continue
            d = (f["detail"] or "").strip()
            if t == "Note":
                if d:
                    notes.append(d if d.endswith(".") else d + ".")
                continue
            evts.append(self.evenement(pid, f))
        if evts:
            par.append(" ".join(evts))
        if notes:
            par.append(" ".join(notes))

        # ---- mariages et enfants
        unions = []
        for uid, o in p["unions"]:
            mar = next((f for f in m.F if f["union_id"] == uid and f["type"] == "Mariage"), None)
            div = next((f for f in m.F if f["union_id"] == uid and f["type"] == "Divorce"), None)
            enf = [c for c in p["enfants"] if o and o in (m.P[c]["pere_id"], m.P[c]["mere_id"])]
            cle = self.year(mar["date"]) if mar else None
            if not cle and enf:
                cle = min((self.year((self.naissance(c) or {}).get("date")) or 9999) for c in enf)
            unions.append((cle or 9999, uid, o, mar, div, enf))
        rang = getattr(m, "rang", lambda a, b: None)   # n° de noce noté dans la base : il prime sur les dates
        unions.sort(key=lambda x: (rang(pid, x[1]) or 99, x[0]))
        maries = [u for u in unions if u[3]]
        avec_enf = set(c for u in unions for c in u[5])
        if unions:
            if len(maries) > 1:
                par.append(f"{il} s'est marié{e} {NOMBRES.get(len(maries), str(len(maries)))} fois.")
            for i, (cle, uid, o, mar, div, enf) in enumerate(unions, 1):
                conj = self.nom(o) + self.ne_le(o) if o else "une personne dont on ne connaît pas le nom"
                if mar:
                    debut = FOIS.get(i, f"La {i}e fois") + ", " if len(unions) > 1 else ""
                    q = self.quand(mar["date"])
                    s = (f"{debut}{self.il(pid, not debut)} s'est marié{e}" + (f" {q}" if q else "") + self.ou(mar) + f" avec {conj}.")
                else:
                    s = (f"{FOIS.get(i, f'La {i}e fois')}, " if len(unions) > 1 else "") + \
                        f"{self.il(pid, len(unions) == 1)} a vécu avec {conj}" + \
                        (" (on ne connaît pas la date du mariage)." if o else ".")
                if div:
                    s += f" Ils ont divorcé {self.quand(div['date'])}{self.ou(div)}.".replace("divorcé .", "divorcé.")
                if enf:
                    l = [self.nom(c, court=True) + self.ne_le(c) for c in
                         sorted(enf, key=lambda c: self.year((self.naissance(c) or {}).get("date")) or 9999)]
                    if len(enf) == 1:
                        s += f" De cette union est né{self.e(enf[0])} {l[0]}."
                    else:
                        s += f" De cette union sont nés {NOMBRES.get(len(enf), str(len(enf))).replace('une', 'un')} enfants : " + "; ".join(l) + "."
                par.append(s[0].upper() + s[1:])
        autres = [c for c in p["enfants"] if c not in avec_enf]
        if autres:
            l = [self.nom(c) + self.ne_le(c) for c in sorted(autres, key=lambda c: self.year((self.naissance(c) or {}).get("date")) or 9999)]
            par.append(f"{il} a aussi eu " + (f"un enfant : {l[0]}." if len(l) == 1 else f"{len(l)} enfants : " + "; ".join(l) + "."))
        if not unions and not p["enfants"]:
            par.append("On ne lui connaît ni conjoint ni enfant.")

        # ---- décès
        d = m.premier(pid, "Décès")
        inh = m.premier(pid, "Inhumation")
        if d and (d["date"] or d["lieu"]):
            s = f"{il} est décédé{e} {self.quand(d['date'])}{self.ou(d)}".replace("  ", " ")
            a = self.age(n, d)
            if a:
                s += f", à l'âge de {a}"
            elif d.get("age"):
                s += f", à l'âge de {d['age']}" + ("" if "an" in d["age"] else " ans")
            s += "."
            if inh and (inh["date"] or inh["lieu"]):
                s += f" {il} a été inhumé{e} {self.quand(inh['date'])}{self.ou(inh)}.".replace("  ", " ")
            par.append(s)
        elif inh and (inh["date"] or inh["lieu"]):
            par.append(f"{il} a été inhumé{e} {self.quand(inh['date'])}{self.ou(inh)}.".replace("  ", " "))
        else:
            ny = self.year((n or {}).get("date"))
            if not (ny and ny >= datetime.date.today().year - 100):
                par.append("On ne connaît pas encore la date de son décès.")

        for r in getattr(m, "S", {}).get(pid, []):
            if not (r.get("cimetiere") or r.get("commune")):
                continue
            lieu = r["cimetiere"] or f"le cimetière de {r['commune']}"
            lieu = re.sub(r"^Cimetière", "le cimetière", lieu)
            lieu = re.sub(r"^Crématorium", "le crématorium", lieu)
            lieu = re.sub(r"^Sépulture de guerre", "une sépulture de guerre", lieu)
            emp = ", ".join(x for x in ((f"division {r['division']}" if r.get("division") else ""),
                                        (f"ligne {r['ligne']}" if r.get("ligne") else ""),
                                        (f"tombe numéro {r['numero']}" if r.get("numero") else "")) if x)
            etat = r.get("etat") or ""
            a_lieu = ("au " + lieu[3:]) if lieu.startswith("le ") else ("dans " + lieu)  # « au cimetière de… »
            avec = self.avec(pid, r)
            if "incinér" in etat:
                par.append(f"{il} a été incinéré{e} {a_lieu}" + (f", {emp}" if emp else "")
                           + (f", comme {avec}" if avec else "")
                           + (", et ses cendres ont été dispersées sur place" if "dispers" in etat and "columbarium" not in etat else "") + ".")
            elif "disparue" in etat:
                par.append(f"{il} avait été inhumé{e} {a_lieu}" + (f" ({emp})" if emp else "") + ", mais la tombe a disparu.")
            elif "à trouver" in etat:
                par.append(f"{il} est inhumé{e} {a_lieu} ; l'emplacement exact de la tombe reste à trouver.")
            else:
                par.append(f"{il} repose {a_lieu}" + (f", {emp}" if emp else "") + (f", avec {avec}" if avec else "") + ".")
        if p["note"]:
            t = p["note"].strip()
            par.append(t if t.endswith(".") else t + ".")
        return "\n\n".join(x.replace(" .", ".").replace(" ,", ",") for x in par)


# ===================================================================== voix
import os, sys, wave, time, threading, subprocess, tempfile

ICI = os.path.dirname(os.path.abspath(__file__))  # dossier extensions/recit_de_vie
DOSSIER_VOIX = os.path.join(ICI, "voix")  # voix portables (Piper) : voyagent avec l'appli sur la clé USB
PAYS = {"France": "France", "Canada": "Québec", "Switzerland": "Suisse"}
NOMS_PIPER = {"siwis": "Siwis (femme)", "tom": "Tom (homme)", "upmc": "UPMC", "gilles": "Gilles (homme)",
              "mls": "MLS", "mls_1840": "MLS 1840"}


class Voix:
    """Lecture à voix haute.
    - voix PORTABLES (Piper, dossier extensions/recit_de_vie/voix) : identiques sur tous les ordinateurs ;
    - voix de Windows (y compris Julie, Paul… que Windows cache aux applis)."""

    def __init__(self):
        self.v = None
        self.erreur = None
        self.voix = {}       # libellé -> ("sapi", jeton) ou ("piper", modèle.onnx)
        self.choix = None
        self._proc = None
        self._fin = 0        # heure de fin de la lecture Piper
        self._gen = False    # Piper en train de fabriquer le son
        self._stop = False
        for onnx in sorted(_glob_onnx()):
            base = os.path.basename(onnx)[:-5]            # fr_FR-siwis-medium
            parts = base.split("-")
            nom = NOMS_PIPER.get(parts[1] if len(parts) > 1 else base, parts[1] if len(parts) > 1 else base)
            self.voix[f"Portable : {nom}{' – ' + parts[2] if len(parts) > 2 and parts[2] != 'medium' else ''}"] = ("piper", onnx)
        try:
            import win32com.client
            self.v = win32com.client.Dispatch("SAPI.SpVoice")
            vus = set()
            for cat_id in (r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices",
                           r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\Voices"):
                try:
                    cat = win32com.client.Dispatch("SAPI.SpObjectTokenCategory")
                    cat.SetId(cat_id, False)
                    toks = cat.EnumerateTokens()
                except Exception:
                    continue
                for t in toks:
                    d = t.GetDescription()                 # "Microsoft Julie - French (France)"
                    if "French" not in d:
                        continue
                    nom = d.replace("Microsoft ", "").replace(" Desktop", "").split(" - ")[0].strip()
                    pays = next((v for k, v in PAYS.items() if k in d), "")
                    lib = f"Windows : {nom}" + (f" ({pays})" if pays else "")
                    if nom not in vus:
                        vus.add(nom)
                        self.voix[lib] = ("sapi", t)
        except Exception as ex:
            self.v = None
            self.erreur = str(ex)

    def noms(self):
        return list(self.voix)

    def defaut(self):
        """Une voix portable s'il y en a une, sinon Julie / Paul… et Hortense en tout dernier."""
        for k in self.voix:
            if k.startswith("Portable"):
                return k
        for pref in ("Julie", "Paul", "Nathalie", "Caroline", "Guillaume", "Claude"):
            for k in self.voix:
                if pref in k:
                    return k
        return next(iter(self.voix), None)

    def choisir(self, libelle):
        if libelle not in self.voix:
            libelle = self.defaut()
        self.choix = libelle
        return libelle

    @staticmethod
    def preparer(texte):
        """Les NOMS EN MAJUSCULES sont remis en minuscules (sinon la voix les épelle parfois)."""
        t = re.sub(r"\b([A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸ][A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸ'\-]+)\b", lambda x: x.group(1).capitalize(), texte)
        t = t.replace("«", "").replace("»", "").replace(" ; ", ", ").replace("; ", ", ")
        return re.sub(r"\b1er\b", "premier", t)

    def parler(self, texte, vitesse=0):
        self.stop()
        texte = self.preparer(texte)
        genre, obj = self.voix.get(self.choix or self.choisir(None), (None, None))
        if genre == "sapi":
            self.v.Voice = obj
            self.v.Rate = int(vitesse)
            self.v.Speak(texte, 1 | 2)  # asynchrone + purge
        elif genre == "piper":
            self._stop = False
            self._gen = True
            threading.Thread(target=self._piper, args=(obj, texte, vitesse), daemon=True).start()
        else:
            raise RuntimeError("Aucune voix française trouvée sur cet ordinateur.")

    def _piper(self, modele, texte, vitesse):
        import winsound
        try:
            exe = os.path.join(DOSSIER_VOIX, "piper", "piper.exe")
            wav = os.path.join(tempfile.gettempdir(), "genealogie_lecture.wav")
            winsound.PlaySound(None, 0)
            echelle = max(0.5, min(1.6, 1.0 - 0.08 * int(vitesse)))  # vitesse + -> plus rapide
            self._proc = subprocess.Popen([exe, "--model", modele, "--output_file", wav, "--length_scale", f"{echelle:.2f}",
                                           "--sentence_silence", "0.35"],
                                          stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                          cwd=os.path.dirname(exe), creationflags=0x08000000)
            self._proc.communicate(texte.replace("\n", " ").encode("utf-8"))
            if self._stop or not os.path.exists(wav):
                return
            with wave.open(wav) as w:
                duree = w.getnframes() / float(w.getframerate())
            self._fin = time.time() + duree
            winsound.PlaySound(wav, winsound.SND_FILENAME | winsound.SND_ASYNC)
        except Exception as ex:
            self.erreur = str(ex)
        finally:
            self._gen = False
            self._proc = None

    def en_cours(self):
        if self._gen or time.time() < self._fin:
            return True
        if self.v is not None:
            try:
                return self.v.Status.RunningState == 2
            except Exception:
                return False
        return False

    def stop(self):
        self._stop = True
        self._fin = 0
        if self.v is not None:
            try:
                self.v.Speak("", 1 | 2)
            except Exception:
                pass
        try:
            import winsound
            winsound.PlaySound(None, 0)
        except Exception:
            pass
        pr = self._proc
        if pr is not None and pr.poll() is None:
            pr.kill()


def _glob_onnx():
    import glob
    return [p for p in glob.glob(os.path.join(DOSSIER_VOIX, "*.onnx"))
            if os.path.exists(os.path.join(DOSSIER_VOIX, "piper", "piper.exe"))]
