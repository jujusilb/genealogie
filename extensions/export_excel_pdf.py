# -*- coding: utf-8 -*-
"""Export Excel / PDF.

- Fichier > Exporter en Excel (.xlsx) : un classeur avec une feuille « Personnes » lisible
  (naissance, décès, parents…), une feuille « Renseignements », puis une feuille par table de la base.
- Fichier > Exporter un acte transcrit en PDF : l'image de l'acte (toutes ses pages) + sa transcription,
  dans un seul PDF facile à envoyer ou imprimer. Aussi un bouton « 📄 PDF » dans la visionneuse
  (il prend le texte affiché, même pas encore enregistré).
Rien n'est jamais écrit dans le dossier SOURCE (lecture seule).
"""
import io
import os
import datetime
from tkinter import filedialog, messagebox

EXTENSION = {
    "nom": "Export Excel / PDF",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Exporter la base en Excel (.xlsx) ; exporter un acte transcrit (image + transcription) en PDF.",
}

APPLI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENEALOGIE = os.path.dirname(APPLI)
SOURCE = os.path.join(GENEALOGIE, "SOURCE")
POLICES = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def _dans_source(p):
    p, s = os.path.normcase(os.path.abspath(p)), os.path.normcase(os.path.abspath(SOURCE))
    return p == s or p.startswith(s + os.sep)


def _dossier(app):
    d = app.setting("export_dossier") or GENEALOGIE
    return d if os.path.isdir(d) else GENEALOGIE


def _demander_sortie(app, titre, nom, ext, types):
    p = filedialog.asksaveasfilename(title=titre, initialdir=_dossier(app), initialfile=nom + ext,
                                     defaultextension=ext, filetypes=types)
    if not p:
        return None
    if _dans_source(p):
        messagebox.showerror(titre, "Le dossier SOURCE est en lecture seule : choisis un autre endroit.")
        return None
    app.set_setting("export_dossier", os.path.dirname(p))
    return p


# ===================================================================== Excel
def exporter_excel(app, chemin):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    m, fd = app.m, app.fdate
    wb = Workbook()
    gras = Font(bold=True, color="000000")
    fond = PatternFill("solid", fgColor="DCE6F2")

    def propre(v):
        if isinstance(v, str):
            return ILLEGAL_CHARACTERS_RE.sub("", v)
        if v is None or isinstance(v, (int, float, datetime.date, datetime.datetime)):
            return v
        return str(v)

    def feuille(ws, entetes, lignes, largeurs=None):
        ws.append(entetes)
        for c in ws[1]:
            c.font, c.fill = gras, fond
        for r in lignes:
            ws.append([propre(v) for v in r])
        ws.freeze_panes = "A2"
        if ws.max_row > 1:
            ws.auto_filter.ref = ws.dimensions
        for i, h in enumerate(entetes):
            lettre = ws.cell(row=1, column=i + 1).column_letter
            if largeurs:
                w = largeurs[i]
            else:
                w = max([len(str(h))] + [len(str(ws.cell(row=k, column=i + 1).value or ""))
                                         for k in range(2, min(ws.max_row, 300) + 1)])
            ws.column_dimensions[lettre].width = min(max(w + 2, 8), 60)

    def evt(pid, *types):
        f = m.premier(pid, *types) or {}
        return fd(f.get("date")) if f.get("date") else "", f.get("lieu") or ""

    # ---- Personnes (lisible)
    ws = wb.active
    ws.title = "Personnes"
    lignes = []
    for pid, p in sorted(m.P.items(), key=lambda kv: (kv[1].get("nom") or "", kv[1].get("prenoms") or "")):
        nd, nl = evt(pid, "Naissance", "Baptême")
        dd, dl = evt(pid, "Décès", "Inhumation")
        lignes.append([p.get("nom"), p.get("prenoms"), p.get("sexe"), p.get("sosa"), p.get("branche"), nd, nl, dd, dl,
                       m.nom(p["pere_id"]) if p.get("pere_id") in m.P else "",
                       m.nom(p["mere_id"]) if p.get("mere_id") in m.P else "",
                       "; ".join(m.nom(o) for _, o in p.get("unions", []) if o in m.P),
                       len(p.get("enfants", [])), pid])
    feuille(ws, ["Nom", "Prénoms", "Sexe", "Sosa", "Branche", "Naissance", "Lieu de naissance", "Décès", "Lieu de décès",
                 "Père", "Mère", "Conjoint(s)", "Enfants", "id"], lignes)

    # ---- Renseignements (avec le nom de la personne)
    ws = wb.create_sheet("Renseignements")
    lignes = []
    for f in m.F:
        qui = m.nom(f["personne_id"]) if f.get("personne_id") in m.P else ""
        if not qui and f.get("union_id") in m.U:
            u = m.U[f["union_id"]]
            qui = " × ".join(m.nom(x) for x in (u["conjoint1_id"], u["conjoint2_id"]) if x in m.P)
        lignes.append([qui, f.get("type"), fd(f.get("date")) if f.get("date") else "", f.get("lieu"), f.get("adresse"),
                       f.get("detail"), f.get("age"), f.get("source"), f.get("id")])
    lignes.sort(key=lambda r: (r[0] or "", r[1] or ""))
    feuille(ws, ["Personne", "Type", "Date", "Lieu", "Adresse", "Détail", "Âge", "Source", "id"], lignes)

    # ---- une feuille par table de la base (données brutes, identifiants entiers et clés étrangères)
    for (t,) in app.db.con.execute("select name from sqlite_master where type='table' and name not in ('journal','sqlite_sequence') "
                                   "order by name").fetchall():
        ws = wb.create_sheet(("table " + t)[:31])
        cur = app.db.con.execute(f'select * from "{t}" order by 1')
        feuille(ws, [c[0] for c in cur.description], [tuple(r) for r in cur.fetchall()])
    wb.save(chemin)
    return len(m.P), len(m.F), len(wb.sheetnames)


