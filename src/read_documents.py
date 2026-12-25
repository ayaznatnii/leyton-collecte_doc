"""Lecture des documents : transforme chaque PDF en texte et l'associe à sa classe.

La classe d'un document = le nom du dossier où il se trouve
(data/raw/facture/ -> "facture").

Pour vérifier la lecture :
    python src/read_documents.py
"""
import logging
from pathlib import Path

from pypdf import PdfReader

logging.getLogger("pypdf").setLevel(logging.ERROR)  # coupe les avertissements sur les vieux PDF

RACINE = Path(__file__).resolve().parent.parent
DONNEES = RACINE / "data" / "raw"
CLASSES = ["facture", "fiche_de_paie", "contrat", "compte_rendu_rd"]

# On ne garde que le DÉBUT de chaque document. Sans cela, les contrats
# (jusqu'à 80 pages) se reconnaîtraient simplement à leur longueur.
MAX_PAGES = 2
MAX_CARACTERES = 3000


def lire_pdf(chemin):
    """Renvoie le texte du début d'un PDF (texte natif, pas encore d'OCR)."""
    lecteur = PdfReader(str(chemin))
    morceaux = [page.extract_text() or "" for page in lecteur.pages[:MAX_PAGES]]
    texte = " ".join(" ".join(morceaux).split())  # espaces multiples -> un seul
    return texte[:MAX_CARACTERES]


def charger_corpus(classes=CLASSES):
    """Renvoie une liste de (chemin, texte, classe) pour tous les PDF."""
    documents = []
    for classe in classes:
        for chemin in sorted((DONNEES / classe).glob("*.pdf")):
            try:
                texte = lire_pdf(chemin)
            except Exception as erreur:  # un PDF abîmé ne doit pas tout arrêter
                print(f"Illisible : {chemin.name} ({erreur})")
                continue
            if texte:
                documents.append((chemin, texte, classe))
    return documents


if __name__ == "__main__":
    corpus = charger_corpus()
    print(f"{len(corpus)} documents lus.")
    for classe in CLASSES:
        textes = [t for _, t, c in corpus if c == classe]
        moyenne = sum(len(t) for t in textes) // max(len(textes), 1)
        print(f"  {classe:16s} {len(textes):4d} documents, {moyenne} caractères en moyenne")
    chemin, texte, classe = corpus[0]
    print(f"\nExemple ({classe}, {chemin.name}) :\n{texte[:300]}...")