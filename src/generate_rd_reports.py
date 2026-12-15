"""Génère des comptes-rendus R&D fictifs et variés (PDF) dans data/raw/compte_rendu_rd/.

Trois formats de document : compte-rendu de réunion, rapport d'avancement
technique, fiche d'expérimentation. Tout le contenu est inventé.

Lancer depuis n'importe quel dossier :
    python src/generate_rd_reports.py
"""
import random
from datetime import timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from faker import Faker
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# ----------------------------------------------------------------------
# Réglages
# ----------------------------------------------------------------------
SEED = 44              # une graine différente des factures (42) et fiches de paie (43)
NB_DOCUMENTS = 150

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "data" / "raw" / "compte_rendu_rd"

random.seed(SEED)
Faker.seed(SEED)
fake = Faker("fr_FR")

# ----------------------------------------------------------------------
# Banques de contenu
# ----------------------------------------------------------------------
# Chaque projet : un domaine, un objet, et des indicateurs
# (nom, unité, valeur min, valeur max, sens) ; sens = 1 si "plus c'est haut, mieux c'est"
PROJETS = [
    {"objet": "un système de gestion thermique pour batterie lithium-ion",
     "metriques": [("température maximale", "°C", 35, 60, -1), ("durée de vie", "cycles", 500, 2000, 1)]},
    {"objet": "un procédé de séchage à basse température pour produits alimentaires",
     "metriques": [("humidité résiduelle", "%", 3, 15, -1), ("temps de séchage", "h", 2, 12, -1)]},
    {"objet": "un moteur de recommandation en temps réel",
     "metriques": [("latence moyenne", "ms", 20, 400, -1), ("précision", "%", 70, 98, 1)]},
    {"objet": "un bras robotisé de préhension adaptative",
     "metriques": [("taux de saisie réussie", "%", 60, 97, 1), ("temps de cycle", "s", 2, 15, -1)]},
    {"objet": "un matériau composite biosourcé pour l'emballage",
     "metriques": [("résistance à la traction", "MPa", 20, 90, 1), ("masse volumique", "kg/m3", 900, 1600, -1)]},
    {"objet": "un onduleur solaire à haut rendement",
     "metriques": [("rendement", "%", 90, 99, 1), ("pertes thermiques", "W", 10, 120, -1)]},
    {"objet": "un capteur portable de suivi de la glycémie",
     "metriques": [("erreur moyenne", "%", 3, 15, -1), ("autonomie", "h", 12, 96, 1)]},
    {"objet": "un système d'inspection visuelle par apprentissage profond",
     "metriques": [("rappel", "%", 75, 99, 1), ("taux de faux positifs", "%", 1, 8, -1)]},
    {"objet": "un détecteur d'intrusion par apprentissage automatique",
     "metriques": [("taux de détection", "%", 80, 99, 1), ("temps de détection", "ms", 10, 500, -1)]},
    {"objet": "un système de freinage récupératif pour véhicule léger",
     "metriques": [("énergie récupérée", "%", 5, 30, 1), ("distance de freinage", "m", 20, 45, -1)]},
]
NOMS_CODE = ["AURORA", "HELIOS", "ATLAS", "NOVA", "ORION", "ZEPHYR", "TITAN", "LYRA"]
ROLES = ["Ingénieur R&D", "Chef de projet", "Responsable des essais",
         "Directeur technique", "Doctorant", "Ingénieur qualité"]
LIEUX = ["Salle de réunion 2", "Visioconférence", "Laboratoire d'essais", "Salle Innovation"]

CONTEXTE = [
    "Le projet {code} vise à concevoir {objet}.",
    "Cette phase du projet {code} a pour objectif de démontrer la faisabilité technique de {objet}.",
    "Dans le cadre du projet {code}, l'équipe développe {objet}.",
]
CONTEXTE_2 = [
    "Les besoins ont été formalisés dans un cahier des charges validé avec les parties prenantes.",
    "Le périmètre de la période couvre la conception, la réalisation d'un prototype et sa caractérisation.",
    "L'enjeu est d'atteindre un niveau de performance supérieur à celui des solutions disponibles.",
]
VERROU = ("Le principal verrou technologique est de concilier {m1} et {m2}, deux critères "
          "qui évoluent en sens contraire dans les solutions connues.")
