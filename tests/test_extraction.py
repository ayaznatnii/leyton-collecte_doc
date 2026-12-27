"""Tests de l'extraction sur des factures inconnues.  Lancer :  pytest tests/ -v"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from extraction_externe import chercher_date, chercher_total  # noqa: E402
from pipeline_graph import choisir_suite, noeud_extraire, noeud_valider  # noqa: E402


@pytest.mark.parametrize("texte, attendu", [
    ("INVOICE October 4, 1995 Mr Smith, 120 Park Ave, New York", ("October 4, 1995", True)),
    ("Le 21 mars 1974 Monsieur, voici notre note de frais du mois", ("21 mars 1974", True)),
    ("Shipped 09/12/89 Invoice date: 09/14/1989 Net 30 days", ("09/14/1989", True)),
    ("Ordered 10/01/89 Shipped 10/05/89", ("10/01/89", False)),              # laquelle est la bonne ?
    ("Expenses from Jan 1 - Sept 30, 1993. Please remit payment to our bank", ("Sept 30, 1993", False)),
    ("Ref 45/82/20 et 00 January 1985", (None, False)),                      # dates impossibles
])
def test_chercher_date(texte, attendu):
    assert chercher_date(texte) == attendu


@pytest.mark.parametrize("texte, attendu", [
    ("Design 100.00 Tax 6.00 Total due & payable upon receipt $106.00", (106.0, "USD", True)),   # addition
    ("Services $ 59,610.00 TOTAL 59,610.00", (59610.0, None, True)),                             # répétition
    ("Transport 175.00 Exam 50.00 TOTAL 226.00", (226.0, None, False)),       # 175 + 50 = 225 : erreur d'OCR
    ("TOTAL AMOUNT DUE $1,426", (1426.0, "USD", False)),                      # rien ne le confirme
    ("Total due 100.00 Total due 200.00", (None, None, False)),               # contradiction
    ("Sub-total 90.00 Freight 10.00", (None, None, False)),                   # un sous-total n'est pas un total
    ("Aucun montant ici", (None, None, False)),
])
def test_chercher_total(texte, attendu):
    assert chercher_total(texte) == attendu


def suite(texte):
    """Passe un texte de facture (modèle très sûr) dans les étapes extraire puis valider."""
    etat = {"type_predit": "facture", "texte": texte, "confiance": 0.95, "seuil": 0.70}
    etape = noeud_extraire(etat)
    etat.update(champs=etape["champs"], anomalies=etape["anomalies"])
    etat["anomalies"] = etat["anomalies"] + noeud_valider(etat)["anomalies"]
    return etat, choisir_suite(etat)


def test_facture_externe_confirmee_est_acceptee():
    etat, chemin = suite("INVOICE October 4, 1995 Design 100.00 Tax 6.00 Total due $106.00")
    assert chemin == "finaliser"
    assert (etat["champs"]["date"], etat["champs"]["total_ttc"]) == ("October 4, 1995", 106.0)


def test_total_devine_va_en_revue_humaine():
    etat, chemin = suite("INVOICE October 4, 1995 Transport 175.00 Exam 50.00 TOTAL 226.00")
    assert chemin == "revue_humaine"
    assert etat["anomalies"] == ["champs_a_verifier : total_ttc"]
