# leyton-collecte_doc
# 📄 Plateforme intelligente de collecte documentaire

> Projet industriel de Machine Learning · M1 Informatique · ESISA × Leyton CognitX · 2026 – 2027
> **Sujet 1** : une dropzone client où l'IA prend en charge les pièces justificatives

---

## 👥 L'équipe


| Nom, prénom | Classe | Rôle principal | GitHub |
|---|---|---|---|
| `[ZNATNI AYA]` | `[C]` | `[ex : Données]` | `@znatniaya1234@gmail.com` |
| `[CHKOUNI SALMA]` | `[C]` | `[ex : ML classification]` | `salma.chkouni03@gmail.com` |
| 

**Encadrement :** Youssef Mekouar (ESISA) · **Partenaire entreprise :** Leyton CognitX

---

## 1. Contexte : de quoi parle-t-on ?

**Leyton** est un cabinet de conseil qui aide les entreprises à obtenir des aides fiscales pour leurs projets de recherche et d'innovation :

- **CIR** : Crédit d'Impôt Recherche
- **CII** : Crédit d'Impôt Innovation

Pour chaque client, le cabinet constitue un **dossier** qui doit prouver que les dépenses sont justifiées. Ce dossier doit pouvoir résister à un éventuel **contrôle fiscal**. Il contient notamment des **pièces justificatives** : factures, fiches de paie, contrats, comptes-rendus de R&D.

```
Client innovant → Collecte des pièces → Rapport technique → Déclaration → Contrôle fiscal
                        ▲
                  (notre projet)
```

## 2. Le problème

Aujourd'hui, la collecte des pièces se fait **par email**, avec des **relances manuelles** :

- ❌ Aucune visibilité en temps réel sur ce qui est reçu, manquant ou incorrect
- ❌ Les consultants perdent du temps à ouvrir, trier et vérifier chaque document
- ❌ Les erreurs sont découvertes tard, alors qu'elles coûtent cher au client

## 3. Notre solution

Une **plateforme web** en trois parties :

| Partie | Rôle |
|---|---|
| 📥 **Dropzone unique** | Le client dépose toutes ses pièces au même endroit |
| 🤖 **Pipeline d'IA** | Lit, classe, extrait les informations et valide chaque document, puis liste ce qui manque |
| 📊 **Tableau de statut** | Le client et le consultant voient l'état du dossier en temps réel, avec des relances automatiques |

### Le parcours d'un document

```
Dépôt → Lecture (OCR) → Analyse (ML) → Validation → Statut du dossier
```

1. **Dépôt** : le client glisse son fichier (PDF, image, scan).
2. **Lecture** : si le document est une image ou un scan, l'**OCR** le transforme en texte.
3. **Analyse** : le modèle de machine learning **identifie le type** du document et **extrait** les informations clés.
4. **Validation** : des règles et un **score de confiance** décident si le document est accepté, rejeté ou envoyé à un humain.
5. **Statut** : le dossier est mis à jour (reçu, valide, à vérifier, manquant) et les relances partent automatiquement.

## 4. La brique Machine Learning

> *« Comment notre solution apprend-elle à reconnaître, vérifier et fiabiliser les documents déposés ? »*

| Brique | Description | Technologies envisagées | Priorité |
|---|---|---|---|
| **Classification** | Prédire le type du document : facture, fiche de paie, contrat, compte-rendu R&D, autre | TF-IDF + Régression logistique / SVM (baseline), puis embeddings ou CamemBERT | ⭐ Principale |
| **Extraction** | Récupérer les champs clés : montant, date, fournisseur, n° de facture, employé… | OCR (Tesseract / EasyOCR) + NER (spaCy) + règles | Secondaire |
| **Détection d'anomalies** | Repérer les documents illisibles, incomplets, en double ou incohérents | Règles + score de confiance, Isolation Forest | Bonus |

### Un ML utile, intégré, évalué et expliqué

- **Utile** : il remplace le tri manuel des consultants.
- **Intégré** : il est au cœur du pipeline, pas à côté.
- **Évalué** : mesuré sur des documents que le modèle n'a jamais vus (voir section 7).
- **Expliqué** : chaque décision est accompagnée d'un score de confiance et d'une justification.

### Transparence et humain dans la boucle

Une erreur de validation coûte cher au client. Notre règle :

> **L'IA propose, l'expert décide.**