INCERTITUDE = ("À notre connaissance, aucune solution publiée ne permet d'atteindre simultanément "
               "les objectifs visés. Cette incertitude justifie une démarche expérimentale.")
PARAMS = ["de la géométrie du prototype", "de la température de traitement",
          "de l'architecture de la solution", "du protocole de calibration",
          "de la composition du matériau", "de la fréquence d'échantillonnage"]
TRAVAUX = [
    "Un premier prototype a été conçu et une campagne de {n} essais a été réalisée.",
    "Trois itérations de conception ont été comparées sur un banc d'essai dédié.",
    "Une revue de la littérature scientifique et des brevets a été menée pour identifier les approches existantes.",
    "Les mesures ont été réalisées dans des conditions contrôlées, avec trois répétitions par configuration.",
    "Un protocole d'essai a été rédigé puis validé par le responsable qualité.",
    "Les données brutes ont été archivées et analysées à l'aide d'un script de traitement dédié.",
]
DIFFICULTES = [
    "Une dispersion importante des mesures a nécessité une recalibration du banc d'essai.",
    "Les premiers résultats ne confirment pas l'hypothèse H1 : une nouvelle approche doit être étudiée.",
    "Le délai de livraison des composants a retardé la deuxième campagne d'essais.",
    "L'instabilité du prototype à forte charge reste inexpliquée à ce stade.",
    "La reproductibilité des résultats d'une série à l'autre n'est pas encore satisfaisante.",
]
SUITES = [
    "Lancer une deuxième campagne d'essais avec la configuration retenue.",
    "Évaluer une solution alternative pour lever le verrou identifié.",
    "Documenter les résultats négatifs, utiles pour le dossier technique.",
    "Présenter les résultats au comité de pilotage.",
    "Rédiger la synthèse des travaux de la période.",
    "Améliorer le protocole de mesure pour réduire la dispersion.",
]
DECISIONS = [
    "Poursuivre avec la configuration {conf} pour la prochaine campagne.",
    "Abandonner l'approche initiale au profit d'une solution alternative.",
    "Valider le passage à l'étape de pré-industrialisation.",
    "Prolonger la phase d'expérimentation de quelques semaines.",
]
TITRES = {
    "reunion": ["COMPTE-RENDU DE RÉUNION R&D", "COMPTE-RENDU DE RÉUNION DE SUIVI R&D",
                "CR DE RÉUNION - PROJET R&D"],
    "rapport": ["RAPPORT D'AVANCEMENT TECHNIQUE", "RAPPORT TECHNIQUE INTERMÉDIAIRE",
                "NOTE DE SYNTHÈSE R&D"],
    "fiche": ["FICHE D'EXPÉRIMENTATION", "COMPTE-RENDU D'ESSAIS", "FICHE DE SUIVI D'ESSAIS R&D"],
}
POLICES = [("Helvetica", "Helvetica-Bold"), ("Times-Roman", "Times-Bold")]
COULEURS = ["#1F3A5F", "#6A1B9A", "#00695C", "#8B1E3F", "#333333"]


# ----------------------------------------------------------------------
# Fonctions utilitaires
# ----------------------------------------------------------------------
def propre(texte):
    """Remplace les caractères que les polices de base ne savent pas écrire."""
    return texte.encode("cp1252", errors="replace").decode("cp1252")


def nombre(x):
    """12.5 -> '12,5' ; 1200.0 -> '1200'."""
    if abs(x - round(x)) < 0.05 or abs(x) >= 100:
        return str(int(round(x)))
    return f"{x:.1f}".replace(".", ",")


def tirer_valeur(mini, maxi):
    return round(random.uniform(mini, maxi), 1 if maxi < 100 else 0)


def date_fr(d):
    return d.strftime("%d/%m/%Y")


