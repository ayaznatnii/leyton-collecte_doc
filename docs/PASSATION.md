# Passation du projet : plateforme intelligente de collecte documentaire

> Rédigé le 25/12/2026 à partir du travail fait dans Claude Chat, puis complété lors de l'ajout au dépôt.
> Les chiffres marqués « mesuré » viennent de l'ordinateur d'Aya. Aucun chiffre obtenu dans un
> environnement de test ne doit être présenté comme un résultat du projet.

## 1. Contexte et objectif

- **Cadre** : projet industriel ML ESISA × Leyton CognitX, Sujet 1. Du 16/11/2026 au rendu et à la soutenance du 25/01/2027.
- **Objectif** : recevoir des documents (PDF ou scans), déterminer leur type (facture, fiche de paie, contrat, compte rendu R&D), extraire des champs clés, contrôler leur cohérence et envoyer à un humain ce dont l'application n'est pas sûre (« l'IA propose, l'expert décide »).
- **Demandes de l'encadrement** : gérer des documents différents de ceux générés ; intégrer un agent IA (choix : LangGraph).
- **Langue et niveau** : explications pas à pas, en français, niveau débutant. Windows 11, PowerShell 5.1, VS Code, Python 3.13, venv.

## 2. Contraintes

- Données **fictives ou anonymisées uniquement**.
- Aucun secret dans Git. Ne pas pousser `venv/`, `.github/modernize/`, `.pytest_cache/`, `__pycache__/`, `data/external/`, `data/raw/contrat/`, `data/ocr_cache.json`.
- Utiliser `git add` avec des noms de fichiers, pas `git add .`.
- L'IA générative est autorisée mais doit être **déclarée dans le README**. Chaque membre doit pouvoir expliquer tout le code.

## 3. Architecture et décisions

**Pipeline** (`src/pipeline_graph.py`) : `lire` → `classer` → `extraire` → `valider` → `finaliser`, ou `revue_humaine` → `finaliser` si la confiance est sous 0,70 ou s'il y a une anomalie.

**Modèle de base** (`src/train_baseline.py`) : TF-IDF (n-grammes 1-2) + régression logistique, découpage 80/20 stratifié, graine 42.

**Données** : 675 documents.

| Source | Volume | Script |
|---|---|---|
| Factures, fiches de paie, comptes rendus générés | 150 de chaque | `src/generate_*.py` |
| Contrats français générés | 75 | `src/generate_contracts_fr.py` |
| Contrats anglais CUAD v1 (CC BY 4.0) | 150 | `src/sample_cuad_contracts.py` |
| Factures externes RVL-CDIP (hors corpus) | 200 images | `src/download_external.py` |

**Décisions notables** :
- Lecture limitée au début du document, pour que la longueur ne serve pas de raccourci.
- Contrats français et comptes rendus bilingues ajoutés après avoir vu que les mots décisifs des contrats étaient `the, and, of`.
- 100 % sur données générées = données trop faciles, pas une preuve de qualité.

## 4. Terminé (mesuré)

- Générateurs, lecture du corpus, modèle de base : accuracy 1,000 sur 135 documents de test, confiance moyenne 0,876.
- Pipeline LangGraph avec revue humaine, 11 tests.
- Tesseract installé sous Windows (`eng`, `fra`), utilisé via la variable `TESSERACT_CMD`.

## 5. Problème en cours : le modèle ne généralise pas aux factures externes

Mesuré avec `src/evaluer_externes.py`, 200 images RVL-CDIP, seuil 0,70 :

| Mesure | Résultat |
|---|---|
| Classées « facture » (correct) | 3 / 200 (2 %) |
| Prédites « contrat » | 190 |
| Autres | 4 compte_rendu_rd, 1 fiche_de_paie, 2 inconnu |
| Confiance moyenne | 0,41 |
| Envoyées à un humain | 196 (98 %) |
| Acceptées automatiquement | 4, **toutes fausses** |

**Cause probable** : apprentissage par raccourci (« texte anglais = contrat »), et aucun texte issu d'OCR à l'entraînement.

