# -*- coding: utf-8 -*-
"""Page « 🔗 Transcriptions à rattacher » (rubrique Recherches).
Chaque transcription d'acte (table actes) est rattachée à l'événement qu'elle prouve : l'acte de naissance à la
Naissance, l'acte de mariage au Mariage du couple, le matricule au Militaire… L'appli PROPOSE l'événement (d'après le
nom de l'acte et les dates écrites dedans) ; rien n'est rattaché sans avoir été coché.
Le lien est rangé dans faits_sources.acte_id (la source de l'événement pointe vers l'acte transcrit).
"""
import os, re, difflib, unicodedata
import tkinter as tk
from tkinter import ttk, messagebox

EXTENSION = {
    "nom": "Transcriptions à rattacher",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Rattacher chaque transcription d'acte à son événement (naissance, mariage, décès…), après validation.",
}
NOIR = "#000000"
TYPES = {"naissance": ["Naissance"], "baptême": ["Baptême", "Naissance"], "décès": ["Décès", "Inhumation"], "mariage": ["Mariage"],
         "militaire": ["Militaire", "Campagne / mobilisation"], "naturalisation": ["Naturalisation"],
         "déportation": ["Déportation", "Résistance / internement"], "recensement": ["Recensement", "Domicile"]}
VIDES = {"DECES", "DECE", "NAISSANCE", "MARIAGE", "BAPTEME", "MATRICULE", "DEPOT", "GENEA", "MILIT", "ESS", "FRAD", "HD", "NOTE",
         "SCAN", "LDEPOT", "ETAT", "CIVIL", "EC", "AD", "DE", "DU", "LA", "LE", "ET", "RM", "DP", "RECENCEMENT", "RECENSEMENT",
         "RUE", "ACTES", "BRANCHE", "PAPA", "MAMAN", "MILITAIRE", "SHOAH", "DOSSIER", "NATURALISATION", "ETATS", "SERVICE",
         "TXT", "LM", "COPIE", "AVIS", "MUTATION", "REFORME", "FEUILLET", "REGIMENT", "MARCHE", "LEGION", "ETRANGERE",
         "MOBILISATION", "RECRUTEMENT", "PHOTO"}


def _n(s):
    return unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().upper()


def _toks(s):
    return [t for t in re.split(r"[^A-Z]+", _n(s)) if t]


def _proche(a, b):
    return a == b or (len(a) > 3 and len(b) > 3 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.75)


