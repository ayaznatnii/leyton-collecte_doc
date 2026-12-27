"""Tests de l'interface et de la reprise après une pause.  Lancer :  pytest tests/ -v"""
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))
from pipeline_graph import CHEMIN_MODELE, construire_graphe, reprendre, traiter  # noqa: E402

pytestmark = pytest.mark.skipif(not CHEMIN_MODELE.exists(), reason="modèle absent")
LIGNES = ["FACTURE", "Facture n° F-00042", "Date : 04/10/2025", "Total HT 100,00 EUR",
          "TVA 20 % 20,00 EUR", "Total TTC 120,00 EUR"]


@pytest.fixture
def facture(tmp_path):
    from reportlab.pdfgen import canvas
    chemin = tmp_path / "facture.pdf"
    page = canvas.Canvas(str(chemin))
    for i, ligne in enumerate(LIGNES):
        page.drawString(60, 700 - 30 * i, ligne)
    page.save()
    return chemin


def en_pause(facture):
    graphe = construire_graphe()
    etat = traiter(facture, seuil=1.01, graphe=graphe, identifiant="doc")      # seuil impossible : pause
    assert etat["statut"] == "en_attente_revue"
    return graphe, etat


def test_les_champs_corriges_par_l_humain_sont_gardes(facture):
    graphe, etat = en_pause(facture)
    final = reprendre(graphe, "doc", {"decision": "accepter", "champs": {**etat["champs"], "total_ttc": 121.0}})
    assert final["statut"] == "valide_par_un_humain"
    assert final["champs"]["total_ttc"] == 121.0


def test_changer_le_type_change_les_champs(facture):
    graphe, _ = en_pause(facture)
    final = reprendre(graphe, "doc", {"decision": "corriger", "type": "contrat"})
    assert final["statut"] == "corrige_par_un_humain"
    assert final["champs"] == {"date": "04/10/2025"}


def test_on_ne_decide_pas_deux_fois(facture):
    graphe, _ = en_pause(facture)
    reprendre(graphe, "doc", {"decision": "rejeter"})
    with pytest.raises(ValueError):
        reprendre(graphe, "doc", {"decision": "accepter"})


def test_interface_verifier_puis_valider(facture):
    testing = pytest.importorskip("streamlit.testing.v1")
    graphe, etat = en_pause(facture)
    app = testing.AppTest.from_file(str(RACINE / "src" / "app.py"), default_timeout=60)
    for cle, valeur in {"documents": {"doc": {"nom": "f.pdf", "contenu": facture.read_bytes(), "etat": etat}},
                        "graphe": graphe, "numero_depot": 0, "message": None}.items():
        app.session_state[cle] = valeur
    app.run()
    assert not app.exception
    next(b for b in app.button if b.label == "Valider").click().run()
    assert not app.exception
    assert app.session_state["documents"]["doc"]["etat"]["statut"].endswith("par_un_humain")