# ===================================================================== PDF d'un acte
def _pages_image(fichier):
    """Pages de l'acte -> liste de (octets PNG/JPEG, largeur, hauteur)."""
    import pymupdf
    ext = os.path.splitext(fichier)[1].lower()
    out = []
    if ext == ".pdf":
        with pymupdf.open(fichier) as src:
            for pg in src:
                pix = pg.get_pixmap(dpi=150)
                out.append((pix.tobytes("png"), pix.width, pix.height))
        return out
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(fichier) as im:
        for k in range(getattr(im, "n_frames", 1)):
            im.seek(k)
            fr = ImageOps.exif_transpose(im.convert("RGB"))
            if max(fr.size) > 3000:  # PDF raisonnable : 3000 px suffisent pour lire un acte
                fr.thumbnail((3000, 3000))
            b = io.BytesIO()
            fr.save(b, "JPEG", quality=88)
            out.append((b.getvalue(), fr.width, fr.height))
    return out


def exporter_pdf_acte(fichier, texte, sortie, chemin_affiche=""):
    import pymupdf
    W, H = pymupdf.paper_size("a4")
    MG = 42
    reg = os.path.join(POLICES, "arial.ttf")
    grs = os.path.join(POLICES, "arialbd.ttf")
    if not os.path.exists(reg):
        reg = grs = None
    f_reg = pymupdf.Font(fontfile=reg) if reg else pymupdf.Font("helv")
    f_grs = pymupdf.Font(fontfile=grs) if grs else pymupdf.Font("hebo")
    doc = pymupdf.open()

    def ecrire(page, x, y, t, taille, gras=False):
        kw = dict(fontsize=taille, color=(0, 0, 0))
        if reg:
            kw.update(fontname="AB" if gras else "AR", fontfile=grs if gras else reg)
        else:
            kw.update(fontname="hebo" if gras else "helv")
        page.insert_text((x, y), t, **kw)

    def couper(t, font, taille, largeur):
        """Découpe un paragraphe en lignes qui tiennent dans la largeur."""
        lignes, cur = [], ""
        for mot in t.replace("\t", "    ").split(" "):
            essai = (cur + " " + mot) if cur else mot
            if font.text_length(essai, fontsize=taille) <= largeur:
                cur = essai
                continue
            if cur:
                lignes.append(cur)
            while font.text_length(mot, fontsize=taille) > largeur:  # mot trop long : coupé
                k = len(mot)
                while k > 1 and font.text_length(mot[:k], fontsize=taille) > largeur:
                    k -= 1
                lignes.append(mot[:k])
                mot = mot[k:]
            cur = mot
        lignes.append(cur)
        return lignes

    # ---- page 1 : titre + première image
    titre = os.path.splitext(os.path.basename(fichier))[0]
    page = doc.new_page(width=W, height=H)
    y = MG + 16
    for lg in couper(titre, f_grs, 16, W - 2 * MG):
        ecrire(page, MG, y, lg, 16, gras=True)
        y += 20
    for lg in couper("Fichier : " + (chemin_affiche or fichier), f_reg, 8.5, W - 2 * MG):
        ecrire(page, MG, y, lg, 8.5)
        y += 11
    ecrire(page, MG, y, "Exporté le " + datetime.date.today().strftime("%d/%m/%Y"), 8.5)
    y += 14
    images = _pages_image(fichier)
    for k, (octets, w, h) in enumerate(images):
        if k:
            page = doc.new_page(width=W, height=H)
            y = MG
        page.insert_image(pymupdf.Rect(MG, y, W - MG, H - MG - 14), stream=octets, keep_proportion=True)

    # ---- transcription
    if texte and texte.strip():
        page = doc.new_page(width=W, height=H)
        y = MG + 14
        ecrire(page, MG, y, "Transcription", 14, gras=True)
        y += 24
        T, IL = 11, 15
        for par in texte.replace("\r\n", "\n").split("\n"):
            for lg in (couper(par, f_reg, T, W - 2 * MG) if par.strip() else [""]):
                if y > H - MG - 14:
                    page = doc.new_page(width=W, height=H)
                    y = MG + 12
                ecrire(page, MG, y, lg, T)
                y += IL

    # ---- numéros de page
    n = doc.page_count
    for i, pg in enumerate(doc):
        t = f"{titre} — page {i + 1} / {n}"
        ecrire(pg, W - MG - f_reg.text_length(t, fontsize=8), H - MG / 2, t, 8)
    doc.save(sortie, garbage=3, deflate=True)
    doc.close()
    return n, len(images)