def creer_contenu():
    """Invente tout le contenu d'un document (sans le mettre en page)."""
    projet = random.choice(PROJETS)
    code = f"{random.choice(NOMS_CODE)}-{random.randint(2024, 2026)}-{random.randint(1, 99):02d}"
    date = fake.date_between(start_date="-2y", end_date="today")
    (nom1, _, _, _, _), (nom2, _, _, _, _) = projet["metriques"]

    # Objectifs (un par indicateur), puis mesures par configuration
    cibles = {m[0]: tirer_valeur(m[2], m[3]) for m in projet["metriques"]}
    configs = sorted(random.sample(["A", "B", "C", "D"], k=random.randint(2, 3)))
    essais = []
    for conf in configs:
        for nom, unite, mini, maxi, sens in projet["metriques"]:
            cible = cibles[nom]
            mesure = cible * random.uniform(0.8, 1.2)
            ratio = mesure / cible if sens == 1 else cible / mesure
            statut = "Atteint" if ratio >= 0.98 else "Partiel" if ratio >= 0.9 else "Non atteint"
            essais.append((f"Configuration {conf}", nom,
                           f"{nombre(cible)} {unite}", f"{nombre(mesure)} {unite}", statut))

    participants = [(propre(fake.name()), random.choice(ROLES))
                    for _ in range(random.randint(3, 5))]
    suites = random.sample(SUITES, k=3)
    actions = [(s, random.choice(participants)[0],
                date_fr(date + timedelta(days=random.randint(7, 60)))) for s in suites]

    hypotheses = [
        f"Hypothèse H{n} : une modification {random.choice(PARAMS)} permettrait "
        f"d'améliorer l'indicateur « {nom} » d'au moins {random.randint(5, 30)} %."
        for n, (nom, *_) in enumerate(projet["metriques"], start=1)
    ]
    return {
        "code": code,
        "date": date,
        "lieu": random.choice(LIEUX),
        "participants": participants,
        "contexte": " ".join([random.choice(CONTEXTE).format(code=code, objet=projet["objet"]),
                              random.choice(CONTEXTE_2)]),
        "verrou": VERROU.format(m1=nom1, m2=nom2) + " " + INCERTITUDE,
        "hypotheses": hypotheses,
        "travaux": random.sample(TRAVAUX, k=3),
        "n_essais": random.randint(6, 40),
        "essais": essais,
        "difficultes": random.sample(DIFFICULTES, k=2),
        "decisions": [random.choice(DECISIONS).format(conf=random.choice(configs)),
                      random.choice(DECISIONS).format(conf=random.choice(configs))],
        "actions": actions,
        "suites": suites,
    }


# ----------------------------------------------------------------------
# Mise en page (reportlab "platypus" : le texte passe à la ligne tout seul)
# ----------------------------------------------------------------------
def creer_styles(police, gras, couleur):
    return {
        "titre": ParagraphStyle("titre", fontName=gras, fontSize=17, leading=21,
                                textColor=couleur, spaceAfter=10),
        "h": ParagraphStyle("h", fontName=gras, fontSize=12, leading=15,
                            textColor=couleur, spaceBefore=10, spaceAfter=4),
        "p": ParagraphStyle("p", fontName=police, fontSize=10.5, leading=14,
                            alignment=random.choice([TA_LEFT, TA_JUSTIFY]), spaceAfter=4),
        "cell": ParagraphStyle("cell", fontName=police, fontSize=9, leading=11),
    }


def P(texte, style):
    return Paragraph(escape(texte), style)


def liste(elements, S):
    return [Paragraph("- " + escape(e), S["p"]) for e in elements]


