import random
from pathlib import Path
from faker import Faker
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

fake = Faker("fr_FR")  # données en français
OUT = Path("data/raw/facture")
OUT.mkdir(parents=True, exist_ok=True)  # crée le dossier s'il n'existe pas


def creer_facture(numero: int):
    fournisseur = fake.company()
    client = fake.company()
    date = fake.date_between(start_date="-2y", end_date="today")
    lignes = []
    for _ in range(random.randint(1, 5)):
        designation = fake.bs()
        quantite = random.randint(1, 10)
        prix = round(random.uniform(20, 800), 2)
        lignes.append((designation, quantite, prix))

    total_ht = round(sum(q * p for _, q, p in lignes), 2)
    tva = round(total_ht * 0.20, 2)
    total_ttc = round(total_ht + tva, 2)

    chemin = OUT / f"facture_{numero:04d}.pdf"
    c = canvas.Canvas(str(chemin), pagesize=A4)

    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, 780, "FACTURE")
    c.setFont("Helvetica", 11)
    c.drawString(50, 755, f"Facture n° F-{numero:05d}")
    c.drawString(50, 740, f"Date : {date.strftime('%d/%m/%Y')}")
    c.drawString(50, 710, f"Fournisseur : {fournisseur}")
    c.drawString(50, 695, f"Client : {client}")

    y = 650
    c.drawString(50, y, "Désignation")
    c.drawString(350, y, "Qté")
    c.drawString(420, y, "Prix unit. HT")
    y -= 20
    for designation, quantite, prix in lignes:
        c.drawString(50, y, designation[:45])
        c.drawString(350, y, str(quantite))
        c.drawString(420, y, f"{prix:.2f} EUR")
        y -= 18

    y -= 20
    c.drawString(350, y, f"Total HT : {total_ht:.2f} EUR")
    c.drawString(350, y - 18, f"TVA 20% : {tva:.2f} EUR")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(350, y - 40, f"Total TTC : {total_ttc:.2f} EUR")
    c.save()


for i in range(1, 6):
    creer_facture(i)

print("5 factures créées dans", OUT)