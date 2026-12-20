# -*- coding: utf-8 -*-
"""
Migration DuckDB (ancienne base) -> SQLite (nouveau schéma, schema.sql).

    python migration.py  <ancienne.duckdb>  <nouvelle.sqlite>  [rapport.txt]

- L'ancienne base n'est ouverte qu'en lecture.
- La nouvelle base est créée vide à partir de schema.sql (le fichier ne doit pas exister).
- Les anciens identifiants texte (H96, HE135, L58a…) ne sont pas gardés : chaque ligne a son id entier.
- Un rapport liste ce qui a été converti, ce qui a été deviné et ce qui n'a pas trouvé sa place.
"""
import os, re, sys, json, sqlite3, datetime, unicodedata
import duckdb

ICI = os.path.dirname(os.path.abspath(__file__))
MOIS = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
MOIS_REP = {"VEND": 1, "BRUM": 2, "FRIM": 3, "NIVO": 4, "PLUV": 5, "VENT": 6, "GERM": 7, "FLOR": 8, "PRAI": 9,
            "MESS": 10, "THER": 11, "FRUC": 12, "COMP": 13}
ROMAINS = {"I": 1, "V": 5, "X": 10, "L": 50}
# 1er vendémiaire de chaque année républicaine (calendrier réellement appliqué)
DEBUT_AN = {1: (1792, 9, 22), 2: (1793, 9, 22), 3: (1794, 9, 22), 4: (1795, 9, 23), 5: (1796, 9, 22), 6: (1797, 9, 22),
            7: (1798, 9, 22), 8: (1799, 9, 23), 9: (1800, 9, 23), 10: (1801, 9, 23), 11: (1802, 9, 23), 12: (1803, 9, 24),
            13: (1804, 9, 23), 14: (1805, 9, 23)}


def romain(s):
    s = s.upper()
    t = 0
    for i, ch in enumerate(s):
        v = ROMAINS.get(ch, 0)
        t += -v if i + 1 < len(s) and ROMAINS.get(s[i + 1], 0) > v else v
    return t


def sans_accent(s):
    return unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode()


def cle(s):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", sans_accent(s).lower()).split())


def iso(y, m, d):
    return f"{y:04d}" + (f"-{m:02d}" if m else "") + (f"-{d:02d}" if m and d else "")


def gregorien(cal, j, m, a):
    """(jour, mois, année) écrits dans le calendrier cal -> chaîne triable grégorienne."""
    if cal == "républicain":
        if a not in DEBUT_AN or not m:
            return None
        y0, m0, d0 = DEBUT_AN[a]
        d = datetime.date(y0, m0, d0) + datetime.timedelta(days=(m - 1) * 30 + ((j or 1) - 1))
        return d.isoformat() if j else iso(d.year, d.month, 0)
    if cal == "julien" and j and m:
        # jour julien -> grégorien (différence 10 j avant 1700, 11 j au 18e, 12 j au 19e)
        a_, m_ = (a - 1, m + 12) if m <= 2 else (a, m)
        jd = int(365.25 * (a_ + 4716)) + int(30.6001 * (m_ + 1)) + j - 1524
        z = jd + 0.5
        al = int((z - 1867216.25) / 36524.25)
        A = z + 1 + al - int(al / 4)
        B = A + 1524
        C = int((B - 122.1) / 365.25)
        D = int(365.25 * C)
        E = int((B - D) / 30.6001)
        day = int(B - D - int(30.6001 * E))
        mon = E - 1 if E < 14 else E - 13
        yr = C - 4716 if mon > 2 else C - 4715
        return iso(yr, mon, day)
    return iso(a, m or 0, j or 0)


