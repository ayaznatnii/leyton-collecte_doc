"""Réentraîne le classifieur pour qu'il comprenne des documents SCANNÉS (lus par OCR),
et mesure honnêtement le gain avant / après.

    python src/reentrainer_ocr.py              # entraîne et compare (le pipeline ne change pas)
    python src/reentrainer_ocr.py --adopter    # idem + remplace le modèle utilisé par le pipeline

Idée (en 3 points) :
  1. Les 200 factures externes sont coupées en 2 : 100 pour APPRENDRE, 100 pour TESTER.
     Les 100 de test ne sont jamais vues à l'entraînement : c'est le vrai examen.
  2. Pour que le modèle n'apprenne pas « texte abîmé par l'OCR = facture », on fabrique aussi
     des versions « scannées » (floues, bruitées, légèrement tournées) de documents des
     4 classes, lues par le même OCR.
  3. On compare l'ancien modèle et le nouveau sur les mêmes documents de test.
"""
import argparse
import io
import json
import os
import random
import shutil
import sys
import tempfile
import threading
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import joblib
import numpy as np
from PIL import Image
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluer_externes import couper_externes, lister_images  # noqa: E402
from pipeline_graph import CHEMIN_MODELE, MIN_CARACTERES, lire_image  # noqa: E402
from read_documents import CLASSES, RACINE, charger_corpus  # noqa: E402

SEED = 42
SEUIL = 0.70
VERSION_OCR = "x2"    # à changer si lire_image() change : force à relire les images
CACHE_OCR = RACINE / "data" / "ocr_cache.json"
CHEMIN_V2 = RACINE / "models" / "modele_v2_ocr.joblib"
CHEMIN_SAUVEGARDE_V1 = RACINE / "models" / "baseline_v1_sauvegarde.joblib"


# ----------------------------------------------------------------------
# OCR avec mémoire (pour ne pas refaire 10 minutes de calcul à chaque essai)
# ----------------------------------------------------------------------
_cache = json.loads(CACHE_OCR.read_text(encoding="utf-8")) if CACHE_OCR.exists() else {}