Si la confiance du modèle est inférieure à un seuil (par exemple **70 %**, à calibrer), le document n'est pas validé automatiquement : il est **signalé à un consultant** pour vérification.

## 5. Architecture

```
┌──────────────────────────────┐
│  Frontend                    │  Dropzone + tableau de statut
└──────────────┬───────────────┘
               │
┌──────────────▼───────────────┐
│  Backend API (FastAPI)       │
└──────────────┬───────────────┘
               │
┌──────────────▼───────────────┐
│  Pipeline                    │
│  OCR → Classification (ML)   │
│      → Extraction → Validation│
└──────────────┬───────────────┘
               │
┌──────────────▼───────────────┐
│  Base de données (SQLite)    │  Documents, statuts, scores
└──────────────────────────────┘
```

**Stack technique :** Python · FastAPI · scikit-learn · spaCy · Tesseract · Streamlit (ou React) · SQLite

*(Schéma détaillé et justification des choix : voir `docs/`.)*

## 6. Les données

Pour des raisons de **confidentialité**, nous n'utilisons **aucun vrai document client**. Nous générons un **jeu de documents fictifs** :

- Types : factures, fiches de paie, contrats, comptes-rendus R&D
- Générés avec Python (Faker, reportlab) à partir de plusieurs modèles de mise en page
- Variations : polices, mises en page, qualité de scan (flou, bruit, rotation)
- Volume visé : `[À COMPLÉTER : ex. 150 documents par classe]`
- Séparation en **entraînement / validation / test**

Emplacement : `data/`

## 7. Évaluation

| Brique | Métriques |
|---|---|
| Classification | Accuracy, précision, rappel, F1 par classe, matrice de confusion |
| Extraction | Précision / rappel par champ |
| Anomalies | Précision / rappel sur des anomalies injectées volontairement |
| Confiance | Taux de documents envoyés à un humain, erreurs évitées grâce au seuil |

### Résultats

> `[À COMPLÉTER au fil du projet : tableau de résultats, matrice de confusion, analyse des erreurs]`

## 8. Structure du dépôt

```
leyton-ml-gXX-sujet1/
├── README.md     → l'équipe, le sujet, la démo
├── docs/         → cadrage, architecture
├── data/         → documents fictifs
├── src/          → le code
└── reports/      → rapports
```

## 9. Installation et lancement

> ⚠️ À adapter au fur et à mesure que le projet avance.

```bash
# 1. Cloner le dépôt
git clone https://github.com/NOM-UTILISATEUR/leyton-ml-gXX-sujet1.git
cd leyton-ml-gXX-sujet1

# 2. Créer un environnement virtuel
python -m venv venv
source venv/bin/activate        # Windows : venv\Scripts\activate

# 3. Installer les dépendances
pip install -r requirements.txt

# 4. Lancer l'application
# (commande à compléter)
```

## 10. Démo

> `[À COMPLÉTER : captures d'écran, lien vers une vidéo de démonstration]`

## 11. Règles du projet

- 🔒 **Données fictives ou anonymisées uniquement**
- 🧑‍⚖️ **Humain dans la boucle** : l'IA propose, l'expert décide
- ⚡ **IA générative utilisée comme outil, déclarée** : `[À COMPLÉTER : outils utilisés et pour quoi]`
- 💬 Chaque membre doit pouvoir **expliquer tout le code** du groupe

## 12. Planning

| Étape | Contenu | Statut |
|---|---|---|
| 1. Lancement | Groupe, sujet, dépôt Git, inscription | ⬜ |
| 2. Comprendre et découper | Besoin, vocabulaire, briques, données | ⬜ |
| 3. Architecture | Conception, place de la brique ML | ⬜ |
| 4. Développement | Prototype, brique ML, intégration, tests | ⬜ |
| 5. Revue de mi-parcours | Présentation devant l'encadrement | ⬜ |
| 6. Amélioration | Retours, finalisation du code et de la démo | ⬜ |
| 7. Rendu et soutenance | Dépôt final, démo, jury | ⬜ |

## 13. Limites et pistes d'amélioration

> `[À COMPLÉTER en fin de projet : ce qui ne marche pas encore, ce qu'on ferait avec plus de temps]`

## 14. Contacts

- Encadrant ESISA : Youssef Mekouar · y.mekouar@esisa.ac.ma
- Contact du groupe : `[À COMPLÉTER]`

---

*ESISA × Leyton CognitX · Projets industriels de machine learning 2026 – 2027*