def proposer(con):
    """-> liste de dict(acte_id, type, titre, fichiers, texte, propositions=[dict(fait_id, type, qui, annee, lieu, score, choisi)])"""
    P = {}
    for i, nom, pre in con.execute("select id, nom, prenoms from v_personnes"):
        P[i] = dict(id=i, nom=_toks(nom), pre=_toks(pre), lib=f"{nom or ''} {pre or ''}".strip())
    F = [dict(id=r[0], personne_id=r[1], union_id=r[2], type=r[3], annee=r[4], lieu=r[5]) for r in con.execute(
        """select f.id, f.personne_id, f.union_id, t.libelle, d.annee, v.lieu from faits f join types_faits t on t.id=f.type_fait_id
           left join dates d on d.id=f.date_id left join v_faits v on v.id=f.id""")]
    U = {i: (a, b) for i, a, b in con.execute("select id, conjoint1_id, conjoint2_id from v_unions")}

    def personnes(mots):
        res = []
        for p in P.values():
            if not p["nom"] or not p["pre"] or not any(_proche(m, s) for m in mots for s in p["nom"]):
                continue
            if any(_proche(m, p["pre"][0]) for m in mots):
                res.append((p["id"], 1 + sum(1 for x in p["pre"][1:] if x in mots) * 0.3))
            elif any(x in mots for x in p["pre"][1:]):
                res.append((p["id"], 0.6))           # « Meyer » pour Marcel Meyer
        return res

    lignes = []
    for aid, typ, titre, texte, fichiers in con.execute(
            """select a.id, a.type, a.titre, a.texte, group_concat(af.fichier_texte, '|') from actes a
               join actes_fichiers af on af.acte_id=a.id group by a.id order by a.id""").fetchall():
        fich = (fichiers or "").split("|")
        if all(f.startswith("ARCHIVES DE PARIS") for f in fich):
            continue          # fiches d'archives (registre du commerce…) : pas un événement précis
        if typ == "autre" and "RECEN" in _n(titre):
            typ = "recensement"
        if typ not in TYPES:
            continue
        garder = lambda x: [m for m in _toks(x) if m not in VIDES and len(m) > 1]
        dossiers = " ".join(os.path.dirname(f) for f in fich)
        gens = personnes(garder(titre)) or personnes(garder(titre + " " + dossiers))
        if typ == "mariage":   # « mariage DURAND MARTIN Marie » : le prénom de l'époux est dans le dossier
            gens = list(dict(gens + personnes(garder(titre + " " + dossiers))).items())
        if not gens:   # nom seul (« Dupont ») : les porteurs du nom qui ont ce type d'événement
            mots = garder(titre + " " + dossiers)
            ok = {fa["personne_id"] for fa in F if fa["type"] in TYPES[typ] and fa["personne_id"]}
            gens = [(p["id"], 0.5) for p in P.values() if p["id"] in ok and any(_proche(m, s) for m in mots for s in p["nom"])]
        annees = set(re.findall(r"(?<!\d)(1[5-9]\d\d|20\d\d)(?!\d)", titre + " " + " ".join(fich)))
        texte = texte or ""
        ids = dict(gens)
        props = []
        for fa in F:
            if fa["type"] not in TYPES[typ]:
                continue
            if fa["union_id"]:
                c1, c2 = U.get(fa["union_id"], (None, None))
                if typ != "mariage" or not (c1 in ids and c2 in ids):
                    continue
                qui, sc = f"{P[c1]['lib']}  ×  {P[c2]['lib']}", 2
            else:
                if typ == "mariage" or fa["personne_id"] not in ids:
                    continue
                qui, sc = P[fa["personne_id"]]["lib"], ids[fa["personne_id"]]
            an = fa["annee"]
            if an and str(an) in texte:
                sc += 1
            if an and str(an) in annees:
                sc += 1
            if an and annees and str(an) not in annees and typ == "recensement":
                continue
            sc -= 0.5 * TYPES[typ].index(fa["type"])
            props.append(dict(fait_id=fa["id"], type=fa["type"], qui=qui, annee=an or "", lieu=fa["lieu"] or "", score=round(sc, 2)))
        props.sort(key=lambda x: -x["score"])
        # coché d'avance seulement quand c'est sûr : nom + prénom trouvés, un seul meilleur candidat (sauf naturalisation du couple)
        egaux = [p for p in props if props and p["score"] == props[0]["score"]]
        sur = bool(props) and props[0]["score"] >= 2 and (len(egaux) == 1 or all(p["type"] == "Naturalisation" for p in egaux))
        for k, p in enumerate(props):
            p["choisi"] = sur and (k == 0 or (p in egaux and p["type"] == "Naturalisation"))
        lignes.append(dict(acte_id=aid, type=typ, titre=titre, fichiers=fich, texte=texte, propositions=props))
    return lignes


def rattacher(base, fait_id, acte_id):
    """Relie l'acte à l'événement : la source de l'événement (ou une source créée au nom de l'acte) pointe vers l'acte."""
    con = base.con
    if con.execute("select 1 from faits_sources where fait_id=? and acte_id=?", [fait_id, acte_id]).fetchone():
        return False
    libre = con.execute("select id from faits_sources where fait_id=? and acte_id is null", [fait_id]).fetchall()
    if len(libre) == 1:            # l'événement a déjà UNE source sans acte : c'est ce document
        con.execute("update faits_sources set acte_id=? where id=?", [acte_id, libre[0][0]])
    else:
        sid, titre = con.execute("select source_id, titre from actes where id=?", [acte_id]).fetchone()
        if not sid:
            titre = re.sub(r"\s+(depot-|FRAD|__|\(SCAN).*$", "", titre or "Acte").strip() or "Acte"
            sid = con.execute("select id from sources where titre=?", [titre]).fetchone()
            sid = sid[0] if sid else con.execute("insert into sources(titre) values (?)", [titre]).lastrowid
            con.execute("update actes set source_id=? where id=?", [sid, acte_id])
        con.execute("insert into faits_sources(fait_id, source_id, acte_id) values (?,?,?) "
                    "on conflict(fait_id, source_id) do update set acte_id=excluded.acte_id", [fait_id, sid, acte_id])
    base._log("faits_sources", "upsert", str(fait_id), {"fait_id": fait_id, "acte_id": acte_id})
    return True


