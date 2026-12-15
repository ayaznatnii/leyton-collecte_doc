"""Génère des fiches de paie fictives et variées (PDF) dans data/raw/fiche_de_paie/.

Les taux de cotisation sont simplifiés et FICTIFS : ils servent uniquement
à fabriquer des documents d'entraînement, pas à calculer une vraie paie.

Lancer depuis n'importe quel dossier :
    python src/generate_payslips.py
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
SEED = 43              # autre graine que les factures (42)
NB_FICHES = 150

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "data" / "raw" / "fiche_de_paie"

random.seed(SEED)
Faker.seed(SEED)
fake_fr = Faker("fr_FR")
fake_en = Faker("en_GB")

# ----------------------------------------------------------------------
# Textes (français ou anglais)
# ----------------------------------------------------------------------
TITRES = {
    "fr": ["BULLETIN DE PAIE", "FICHE DE PAIE", "BULLETIN DE SALAIRE"],
    "en": ["PAYSLIP", "PAY SLIP", "SALARY STATEMENT"],
}
MOIS = {
    "fr": ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet",
           "Août", "Septembre", "Octobre", "Novembre", "Décembre"],
    "en": ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"],
}
TEXTES = {
    "fr": {"periode": "Période", "employeur": "Employeur", "salarie": "Salarié",
           "emploi": "Emploi", "matricule": "Matricule", "rubrique": "Rubrique",
           "taux": "Taux", "montant": "Montant", "base": "Salaire de base",
           "prime": "Prime", "brut": "SALAIRE BRUT",
           "retenues": "Total des cotisations", "net": "NET À PAYER"},
    "en": {"periode": "Period", "employeur": "Employer", "salarie": "Employee",
           "emploi": "Job title", "matricule": "Employee ID", "rubrique": "Item",
           "taux": "Rate", "montant": "Amount", "base": "Base salary",
           "prime": "Bonus", "brut": "GROSS PAY",
           "retenues": "Total deductions", "net": "NET PAY"},
}
# (libellé français, libellé anglais, taux de référence en %) - taux fictifs
COTISATIONS = [
    ("Assurance vieillesse", "Pension", 6.9),
    ("Assurance chômage", "Unemployment insurance", 2.4),
    ("Retraite complémentaire", "Supplementary pension", 3.15),
    ("CSG / CRDS", "Social levy", 9.7),
    ("Mutuelle santé", "Health plan", 1.2),
    ("Prévoyance", "Life cover", 0.8),
]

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
    """Invente le contenu d'une fiche de paie (sans la dessiner)."""
    langue = random.choices(["fr", "en"], weights=[0.7, 0.3])[0]
    f = fake_fr if langue == "fr" else fake_en
    T = TEXTES[langue]
    devise = random.choice(["EUR", "MAD"])

    salaire_base = round(random.uniform(1800, 6000), 2)
    prime = round(random.uniform(100, 900), 2) if random.random() < 0.4 else 0.0
    brut = round(salaire_base + prime, 2)

    # lignes du tableau : (libellé, taux, montant, en gras ?)
    rubriques = [(T["base"], "", fmt(salaire_base, langue, devise), False)]
    if prime:
        rubriques.append((T["prime"], "", fmt(prime, langue, devise), False))
    rubriques.append((T["brut"], "", fmt(brut, langue, devise), True))

    total_cotisations = 0.0
    for fr, en, taux_ref in random.sample(COTISATIONS, k=random.randint(3, 5)):
        taux = round(taux_ref * random.uniform(0.9, 1.1), 2)
        montant = round(brut * taux / 100, 2)
        total_cotisations += montant
        libelle = fr if langue == "fr" else en
        taux_txt = f"{taux:.2f} %".replace(".", ",") if langue == "fr" else f"{taux:.2f} %"
        rubriques.append((libelle, taux_txt, "- " + fmt(montant, langue, devise), False))

    total_cotisations = round(total_cotisations, 2)
    net = round(brut - total_cotisations, 2)
    rubriques.append((T["retenues"], "", "- " + fmt(total_cotisations, langue, devise), True))
    rubriques.append((T["net"], "", fmt(net, langue, devise), True))

    return {
        "langue": langue,
        "titre": random.choice(TITRES[langue]),
        "periode": f"{random.choice(MOIS[langue])} {random.choice([2024, 2025, 2026])}",
        "employeur": propre(f.company()),
        "salarie": propre(f.name()),
        "emploi": propre(f.job()),
        "matricule": f"{random.randint(1000, 99999)}",
        "rubriques": rubriques,
    }


