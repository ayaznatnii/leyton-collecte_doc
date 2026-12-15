"""Génère des factures fictives et variées (PDF) dans data/raw/facture/.

Lancer depuis n'importe quel dossier :
    python src/generate_invoices.py
"""
import random
from pathlib import Path

from faker import Faker
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# ----------------------------------------------------------------------
# Réglages
# ----------------------------------------------------------------------
SEED = 42              # graine : mêmes documents à chaque lancement
NB_FACTURES = 150      # nombre de factures à créer

# Le dossier du projet = le dossier au-dessus de "src/", quel que soit
# l'endroit d'où on lance le script.
RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "data" / "raw" / "facture"

random.seed(SEED)
Faker.seed(SEED)
fake_fr = Faker("fr_FR")
fake_en = Faker("en_GB")

# ----------------------------------------------------------------------
# Textes (français ou anglais)
# ----------------------------------------------------------------------
TITRES = {
    "fr": ["FACTURE", "FACTURE DE VENTE", "NOTE D'HONORAIRES"],
    "en": ["INVOICE", "TAX INVOICE", "SALES INVOICE"],
}
TEXTES = {
    "fr": {"numero": "Facture n°", "date": "Date", "fournisseur": "Fournisseur",
           "client": "Client", "designation": "Désignation", "qte": "Qté",
           "pu": "Prix unit. HT", "total": "Total", "total_ht": "Total HT",
           "tva": "TVA", "ttc": "Total TTC", "paiement": "Paiement à 30 jours"},
    "en": {"numero": "Invoice no.", "date": "Date", "fournisseur": "Supplier",
           "client": "Customer", "designation": "Description", "qte": "Qty",
           "pu": "Unit price", "total": "Total", "total_ht": "Subtotal",
           "tva": "VAT", "ttc": "Total due", "paiement": "Payment within 30 days"},
}

# Polices (normale, gras) fournies avec reportlab
POLICES = [("Helvetica", "Helvetica-Bold"),
           ("Times-Roman", "Times-Bold"),
           ("Courier", "Courier-Bold")]


# ----------------------------------------------------------------------
# Fonctions utilitaires
# ----------------------------------------------------------------------
def propre(texte):
    """Remplace les caractères que les polices de base ne savent pas écrire."""
    return texte.encode("cp1252", errors="replace").decode("cp1252")


def fmt(montant, langue, devise):
    """1234.5 -> '1 234,50 EUR' (français) ou '1,234.50 EUR' (anglais)."""
    s = f"{montant:,.2f}"
    if langue == "fr":
        s = s.replace(",", " ").replace(".", ",")
    return f"{s} {devise}"


def creer_donnees(i):
    """Invente le contenu d'une facture (sans la dessiner)."""
    langue = random.choices(["fr", "en"], weights=[0.7, 0.3])[0]
    f = fake_fr if langue == "fr" else fake_en
    annee = random.choice([2024, 2025, 2026])

    lignes = []
    for _ in range(random.randint(1, 8)):
        designation = propre(f.catch_phrase())
        quantite = random.randint(1, 10)
        prix = round(random.uniform(20, 800), 2)
        lignes.append((designation, quantite, prix))

    taux = random.choice([20.0, 10.0, 5.5])
    total_ht = round(sum(q * p for _, q, p in lignes), 2)
    tva = round(total_ht * taux / 100, 2)

    return {
        "langue": langue,
        "titre": random.choice(TITRES[langue]),
        "numero": random.choice([f"F-{i:05d}", f"{annee}-{i:04d}", f"INV/{annee}/{i:03d}"]),
        "date": f.date_between(start_date="-2y", end_date="today").strftime("%d/%m/%Y"),
        "fournisseur": propre(f.company()),
        "client": propre(f.company()),
        "devise": random.choice(["EUR", "MAD"]),
        "lignes": lignes,
        "taux": taux,
        "total_ht": total_ht,
        "tva": tva,
        "ttc": round(total_ht + tva, 2),
    }


def tableau(c, d, T, police, gras, y):
    """Dessine le tableau des lignes. Renvoie la position y juste en dessous."""
    c.setFont(gras, 10)
    c.drawString(50, y, T["designation"])
    c.drawString(330, y, T["qte"])
    c.drawRightString(450, y, T["pu"])
    c.drawRightString(545, y, T["total"])
    c.line(50, y - 5, 545, y - 5)
    y -= 22
    c.setFont(police, 10)
    for designation, q, p in d["lignes"]:
        c.drawString(50, y, designation[:38])
        c.drawString(330, y, str(q))
        c.drawRightString(450, y, fmt(p, d["langue"], d["devise"]))
        c.drawRightString(545, y, fmt(q * p, d["langue"], d["devise"]))
        y -= 18
    c.line(50, y + 8, 545, y + 8)
    return y - 15


