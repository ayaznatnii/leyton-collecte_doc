import random
from pathlib import Path
from faker import Faker
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

fake = Faker("fr_FR")
OUT = Path("data/raw/fiche_de_paie")
OUT.mkdir(parents=True, exist_ok=True)

MOIS = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet",
        "Août", "Septembre", "Octobre", "Novembre", "Décembre"]


def creer_fiche(numero: int):
    employeur = fake.company()
    employe = fake.name()
    poste = fake.job()
    mois = random.choice(MOIS)
    annee = random.choice([2024, 2025, 2026])

    brut = round(random.uniform(1800, 6500), 2)
    cotisations = round(brut * random.uniform(0.21, 0.23), 2)  # cotisations sociales
    net = round(brut - cotisations, 2)

    chemin = OUT / f"fiche_paie_{numero:04d}.pdf"
    c = canvas.Canvas(str(chemin), pagesize=A4)

    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, 780, "BULLETIN DE PAIE")
    c.setFont("Helvetica", 11)
    c.drawString(50, 755, f"Période : {mois} {annee}")
    c.drawString(50, 725, f"Employeur : {employeur}")
    c.drawString(50, 710, f"Salarié : {employe}")
    c.drawString(50, 695, f"Emploi : {poste[:50]}")

    c.drawString(50, 650, "Salaire brut")
    c.drawString(400, 650, f"{brut:.2f} EUR")
    c.drawString(50, 630, "Cotisations sociales salariales")
    c.drawString(400, 630, f"- {cotisations:.2f} EUR")

    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 595, "NET À PAYER")
    c.drawString(400, 595, f"{net:.2f} EUR")
    c.save()


for i in range(1, 6):
    creer_fiche(i)

print("5 fiches de paie créées dans", OUT)