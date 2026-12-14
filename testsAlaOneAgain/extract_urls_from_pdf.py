# -*- coding: utf-8 -*-
"""
extract_urls_from_pdf.py

Extrait les URLs de fichiers PDF sélectionnés via une boîte de dialogue,
les écrit dans la note quotidienne d'Obsidian (créée si absente) puis
l'ouvre dans Obsidian.

Conçu pour être lancé depuis Obsidian avec le plugin "Python Panel".

Prérequis : pip install pypdf
"""

import json
import os
import re
import sys
import urllib.parse
from datetime import datetime
from pathlib import Path

# --- Dépendance externe -----------------------------------------------------
try:
    from pypdf import PdfReader
except ImportError:
    print("# ⚠️ Le module `pypdf` est manquant.")
    print("# Installez-le avec la même version de Python que celle configurée")
    print("# dans Python Panel :  pip install pypdf")
    sys.exit(1)

# --- Localisation du vault -----------------------------------------------------
# Le script vit dans <vault>/8 - Outils/scriptPython/ → le vault est 2 niveaux
# au-dessus. Si le script est déplacé, on retombe sur ce chemin en dur.
VAULT_CANDIDATS = [
    Path(__file__).resolve().parents[2],
    Path(r"C:\Users\thema\Documents\BFAIBS\BFAIBS"),
]
VAULT = next(
    (p for p in VAULT_CANDIDATS if (p / ".obsidian").is_dir()),
    VAULT_CANDIDATS[-1],
)

# --- Sélection des PDF (boîte de dialogue) -----------------------------------
def selectionner_pdfs():
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        print("# ⚠️ tkinter n'est pas disponible avec cette installation de Python.")
        return None

    root = tk.Tk()
    root.withdraw()                 # pas de fenêtre principale
    root.attributes("-topmost", True)  # la boîte de dialogue au-dessus d'Obsidian
    root.focus_force()
    chemins = filedialog.askopenfilenames(
        title="Sélectionner les PDF à analyser",
        filetypes=[("Fichiers PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
    )
    root.destroy()
    return list(chemins) if chemins else None

# --- Extraction des URLs ------------------------------------------------------
RE_URL = re.compile(r"(?:https?://|www\.)[^\s<>()\[\]{}\"']+", re.IGNORECASE)

def extraire_urls(pdf_path):
    """Retourne (urls_dans_le_texte, urls_des_liens_cliquables)."""
    urls_texte = []
    urls_annotations = []

    reader = PdfReader(pdf_path)
    for page in reader.pages:
        # 1) Hyperliens cliquables (annotations /URI) — les plus fiables
        try:
            for annot in (page.get("/Annots") or []):
                obj = annot.get_object()
                action = obj.get("/A")
                if action is None:
                    continue
                uri = action.get_object().get("/URI")
                if uri:
                    urls_annotations.append(str(uri).strip())
        except Exception:
            pass  # page sans annotations lisibles

        # 2) URLs visibles dans le texte de la page
        try:
            texte = page.extract_text() or ""
        except Exception:
            texte = ""
        for m in RE_URL.finditer(texte):
            url = m.group(0).rstrip(".,;:!?")
            urls_texte.append(url)

    return urls_texte, urls_annotations

def deduplique(seq):
    """Supprime les doublons en conservant l'ordre d'apparition."""
    vus = set()
    resultat = []
    for item in seq:
        cle = item.rstrip("/").lower()
        if cle not in vus:
            vus.add(cle)
            resultat.append(item)
    return resultat

# --- Note quotidienne -----------------------------------------------------
def format_notes_quotidiennes():
    """Lit la config du plugin core 'Daily notes' ; valeurs par défaut sinon."""
    cfg = {}
    fichier_cfg = VAULT / ".obsidian" / "daily-notes.json"
    if fichier_cfg.is_file():
        try:
            cfg = json.loads(fichier_cfg.read_text(encoding="utf-8"))
        except Exception:
            pass
    return cfg.get("folder", ""), cfg.get("format", "YYYY-MM-DD")

def chemin_note_du_jour():
    """Chemin complet de la note quotidienne d'aujourd'hui."""
    dossier, moment_fmt = format_notes_quotidiennes()
    # Tokens moment.js → strftime (les plus courants ; [\é] restent littéraux)
    py_fmt = (moment_fmt
              .replace("YYYY", "%Y").replace("YY", "%y")
              .replace("MMMM", "%B").replace("MMM", "%b")
              .replace("MM", "%m").replace("DDDD", "%j").replace("DD", "%d")
              .replace("dddd", "%A").replace("ddd", "%a"))
    nom = datetime.now().strftime(py_fmt) + ".md"
    chemin = VAULT / dossier / nom if dossier else VAULT / nom
    chemin.parent.mkdir(parents=True, exist_ok=True)
    return chemin

def ecrire_dans_note_du_jour(contenu):
    """Ajoute le contenu à la note quotidienne ; la crée si nécessaire."""
    note = chemin_note_du_jour()
    if note.is_file():
        texte = note.read_text(encoding="utf-8")
        # une ligne vide avant le nouveau bloc, sauf s'il y en a déjà assez
        separateur = "" if (not texte or texte.endswith("\n\n")) else "\n"
        note.write_text(texte + separateur + contenu, encoding="utf-8")
        creee = False
    else:
        note.write_text(f"# {note.stem}\n\n{contenu}", encoding="utf-8")
        creee = True
    return note, creee

def ouvrir_dans_obsidian(note):
    """Ouvre la note dans Obsidian via l'URI obsidian://daily (plugin core)."""
    vault_name = VAULT.name
    os.startfile(f"obsidian://daily?vault={urllib.parse.quote(vault_name)}")

# --- Programme principal ------------------------------------------------------
def main():
    print("# 🔎 Sélectionnez un ou plusieurs PDF dans la boîte de dialogue…")

    pdfs = selectionner_pdfs()
    if not pdfs:
        print("# Aucun PDF sélectionné.")
        return

    # Extraction
    sections = []
    for pdf in pdfs:
        nom = Path(pdf).name
        print(f"# 📄 Analyse de {nom}…")
        try:
            urls_texte, urls_liens = extraire_urls(pdf)
        except Exception as e:
            print(f"# ❌ Erreur de lecture : {e}")
            continue
        tout = deduplique(urls_liens + urls_texte)
        lignes = [f"- {url}" for url in tout] or ["_Aucune URL trouvée._"]
        sections.append(f"### 📄 {nom}\n" + "\n".join(lignes))

    if not sections:
        print("# Rien à ajouter.")
        return

    contenu = ("\n## 🔗 URLs extraites (PDF) — "
               + datetime.now().strftime("%H:%M") + "\n"
               + "\n\n".join(sections) + "\n")

    # Écriture dans la note quotidienne + ouverture dans Obsidian
    try:
        note, creee = ecrire_dans_note_du_jour(contenu)
        print(f"# ✅ URLs {'ajoutées à' if not creee else 'écrites dans'} "
              f"la note quotidienne : {note.name}")
        ouvrir_dans_obsidian(note)
        print("# 👉 La note est ouverte dans Obsidian.")
    except Exception as e:
        print(f"# ❌ Impossible d'écrire dans la note quotidienne : {e}")
        print("--- Contenu extrait (à copier manuellement) ---")
        print(contenu)

if __name__ == "__main__":
    main()
