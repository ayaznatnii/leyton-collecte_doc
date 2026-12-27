"""Tests de l'évaluation externe et des faux scans.  Lancer :  pytest tests/ -v"""
import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from evaluer_externes import couper_externes, resumer  # noqa: E402
from pipeline_graph import TESSERACT_WINDOWS, lire_image  # noqa: E402
from reentrainer_ocr import pdf_vers_faux_scan  # noqa: E402

besoin_tesseract = pytest.mark.skipif(
    not (shutil.which("tesseract") or TESSERACT_WINDOWS.exists() or Path(os.environ.get("TESSERACT_CMD", "absent")).exists()),
    reason="Tesseract n'est pas installé (ou TESSERACT_CMD n'est pas défini)")


@pytest.fixture
def facture_pdf(tmp_path):
    from reportlab.pdfgen import canvas
    chemin = tmp_path / "facture.pdf"
    page = canvas.Canvas(str(chemin))
    page.setFont("Helvetica", 24)
    page.drawString(60, 700, "FACTURE Total TTC 1200 EUR")
    page.drawString(60, 650, "Merci pour votre commande")
    page.save()
    return chemin


def test_apprentissage_et_test_ne_se_melangent_pas():
    images = [f"img_{i}" for i in range(200)]
    apprendre, tester = couper_externes(images)
    assert len(apprendre) == len(tester) == 100
    assert not set(apprendre) & set(tester)
    assert couper_externes(images) == [apprendre, tester]      # toujours la même coupe


def test_document_sur_mais_avec_anomalie_n_est_pas_compte_comme_accepte():
    r = resumer([
        {"type_predit": "contrat", "confiance": 0.8, "statut": "valide_automatiquement"},
        {"type_predit": "facture", "confiance": 0.9, "statut": "en_attente_revue"},
    ])
    assert (r["acceptes"], r["acceptes_faux"], r["revue"], r["bons"]) == (1, 1, 1, 1)


def test_faux_scan_est_reproductible(facture_pdf):
    a, b = pdf_vers_faux_scan(facture_pdf, 7), pdf_vers_faux_scan(facture_pdf, 7)
    assert a.tobytes() == b.tobytes()
    assert a.tobytes() != pdf_vers_faux_scan(facture_pdf, 8).tobytes()


@besoin_tesseract
def test_ocr_lit_un_faux_scan(facture_pdf, tmp_path):
    image = tmp_path / "scan.png"
    pdf_vers_faux_scan(facture_pdf, 7).save(image)
    assert "facture" in lire_image(image).lower()


@pytest.mark.parametrize("cote, attendu", [(1000, 2000), (2000, 2000)])
def test_seules_les_petites_images_sont_agrandies(monkeypatch, tmp_path, cote, attendu):
    import pytesseract
    from PIL import Image
    tailles = []
    monkeypatch.setattr(pytesseract, "get_languages", lambda config="": ["eng"])
    monkeypatch.setattr(pytesseract, "image_to_string", lambda image, lang: tailles.append(image.size) or "ok")
    Image.new("RGB", (cote, cote), "white").save(tmp_path / "image.png")
    lire_image(tmp_path / "image.png")
    assert tailles == [(attendu, attendu)]
