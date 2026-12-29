# -*- coding: utf-8 -*-
"""
Extension : Foyers.
Grand onglet « 👪 Foyers » : chercher une famille par le couple, et voir tout le foyer d'un coup d'œil.
- On tape un ou plusieurs mots (ex. « dupont martin ») : chaque mot doit se trouver dans le nom ou les prénoms
  de l'un des deux conjoints. Les couples sont ceux saisis (unions) et ceux connus seulement par un enfant.
- Clic sur un couple : le mini-arbre du foyer. En haut les deux conjoints ; en bas, sur une même ligne, tous les
  enfants qui ont vécu sous ce toit :
    · au milieu, les enfants du couple, reliés au couple par un trait double ;
    · à gauche, les enfants du premier conjoint seul (autre union), reliés à lui seul par un trait simple ;
    · à droite, ceux du second conjoint seul, reliés à lui seul par un trait simple.
  Sous chaque demi-frère / demi-sœur : l'autre parent. Clic sur une case : aller sur la fiche.
- « Autres personnes du foyer » : grand-parent, neveu, domestique… qui vivaient sous ce toit. Bouton
  « ➕ Ajouter une personne au foyer… » ; clic droit sur sa case pour la retirer. Elles sont enregistrées comme
  participation « membre du foyer » (avec le lien) sur le fait « Domicile du couple » de l'union.
- Sous l'arbre : le mariage (n° de noce de chacun) et les autres événements du couple (domicile, divorce…).
Écrit dans la base seulement quand on ajoute ou retire une personne du foyer.
"""
import unicodedata
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

EXTENSION = {
    "nom": "Foyers",
    "version": "2.3",
    "auteur": "Claude",
    "description": "Recherche par couple, avec le mini-arbre du foyer (enfants du couple et demi-frères et sœurs).",
}
NOIR = "#000000"
BLANC = "#FFFFFF"
ZEBRE = "#EEF3FA"
BANDEAU = "#DCE6F2"
FOND_CONJOINT = "#DCE6F2"
FOND_COMMUN = "#E3F1E0"
FOND_DEMI = "#FBF0DC"
FOND_AUTRE = "#EDE7F6"
ROLE = "membre du foyer"
BW, BH, GAP, GROUPE = 160, 56, 12, 34   # case : largeur, hauteur ; écart entre cases, entre groupes


def sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


