"""Entraîne et évalue la baseline : TF-IDF + régression logistique.

    python src/train_baseline.py

Produit :
  - models/baseline_tfidf_logreg.joblib   le modèle entraîné
  - reports/baseline_rapport.txt          métriques et erreurs
  - reports/matrice_confusion.png         matrice de confusion
"""
import joblib
import matplotlib

matplotlib.use("Agg")  # dessiner dans un fichier, sans ouvrir de fenêtre
import matplotlib.pyplot as plt
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (ConfusionMatrixDisplay, accuracy_score,
                             classification_report)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from read_documents import CLASSES, RACINE, charger_corpus

SEED = 42
SEUIL_CONFIANCE = 0.70   # en dessous : revue humaine
DOSSIER_MODELES = RACINE / "models"
DOSSIER_RAPPORTS = RACINE / "reports"


def main():
    DOSSIER_MODELES.mkdir(exist_ok=True)
    DOSSIER_RAPPORTS.mkdir(exist_ok=True)

    # 1. Lire les documents
    corpus = charger_corpus()
    chemins = [c for c, _, _ in corpus]
    textes = [t for _, t, _ in corpus]
    etiquettes = [e for _, _, e in corpus]
    print(f"{len(corpus)} documents lus.")

    # 2. Séparer entraînement (80 %) et test (20 %), en gardant les proportions
    (tr_textes, te_textes, tr_etiq, te_etiq,
     _, te_chemins) = train_test_split(textes, etiquettes, chemins, test_size=0.2,
                                       stratify=etiquettes, random_state=SEED)
    print(f"Entraînement : {len(tr_textes)} documents, test : {len(te_textes)} documents.")

    # 3. Construire et entraîner le modèle
    modele = Pipeline([
        ("tfidf", TfidfVectorizer(lowercase=True, ngram_range=(1, 2),
                                  min_df=2, max_features=20000)),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced")),
    ])
    modele.fit(tr_textes, tr_etiq)

    # 4. Prédire sur le test et mesurer
    predictions = modele.predict(te_textes)
    confiances = modele.predict_proba(te_textes).max(axis=1)
    precision = accuracy_score(te_etiq, predictions)
    rapport = classification_report(te_etiq, predictions, labels=CLASSES, digits=3)

    lignes = [f"Accuracy sur le test : {precision:.3f}", "", rapport]

    douteux = int((confiances < SEUIL_CONFIANCE).sum())
    lignes.append(f"Confiance moyenne : {confiances.mean():.3f}")
    lignes.append(f"Documents sous le seuil de {SEUIL_CONFIANCE:.0%} (revue humaine) : "
                  f"{douteux} sur {len(te_textes)}")

    erreurs = [(c.name, vrai, pred, conf)
               for c, vrai, pred, conf in zip(te_chemins, te_etiq, predictions, confiances)
               if vrai != pred]
    lignes.append(f"\nErreurs : {len(erreurs)}")
    for nom, vrai, pred, conf in erreurs:
        lignes.append(f"  {nom} : vrai={vrai}, prédit={pred} (confiance {conf:.2f})")

    # 5. Explicabilité : les mots qui comptent le plus pour chaque classe
    mots = modele.named_steps["tfidf"].get_feature_names_out()
    coefficients = modele.named_steps["clf"].coef_
    lignes.append("\nMots les plus déterminants par classe :")
    for i, classe in enumerate(modele.named_steps["clf"].classes_):
        meilleurs = coefficients[i].argsort()[-8:][::-1]
        lignes.append(f"  {classe} : " + ", ".join(mots[meilleurs]))

    texte_rapport = "\n".join(lignes)
    print("\n" + texte_rapport)
    (DOSSIER_RAPPORTS / "baseline_rapport.txt").write_text(texte_rapport, encoding="utf-8")

    # 6. Matrice de confusion en image
    ConfusionMatrixDisplay.from_predictions(te_etiq, predictions, labels=CLASSES,
                                            xticks_rotation=30, cmap="Blues")
    plt.title("Matrice de confusion (jeu de test)")
    plt.tight_layout()
    plt.savefig(DOSSIER_RAPPORTS / "matrice_confusion.png", dpi=150)

    # 7. Sauvegarder le modèle
    joblib.dump(modele, DOSSIER_MODELES / "baseline_tfidf_logreg.joblib")
    print("\nModèle, rapport et matrice de confusion enregistrés.")


if __name__ == "__main__":
    main()