def tableau(entetes, lignes, largeurs_cm, S, couleur):
    donnees = [[Paragraph(f"<b>{escape(e)}</b>", S["cell"]) for e in entetes]]
    donnees += [[P(str(c), S["cell"]) for c in ligne] for ligne in lignes]
    t = Table(donnees, colWidths=[w * cm for w in largeurs_cm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EAF0")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def tableau_essais(d, S, couleur):
    return tableau(["Configuration", "Indicateur", "Objectif", "Mesuré", "Statut"],
                   d["essais"], [3.2, 4.6, 3.0, 3.0, 3.2], S, couleur)


def doc_reunion(d, S, couleur):
    noms = ", ".join(f"{n} ({r})" for n, r in d["participants"])
    story = [Paragraph(random.choice(TITRES["reunion"]).replace("&", "&amp;"), S["titre"]),
             P(f"Projet : {d['code']}", S["p"]),
             P(f"Date : {date_fr(d['date'])} - Lieu : {d['lieu']}", S["p"]),
             P(f"Participants : {noms}", S["p"]),
             P("Ordre du jour", S["h"])]
    story += liste(["Rappel du contexte et des objectifs", "Point sur les essais réalisés",
                    "Difficultés rencontrées", "Décisions et prochaines étapes"], S)
    story += [P("Points abordés", S["h"]), P(d["contexte"], S["p"]),
              P(d["travaux"][0].format(n=d["n_essais"]), S["p"]),
              P(d["difficultes"][0], S["p"]),
              P("Décisions", S["h"])] + liste(d["decisions"], S)
    story += [P("Actions à mener", S["h"]),
              tableau(["Action", "Responsable", "Échéance"], d["actions"], [9.0, 4.5, 3.5], S, couleur)]
    return story


def doc_rapport(d, S, couleur):
    story = [Paragraph(random.choice(TITRES["rapport"]).replace("&", "&amp;"), S["titre"]),
             P(f"Projet {d['code']} - {date_fr(d['date'])}", S["p"]),
             P("1. Contexte et objectifs", S["h"]), P(d["contexte"], S["p"]),
             P("2. Verrous technologiques et hypothèses", S["h"]), P(d["verrou"], S["p"])]
    story += [P(h, S["p"]) for h in d["hypotheses"]]
    story += [P("3. Travaux réalisés", S["h"])]
    story += [P(t.format(n=d["n_essais"]), S["p"]) for t in d["travaux"]]
    story += [P("4. Résultats", S["h"]), tableau_essais(d, S, couleur),
              P("5. Difficultés rencontrées", S["h"])] + liste(d["difficultes"], S)
    story += [P("6. Perspectives", S["h"])] + liste(d["suites"], S)
    return story


def doc_fiche(d, S, couleur):
    story = [Paragraph(random.choice(TITRES["fiche"]).replace("&", "&amp;"), S["titre"]),
             P(f"Projet : {d['code']} - Date : {date_fr(d['date'])}", S["p"]),
             P("Objectif de l'essai", S["h"]), P(d["hypotheses"][0], S["p"]),
             P("Protocole", S["h"])]
    story += liste([t.format(n=d["n_essais"]) for t in d["travaux"]], S)
    story += [P("Résultats", S["h"]), tableau_essais(d, S, couleur),
              P("Conclusion", S["h"]), P(d["decisions"][0], S["p"]),
              P(d["difficultes"][0], S["p"])]
    return story


FORMATS = [doc_reunion, doc_rapport, doc_fiche]


# ----------------------------------------------------------------------
# Programme principal
# ----------------------------------------------------------------------
def main():
    SORTIE.mkdir(parents=True, exist_ok=True)
    for i in range(1, NB_DOCUMENTS + 1):
        d = creer_contenu()
        police, gras = random.choice(POLICES)
        couleur = colors.HexColor(random.choice(COULEURS))
        S = creer_styles(police, gras, couleur)
        story = random.choice(FORMATS)(d, S, couleur)

        chemin = SORTIE / f"compte_rendu_rd_{i:04d}.pdf"
        doc = SimpleDocTemplate(str(chemin), pagesize=A4, invariant=1,
                                leftMargin=2 * cm, rightMargin=2 * cm,
                                topMargin=2 * cm, bottomMargin=2 * cm)
        doc.build(story)
    print(f"{NB_DOCUMENTS} comptes-rendus R&D créés dans {SORTIE}")


if __name__ == "__main__":
    main()