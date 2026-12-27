"""Évalue le pipeline sur les factures externes (RVL-CDIP) : documents que le modèle n'a JAMAIS vus.

Usage :  python src/evaluer_externes.py [--dossier data/external/rvl_invoice] [--seuil 0.70] [--max 200]
         python src/evaluer_externes.py --test-seulement     # après reentrainer_ocr.py --adopter

IMPORTANT : reentrainer_ocr.py apprend sur la moitié de ces images. Pour noter le nouveau
modèle honnêtement, il faut --test-seulement (les 100 images qu'il n'a pas vues).

Aucune décision humaine n'est donnée : les documents incertains restent « en_attente_revue ».
Sortie : tableau récapitulatif dans le terminal + reports/evaluation_externe.csv
         (ou reports/evaluation_externe_test.csv avec --test-seulement)
"""
import argparse
import csv
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sklearn.model_selection import train_test_split

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

from pipeline_graph import EXTENSIONS_IMAGE, traiter  # noqa: E402

VRAI_TYPE = "facture"  # tous les documents du dossier sont des factures
SEED = 42


def lister_images(dossier):
    dossier = Path(dossier)
    if not dossier.is_dir():
        sys.exit(f"Dossier introuvable : {dossier}\nLance d'abord : python src/download_external.py")
    return sorted(f for f in dossier.iterdir() if f.suffix.lower() in EXTENSIONS_IMAGE)


def couper_externes(images):
    """Renvoie (images pour apprendre, images pour tester) : toujours la même coupe 50/50."""
    return train_test_split(images, test_size=0.5, random_state=SEED)


def resumer(lignes):
    """Calcule les chiffres du récapitulatif à partir des lignes du CSV."""
    # Accepté = vraiment validé sans humain. La confiance seule ne suffit pas :
    # un document très sûr mais avec une anomalie part quand même en revue.
    acceptes = [l for l in lignes if l["statut"] == "valide_automatiquement"]
    return {
        "n": len(lignes),
        "types": Counter(l["type_predit"] for l in lignes),
        "bons": sum(l["type_predit"] == VRAI_TYPE for l in lignes),
        "acceptes": len(acceptes),
        "acceptes_faux": sum(l["type_predit"] != VRAI_TYPE for l in acceptes),
        "revue": sum(l["statut"] == "en_attente_revue" for l in lignes),
        "erreurs": sum(l["statut"] == "erreur" for l in lignes),
        "confiance_moyenne": sum(l["confiance"] for l in lignes) / len(lignes),
    }


def evaluer(f, seuil):
    """Passe une image dans le pipeline et renvoie sa ligne du CSV."""
    try:
        etat = traiter(f, decider=None, seuil=seuil)
        return {
            "fichier": f.name,
            "type_predit": etat.get("type_predit"),
            "confiance": round(float(etat.get("confiance") or 0), 3),
            "statut": etat.get("statut"),
            "champs_trouves": sum(1 for v in (etat.get("champs") or {}).values() if v is not None),
            "date": (etat.get("champs") or {}).get("date"),
            "total_ttc": (etat.get("champs") or {}).get("total_ttc"),
            "anomalies": "; ".join(etat.get("anomalies") or []),
        }
    except Exception as e:  # on continue même si un fichier plante
        return {"fichier": f.name, "type_predit": None, "confiance": 0, "statut": "erreur",
                "champs_trouves": 0, "date": None, "total_ttc": None, "anomalies": f"{type(e).__name__}: {e}"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dossier", default=str(RACINE / "data" / "external" / "rvl_invoice"))
    p.add_argument("--seuil", type=float, default=0.70)
    p.add_argument("--max", type=int, default=200)
    p.add_argument("--test-seulement", action="store_true",
                   help="n'évaluer que les images jamais vues par reentrainer_ocr.py")
    a = p.parse_args()

    fichiers = lister_images(a.dossier)
    if a.test_seulement and len(fichiers) >= 2:
        fichiers = sorted(couper_externes(fichiers)[1])
    fichiers = fichiers[: a.max]
    if not fichiers:
        sys.exit(f"Aucune image trouvée dans {a.dossier}")

    # Plusieurs documents à la fois, en laissant la moitié du processeur libre.
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    lignes = []
    with ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2))) as equipe:
        for i, ligne in enumerate(equipe.map(lambda f: evaluer(f, a.seuil), fichiers), 1):
            lignes.append(ligne)
            if i % 20 == 0 or i == len(fichiers):
                print(f"  {i}/{len(fichiers)} traités...", flush=True)

    (RACINE / "reports").mkdir(exist_ok=True)
    nom = "evaluation_externe_test.csv" if a.test_seulement else "evaluation_externe.csv"
    sortie = RACINE / "reports" / nom
    with open(sortie, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(lignes[0].keys()))
        w.writeheader()
        w.writerows(lignes)

    r = resumer(lignes)
    n = r["n"]
    print("\n=========== RÉSULTAT SUR DES FACTURES EXTERNES ===========")
    print(f"Documents testés                     : {n}")
    print(f"Classés « {VRAI_TYPE} » (bonne réponse)   : {r['bons']}  ({r['bons'] / n:.0%})")
    print(f"Répartition des types prédits        : {dict(r['types'])}")
    print(f"Confiance moyenne                    : {r['confiance_moyenne']:.2f}")
    print(f"Envoyés à un humain                  : {r['revue']}  ({r['revue'] / n:.0%})")
    print(f"Acceptés automatiquement             : {r['acceptes']}  "
          f"(dont {r['acceptes_faux']} FAUX = erreurs silencieuses)")
    print(f"Erreurs techniques                   : {r['erreurs']}")
    print(f"\nDétail : {sortie}")


if __name__ == "__main__":
    main()