def lire_date(txt):
    """Texte de l'ancienne base -> dict (precision, calendrier, jour, mois, annee, *_fin) ou None si illisible."""
    t = (txt or "").strip()
    if not t:
        return None
    cal = "grégorien"
    m = re.match(r"@#D(FRENCH R|JULIAN)@\s*", t)
    if m:
        cal = "républicain" if m.group(1) == "FRENCH R" else "julien"
        t = t[m.end():]
    r = {"precision": "exact", "calendrier": cal}
    m = re.fullmatch(r"entre (\d{1,2})/(\d{4}) et (\d{1,2})/(\d{4})", t)
    if m:
        r.update(precision="entre", mois=int(m.group(1)), annee=int(m.group(2)), mois_fin=int(m.group(3)), annee_fin=int(m.group(4)))
        return r
    m = re.fullmatch(r"BET (.+) AND (.+)", t)
    if m:
        a, b = lire_date(m.group(1)), lire_date(m.group(2))
        if a and b:
            r.update(precision="entre", jour=a.get("jour"), mois=a.get("mois"), annee=a["annee"],
                     jour_fin=b.get("jour"), mois_fin=b.get("mois"), annee_fin=b["annee"])
            return r
    m = re.match(r"(ABT|EST|CAL|BEF|AFT|vers|avant|après|apres)\s+", t, re.I)
    if m:
        r["precision"] = {"abt": "vers", "est": "vers", "cal": "calculée", "bef": "avant", "aft": "après",
                          "vers": "vers", "avant": "avant", "après": "après", "apres": "après"}[m.group(1).lower()]
        t = t[m.end():]
    if cal == "républicain":
        m = re.fullmatch(r"(?:(\d{1,2}) )?([A-Z]{4}) an ([IVXL]+)", t)
        if m:
            r.update(jour=int(m.group(1)) if m.group(1) else None, mois=MOIS_REP.get(m.group(2)), annee=romain(m.group(3)))
            return r if r["mois"] else None
        return None
    m = re.fullmatch(r"(?:(?:(\d{1,2}) )?([A-Z]{3}) )?(\d{3,4})", t)
    if m:
        r.update(jour=int(m.group(1)) if m.group(1) else None, mois=MOIS.get(m.group(2)) if m.group(2) else None,
                 annee=int(m.group(3)))
        if m.group(2) and not r["mois"]:
            return None
        return r
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)
    if m:
        r.update(jour=int(m.group(1)), mois=int(m.group(2)), annee=int(m.group(3)))
        return r
    return None


def lire_heure(txt):
    t = (txt or "").lower().strip()
    if t in ("midi",):
        return 12, 0
    if t in ("minuit",):
        return 0, 0
    m = re.match(r"(\d{1,2})\s*h\s*(\d{1,2})?\s*(du soir|de relevée|du matin)?", t)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3) in ("du soir", "de relevée") and h < 12:
        h += 12
    return h, mi


ADR_TYPES = [(r"\bcamp\b", "camp"), (r"\b(h[oô]pital|hospice|clinique)\b", "hôpital"), (r"\bcimeti[eè]re\b", "cimetière"),
             (r"\b(mairie|justice de paix|bureau|d[ée]p[oô]t|maison d'arr[eê]t|commission|caserne)\b", "établissement"),
             (r".", "hameau / lieu-dit")]