def setup(app):
    def build(cadre):
        etat = {"lignes": [], "coches": set(), "par_iid": {}}
        haut = ttk.Frame(cadre, padding=(0, 0, 0, 6))
        haut.pack(fill="x")
        ttk.Label(haut, text="🔗 Transcriptions à rattacher", font=("Segoe UI", 14, "bold"), foreground=NOIR).pack(side="left", padx=(0, 14))
        cacher = tk.BooleanVar(value=True)
        ttk.Checkbutton(haut, text="cacher celles déjà rattachées", variable=cacher, command=lambda: remplir()).pack(side="left")
        ttk.Button(haut, text="↻ Recalculer", command=lambda: charger()).pack(side="left", padx=8)
        info = tk.StringVar()
        ttk.Label(cadre, textvariable=info, foreground=NOIR, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(cadre, foreground=NOIR, wraplength=1150, justify="left",
                  text="Chaque transcription (en gras) est suivie des événements proposés. ☑ = sera rattaché. Clic sur la case pour "
                       "cocher / décocher. Si l'événement proposé n'est pas le bon : « Choisir un autre événement… ». "
                       "Puis « Rattacher les lignes cochées ».").pack(anchor="w", pady=(0, 4))
        pane = ttk.PanedWindow(cadre, orient="vertical")
        pane.pack(fill="both", expand=True)
        h, b = ttk.Frame(pane), ttk.Frame(pane)
        pane.add(h, weight=3)
        pane.add(b, weight=1)
        cols = (("ok", "", 34), ("evt", "Événement", 170), ("qui", "Personne / couple", 330), ("an", "Année", 70), ("lieu", "Lieu", 330))
        tv = ttk.Treeview(h, columns=[c for c, _, _ in cols], show="tree headings", selectmode="browse")
        tv.heading("#0", text="Transcription")
        tv.column("#0", width=430)
        for c_, t, w in cols:
            tv.heading(c_, text=t)
            tv.column(c_, width=w, anchor="center" if c_ in ("ok", "an") else "w")
        tv.tag_configure("acte", font=("Segoe UI", 10, "bold"), foreground=NOIR)
        tv.tag_configure("fait", foreground=NOIR)
        tv.tag_configure("rien", foreground="#8b0000")
        sy = ttk.Scrollbar(h, command=tv.yview)
        tv.configure(yscrollcommand=sy.set)
        sy.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)
        ttk.Label(b, text="Texte de la transcription :", foreground=NOIR, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ex = tk.Text(b, height=6, wrap="word", font=("Segoe UI", 11), foreground=NOIR, background="#fffdf6")
        ex.pack(fill="both", expand=True)
        bt = ttk.Frame(b)
        bt.pack(fill="x", pady=4)

        def lies():
            return {(f, a) for f, a in app.base.con.execute("select fait_id, acte_id from faits_sources where acte_id is not null")}

        def charger():
            etat["lignes"] = proposer(app.base.con)
            deja = lies()
            etat["coches"] = {(p["fait_id"], l["acte_id"]) for l in etat["lignes"] for p in l["propositions"]
                              if p["choisi"] and (p["fait_id"], l["acte_id"]) not in deja}
            remplir()

        def remplir():
            tv.delete(*tv.get_children())
            etat["par_iid"] = {}
            deja = lies()
            actes_lies = {a for _, a in deja}
            n = 0
            for l in etat["lignes"]:
                if cacher.get() and l["acte_id"] in actes_lies:
                    continue
                a_iid = tv.insert("", "end", text=f"{l['titre'][:70]}   ({l['type']})", open=True, tags=("acte",))
                etat["par_iid"][a_iid] = (l, None)
                for p in l["propositions"]:
                    cle = (p["fait_id"], l["acte_id"])
                    marque = "✔ rattaché" if cle in deja else ("☑" if cle in etat["coches"] else "☐")
                    i = tv.insert(a_iid, "end", text="", values=(marque, p["type"], p["qui"], p["annee"], p["lieu"]), tags=("fait",))
                    etat["par_iid"][i] = (l, p)
                if not l["propositions"]:
                    i = tv.insert(a_iid, "end", text="", values=("", "aucun événement trouvé", "→ « Choisir un autre événement… »", "", ""),
                                  tags=("rien",))
                    etat["par_iid"][i] = (l, None)
                n += 1
            info.set(f"{n} transcription(s) affichée(s) — {len(actes_lies)} déjà rattachée(s) — {len(etat['coches'])} rattachement(s) coché(s)")

        def courant():
            s = tv.selection()
            return etat["par_iid"].get(s[0], (None, None)) if s else (None, None)

        def montrer(*_):
            l, p = courant()
            ex.delete("1.0", "end")
            if l:
                ex.insert("end", l["texte"] or "(transcription vide)")

        def clic(e):
            i = tv.identify_row(e.y)
            if not i or tv.identify_column(e.x) != "#1":
                return
            l, p = etat["par_iid"].get(i, (None, None))
            if not p or tv.set(i, "ok").startswith("✔"):
                return
            cle = (p["fait_id"], l["acte_id"])
            etat["coches"].symmetric_difference_update({cle})
            tv.set(i, "ok", "☑" if cle in etat["coches"] else "☐")
            info.set(re.sub(r"\d+ rattachement\(s\) coché\(s\)$", f"{len(etat['coches'])} rattachement(s) coché(s)", info.get()))

        def ouvrir():
            l, _ = courant()
            if not l:
                app.rien_choisi("une transcription dans la liste")
                return
            trans = os.path.normpath(app.setting("transcriptions_dossier", os.path.join(app.moteur.APPLI, "..", "TRANSCRIPTIONS")))
            img = app.base.un("select fichier from actes_fichiers where acte_id=? and fichier is not null order by ordre", [l["acte_id"]])
            if img and getattr(app, "voir_acte", None):
                racine = app.visionneuse.ch.actes() if getattr(app, "visionneuse", None) else ""
                app.voir_acte([os.path.join(racine, img)], 0, l["titre"])
                return
            p_ = os.path.join(trans, l["fichiers"][0])
            if os.path.exists(p_):
                os.startfile(p_)
            else:
                messagebox.showinfo("Transcription", l["texte"][:3000] or "(vide)")

        def autre():
            l, _ = courant()
            if not l:
                app.rien_choisi("une transcription dans la liste")
                return
            pid = app.ChoixPersonne(app, app.m, "Événement de qui ? (pour un mariage : un des deux époux)").result
            if not pid:
                return
            uids = [u for u, r in app.m.U.items() if pid in (r["conjoint1_id"], r["conjoint2_id"])]
            faits = app.base.q("""select f.id, t.libelle type, f.personne_id, f.union_id, d.annee, v.lieu from faits f
                join types_faits t on t.id=f.type_fait_id left join dates d on d.id=f.date_id left join v_faits v on v.id=f.id
                where f.personne_id=? or f.union_id in (%s) order by d.tri""" % (",".join("?" * len(uids)) or "null"), [pid] + uids)
            if not faits:
                messagebox.showinfo("Rattacher", f"{app.m.nom(pid)} n'a aucun événement en base.")
                return
            w = tk.Toplevel(cadre)
            w.title("Choisir l'événement")
            w.transient(cadre.winfo_toplevel())
            ttk.Label(w, text=f"Événements de {app.m.nom(pid)} :", foreground=NOIR, padding=8).pack(anchor="w")
            lb = tk.Listbox(w, width=90, height=min(18, len(faits)), foreground=NOIR, font=("Segoe UI", 10))
            for f in faits:
                lb.insert("end", f"{f['type']}  {f['annee'] or ''}  {f['lieu'] or ''}" + ("   (couple)" if f["union_id"] else ""))
            lb.pack(fill="both", expand=True, padx=8)

            def ok():
                s = lb.curselection()
                if not s:
                    return
                f = faits[s[0]]
                if f["union_id"]:
                    c1, c2 = app.m.U[str(f["union_id"])]["conjoint1_id"], app.m.U[str(f["union_id"])]["conjoint2_id"]
                    qui = f"{app.m.nom(c1)}  ×  {app.m.nom(c2)}"
                else:
                    qui = app.m.nom(str(f["personne_id"]))
                for p in l["propositions"]:
                    etat["coches"].discard((p["fait_id"], l["acte_id"]))
                l["propositions"].insert(0, dict(fait_id=f["id"], type=f["type"], qui=qui, annee=f["annee"] or "",
                                                 lieu=f["lieu"] or "", score=99, choisi=True))
                etat["coches"].add((f["id"], l["acte_id"]))
                w.destroy()
                remplir()
            ttk.Button(w, text="Prendre cet événement", command=ok).pack(pady=8)
            lb.bind("<Double-1>", lambda e: ok())
            w.grab_set()

        def valider():
            if not etat["coches"]:
                messagebox.showinfo("Rattacher", "Rien n'est coché.")
                return
            if not messagebox.askyesno("Rattacher", f"Rattacher {len(etat['coches'])} transcription(s) à leur événement ?"):
                return
            n = sum(1 for f, a in sorted(etat["coches"]) if rattacher(app.base, f, a))
            app.base.commit()
            etat["coches"].clear()
            app.data_changed()
            remplir()
            messagebox.showinfo("Rattacher", f"{n} rattachement(s) fait(s). Dans la fiche, la source de l'événement porte 📜.")

        for t, fn in (("👁 Ouvrir la transcription", ouvrir), ("➕ Choisir un autre événement…", autre),
                      ("✔ Rattacher les lignes cochées", valider)):
            ttk.Button(bt, text=t, command=fn).pack(side="left", padx=(0, 6))
        tv.bind("<<TreeviewSelect>>", montrer)
        tv.bind("<ButtonRelease-1>", clic)
        charger()

    app.add_main_tab("🔗 Transcriptions à rattacher", build, groupe="recherches")