def tableau(c, d, T, police, gras, y):
    """Dessine le tableau des rubriques. Renvoie la position y en dessous."""
    c.setFont(gras, 10)
    c.drawString(50, y, T["rubrique"])
    c.drawRightString(400, y, T["taux"])
    c.drawRightString(545, y, T["montant"])
    c.line(50, y - 5, 545, y - 5)
    y -= 22
    for libelle, taux, montant, en_gras in d["rubriques"]:
        c.setFont(gras if en_gras else police, 10)
        if en_gras:
            c.line(50, y + 12, 545, y + 12)
        c.drawString(50, y, libelle)
        c.drawRightString(400, y, taux)
        c.drawRightString(545, y, montant)
        y -= 18
    return y


# ----------------------------------------------------------------------
# Les 4 mises en page
# ----------------------------------------------------------------------
def classique(c, d, T, police, gras):
    c.setFont(gras, 20)
    c.drawString(50, 780, d["titre"])
    c.setFont(police, 11)
    c.drawString(50, 755, f'{T["periode"]} : {d["periode"]}')
    c.drawString(50, 725, f'{T["employeur"]} : {d["employeur"]}')
    c.drawString(50, 710, f'{T["salarie"]} : {d["salarie"]}')
    c.drawString(50, 695, f'{T["emploi"]} : {d["emploi"][:50]}')
    c.drawString(50, 680, f'{T["matricule"]} : {d["matricule"]}')
    tableau(c, d, T, police, gras, 630)


def bandeau(c, d, T, police, gras):
    couleur = random.choice([colors.HexColor("#1F3A5F"),
                             colors.HexColor("#6A1B9A"),
                             colors.HexColor("#00695C")])
    c.setFillColor(couleur)
    c.rect(0, 740, 595, 102, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(gras, 24)
    c.drawString(50, 765, d["titre"])
    c.setFont(police, 11)
    c.drawRightString(545, 810, d["employeur"][:38])
    c.drawRightString(545, 795, f'{T["periode"]} : {d["periode"]}')
    c.setFillColor(colors.black)
    c.setFont(police, 11)
    c.drawString(50, 710, f'{T["salarie"]} : {d["salarie"]}')
    c.drawString(50, 692, f'{T["emploi"]} : {d["emploi"][:50]}')
    c.drawString(50, 674, f'{T["matricule"]} : {d["matricule"]}')
    tableau(c, d, T, police, gras, 625)


def centre(c, d, T, police, gras):
    c.setFont(gras, 22)
    c.drawCentredString(297, 790, d["titre"])
    c.setFont(police, 10)
    c.drawCentredString(297, 770, f'{T["periode"]} : {d["periode"]}')
    c.setFont(gras, 10)
    c.drawString(50, 725, T["employeur"])
    c.drawString(330, 725, T["salarie"])
    c.setFont(police, 10)
    c.drawString(50, 710, d["employeur"][:40])
    c.drawString(330, 710, d["salarie"][:40])
    c.drawString(330, 695, d["emploi"][:40])
    c.drawString(330, 680, f'{T["matricule"]} {d["matricule"]}')
    tableau(c, d, T, police, gras, 640)


def minimal(c, d, T, police, gras):
    """Style 'imprimante' en police à chasse fixe."""
    police, gras = "Courier", "Courier-Bold"
    c.setFont(gras, 12)
    c.drawString(50, 780, d["titre"])
    c.setFont(police, 10)
    y = 760
    for ligne in [f'{T["periode"]} : {d["periode"]}',
                  "-" * 60,
                  f'{T["employeur"]} : {d["employeur"]}'[:70],
                  f'{T["salarie"]} : {d["salarie"]}'[:70],
                  f'{T["emploi"]} : {d["emploi"]}'[:70],
                  f'{T["matricule"]} : {d["matricule"]}',
                  "-" * 60]:
        c.drawString(50, y, ligne)
        y -= 15
    tableau(c, d, T, police, gras, y - 15)


MISES_EN_PAGE = [classique, bandeau, centre, minimal]


# ----------------------------------------------------------------------
# Programme principal
# ----------------------------------------------------------------------
def main():
    SORTIE.mkdir(parents=True, exist_ok=True)
    for i in range(1, NB_FICHES + 1):
        d = creer_donnees(i)
        T = TEXTES[d["langue"]]
        police, gras = random.choice(POLICES)
        mise_en_page = random.choice(MISES_EN_PAGE)

        chemin = SORTIE / f"fiche_paie_{i:04d}.pdf"
        c = canvas.Canvas(str(chemin), pagesize=A4, invariant=1)
        mise_en_page(c, d, T, police, gras)
        c.save()
    print(f"{NB_FICHES} fiches de paie créées dans {SORTIE}")


if __name__ == "__main__":
    main()