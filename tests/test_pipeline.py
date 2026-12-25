"""Tests automatiques du pipeline.  Lancer :  pytest tests/ -v   (depuis la racine du projet)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from pipeline_graph import (CHEMIN_MODELE, choisir_suite, construire_graphe, parse_montant,  # noqa: E402
                            traiter)

RACINE = Path(__file__).resolve().parent.parent
FACTURE = RACINE / "data" / "raw" / "facture" / "facture_0001.pdf"
besoin_donnees = pytest.mark.skipif(not (CHEMIN_MODELE.exists() and FACTURE.exists()),
                                    reason="lancer d'abord les générateurs et train_baseline.py")


@pytest.mark.parametrize("brut, attendu", [("1 234,56", 1234.56), ("1,234.56", 1234.56),
                                           ("18,867.38", 18867.38), ("194,10", 194.10), ("abc", None)])
def test_parse_montant(brut, attendu):
    assert parse_montant(brut) == attendu


def test_confiance_haute_sans_anomalie_va_en_automatique():
    assert choisir_suite({"confiance": 0.9, "seuil": 0.7, "anomalies": []}) == "finaliser"


def test_confiance_basse_va_en_revue_humaine():
    assert choisir_suite({"confiance": 0.5, "seuil": 0.7, "anomalies": []}) == "revue_humaine"


def test_anomalie_va_en_revue_humaine_meme_si_confiance_haute():
    assert choisir_suite({"confiance": 0.99, "seuil": 0.7, "anomalies": ["incoherence_totaux"]}) == "revue_humaine"


@besoin_donnees
def test_facture_traitee_automatiquement():
    etat = traiter(FACTURE)
    assert etat["statut"] == "valide_automatiquement"
    assert etat["type_final"] == "facture"
    assert etat["champs"]["total_ttc"] is not None


@besoin_donnees
def test_pause_puis_reprise_avec_correction_humaine():
    graphe = construire_graphe()
    en_attente = traiter(FACTURE, seuil=0.99, graphe=graphe)          # seuil trop haut : pause
    assert en_attente["statut"] == "en_attente_revue"
    final = traiter(FACTURE, seuil=0.99, graphe=graphe,
                    decider=lambda demande: {"decision": "corriger", "type": "contrat"})
    assert final["statut"] == "corrige_par_un_humain"
    assert final["type_final"] == "contrat"


def test_fichier_introuvable_ne_plante_pas():
    pytest.importorskip("sklearn")
    if not CHEMIN_MODELE.exists():
        pytest.skip("modèle absent")
    etat = traiter(RACINE / "data" / "n_existe_pas.pdf", decider=lambda d: {"decision": "rejeter"})
    assert "fichier_introuvable" in etat["anomalies"]
    assert etat["statut"] == "rejete_par_un_humain"