def migrer(src, dst, rapport_txt=None):
    if os.path.exists(dst):
        raise SystemExit(f"{dst} existe déjà : je ne l'écrase pas.")
    R = []          # rapport
    def note(s):
        R.append(s)
    d = duckdb.connect(src, read_only=True)
    Q = lambda sql, *a: d.execute(sql, list(a)).fetchall()
    def rows(t):
        cur = d.execute(f"select * from {t}")
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    global rows_unions
    rows_unions = rows("unions")

    s = sqlite3.connect(dst)
    s.executescript(open(os.path.join(ICI, "schema.sql"), encoding="utf-8").read())
    s.execute("PRAGMA foreign_keys = ON")
    X = s.execute
    COLS = {}
    def ins(t, **kw):
        if t not in COLS:
            COLS[t] = {r[1] for r in s.execute(f"pragma table_info({t})")}
        kw = {k: v for k, v in kw.items() if k in COLS[t]}   # (plus de colonne « code » : seuls les id entiers comptent)
        return X(f"insert into {t} ({','.join(kw)}) values ({','.join('?' * len(kw))})", list(kw.values())).lastrowid
    def dico(t, lib):
        lib = (lib or "").strip()
        if not lib:
            return None
        r = X(f"select id from {t} where libelle = ? collate nocase", [lib]).fetchone()
        return r[0] if r else ins(t, libelle=lib)

    # ---------------- dictionnaires simples
    cal = {c: ins("types_calendrier", libelle=c) for c in ("grégorien", "julien", "républicain")}
    ordre_tl = ["pays", "région", "département", "district", "commune", "arrondissement", "voie", "numéro",
                "hameau / lieu-dit", "établissement", "hôpital", "cimetière", "camp", "lieu non situé"]
    for k, t in enumerate(ordre_tl):
        ins("types_lieux", libelle=t, ordre=k)
    TL = dict(X("select libelle, id from types_lieux").fetchall())
    M = {"noms": {}, "prenoms": {}}
    for r in rows("noms"):
        M["noms"][r["id"]] = dico("noms", r["libelle"])
    for r in rows("prenoms"):
        M["prenoms"][r["id"]] = dico("prenoms", r["libelle"])

    # ---------------- types de faits et leurs cases
    TF = {}
    for r in sorted(rows("types_faits"), key=lambda r: (r["ordre"] or 999, r["id"])):
        cat = dico("categories_faits", r["categorie"] or "autre")
        concerne = "union" if r["id"] in ("Mariage", "Divorce", "Contrat de mariage", "Publication des bans",
                                          "Domicile du couple", "Séparation", "PACS", "Fiançailles") else "personne"
        TF[r["id"]] = ins("types_faits", libelle=r["id"], categorie_id=cat, concerne=concerne, ordre=r["ordre"])
        try:
            champs = json.loads(r["champs"]) if r["champs"] else []
        except ValueError:
            champs = []
        for k, ch in enumerate(champs):
            if isinstance(ch, dict) and ch.get("cle"):
                ins("types_faits_champs", type_fait_id=TF[r["id"]], cle=ch["cle"], libelle=ch.get("libelle") or ch["cle"],
                    genre={"date": "date", "oui/non": "oui/non", "nombre": "nombre"}.get(ch.get("genre"), "texte"), ordre=k)
    for t, in Q("select distinct type from faits where type not in (select id from types_faits)"):
        TF[t] = ins("types_faits", libelle=t, categorie_id=dico("categories_faits", "autre"))
        note(f"Type de fait sans fiche créé : {t}")

    # ---------------- lieux
    LI = {}
    lieux = {r["id"]: r for r in rows("lieux")}
    def creer_lieu(old):
        if old in LI:
            return LI[old]
        r = lieux[old]
        par = creer_lieu(r["parent_id"]) if r["parent_id"] in lieux else None
        t = r["type"] or "lieu non situé"
        if t not in TL:
            TL[t] = ins("types_lieux", libelle=t, ordre=99)
        LI[old] = ins("lieux", code=old, nom=r["nom"], type_lieu_id=TL[t], parent_id=par, code_insee=r["code_insee"],
                      latitude=r["latitude"], longitude=r["longitude"], note=r["note"])
        return LI[old]
    for old in lieux:
        creer_lieu(old)
    for r in rows("lieux_noms"):
        if r["lieu_id"] in LI:
            ins("lieux_noms", code=r["id"], lieu_id=LI[r["lieu_id"]], nom=r["nom"], note=r["note"])

    # ---------------- sources et actes
    SO = {}
    for r in rows("sources"):
        SO[r["id"]] = ins("sources", code=r["id"], titre=r["titre"] or r["fichier"] or r["id"], cote=r["cote"],
                          note="; ".join(x for x in (r["note"], f"fichier : {r['fichier']}" if r["fichier"] else None) if x) or None)
    AC = {}
    for r in rows("actes"):
        AC[r["id"]] = ins("actes", code=r["id"], type=r["type"], titre=r["titre"], source_id=SO.get(r["source_id"]),
                          texte=r["texte"], note=r["note"])
    vus = set()
    for r in sorted(rows("actes_fichiers"), key=lambda r: (r["acte_id"], r["ordre"] or 0)):
        if r["acte_id"] not in AC:
            continue
        o = r["ordre"] or 1
        while (r["acte_id"], o) in vus:
            o += 1
        vus.add((r["acte_id"], o))
        ins("actes_fichiers", code=r["id"], acte_id=AC[r["acte_id"]], fichier=r["fichier"], fichier_texte=r["fichier_texte"], ordre=o)
    texte_source = {}
    def source_texte(t):
        k = " ".join(t.split())
        if k not in texte_source:
            texte_source[k] = ins("sources", titre=k)
        return texte_source[k]

    # ---------------- personnes, noms, prénoms, notes
    PE = {}
    pers = {r["id"]: r for r in rows("personnes")}
    for i, r in pers.items():
        sexe = r["sexe"] if r["sexe"] in ("H", "F") else None
        if r["sexe"] and not sexe:
            note(f"Sexe inconnu « {r['sexe']} » pour {i} : laissé vide")
        PE[i] = ins("personnes", code=i, sexe=sexe, sosa=r["sosa"], surnom=r["surnom"] or None)
        if (r["note"] or "").strip():
            ins("notes", personne_id=PE[i], genre="fiche", texte=r["note"].strip())
    avec_nom = set()
    # si la table des noms ne dit pas la même chose que le nom affiché, c'est le nom affiché qui gagne
    # (les corrections faites depuis l'appli n'avaient pas toujours été recopiées dans la table)
    lib_nom = {r["id"]: r["libelle"] for r in rows("noms")}
    table_nom = {}
    for r in sorted(rows("personnes_noms"), key=lambda r: r["ordre"] or 0):
        table_nom.setdefault(r["personne_id"], []).append(lib_nom.get(r["nom_id"], ""))
    for i, r in pers.items():
        if i in table_nom and " ".join(table_nom[i]).strip() != (r["nom"] or "").strip() and (r["nom"] or "").strip():
            note(f"Nom différent pour {i} : table « {' '.join(table_nom[i])} », affiché « {r['nom']} » -> gardé « {r['nom']} »")
            avec_nom.add(i)
            ins("personnes_noms", personne_id=PE[i], nom_id=dico("noms", r["nom"].strip()), type="naissance", ordre=1)
    for r in rows("personnes_noms"):
        if r["personne_id"] in avec_nom and r["personne_id"] in table_nom and len(table_nom[r["personne_id"]]) and \
                " ".join(table_nom[r["personne_id"]]).strip() != (pers[r["personne_id"]]["nom"] or "").strip():
            continue
        if r["personne_id"] in PE and r["nom_id"] in M["noms"]:
            t = {"patronyme": "naissance", "naissance": "naissance", "usage": "usage", "épouse": "épouse"}.get(r["type"] or "", "variante")
            ins("personnes_noms", personne_id=PE[r["personne_id"]], nom_id=M["noms"][r["nom_id"]], type=t, ordre=r["ordre"] or 1)
            avec_nom.add(r["personne_id"])
    n = 0
    for i, r in pers.items():
        if i not in avec_nom and (r["nom"] or "").strip():
            for k, mot in enumerate([r["nom"].strip()], 1):
                ins("personnes_noms", personne_id=PE[i], nom_id=dico("noms", mot), type="naissance", ordre=k)
            n += 1
    note(f"Noms de famille repris du texte (pas encore dans personnes_noms) : {n}")
    avec_pre = set()
    lib_pre = {r["id"]: r["libelle"] for r in rows("prenoms")}
    table_pre = {}
    for r in sorted(rows("personnes_prenoms"), key=lambda r: r["ordre"] or 0):
        table_pre.setdefault(r["personne_id"], []).append(lib_pre.get(r["prenom_id"], ""))
    differents = {i for i, r in pers.items() if i in table_pre and " ".join(table_pre[i]) != " ".join((r["prenoms"] or "").split())}
    for i in differents:
        note(f"Prénoms différents pour {i} : table « {' '.join(table_pre[i])} », affiché « {pers[i]['prenoms']} » -> gardé l'affiché")
    for r in sorted(rows("personnes_prenoms"), key=lambda r: (r["personne_id"], r["ordre"] or 0)):
        if r["personne_id"] in differents:
            continue
        if r["personne_id"] in PE and r["prenom_id"] in M["prenoms"]:
            ins("personnes_prenoms", personne_id=PE[r["personne_id"]], prenom_id=M["prenoms"][r["prenom_id"]],
                ordre=r["ordre"], usuel=1 if r["usuel"] == "oui" else 0)
            avec_pre.add(r["personne_id"])
    for i, r in pers.items():
        if i not in avec_pre and (r["prenoms"] or "").strip():
            for k, mot in enumerate(r["prenoms"].split(), 1):
                ins("personnes_prenoms", personne_id=PE[i], prenom_id=dico("prenoms", mot), ordre=k)
            note(f"Prénoms repris du texte pour {i} : {r['prenoms']}")
    for r in rows("commentaires"):
        if r["personne_id"] in PE and (r["texte"] or "").strip():
            ins("notes", code=r["id"], personne_id=PE[r["personne_id"]], genre="commentaire", texte=r["texte"].strip(),
                horodatage=r["modifie_le"])

    # ---------------- filiations : la référence est ce que l'appli affiche (pere_id / mere_id)
    fil = {(r["enfant_id"], r["role"]): r for r in rows("filiations")}
    for i, r in pers.items():
        for role, champ in (("père", "pere_id"), ("mère", "mere_id")):
            par = r[champ]
            ancien = fil.get((i, role))
            if ancien and ancien["parent_id"] != par:
                note(f"Désaccord filiation {i} ({role}) : pere/mere_id = {par}, table filiations = {ancien['parent_id']} -> gardé {par}")
            if par in PE and par != i:
                ins("filiations", enfant_id=PE[i], parent_id=PE[par], role=role,
                    type=(ancien or {}).get("type") or "biologique", certitude=(ancien or {}).get("certitude"),
                    source_id=SO.get((ancien or {}).get("source_id")), note=(ancien or {}).get("note"))

    # ---------------- unions
    UN = {}
    for r in rows("unions"):
        a, b = PE.get(r["conjoint1_id"]), PE.get(r["conjoint2_id"])
        if a and a == b:
            b = None
        UN[r["id"]] = ins("unions", code=r["id"], conjoint1_id=a, conjoint2_id=b, note=r["note"] or None)

    # ---------------- métiers et rôles
    ROLE = {}
    def role(lib):
        lib = (lib or "témoin").strip()
        if lib not in ROLE:
            ROLE[lib] = dico("roles", lib)
        return ROLE[lib]

    # ---------------- faits
    details, codes_det = {}, {}
    for r in rows("faits_details"):
        details.setdefault(r["fait_id"], {})[r["champ"]] = r["valeur"]
        codes_det[(r["fait_id"], r["champ"])] = r["id"]
    FA = {}
    dates_ko = []
    adresses_lieux = 0
    nouveaux_lieux = {}
    for r in rows("faits"):
        if not (r["personne_id"] in PE or r["union_id"] in UN):
            note(f"Fait {r['id']} sans personne ni union valide : ignoré")
            continue
        det = dict(details.get(r["id"], {}))
        date_id = None
        if (r["date"] or "").strip():
            dt = lire_date(r["date"])
            if dt:
                fin = det.pop("fin", None)
                if fin:
                    df = lire_date(fin)
                    if df and dt["precision"] == "exact":
                        dt.update(precision="période", jour_fin=df.get("jour"), mois_fin=df.get("mois"), annee_fin=df["annee"])
                    else:
                        det["fin"] = fin
                h = lire_heure(det.get("heure")) if det.get("heure") else None
                if h:
                    det.pop("heure")
                tri = gregorien(dt["calendrier"], dt.get("jour"), dt.get("mois"), dt["annee"])
                tri_fin = gregorien(dt["calendrier"], dt.get("jour_fin"), dt.get("mois_fin"), dt["annee_fin"]) if dt.get("annee_fin") else None
                date_id = ins("dates", precision=dt["precision"], type_calendrier_id=cal[dt["calendrier"]],
                              jour=dt.get("jour"), mois=dt.get("mois"), annee=dt["annee"],
                              heure=h[0] if h else None, minute=h[1] if h else None,
                              jour_fin=dt.get("jour_fin"), mois_fin=dt.get("mois_fin"), annee_fin=dt.get("annee_fin"),
                              tri=tri, tri_fin=tri_fin)
            else:
                dates_ko.append((r["id"], r["date"]))
        lieu = LI.get(r["lieu_id"])
        precision = None
        adr = (r["adresse"] or "").strip()
        if adr and lieu:
            t_lieu = lieux[r["lieu_id"]]["type"]
            mpar = re.search(r"\(([^)]*)\)\s*$", adr)
            if t_lieu in ("voie", "numéro"):
                precision = mpar.group(1) if mpar else None      # le reste de l'adresse est déjà dans le lieu
            elif not re.fullmatch(r"(?i)paris\s*\d*(e|ème|er)?|\d{1,2}\s*(e|ème|er)?(\s*arr?ondissement)?|\d+.*\d{4}", adr):
                # adresse qui n'est pas une rue (hameau, camp, hôpital…) : devient un lieu sous la commune
                nom = re.sub(r"^(à son domicile|en son domicile)\s*,?\s*", "", adr, flags=re.I)
                nom = nom[:1].upper() + nom[1:]
                typ = next(t for rx, t in ADR_TYPES if re.search(rx, nom, re.I))
                k = (lieu, cle(nom))
                if k not in nouveaux_lieux:
                    nouveaux_lieux[k] = ins("lieux", nom=nom, type_lieu_id=TL[typ], parent_id=lieu)
                    note(f"Adresse devenue lieu ({typ}) : « {nom} » sous {lieux[r['lieu_id']]['nom']}")
                lieu = nouveaux_lieux[k]
                adresses_lieux += 1
            else:
                precision = adr
        elif adr:
            precision = adr
        metier_id, desc = None, (r["detail"] or "").strip() or None
        if r["type"] == "Métier" and desc:
            metier_id, desc = dico("metiers", desc), None
        FA[r["id"]] = ins("faits", code=r["id"], type_fait_id=TF[r["type"]], personne_id=PE.get(r["personne_id"]),
                          union_id=None if r["personne_id"] in PE else UN.get(r["union_id"]), date_id=date_id,
                          lieu_id=lieu, lieu_precision=precision, metier_id=metier_id, age=(r["age"] or None),
                          description=desc)
        if (r["source"] or "").strip():
            X("insert or ignore into faits_sources (fait_id, source_id) values (?,?)", [FA[r["id"]], source_texte(r["source"])])
        # cases propres au type
        for champ, val in det.items():
            if not (val or "").strip():
                continue
            if champ == "mariage" and r["type"] == "Légitimation" and r["personne_id"] in pers:
                pp = (pers[r["personne_id"]]["pere_id"], pers[r["personne_id"]]["mere_id"])
                u = [UN[x["id"]] for x in rows_unions if {x["conjoint1_id"], x["conjoint2_id"]} == set(pp)] if all(pp) else []
                if u:
                    ins("faits_liens", fait_id=FA[r["id"]], union_id=u[0], nature="mariage des parents")
                    continue
                note(f"Légitimation {r['id']} : union des parents introuvable, texte gardé : {val}")
            cid = X("select id from types_faits_champs where type_fait_id=? and cle=?", [TF[r["type"]], champ]).fetchone()
            cid = cid[0] if cid else ins("types_faits_champs", type_fait_id=TF[r["type"]], cle=champ, libelle=champ)
            ins("faits_details", code=codes_det.get((r["id"], champ)), fait_id=FA[r["id"]], champ_id=cid, valeur=val)
    note(f"Adresses non-rue converties en lieux : {adresses_lieux}")
    for fid, txt in dates_ko:
        note(f"DATE ILLISIBLE, laissée vide (texte mis dans la description) : {fid} « {txt} »")
        X("update faits set description = trim(coalesce(description,'') || ' [date : ' || ? || ']') where id=?", [txt, FA[fid]])
    for r in rows("faits_sources"):
        if r["fait_id"] in FA and r["source_id"] in SO:
            ins("faits_sources", fait_id=FA[r["fait_id"]], source_id=SO[r["source_id"]], note=r["note"])

    # ---------------- participations
    for r in rows("participations"):
        if r["fait_id"] not in FA or r["personne_id"] not in PE:
            note(f"Participation {r['id']} orpheline : ignorée")
            continue
        sid = SO.get(r["source_id"]) or (source_texte(r["source"]) if (r["source"] or "").strip() else None)
        X("insert or ignore into participations (fait_id, personne_id, role_id, age_declare, metier_id, domicile, lien, signe, source_id, note)"
          " values (?,?,?,?,?,?,?,?,?,?)",
          [FA[r["fait_id"]], PE[r["personne_id"]], role(r["role"]), r["age"] or None, dico("metiers", r["metier"]),
           r["domicile"] or None, r["lien"] or None, {"oui": 1, "non": 0}.get(r["signe"]), sid, r["note"] or None])

    # ---------------- sépultures
    for r in rows("sepultures"):
        base = LI.get(r["lieu_id"])
        lieu = base
        if (r["cimetiere"] or "").strip():
            k = (base, cle(r["cimetiere"]))
            if k not in nouveaux_lieux:
                nouveaux_lieux[k] = ins("lieux", nom=r["cimetiere"].strip(), type_lieu_id=TL["cimetière"], parent_id=base)
            lieu = nouveaux_lieux[k]
        if not lieu:
            note(f"Sépulture {r['id']} sans lieu : ignorée ({r['cimetiere']} / {r['commune']})")
            continue
        sid = ins("sepultures", code=r["id"], lieu_id=lieu, division=r["division"], allee=r["allee"], ligne=r["ligne"], colonne=r["colonne"],
                  numero=r["numero"], case_urne=r["case_urne"], concession=r["concession"], etat=r["etat"],
                  latitude=r["latitude"], longitude=r["longitude"], reperes=r["reperes"], note=r["note"])
        qui = [r["personne_id"]] + re.split(r"[\s,;]+", r["avec"] or "")
        for q in dict.fromkeys(x for x in qui if x):
            if q in PE:
                inh = X("select f.id from faits f join types_faits t on t.id=f.type_fait_id where f.personne_id=? and t.libelle='Inhumation'",
                        [PE[q]]).fetchone()
                X("insert or ignore into sepultures_personnes (sepulture_id, personne_id, inhumation_fait_id) values (?,?,?)",
                  [sid, PE[q], inh[0] if inh else None])
            else:
                note(f"Sépulture {r['id']} : « {q} » n'est pas une personne connue")
        for k, f in enumerate(x for x in (r["fichiers"] or "").splitlines() if x.strip()):
            ins("sepultures_fichiers", sepulture_id=sid, fichier=f.strip(), ordre=k + 1)

    # ---------------- réglages et journal
    for r in rows("reglages"):
        ins("reglages", cle=r["cle"], valeur=r["valeur"])
    for r in rows("journal"):
        ins("journal", uuid=r["uuid"], horodatage=r["horodatage"], machine=r["machine"], table_nom=r["tbl"],
            operation={"upsert": "modification", "delete": "suppression"}.get(r["op"], "modification"),
            ligne_code=r["row_id"], donnees=r["donnees"])
    s.commit()

    # ---------------- contrôles
    pb = X("PRAGMA foreign_key_check").fetchall()
    note(f"Contrôle des clés étrangères : {len(pb)} problème(s)" + (f" {pb[:10]}" if pb else ""))
    note(f"Contrôle d'intégrité : {X('PRAGMA integrity_check').fetchone()[0]}")
    comp = [("personnes", "personnes"), ("unions", "unions"), ("faits", "faits"), ("lieux", "lieux"),
            ("participations", "participations"), ("actes", "actes"), ("actes_fichiers", "actes_fichiers"),
            ("sepultures", "sepultures")]
    lignes = ["", "NOMBRE DE LIGNES (ancienne -> nouvelle)"]
    for a, b in comp:
        lignes.append(f"  {a:16} {Q(f'select count(*) from {a}')[0][0]:6} -> {X(f'select count(*) from {b}').fetchone()[0]:6}")
    for t in ("dates", "noms", "prenoms", "metiers", "roles", "sources", "filiations", "notes", "faits_details",
              "faits_liens", "faits_sources", "sepultures_personnes", "sepultures_fichiers", "journal"):
        lignes.append(f"  nouvelle table {t:22} {X(f'select count(*) from {t}').fetchone()[0]:6}")
    R.extend(lignes)
    s.close()
    texte = "\n".join(R)
    if rapport_txt:
        open(rapport_txt, "w", encoding="utf-8").write(f"RAPPORT DE MIGRATION — {datetime.datetime.now():%d/%m/%Y %H:%M}\n"
                                                       f"Source : {src}\nNouvelle base : {dst}\n\n" + texte + "\n")
    return texte


rows_unions = []

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    src, dst = sys.argv[1], sys.argv[2]
    _d = duckdb.connect(src, read_only=True)
    _c = _d.execute("select * from unions")
    rows_unions = [dict(zip([c[0] for c in _c.description], r)) for r in _c.fetchall()]
    _d.close()
    print(migrer(src, dst, sys.argv[3] if len(sys.argv) > 3 else None))