# ===================================================================== branchement
def setup(app):
    def transcription(fichier):
        if hasattr(app, "transcription_de"):  # extension Visionneuse active
            p = app.transcription_de(fichier)
        else:
            rel = os.path.relpath(fichier, os.path.join(SOURCE, "PRINCIPAL"))
            p = os.path.join(GENEALOGIE, "TRANSCRIPTIONS", os.path.splitext(rel)[0] + ".txt")
        for enc in ("utf-8-sig", "cp1252"):
            try:
                with open(p, encoding=enc) as fh:
                    return fh.read()
            except UnicodeDecodeError:
                continue
            except OSError:
                return None
        return None

    def affiche(fichier):
        vis = getattr(app, "visionneuse", None)
        racine = vis.ch.actes() if vis else os.path.join(SOURCE, "PRINCIPAL")
        try:
            r = os.path.relpath(fichier, racine)
            return fichier if r.startswith("..") else r
        except ValueError:
            return fichier

    def pdf(fichier, texte, parent=None):
        if not (texte and texte.strip()):
            if not messagebox.askyesno("PDF de l'acte", "Cet acte n'a pas encore de transcription.\n\n"
                                                        "Faire quand même le PDF avec l'image seule ?", parent=parent):
                return
        nom = os.path.splitext(os.path.basename(fichier))[0]
        sortie = _demander_sortie(app, "Enregistrer le PDF de l'acte", nom, ".pdf", [("PDF", "*.pdf")])
        if not sortie:
            return
        try:
            n, ni = exporter_pdf_acte(fichier, texte, sortie, affiche(fichier))
        except Exception as e:
            messagebox.showerror("PDF de l'acte", f"Le PDF n'a pas pu être fait :\n{e}", parent=parent)
            return
        if messagebox.askyesno("PDF de l'acte", f"PDF créé ({n} page(s)) :\n{sortie}\n\nL'ouvrir maintenant ?", parent=parent):
            os.startfile(sortie)

    def menu_pdf():
        vis = getattr(app, "visionneuse", None)
        f = filedialog.askopenfilename(title="Choisir l'acte (image ou PDF)",
                                       initialdir=vis.ch.actes() if vis else os.path.join(SOURCE, "PRINCIPAL"),
                                       filetypes=[("Actes", "*.jpg *.jpeg *.png *.tif *.tiff *.bmp *.gif *.webp *.jfif *.pdf"),
                                                  ("Tous", "*.*")])
        if f:
            pdf(os.path.normpath(f), transcription(f))

    def menu_excel():
        sortie = _demander_sortie(app, "Exporter en Excel", "genealogie_" + datetime.date.today().strftime("%Y%m%d"),
                                  ".xlsx", [("Excel", "*.xlsx")])
        if not sortie:
            return
        try:
            n_p, n_f, n_s = exporter_excel(app, sortie)
        except PermissionError:
            messagebox.showerror("Exporter en Excel", "Le fichier est sans doute ouvert dans Excel : ferme-le et recommence.")
            return
        if messagebox.askyesno("Exporter en Excel", f"Classeur créé : {n_s} feuilles ({n_p} personnes, {n_f} renseignements).\n"
                                                    f"{sortie}\n\nL'ouvrir maintenant ?"):
            os.startfile(sortie)

    app.add_menu_command("Exporter en Excel (.xlsx)…", menu_excel, menu="exporter")
    app.add_menu_command("Exporter un acte transcrit en PDF…", menu_pdf, menu="exporter")

    def bouton_visionneuse():  # la visionneuse se charge après cette extension : on attend la fin du chargement
        if hasattr(app, "add_bouton_visionneuse"):
            app.add_bouton_visionneuse("📄 PDF", lambda win, f, texte: pdf(f, texte if texte is not None else transcription(f), win))
    app.after(0, bouton_visionneuse)