def totaux(c, d, T, police, gras, y):
    """Dessine HT, TVA et TTC en bas du tableau."""
    lignes = [(T["total_ht"], d["total_ht"], police),
              (f'{T["tva"]} {d["taux"]:g}%', d["tva"], police),
              (T["ttc"], d["ttc"], gras)]
    for libelle, valeur, font in lignes:
        c.setFont(font, 11)
        c.drawString(350, y, libelle)
        c.drawRightString(545, y, fmt(valeur, d["langue"], d["devise"]))
        y -= 18
    c.setFont(police, 9)
    c.drawString(50, y - 10, T["paiement"])


# ----------------------------------------------------------------------
# Les 4 mises en page
# ----------------------------------------------------------------------
def classique(c, d, T, police, gras):
    c.setFont(gras, 20)
    c.drawString(50, 780, d["titre"])
    c.setFont(police, 11)
    c.drawString(50, 755, f'{T["numero"]} {d["numero"]}')
    c.drawString(50, 740, f'{T["date"]} : {d["date"]}')
    c.drawString(50, 710, f'{T["fournisseur"]} : {d["fournisseur"]}')
    c.drawString(50, 695, f'{T["client"]} : {d["client"]}')
    y = tableau(c, d, T, police, gras, 640)
    totaux(c, d, T, police, gras, y)


def bandeau(c, d, T, police, gras):
    couleur = random.choice([colors.HexColor("#1F3A5F"),
                             colors.HexColor("#8B1E3F"),
                             colors.HexColor("#2E7D32")])
    c.setFillColor(couleur)
    c.rect(0, 740, 595, 102, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(gras, 24)
    c.drawString(50, 765, d["titre"])
    c.setFont(police, 11)
    c.drawRightString(545, 810, d["fournisseur"][:38])
    c.drawRightString(545, 795, f'{T["numero"]} {d["numero"]}')
    c.setFillColor(colors.black)
    c.setFont(police, 11)
    c.drawString(50, 710, f'{T["date"]} : {d["date"]}')
    c.drawString(50, 692, f'{T["client"]} : {d["client"]}')
    y = tableau(c, d, T, police, gras, 640)
    totaux(c, d, T, police, gras, y)


def centre(c, d, T, police, gras):
    c.setFont(gras, 22)
    c.drawCentredString(297, 790, d["titre"])
    c.setFont(police, 10)
    c.drawCentredString(297, 770, f'{T["numero"]} {d["numero"]}  -  {T["date"]} : {d["date"]}')
    c.setFont(gras, 10)
    c.drawString(50, 720, T["fournisseur"])
    c.drawString(330, 720, T["client"])
    c.setFont(police, 10)
    c.drawString(50, 705, d["fournisseur"][:40])
    c.drawString(330, 705, d["client"][:40])
    y = tableau(c, d, T, police, gras, 650)
    totaux(c, d, T, police, gras, y)


def minimal(c, d, T, police, gras):
    """Style 'ticket' en police à chasse fixe, quelle que soit la police tirée."""
    police, gras = "Courier", "Courier-Bold"
    c.setFont(gras, 12)
    c.drawString(50, 780, d["titre"])
    c.setFont(police, 10)
    y = 760
    for ligne in [f'{T["numero"]} {d["numero"]}',
                  f'{T["date"]} : {d["date"]}',
                  "-" * 60,
                  f'{T["fournisseur"]} : {d["fournisseur"]}'[:70],
                  f'{T["client"]} : {d["client"]}'[:70],
                  "-" * 60]:
        c.drawString(50, y, ligne)
        y -= 15
    y = tableau(c, d, T, police, gras, y - 15)
    totaux(c, d, T, police, gras, y)


MISES_EN_PAGE = [classique, bandeau, centre, minimal]


# ----------------------------------------------------------------------
# Programme principal
# ----------------------------------------------------------------------
def main():
    SORTIE.mkdir(parents=True, exist_ok=True)
    for i in range(1, NB_FACTURES + 1):
        d = creer_donnees(i)
        T = TEXTES[d["langue"]]
        police, gras = random.choice(POLICES)
        mise_en_page = random.choice(MISES_EN_PAGE)

        chemin = SORTIE / f"facture_{i:04d}.pdf"
        c = canvas.Canvas(str(chemin), pagesize=A4, invariant=1)
        mise_en_page(c, d, T, police, gras)
        c.save()
    print(f"{NB_FACTURES} factures créées dans {SORTIE}")


if __name__ == "__main__":
    main()