**Pourquoi ces erreurs sont silencieuses** : `contrat` n'a aucun champ obligatoire dans `OBLIGATOIRES`. Un document pris à tort pour un contrat n'est donc jamais arrêté par la validation, seulement par le seuil.

**Correction proposée** : `src/reentrainer_ocr.py`, à lancer sur la machine d'Aya.
1. 200 images externes coupées en 100 pour apprendre et 100 pour tester.
2. Faux scans des 4 classes, pour éviter le raccourci « texte abîmé = facture ».
3. Comparaison ancien / nouveau modèle sur trois jeux de test.

**Attention à la mesure « après »** : le nouveau modèle a appris sur la moitié des images externes. Il faut utiliser `python src/evaluer_externes.py --test-seulement`. Pour une comparaison équitable, prendre l'ancien score sur ces mêmes 100 images (tableau 1 de `reentrainer_ocr.py`), pas les 2 % mesurés sur les 200.

**Limites** : les images d'apprentissage et de test viennent du même corpus ; les extracteurs regex sont écrits pour les factures générées et trouvent peu de champs sur les scans.

## 6. Prochaines étapes

1. Lancer `reentrainer_ocr.py`, lire les 3 tableaux, décider d'adopter ou d'ajuster.
2. Examiner les images `inconnu` (ex. `invoice_ext_0004.png`, `invoice_ext_0045.png`).
3. Ajouter une classe « autre » ; choisir le seuil par mesure ; donner des champs obligatoires aux contrats.
4. Relancer `evaluer_externes.py --test-seulement` après adoption.
5. Adapter les extracteurs aux factures réelles.
6. API (FastAPI), SQLite, interface (Streamlit : dépôt et tableau de statut).
7. README : résultats, sources et licences, déclaration d'IA générative. Rapport, démo, soutenance.
8. Ajouter `docs/BACKLOG.md` au dépôt (il n'existe pour l'instant que sur la machine d'Aya).

## 7. Résultat du réentraînement (session cloud, 25/12/2026)

Mesuré hors de la machine d'Aya (Tesseract 5.3.4 sous Linux), sur le corpus réel. L'OCR varie selon la version : à reproduire sur la machine d'Aya avant de citer ces chiffres.

Réglages choisis par validation croisée sur la partie apprentissage : petites images agrandies ×2 avant l'OCR, 70 faux scans par type.

| Jeu de test | Mesure | Ancien | Nouveau |
|---|---|---|---|
| 98 factures externes lisibles (2 illisibles exclues) | Bien classées | 0 % | 94 % |
| | Confiance sous 70 % (vers un humain) | 96 % | 70 % |
| | Sûres mais fausses | 4 | 1 |
| 135 documents propres | Bien classés | 100 % | 100 % |
| 133 faux scans lisibles (2 illisibles exclus) | Bien classés | 86 % | 90 % |
| | dont factures | 27/30 | 30/30 |
| | dont fiches de paie | 22/30 | 23/30 |
| | dont contrats | 43/43 | 40/43 |
| | dont comptes rendus | 23/30 | 27/30 |
| | Sûrs mais faux | 0 | 0 |

- Effet propre des 70 faux scans, à OCR et test identiques : faux scans 86 % -> 90 %, contrats 39/43 -> 40/43. Le premier essai (10/14 contrats) portait sur trop peu de documents pour être comparé directement.
- **Une erreur silencieuse** : `invoice_ext_0161.png`, classée « contrat » à 0,707. Examiner l'image : le texte parle d'un accord de programme commercial, l'étiquette « facture » de RVL-CDIP est discutable. Donner des champs obligatoires aux contrats bloquerait ce cas.
- **Point faible** : fiches de paie scannées, 23/30.
- `invoice_ext_0004.png` est tournée à 90° ; `invoice_ext_0045.png` est un ticket de calculatrice manuscrit.
- `reports/evaluation_externe.csv` date d'avant l'agrandissement ×2 : à régénérer avec `--test-seulement` après adoption.
- Détail : `reports/reentrainement_ocr.txt`. Modèle : `models/modele_v2_ocr.joblib`, **pas encore adopté** par le pipeline.