_verrou = threading.Lock()                               # pypdfium2 ne supporte pas plusieurs fils à la fois
NB_LECTEURS = max(1, min(4, (os.cpu_count() or 2) // 2))  # on laisse la moitié du processeur libre


def ocr_avec_cache(taches):
    """taches = liste de (clé, fonction qui fabrique l'image). Renvoie les textes, dans le même ordre.

    Plusieurs images sont lues en même temps ; celles déjà en mémoire ne sont pas relues.
    """
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")       # un seul coeur par Tesseract

    def lire(tache):
        cle, fabrique_image = tache
        tmp = Path(dossier_tmp) / f"{zlib.crc32(cle.encode())}.png"
        with _verrou:
            fabrique_image().save(tmp)
        return cle, lire_image(tmp)

    taches = [(f"{VERSION_OCR}/{cle}", fabrique) for cle, fabrique in taches]
    a_lire = [t for t in taches if t[0] not in _cache]
    with tempfile.TemporaryDirectory() as dossier_tmp, ThreadPoolExecutor(NB_LECTEURS) as equipe:
        for i, (cle, texte) in enumerate(equipe.map(lire, a_lire), 1):
            _cache[cle] = texte
            if i % 20 == 0 or i == len(a_lire):   # sauvegarde régulière : on peut interrompre et reprendre
                sauver_cache()
                print(f"  {i}/{len(a_lire)} images lues...", flush=True)
    return [_cache[cle] for cle, _ in taches]


def sauver_cache():
    CACHE_OCR.parent.mkdir(exist_ok=True)
    CACHE_OCR.write_text(json.dumps(_cache, ensure_ascii=False), encoding="utf-8")


# ----------------------------------------------------------------------
# Fabriquer un « faux scan » à partir d'un PDF propre
# ----------------------------------------------------------------------
def pdf_vers_faux_scan(chemin_pdf, graine):
    import pypdfium2 as pdfium
    from PIL import ImageFilter

    rng = random.Random(graine)
    with pdfium.PdfDocument(str(chemin_pdf)) as pdf:
        image = pdf[0].render(scale=rng.uniform(1.0, 1.3)).to_pil().convert("L")
    image = image.rotate(rng.uniform(-2.0, 2.0), expand=True, fillcolor=255)
    image = image.filter(ImageFilter.GaussianBlur(rng.uniform(0.5, 1.2)))
    tableau = np.asarray(image, dtype=np.float32)
    tableau = 255 - (255 - tableau) * rng.uniform(0.7, 1.0)               # encre un peu pâle
    tableau = tableau + np.random.default_rng(graine).normal(0, rng.uniform(8, 20), tableau.shape)
    image = Image.fromarray(np.clip(tableau, 0, 255).astype("uint8"))
    tampon = io.BytesIO()
    image.save(tampon, format="JPEG", quality=rng.randint(35, 65))        # compression de scanner
    tampon.seek(0)
    return Image.open(tampon).convert("L")


# ----------------------------------------------------------------------
# Mesures
# ----------------------------------------------------------------------
def mesurer(modele, textes, vraies):
    proba = modele.predict_proba(textes)
    classes = list(modele.classes_)
    predits = [classes[i] for i in proba.argmax(axis=1)]
    confs = proba.max(axis=1)
    n = len(textes)
    bons = sum(p == v for p, v in zip(predits, vraies))
    surs = [(p, v) for p, v, c in zip(predits, vraies, confs) if c >= SEUIL]
    return {
        "n": n,
        "bien_classes": bons / n,
        "par_classe": {c: (sum(p == v for p, v in zip(predits, vraies) if v == c), list(vraies).count(c))
                       for c in CLASSES if c in vraies},
        "confiance_moyenne": float(confs.mean()),
        "sous_le_seuil": sum(c < SEUIL for c in confs) / n,
        "surs_mais_faux": sum(p != v for p, v in surs),
    }


def afficher(titre, avant, apres):
    print(f"\n--- {titre} ({avant['n']} documents) ---")
    print(f"{'':34s}{'ANCIEN':>10s}{'NOUVEAU':>10s}")
    for cle, nom, forme in [("bien_classes", "Bien classés", "{:.0%}"),
                            ("confiance_moyenne", "Confiance moyenne", "{:.2f}"),
                            ("sous_le_seuil", f"Confiance sous {SEUIL:.0%} (-> humain)", "{:.0%}"),
                            ("surs_mais_faux", "Sûrs mais FAUX (nombre)", "{}")]:
        print(f"{nom:34s}{forme.format(avant[cle]):>10s}{forme.format(apres[cle]):>10s}")
    if len(avant["par_classe"]) > 1:
        for classe, (bons, total) in avant["par_classe"].items():
            bons_apres = apres["par_classe"][classe][0]
            print(f"{'  dont ' + classe:34s}{f'{bons}/{total}':>10s}{f'{bons_apres}/{total}':>10s}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dossier-externe", default=str(RACINE / "data" / "external" / "rvl_invoice"))
    p.add_argument("--par-classe", type=int, default=70, help="faux scans d'entraînement par classe")
    p.add_argument("--test-par-classe", type=int, default=45, help="faux scans de test par classe")
    p.add_argument("--adopter", action="store_true")
    a = p.parse_args()

    # 1. Factures externes : 100 pour apprendre, 100 pour tester
    images = lister_images(a.dossier_externe)
    if len(images) < 20:
        sys.exit(f"Pas assez d'images dans {a.dossier_externe}")
    tr_img, te_img = couper_externes(images)
    print(f"Factures externes : {len(tr_img)} pour apprendre, {len(te_img)} pour tester.")
    print("Lecture OCR des factures externes (première fois : quelques minutes)...")
    ext_tr = ocr_avec_cache([(f"ext/{f.name}", lambda f=f: Image.open(f)) for f in tr_img])
    ext_te = ocr_avec_cache([(f"ext/{f.name}", lambda f=f: Image.open(f)) for f in te_img])
    ext_tr = [t for t in ext_tr if len(t) >= MIN_CARACTERES]
    ext_te_ok = [t for t in ext_te if len(t) >= MIN_CARACTERES]
    print(f"Factures de test illisibles, exclues du tableau 1 : {len(ext_te) - len(ext_te_ok)}")

    # 2. Documents générés : même découpage 80/20 que train_baseline.py
    corpus = charger_corpus()
    chemins = [c for c, _, _ in corpus]
    textes = [t for _, t, _ in corpus]
    etiq = [e for _, _, e in corpus]
    (tr_t, te_t, tr_e, te_e, tr_c, te_c) = train_test_split(
        textes, etiq, chemins, test_size=0.2, stratify=etiq, random_state=SEED)

    # 3. Faux scans (lus par OCR) : une partie du TRAIN pour apprendre, une partie du TEST pour vérifier
    def faux_scans(liste_chemins, liste_etiq, par_classe, nom):
        rng = random.Random(SEED)
        taches, etiquettes = [], []
        for classe in CLASSES:
            cands = [c for c, e in zip(liste_chemins, liste_etiq) if e == classe]
            for c in rng.sample(cands, min(par_classe, len(cands))):
                graine = zlib.crc32(c.name.encode()) % 10000
                taches.append((f"scan/{nom}/{c.name}", lambda c=c, g=graine: pdf_vers_faux_scan(c, graine=g)))
                etiquettes.append(classe)
        lisibles = [(t, e) for t, e in zip(ocr_avec_cache(taches), etiquettes) if len(t) >= MIN_CARACTERES]
        print(f"  {len(lisibles)} faux scans lus, {len(taches) - len(lisibles)} illisibles exclus.")
        return [t for t, _ in lisibles], [e for _, e in lisibles]

    print("Fabrication et lecture OCR des faux scans d'entraînement...")
    sc_tr_t, sc_tr_e = faux_scans(tr_c, tr_e, a.par_classe, "train")
    print("Fabrication et lecture OCR des faux scans de test...")
    sc_te_t, sc_te_e = faux_scans(te_c, te_e, a.test_par_classe, "test")

    # 4. Entraîner le nouveau modèle
    X = tr_t + sc_tr_t + ext_tr
    y = tr_e + sc_tr_e + ["facture"] * len(ext_tr)
    modele_v2 = Pipeline([
        ("tfidf", TfidfVectorizer(lowercase=True, ngram_range=(1, 2), min_df=2, max_features=20000)),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced")),
    ])
    modele_v2.fit(X, y)
    # Si un nouveau modèle a déjà été adopté, l'ancien est dans la sauvegarde.
    modele_v1 = joblib.load(CHEMIN_SAUVEGARDE_V1 if CHEMIN_SAUVEGARDE_V1.exists() else CHEMIN_MODELE)
    print(f"\nNouveau modèle entraîné sur {len(X)} textes "
          f"({len(tr_t)} PDF propres + {len(sc_tr_t)} faux scans + {len(ext_tr)} factures externes).")

    # 5. Comparer sur des documents que le nouveau modèle n'a JAMAIS vus
    ext_vraies = ["facture"] * len(ext_te_ok)
    afficher("1) FACTURES EXTERNES de test (le vrai examen)",
             mesurer(modele_v1, ext_te_ok, ext_vraies), mesurer(modele_v2, ext_te_ok, ext_vraies))
    afficher("2) Documents générés PROPRES (test d'origine)",
             mesurer(modele_v1, te_t, te_e), mesurer(modele_v2, te_t, te_e))
    afficher("3) Faux scans des 4 classes (vérifie qu'on n'a pas créé un nouveau raccourci)",
             mesurer(modele_v1, sc_te_t, sc_te_e), mesurer(modele_v2, sc_te_t, sc_te_e))
    print("\nLecture : (1) doit monter fortement ; (2) et (3) doivent rester élevés.\n"
          "Si (3) s'effondre pour les contrats/fiches de paie, le modèle a appris « texte abîmé = facture ».")

    # 6. Sauvegarder
    CHEMIN_V2.parent.mkdir(exist_ok=True)
    joblib.dump(modele_v2, CHEMIN_V2)
    print(f"\nNouveau modèle enregistré : {CHEMIN_V2}")
    if a.adopter:
        if not CHEMIN_SAUVEGARDE_V1.exists():   # ne jamais écraser la sauvegarde d'origine
            shutil.copy(CHEMIN_MODELE, CHEMIN_SAUVEGARDE_V1)
        joblib.dump(modele_v2, CHEMIN_MODELE)
        print(f"Adopté par le pipeline (ancien modèle sauvegardé : {CHEMIN_SAUVEGARDE_V1.name}).")
        print("Pour noter le pipeline complet : python src/evaluer_externes.py --test-seulement")
    else:
        print("Le pipeline utilise toujours l'ancien modèle. Pour adopter le nouveau : --adopter")


if __name__ == "__main__":
    main()
