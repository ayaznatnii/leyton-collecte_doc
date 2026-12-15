"""Choisit 150 contrats dans CUAD et les copie dans data/raw/contrat/.

Avant de lancer ce script :
  1. Télécharger CUAD_v1.zip (Zenodo, licence CC BY 4.0)
  2. Le dézipper dans data/external/cuad/
     (on doit obtenir data/external/cuad/CUAD_v1/full_contract_pdf/...)

Source à citer : The Atticus Project, "Contract Understanding Atticus Dataset
(CUAD)", licence CC BY 4.0.

Lancer depuis n'importe quel dossier :
    python src/sample_cuad_contracts.py
"""
import csv
import random
import re
import shutil
from pathlib import Path

# ----------------------------------------------------------------------
# Réglages
# ----------------------------------------------------------------------
SEED = 45
NB_CONTRATS = 150

RACINE = Path(__file__).resolve().parent.parent
SOURCE = RACINE / "data" / "external" / "cuad"
SORTIE = RACINE / "data" / "raw" / "contrat"
JOURNAL = RACINE / "data" / "raw" / "contrat_sources.csv"


def type_de_contrat(chemin):
    """Le dossier parent donne le type (ex : 'Supply', 'License_Agreements')."""
    return re.sub(r"[_ ]+", " ", chemin.parent.name).strip().lower()


def main():
    if not SOURCE.exists():
        raise SystemExit(f"Dossier introuvable : {SOURCE}\n"
                         "Dézippe CUAD_v1.zip dans data/external/cuad/ puis relance.")

    # Certains fichiers finissent en .PDF (majuscules) : on ignore la casse.
    pdfs = sorted(p for p in SOURCE.rglob("*")
                  if p.is_file() and p.suffix.lower() == ".pdf"
                  and "full_contract_pdf" in p.parts)
    if not pdfs:
        raise SystemExit("Aucun PDF trouvé dans data/external/cuad/. Vérifie le dézippage.")
    print(f"{len(pdfs)} contrats trouvés dans CUAD.")

    # On répartit le choix entre tous les types de contrat (variété maximale)
    rng = random.Random(SEED)
    par_type = {}
    for p in pdfs:
        par_type.setdefault(type_de_contrat(p), []).append(p)
    for liste in par_type.values():
        rng.shuffle(liste)

    choisis = []
    types = sorted(par_type)
    while len(choisis) < min(NB_CONTRATS, len(pdfs)):
        for t in types:
            if par_type[t] and len(choisis) < NB_CONTRATS:
                choisis.append((t, par_type[t].pop()))

    SORTIE.mkdir(parents=True, exist_ok=True)
    with open(JOURNAL, "w", newline="", encoding="utf-8") as f:
        ecrivain = csv.writer(f)
        ecrivain.writerow(["fichier", "type_cuad", "fichier_original"])
        for i, (t, p) in enumerate(choisis, start=1):
            nouveau = f"contrat_{i:04d}.pdf"
            shutil.copyfile(p, SORTIE / nouveau)
            ecrivain.writerow([nouveau, t, p.name])

    print(f"{len(choisis)} contrats copiés dans {SORTIE}")
    print(f"Types représentés : {len({t for t, _ in choisis})}")
    print(f"Correspondance écrite dans {JOURNAL}")


if __name__ == "__main__":
    main()