# -*- coding: utf-8 -*-
"""Onglet « 📖 Récit » sur la fiche : récit de vie écrit à partir des renseignements, retouchable, lu à voix haute.

Le moteur du récit et les voix sont dans le dossier « recit_de_vie » à côté de ce fichier.
Pour retirer le récit : supprimer ce fichier ET le dossier recit_de_vie (les récits retouchés restent dans la base).
"""
import os
import re
import datetime
import importlib.util
import shutil
import tempfile
import threading
import urllib.request
import zipfile
import tkinter as tk
from tkinter import ttk, messagebox

EXTENSION = {
    "nom": "Récit de vie",
    "version": "1.0",
    "auteur": "Claude",
    "description": "Onglet Récit : texte de vie automatique, corrigeable, lu à voix haute (voix portables + Windows).",
}

DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recit_de_vie")


# Voix portables (Piper) : téléchargées à la demande, la première fois qu'on lit un récit
PIPER_ZIP = "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip"
HF = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/fr/fr_FR"
VOIX_A_TELECHARGER = [f"{HF}/{n}/medium/fr_FR-{n}-medium.onnx{e}" for n in ("siwis", "tom") for e in ("", ".json")]


def telecharger_voix(dossier, progres):
    """Piper + voix Siwis et Tom -> dossier (extensions/recit_de_vie/voix). progres(texte, fraction 0..1).
    Tout est d'abord écrit dans un dossier temporaire : rien n'est mis en place si un téléchargement échoue."""
    tmp = tempfile.mkdtemp(prefix="voix_")
    try:
        fichiers = [PIPER_ZIP] + VOIX_A_TELECHARGER
        for k, url in enumerate(fichiers):
            nom = url.rsplit("/", 1)[-1]
            req = urllib.request.Request(url, headers={"User-Agent": "genealogie-appli"})
            with urllib.request.urlopen(req, timeout=60) as r, open(os.path.join(tmp, nom), "wb") as f:
                total, fait = int(r.headers.get("Content-Length") or 0), 0
                while True:
                    bloc = r.read(1 << 16)
                    if not bloc:
                        break
                    f.write(bloc)
                    fait += len(bloc)
                    progres(f"{nom} : {fait // 2 ** 20} / {total // 2 ** 20 or '?'} Mo",
                            (k + (fait / total if total else 0)) / len(fichiers))
                if total and fait != total:
                    raise IOError(f"{nom} : téléchargement incomplet")
        progres("Installation…", 1)
        ext = os.path.join(tmp, "zip")
        with zipfile.ZipFile(os.path.join(tmp, PIPER_ZIP.rsplit("/", 1)[-1])) as z:
            z.extractall(ext)
        exe = next((os.path.join(d, "piper.exe") for d, _, fs in os.walk(ext) if "piper.exe" in fs), None)
        if not exe:
            raise IOError("piper.exe introuvable dans le zip téléchargé")
        os.makedirs(dossier, exist_ok=True)
        cible = os.path.join(dossier, "piper")
        if os.path.isdir(cible):
            shutil.rmtree(cible)
        shutil.move(os.path.dirname(exe), cible)
        for url in VOIX_A_TELECHARGER:
            nom = url.rsplit("/", 1)[-1]
            shutil.move(os.path.join(tmp, nom), os.path.join(dossier, nom))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _moteur():
    spec = importlib.util.spec_from_file_location("recit_de_vie_moteur", os.path.join(DOSSIER, "recit_vie.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _date_iso(s):
    """'2026-12-13T10:20:00' -> '13/12/2026'"""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s or "")
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else (s or "")


def setup(app):
    M = _moteur()
    E = {"pid": None, "auto": "", "charge": None}

    def build(fr):
        bar = ttk.Frame(fr)
        bar.pack(fill="x", pady=(0, 4))
        E["btn"] = btn = tk.Button(bar, text="🔊  Lire à voix haute", font=("Segoe UI", 11, "bold"), fg="#000000",
                                   bg="#dfe9f7", activebackground="#c5d8f2", relief="raised", padx=10, command=lire)
        btn.pack(side="left")
        ttk.Label(bar, text="  Voix :").pack(side="left")
        E["cb"] = cb = ttk.Combobox(bar, state="readonly", width=26)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: changer_voix())
        ttk.Label(bar, text="  Vitesse :").pack(side="left")
        E["vitesse"] = vitesse = tk.IntVar(value=int(app.setting("voix_vitesse", "0") or 0))
        tk.Scale(bar, from_=-5, to=5, orient="horizontal", variable=vitesse, length=110, showvalue=True, fg="#000000",
                 command=lambda v: app.set_setting("voix_vitesse", v)).pack(side="left")
        bar2 = ttk.Frame(fr)
        bar2.pack(fill="x", pady=(0, 4))
        ttk.Button(bar2, text="💾 Enregistrer mes corrections", command=enregistrer).pack(side="left")
        ttk.Button(bar2, text="↺ Refaire le texte automatique", command=refaire).pack(side="left", padx=4)
        E["etat"] = tk.StringVar()
        tk.Label(fr, textvariable=E["etat"], fg="#000000", anchor="w", justify="left",
                 font=("Segoe UI", 9, "bold")).pack(fill="x")
        zone = ttk.Frame(fr)
        zone.pack(fill="both", expand=True)
        E["txt"] = txt = tk.Text(zone, wrap="word", font=("Georgia", 12), padx=14, pady=10, undo=True,
                                 foreground="#000000", background="#fffdf6", insertbackground="#000000", spacing2=3)
        sb = ttk.Scrollbar(zone, command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        tk.Label(fr, fg="#000000", anchor="w", justify="left", font=("Segoe UI", 9),
                 text="Tu peux écrire directement dans le texte (ajouter, corriger), puis « Enregistrer ».  "
                      "Sélectionne un passage pour ne lire que lui.").pack(fill="x", pady=(4, 0))
        E["recit"] = M.Recit(app.m, app.fdate, app.year, app.date_complete)
        E["voix"] = voix = M.Voix()
        cb["values"] = voix.noms()
        cb.set(voix.choisir(app.setting("voix_nom")) or "aucune voix française")
        return afficher

    def modifie():
        return E["txt"].get("1.0", "end-1c").strip() != (E["charge"] or "").strip()

    def sauver(pid):
        t = E["txt"].get("1.0", "end-1c").strip()
        if not t or t == E["auto"].strip():
            if pid in app.m.R:
                app.db.delete("recits", pid)
        else:
            app.db.upsert("recits", dict(id=pid, texte=t, modifie_le=datetime.datetime.now().isoformat(timespec="seconds")))
        app.m.R = {r["id"]: r for r in app.db.lire("recits")}
        E["charge"] = t

    def afficher(pid):
        if E["pid"] == pid and modifie():
            return  # même personne, texte en cours de correction : on n'efface pas ce que tu tapes
        if E["pid"] and E["pid"] != pid and modifie():
            if messagebox.askyesno("Récit", f"Tu as modifié le récit de {app.m.nom(E['pid'])} sans l'enregistrer.\n"
                                            "L'enregistrer maintenant ?"):
                sauver(E["pid"])
        if E["pid"] != pid:
            E["voix"].stop()  # on change de personne : on arrête la lecture
        E["pid"] = pid
        E["recit"].m = app.m
        r = app.m.R.get(pid)
        E["auto"] = auto = E["recit"].texte(pid)
        if r and r.get("texte"):
            texte = r["texte"]
            E["etat"].set(f"✍ Texte corrigé par toi (enregistré le {_date_iso(r['modifie_le'])}).  "
                          "« Refaire le texte automatique » reprend les derniers renseignements de la fiche.")
        else:
            texte = auto
            E["etat"].set("Texte écrit automatiquement à partir des renseignements de la fiche.")
        txt = E["txt"]
        txt.delete("1.0", "end")
        txt.insert("1.0", texte)
        txt.edit_reset()
        txt.edit_modified(False)
        E["charge"] = texte

    def enregistrer():
        pid = E["pid"]
        if not pid:
            return
        sauver(pid)
        afficher(pid)
        app.status.set(f"Récit de {app.m.nom(pid)} enregistré.")

    def refaire():
        pid = E["pid"]
        if not pid:
            return
        if pid in app.m.R and not messagebox.askyesno(
                "Récit", "Remplacer ton texte corrigé par un texte refait automatiquement ?\n"
                         "(Tes corrections seront perdues ; pense à les recopier si tu y tiens.)"):
            return
        if pid in app.m.R:
            app.db.delete("recits", pid)
            app.m.R.pop(pid, None)
        E["charge"] = None
        afficher(pid)

    def proposer_voix(apres=None):
        """Fenêtre de téléchargement des voix portables, avec barre d'avancement."""
        w = tk.Toplevel(app)
        w.title("Voix du récit")
        w.transient(app)
        fr = ttk.Frame(w, padding=14)
        fr.pack(fill="both", expand=True)
        lab = tk.StringVar(value="Téléchargement…")
        tk.Label(fr, textvariable=lab, fg="#000000", font=("Segoe UI", 10), width=60, anchor="w").pack(fill="x")
        barre = ttk.Progressbar(fr, length=440, maximum=1000)
        barre.pack(fill="x", pady=8)
        etat = {"txt": "", "f": 0, "fin": None}

        def travail():
            try:
                telecharger_voix(M.DOSSIER_VOIX, lambda t, f: etat.update(txt=t, f=f))
                etat["fin"] = "ok"
            except Exception as e:
                etat["fin"] = e

        def suivre():
            lab.set(etat["txt"] or "Téléchargement…")
            barre["value"] = int(etat["f"] * 1000)
            if etat["fin"] is None:
                w.after(200, suivre)
                return
            w.destroy()
            if etat["fin"] == "ok":
                E["voix"] = voix = M.Voix()
                E["cb"]["values"] = voix.noms()
                E["cb"].set(voix.choisir(None) or "aucune voix française")
                app.set_setting("voix_nom", E["cb"].get())
                messagebox.showinfo("Voix du récit", "Voix installées : Siwis (femme) et Tom (homme).\n"
                                                     "Tu peux changer de voix dans la liste « Voix ».")
                if apres:
                    apres()
            else:
                messagebox.showerror("Voix du récit", f"Téléchargement impossible :\n{etat['fin']}\n\n"
                                                      "La voix de Windows reste utilisée. Tu peux réessayer avec le menu "
                                                      "Outils > « Récit : télécharger les voix ».")
        threading.Thread(target=travail, daemon=True).start()
        suivre()

    def lire():
        voix = E["voix"]
        if not voix.en_cours() and not M._glob_onnx() and not app.setting("voix_proposees"):
            app.set_setting("voix_proposees", "1")   # la question n'est posée qu'une fois
            if messagebox.askyesno("Voix du récit",
                                   "Première lecture : veux-tu télécharger des voix françaises plus naturelles ?\n\n"
                                   "• Siwis (femme) et Tom (homme), voix « Piper »\n"
                                   "• environ 150 Mo, une seule fois (GitHub et Hugging Face)\n\n"
                                   "Non : la voix de Windows est utilisée. Tu pourras les télécharger plus tard "
                                   "(menu Outils > « Récit : télécharger les voix »)."):
                proposer_voix(apres=lire)
                return
        if voix.en_cours():
            voix.stop()
            maj_bouton()
            return
        try:
            t = E["txt"].get("sel.first", "sel.last")
        except tk.TclError:
            t = E["txt"].get("1.0", "end-1c")
        if not t.strip():
            return
        try:
            voix.parler(t, E["vitesse"].get())
        except Exception as e:
            messagebox.showerror("Lecture", f"Impossible de lire à voix haute :\n{e}")
            return
        app.after(300, maj_bouton)

    def changer_voix():
        voix = E["voix"]
        voix.stop()
        app.set_setting("voix_nom", voix.choisir(E["cb"].get()))
        voix.parler("Bonjour, voici ma voix. Je vais vous lire le récit.", E["vitesse"].get())
        app.after(300, maj_bouton)

    def maj_bouton():
        if E["voix"].en_cours():
            E["btn"].config(text="⏹  Arrêter la lecture", bg="#f6d5d5", activebackground="#efbcbc")
            app.after(300, maj_bouton)
        else:
            E["btn"].config(text="🔊  Lire à voix haute", bg="#dfe9f7", activebackground="#c5d8f2")

    def fermeture():
        """Avant de quitter / recharger (F5) : proposer d'enregistrer, couper la voix."""
        try:
            if E["pid"] and modifie() and messagebox.askyesno(
                    "Récit", "Tu as modifié un récit sans l'enregistrer. L'enregistrer avant ?"):
                sauver(E["pid"])
        finally:
            try:
                E["voix"].stop()
            except Exception:
                pass

    app.add_person_tab("📖 Récit", build, position=1)  # juste après « Fiche », comme avant

    def menu_voix():
        if M._glob_onnx() and not messagebox.askyesno("Voix du récit", "Les voix portables sont déjà installées.\n"
                                                                     "Les télécharger à nouveau ?"):
            return
        if not M._glob_onnx() and not messagebox.askyesno("Voix du récit", "Télécharger les voix françaises Siwis et Tom "
                                                                         "(environ 150 Mo, une seule fois) ?"):
            return
        proposer_voix()
    app.add_menu_command("Récit : télécharger les voix (Siwis, Tom)…", menu_voix, menu="outils")
    app.on("fermeture", fermeture)