def setup(app):
    def build(cadre):
        st = ttk.Style()
        st.configure("Foyers.Treeview", rowheight=24, foreground=NOIR, background=BLANC, fieldbackground=BLANC)
        st.configure("Foyers.Treeview.Heading", font=("Segoe UI", 9, "bold"), foreground=NOIR)

        haut = ttk.Frame(cadre, padding=6)
        haut.pack(fill="x")
        ttk.Label(haut, text="Chercher un foyer :", foreground=NOIR).pack(side="left")
        q = tk.StringVar()
        ttk.Entry(haut, textvariable=q, width=30).pack(side="left", padx=4)
        ttk.Label(haut, text="un mot du nom ou du prénom de chacun (ex. « dupont martin »)", foreground=NOIR).pack(side="left", padx=6)
        info = tk.StringVar()
        ttk.Label(haut, textvariable=info, foreground=NOIR).pack(side="right", padx=6)

        pane = ttk.PanedWindow(cadre, orient="horizontal")
        pane.pack(fill="both", expand=True, pady=(4, 0))
        g = ttk.LabelFrame(pane, text=" Foyers ", padding=4)
        d = ttk.Frame(pane, padding=(8, 0, 0, 0))
        pane.add(g, weight=1)
        pane.add(d, weight=4)

        cols = (("foyer", "Couple", 230), ("an", "Mariage", 60), ("enf", "Enfants", 55))
        tv = ttk.Treeview(g, columns=[c for c, _, _ in cols], show="headings", style="Foyers.Treeview")
        for c, t, w in cols:
            tv.heading(c, text=t)
            tv.column(c, width=w, minwidth=40, anchor="w" if c == "foyer" else "center")
        tv.tag_configure("impair", background=ZEBRE, foreground=NOIR)
        tv.tag_configure("pair", background=BLANC, foreground=NOIR)
        sb = ttk.Scrollbar(g, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")

        titre = tk.StringVar()
        tk.Label(d, textvariable=titre, font=("Segoe UI", 15, "bold"), fg=NOIR, anchor="w").pack(fill="x")
        barre = ttk.Frame(d)
        barre.pack(fill="x", pady=(0, 4))
        bt_ajout = ttk.Button(barre, text="➕ Ajouter une personne au foyer…", command=lambda: ajouter_membre())
        bt_ajout.pack(side="left")
        fa = ttk.LabelFrame(d, text=" Le foyer (clic sur une case : aller sur la fiche ; clic droit sur une « autre personne » : la retirer) ", padding=2)
        fa.pack(fill="both", expand=True)
        cv = tk.Canvas(fa, background=BLANC, highlightthickness=0, height=300)
        hs = ttk.Scrollbar(fa, orient="horizontal", command=cv.xview)
        cv.configure(xscrollcommand=hs.set)
        cv.pack(fill="both", expand=True)
        hs.pack(fill="x")
        fe = ttk.LabelFrame(d, text=" Mariage et vie du couple ", padding=2)
        fe.pack(fill="x", pady=(8, 0))
        txt = tk.Text(fe, wrap="word", fg=NOIR, bg=BLANC, font=("Segoe UI", 10), padx=10, pady=6, height=7,
                      relief="flat", borderwidth=0, cursor="arrow")
        txt.pack(fill="x")
        txt.tag_configure("etiq", font=("Segoe UI", 10, "bold"), foreground=NOIR)
        txt.tag_configure("corps", foreground=NOIR)

        etat = {"F": {}, "cur": None}

        def zebrer(arbre):
            for k, it in enumerate(arbre.get_children("")):
                arbre.item(it, tags=("impair" if k % 2 else "pair",))

        tv.bind("<ButtonRelease-1>", lambda ev: tv.after_idle(lambda: zebrer(tv))
                if tv.identify_region(ev.x, ev.y) == "heading" else None, add="+")

        def M():
            return app.m

        def nom(pid):
            return M().nom(pid) if pid and pid in M().P else "inconnu(e)"

        def annee(pid, *types):
            f = M().premier(pid, *types) if pid in M().P else None
            return app.year(f["date"]) if f and f.get("date") else None

        def tri_naissance(pid):
            return (annee(pid, "Naissance", "Baptême") or 9999, M().nom(pid))

        def fin_de(pid):
            """Année de décès (ou d'inhumation) de pid, ou None."""
            return annee(pid, "Décès", "Inhumation") if pid else None

        def union_entre(x, y):
            return next((u for u, o in M().P[x]["unions"] if o == y), None) if x in M().P else None

        def fin_union(uid, x, y):
            """Année où le foyer x × y s'arrête : divorce, ou mort de l'un des deux (la plus tôt)."""
            ans = [fin_de(x), fin_de(y)]
            if uid:
                ans += [app.year(f["date"]) for f in M().F if f.get("union_id") == uid and f["type"] == "Divorce" and f.get("date")]
            ans = [a for a in ans if a]
            return min(ans) if ans else None

        def debut_union(x, y):
            """Pour ranger les unions de x : (n° de noce, année de début). Début = mariage, sinon 1er enfant commun."""
            m = M()
            uid = union_entre(x, y)
            rg = m.rang(x, uid) if (uid and hasattr(m, "rang")) else None
            mar = next((app.year(f["date"]) for f in m.F if uid and f.get("union_id") == uid and f["type"] == "Mariage" and f.get("date")), None)
            nes = [annee(c, "Naissance", "Baptême") for c, q in m.P.items() if {q.get("pere_id"), q.get("mere_id")} >= {x, y}]
            nes = [n for n in nes if n]
            return rg, min([v for v in (mar, min(nes) if nes else None) if v] or [None])

        def sous_ce_toit(c, parent, conjoint, uid):
            """L'enfant c de « parent » (pas de « conjoint ») a-t-il pu vivre dans le foyer parent × conjoint ?
            Non s'il est né après la fin de ce foyer (divorce, mort d'un des deux), ou s'il vient d'une union de
            « parent » plus tardive que celle-ci (n° de noce plus grand ; sinon début plus tardif)."""
            m = M()
            nais = annee(c, "Naissance", "Baptême")
            fin = fin_union(uid, parent, conjoint)
            if nais and fin and nais > fin:
                return False
            p = m.P[c]
            autre = next((o for o in (p.get("pere_id"), p.get("mere_id")) if o and o != parent), None)
            if autre:
                (r_ici, d_ici), (r_la, d_la) = debut_union(parent, conjoint), debut_union(parent, autre)
                if r_ici and r_la:
                    return r_la < r_ici
                if d_ici and d_la and d_la > d_ici:
                    return False
            return True

        # ------------------------------------------------------------ données
        def charger():
            m = M()
            F = {}
            for uid, u in m.U.items():
                F[("u", uid)] = {"uid": uid, "a": u.get("conjoint1_id"), "b": u.get("conjoint2_id")}
            paires = {frozenset(x for x in (f["a"], f["b"]) if x) for f in F.values()}
            for c, p in m.P.items():   # couples connus seulement par un enfant
                pe, me = p.get("pere_id"), p.get("mere_id")
                if pe and me and frozenset((pe, me)) not in paires:
                    paires.add(frozenset((pe, me)))
                    F[("p", pe, me)] = {"uid": None, "a": pe, "b": me}
            enfants_de = {}
            for c, p in m.P.items():
                for x in (p.get("pere_id"), p.get("mere_id")):
                    if x:
                        enfants_de.setdefault(x, []).append(c)
            for f in F.values():
                a, b = f["a"], f["b"]
                if a and b and m.P.get(a, {}).get("sexe") == "F" and m.P.get(b, {}).get("sexe") == "H":
                    f["a"], f["b"] = a, b = b, a   # l'homme à gauche, la femme à droite
                ea, eb = set(enfants_de.get(a, [])), set(enfants_de.get(b, []))
                f["communs"] = sorted(ea & eb, key=tri_naissance)
                f["de_a"] = sorted((c for c in ea - eb if sous_ce_toit(c, a, b, f["uid"])), key=tri_naissance)
                f["de_b"] = sorted((c for c in eb - ea if sous_ce_toit(c, b, a, f["uid"])), key=tri_naissance)
                f["mar"] = next((x for x in m.F if f["uid"] and x.get("union_id") == f["uid"] and x["type"] == "Mariage"), None)
                deja = set(f["communs"]) | set(f["de_a"]) | set(f["de_b"]) | {a, b}
                f["membres"] = []
                for x in m.F:
                    if f["uid"] and x.get("union_id") == f["uid"]:
                        for r in m.PF.get(x["id"], []):
                            if (r.get("role") or "") == ROLE and r["personne_id"] not in deja:
                                deja.add(r["personne_id"])
                                f["membres"].append((r["personne_id"], r.get("lien") or "", r["id"]))
                noms = [m.P[x]["nom"] for x in (a, b) if x in m.P]
                f["titre"] = " × ".join(noms) if noms else "?"
                f["court"] = " × ".join(f"{m.P[x]['nom']} {(m.P[x]['prenoms'] or '').split(' ')[0]}".strip() for x in (a, b) if x in m.P)   # patronyme d'abord
                f["cherche"] = sans_accent(" ".join(f"{m.P[x]['nom']} {m.P[x]['prenoms']}" for x in (a, b) if x in m.P))
            etat["F"] = F

        def remplir(*_):
            sel = tv.selection()
            tv.delete(*tv.get_children(""))
            mots = sans_accent(q.get()).split()
            k = 0
            for cle, f in etat["F"].items():
                if mots and not all(w in f["cherche"] for w in mots):
                    continue
                mar = f["mar"]
                n = len(f["communs"]) + len(f["de_a"]) + len(f["de_b"])
                tv.insert("", "end", iid="|".join(str(x) for x in cle),
                          values=(f["court"], app.year(mar["date"]) if mar and mar.get("date") else "", n or ""))
                k += 1
            zebrer(tv)
            if sel and tv.exists(sel[0]):
                tv.selection_set(sel[0])
                tv.see(sel[0])
            elif k == 1:
                tv.selection_set(tv.get_children("")[0])
            info.set(f"{k} foyer(s) sur {len(etat['F'])}")

        # ------------------------------------------------------------ dessin
        def case(x, y, pid, fond, sous=None):
            p = M().P.get(pid, {})
            l1 = f"{p.get('nom', '')} {p.get('prenoms') or ''}".strip() or "inconnu(e)"   # toujours le patronyme d'abord
            n, dc = annee(pid, "Naissance", "Baptême"), annee(pid, "Décès", "Inhumation")
            l2 = ((f"° {n}" if n else "") + (f"  † {dc}" if dc else "")).strip()
            tag = f"p_{pid}"
            cv.create_rectangle(x, y, x + BW, y + BH, fill=fond, outline=NOIR, width=1, tags=(tag, "case"))
            cv.create_text(x + BW / 2, y + 21, text=l1, font=("Segoe UI", 9, "bold"), fill=NOIR, width=BW - 8, tags=(tag, "case"))
            if l2:
                cv.create_text(x + BW / 2, y + 46, text=l2, font=("Segoe UI", 9), fill=NOIR, tags=(tag, "case"))
            if sous:
                cv.create_text(x + BW / 2, y + BH + 11, text=sous, font=("Segoe UI", 8), fill=NOIR, width=BW + 6)
            cv.tag_bind(tag, "<Button-1>", lambda e, p=pid: app.goto_person(p))
            cv.tag_bind(tag, "<Enter>", lambda e: cv.configure(cursor="hand2"))
            cv.tag_bind(tag, "<Leave>", lambda e: cv.configure(cursor=""))

        def trait(pts, double=False):
            """Un segment (x1, y1, x2, y2) ; double = deux traits parallèles, écartés de 4 points."""
            x1, y1, x2, y2 = pts
            if not double:
                cv.create_line(x1, y1, x2, y2, fill=NOIR, width=1.5)
                return
            vertical = abs(x1 - x2) < abs(y1 - y2)
            for d in (-2, 2):
                if vertical:
                    cv.create_line(x1 + d, y1, x2 + d, y2, fill=NOIR, width=1)
                else:
                    cv.create_line(x1 - 2, y1 + d, x2 + 2, y2 + d, fill=NOIR, width=1)

        def groupe(xs, y_barre, x_depart, y_depart, double, y_enf):
            """Relie un point de départ (parent ou couple) à une rangée d'enfants dont les cases commencent aux xs."""
            if not xs:
                return
            centres = [x + BW / 2 for x in xs]
            gauche, droite = min(centres + [x_depart]), max(centres + [x_depart])
            trait((x_depart, y_depart, x_depart, y_barre), double)
            trait((gauche, y_barre, droite, y_barre), double)
            for c in centres:
                trait((c, y_barre, c, y_enf), double)

        def dessiner(f):
            cv.delete("all")
            if not f:
                return
            m = M()
            a, b = f["a"], f["b"]
            de_a, communs, de_b = f["de_a"], f["communs"], f["de_b"]
            # rangée des enfants : demi de a | communs | demi de b
            xs_a, xs_c, xs_b = [], [], []
            x = 20
            for lst, xs in ((de_a, xs_a), (communs, xs_c), (de_b, xs_b)):
                if lst:
                    if xs_a or xs_c:
                        x += GROUPE - GAP
                    for _ in lst:
                        xs.append(x)
                        x += BW + GAP
            largeur_enf = x - GAP + 20 if (xs_a or xs_c or xs_b) else 0
            largeur = max(cv.winfo_width(), largeur_enf, 2 * BW + 220)
            # les conjoints : au-dessus de leurs enfants si possible
            def milieu(xs):
                return (min(xs) + max(xs) + BW) / 2
            cx = milieu(xs_c) if xs_c else largeur / 2
            xa = (milieu(xs_a) - BW / 2) if xs_a else cx - BW - 60
            xb = (milieu(xs_b) - BW / 2) if xs_b else cx + 60
            xa, xb = min(xa, cx - BW - 40), max(xb, cx + 40)
            dec = 20 - min([xa] + xs_a + xs_c + xs_b)   # tout décaler si un conjoint sort à gauche
            if dec > 0:
                xa, xb, cx = xa + dec, xb + dec, cx + dec
                xs_a[:], xs_c[:], xs_b[:] = [v + dec for v in xs_a], [v + dec for v in xs_c], [v + dec for v in xs_b]
            largeur = max(largeur, xb + BW + 20)
            ya, ye = 16, 160
            if a:
                case(xa, ya, a, FOND_CONJOINT)
            if b:
                case(xb, ya, b, FOND_CONJOINT)
            ym = ya + BH / 2
            cv.create_line(xa + BW, ym, xb, ym, fill=NOIR, width=1.5)   # le trait du couple
            mar = f["mar"]
            lbl = "×" + (f"  {app.year(mar['date'])}" if mar and mar.get("date") else ("" if f["uid"] else "  (union non saisie)"))
            cv.create_text((xa + BW + xb) / 2, ym - 10, text=lbl, font=("Segoe UI", 10, "bold"), fill=NOIR)
            xm = (xa + BW + xb) / 2
            groupe(xs_c, ye - 30, xm, ym, False, ye)                         # trait des deux parents : enfants du couple
            groupe(xs_a, ye - 18, xa + BW / 2, ya + BH, False, ye)           # trait simple : enfants de a seul
            groupe(xs_b, ye - 18, xb + BW / 2, ya + BH, False, ye)           # trait simple : enfants de b seul
            for lst, xs, fond, parent in ((de_a, xs_a, FOND_DEMI, a), (communs, xs_c, FOND_COMMUN, None), (de_b, xs_b, FOND_DEMI, b)):
                for pid, x0 in zip(lst, xs):
                    sous = None
                    if parent:
                        p = m.P[pid]
                        autre = next((o for o in (p.get("pere_id"), p.get("mere_id")) if o and o != parent), None)
                        sous = "autre parent : " + (nom(autre) if autre else "inconnu")
                    case(x0, ye, pid, fond, sous)
            if not (de_a or communs or de_b):
                cv.create_text(largeur / 2, ye + 20, text="aucun enfant connu", font=("Segoe UI", 10, "italic"), fill=NOIR)
            # autres personnes du foyer
            ly = ye + BH + 40
            if f["membres"]:
                cv.create_text(20, ly, text="Autres personnes du foyer :", anchor="w", font=("Segoe UI", 10, "bold"), fill=NOIR)
                x0 = 20
                for pid, lien, rid in f["membres"]:
                    case(x0, ly + 14, pid, FOND_AUTRE, lien or None)
                    cv.tag_bind(f"p_{pid}", "<Button-3>", lambda e, p=pid, r=rid: retirer_membre(p, r))
                    x0 += BW + GAP
                largeur = max(largeur, x0 + 20)
                ly += 14 + BH + 34
            # légende
            for k, (fond, t) in enumerate(((FOND_COMMUN, "enfant du couple (trait venant des deux parents)"),
                                            (FOND_DEMI, "enfant d'un seul des deux (trait venant de son seul parent)"),
                                            (FOND_AUTRE, "autre personne du foyer"))):
                lx, lyk = 20, ly + k * 20
                cv.create_rectangle(lx, lyk, lx + 14, lyk + 14, fill=fond, outline=NOIR)
                cv.create_text(lx + 20, lyk + 7, text=t, anchor="w", font=("Segoe UI", 9), fill=NOIR)
            cv.configure(scrollregion=(0, 0, largeur, ly + 70), height=max(300, int(ly + 70)))

        def details(f):
            txt.configure(state="normal")
            txt.delete("1.0", "end")
            if f:
                m = M()
                mar, uid = f["mar"], f["uid"]
                txt.insert("end", "Mariage : ", "etiq")
                if mar:
                    txt.insert("end", (app.fdate(mar["date"]) or "date inconnue") + (f", {mar['lieu']}" if mar.get("lieu") else "")
                               + (f" — {mar['detail']}" if mar.get("detail") else "") + "\n", "corps")
                else:
                    txt.insert("end", ("inconnu" if uid else "union non saisie dans la base (couple connu par ses enfants)") + "\n", "corps")
                for x in (f["a"], f["b"]):
                    rg = m.rang(x, uid) if (x and uid and hasattr(m, "rang")) else None
                    if rg:
                        txt.insert("end", f"{nom(x)} : ", "etiq")
                        txt.insert("end", f"{'1re' if rg == 1 else f'{rg}e'} noce\n", "corps")
                for ev in sorted((e for e in m.F if uid and e.get("union_id") == uid and e["type"] != "Mariage"),
                                 key=lambda e: app.year(e.get("date")) or 9999):
                    txt.insert("end", f"{ev['type']} : ", "etiq")
                    txt.insert("end", " ".join(v for v in (app.fdate(ev.get("date")) or "", ev.get("adresse") or "", ev.get("lieu") or "",
                                                          ("— " + ev["detail"]) if ev.get("detail") else "") if v) + "\n", "corps")
            txt.configure(state="disabled")

        def ajouter_membre():
            f = etat["cur"]
            if not f:
                return messagebox.showinfo("Foyer", "Choisis d'abord un couple dans la liste.")
            ch = app.ChoixPersonne(app, app.m, "Personne qui vivait dans ce foyer", nouveau=True).result
            if ch == "__nouveau__":
                ch = app.nouvelle_personne({})
            if not ch:
                return
            lien = simpledialog.askstring("Lien avec le foyer",
                                          f"Qui est {app.m.nom(ch)} pour ce foyer ?\n(ex. grand-mère, neveu, domestique, pensionnaire)",
                                          parent=app)
            if lien is None:
                return
            b = app.db
            uid = f["uid"]
            if not uid:   # couple connu seulement par ses enfants : on crée l'union
                uid = b.upsert("unions", {"conjoint1_id": f["a"], "conjoint2_id": f["b"], "origine": "manuel"})
            dom = next((x for x in app.m.F if x.get("union_id") == str(uid) and x["type"] == "Domicile du couple"), None)
            fid = dom["id"] if dom else b.upsert("faits", {"type": "Domicile du couple", "union_id": uid, "origine": "manuel"})
            b.upsert("participations", {"fait_id": fid, "personne_id": ch, "role": ROLE, "lien": lien.strip()})
            b.commit()
            app.data_changed()

        def retirer_membre(pid, rid):
            if messagebox.askyesno("Foyer", f"Retirer {app.m.nom(pid)} des personnes de ce foyer ?\n"
                                            "(la personne reste dans la base ; seul son lien avec ce foyer est effacé)"):
                app.db.delete("participations", rid)
                app.db.commit()
                app.data_changed()

        def montrer(*_):
            sel = tv.selection()
            f = None
            if sel:
                parts = sel[0].split("|")
                f = etat["F"].get(("u", parts[1]) if parts[0] == "u" else ("p", parts[1], parts[2]))
            etat["cur"] = f
            titre.set(f"Foyer {f['titre']}" if f else "")
            dessiner(f)
            details(f)

        tv.bind("<<TreeviewSelect>>", montrer)
        q.trace_add("write", lambda *_: remplir())
        cv.bind("<Configure>", lambda e: dessiner(etat["cur"]) if etat["cur"] else None)

        def rafraichir():
            charger()
            remplir()
            montrer()

        app.on("data_changed", rafraichir)
        rafraichir()

    app.add_main_tab("👪 Foyers", build, groupe="references")
