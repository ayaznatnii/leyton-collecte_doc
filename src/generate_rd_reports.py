"""Génère des comptes-rendus R&D fictifs, en français (70 %) et en anglais (30 %).

Trois formats : compte-rendu de réunion, rapport d'avancement technique,
fiche d'expérimentation. Tout le contenu est inventé.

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
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

# ----------------------------------------------------------------------
# Réglages
# ----------------------------------------------------------------------
SEED = 44
NB_DOCUMENTS = 150
PART_FRANCAIS = 0.7

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "data" / "raw" / "compte_rendu_rd"

random.seed(SEED)
Faker.seed(SEED)
FAKERS = {"fr": Faker("fr_FR"), "en": Faker("en_GB")}

# ----------------------------------------------------------------------
# Projets : objet (fr, en) et indicateurs
# (nom fr, nom en, unité, valeur min, valeur max, sens) ; sens = 1 si "plus haut = mieux"
# ----------------------------------------------------------------------
PROJETS = [
    {"fr": "un système de gestion thermique pour batterie lithium-ion",
     "en": "a thermal management system for a lithium-ion battery",
     "metriques": [("température maximale", "maximum temperature", "°C", 35, 60, -1),
                   ("durée de vie", "service life", "cycles", 500, 2000, 1)]},
    {"fr": "un procédé de séchage à basse température pour produits alimentaires",
     "en": "a low-temperature drying process for food products",
     "metriques": [("humidité résiduelle", "residual moisture", "%", 3, 15, -1),
                   ("temps de séchage", "drying time", "h", 2, 12, -1)]},
    {"fr": "un moteur de recommandation en temps réel",
     "en": "a real-time recommendation engine",
     "metriques": [("latence moyenne", "average latency", "ms", 20, 400, -1),
                   ("précision", "accuracy", "%", 70, 98, 1)]},
    {"fr": "un bras robotisé de préhension adaptative",
     "en": "a robotic arm with adaptive grasping",
     "metriques": [("taux de saisie réussie", "successful grasp rate", "%", 60, 97, 1),
                   ("temps de cycle", "cycle time", "s", 2, 15, -1)]},
    {"fr": "un matériau composite biosourcé pour l'emballage",
     "en": "a biobased composite material for packaging",
     "metriques": [("résistance à la traction", "tensile strength", "MPa", 20, 90, 1),
                   ("masse volumique", "density", "kg/m3", 900, 1600, -1)]},
    {"fr": "un onduleur solaire à haut rendement",
     "en": "a high-efficiency solar inverter",
     "metriques": [("rendement", "efficiency", "%", 90, 99, 1),
                   ("pertes thermiques", "thermal losses", "W", 10, 120, -1)]},
    {"fr": "un capteur portable de suivi de la glycémie",
     "en": "a wearable blood glucose sensor",
     "metriques": [("erreur moyenne", "mean error", "%", 3, 15, -1),
                   ("autonomie", "battery life", "h", 12, 96, 1)]},
    {"fr": "un système d'inspection visuelle par apprentissage profond",
     "en": "a deep-learning visual inspection system",
     "metriques": [("rappel", "recall", "%", 75, 99, 1),
                   ("taux de faux positifs", "false positive rate", "%", 1, 8, -1)]},
    {"fr": "un détecteur d'intrusion par apprentissage automatique",
     "en": "a machine-learning intrusion detector",
     "metriques": [("taux de détection", "detection rate", "%", 80, 99, 1),
                   ("temps de détection", "detection time", "ms", 10, 500, -1)]},
    {"fr": "un système de freinage récupératif pour véhicule léger",
     "en": "a regenerative braking system for a light vehicle",
     "metriques": [("énergie récupérée", "energy recovered", "%", 5, 30, 1),
                   ("distance de freinage", "braking distance", "m", 20, 45, -1)]},
]
NOMS_CODE = ["AURORA", "HELIOS", "ATLAS", "NOVA", "ORION", "ZEPHYR", "TITAN", "LYRA"]

# ----------------------------------------------------------------------
# Textes par langue
# ----------------------------------------------------------------------
T = {
    "fr": {
        "roles": ["Ingénieur R&D", "Chef de projet", "Responsable des essais",
                  "Directeur technique", "Doctorant", "Ingénieur qualité"],
        "lieux": ["Salle de réunion 2", "Visioconférence", "Laboratoire d'essais", "Salle Innovation"],
        "contexte": ["Le projet {code} vise à concevoir {objet}.",
                     "Cette phase du projet {code} a pour objectif de démontrer la faisabilité technique de {objet}.",
                     "Dans le cadre du projet {code}, l'équipe développe {objet}."],
        "contexte2": ["Les besoins ont été formalisés dans un cahier des charges validé avec les parties prenantes.",
                      "Le périmètre de la période couvre la conception, la réalisation d'un prototype et sa caractérisation.",
                      "L'enjeu est d'atteindre un niveau de performance supérieur à celui des solutions disponibles."],
        "verrou": ("Le principal verrou technologique est de concilier {m1} et {m2}, deux critères "
                   "qui évoluent en sens contraire dans les solutions connues."),
        "incertitude": ("À notre connaissance, aucune solution publiée ne permet d'atteindre simultanément "
                        "les objectifs visés. Cette incertitude justifie une démarche expérimentale."),
        "params": ["de la géométrie du prototype", "de la température de traitement",
                   "de l'architecture de la solution", "du protocole de calibration",
                   "de la composition du matériau", "de la fréquence d'échantillonnage"],
        "hypothese": ("Hypothèse H{n} : une modification {param} permettrait d'améliorer "
                      "l'indicateur « {nom} » d'au moins {x} %."),
        "travaux": ["Un premier prototype a été conçu et une campagne de {n} essais a été réalisée.",
                    "Trois itérations de conception ont été comparées sur un banc d'essai dédié.",
                    "Une revue de la littérature scientifique et des brevets a été menée pour identifier les approches existantes.",
                    "Les mesures ont été réalisées dans des conditions contrôlées, avec trois répétitions par configuration.",
                    "Un protocole d'essai a été rédigé puis validé par le responsable qualité.",
                    "Les données brutes ont été archivées et analysées à l'aide d'un script de traitement dédié."],
        "difficultes": ["Une dispersion importante des mesures a nécessité une recalibration du banc d'essai.",
                        "Les premiers résultats ne confirment pas l'hypothèse H1 : une nouvelle approche doit être étudiée.",
                        "Le délai de livraison des composants a retardé la deuxième campagne d'essais.",
                        "L'instabilité du prototype à forte charge reste inexpliquée à ce stade.",
                        "La reproductibilité des résultats d'une série à l'autre n'est pas encore satisfaisante."],
        "suites": ["Lancer une deuxième campagne d'essais avec la configuration retenue.",
                   "Évaluer une solution alternative pour lever le verrou identifié.",
                   "Documenter les résultats négatifs, utiles pour le dossier technique.",
                   "Présenter les résultats au comité de pilotage.",
                   "Rédiger la synthèse des travaux de la période.",
                   "Améliorer le protocole de mesure pour réduire la dispersion."],
        "decisions": ["Poursuivre avec la configuration {conf} pour la prochaine campagne.",
                      "Abandonner l'approche initiale au profit d'une solution alternative.",
                      "Valider le passage à l'étape de pré-industrialisation.",
                      "Prolonger la phase d'expérimentation de quelques semaines."],
        "titres": {"reunion": ["COMPTE-RENDU DE RÉUNION R&D", "COMPTE-RENDU DE RÉUNION DE SUIVI R&D",
                               "CR DE RÉUNION - PROJET R&D"],
                   "rapport": ["RAPPORT D'AVANCEMENT TECHNIQUE", "RAPPORT TECHNIQUE INTERMÉDIAIRE",
                               "NOTE DE SYNTHÈSE R&D"],
                   "fiche": ["FICHE D'EXPÉRIMENTATION", "COMPTE-RENDU D'ESSAIS",
                             "FICHE DE SUIVI D'ESSAIS R&D"]},
        "L": {"projet": "Projet", "date": "Date", "lieu": "Lieu", "participants": "Participants",
              "ordre": "Ordre du jour",
              "ordre_items": ["Rappel du contexte et des objectifs", "Point sur les essais réalisés",
                              "Difficultés rencontrées", "Décisions et prochaines étapes"],
              "points": "Points abordés", "decisions": "Décisions", "actions": "Actions à mener",
              "h_actions": ["Action", "Responsable", "Échéance"],
              "s1": "1. Contexte et objectifs", "s2": "2. Verrous technologiques et hypothèses",
              "s3": "3. Travaux réalisés", "s4": "4. Résultats", "s5": "5. Difficultés rencontrées",
              "s6": "6. Perspectives", "objectif": "Objectif de l'essai", "protocole": "Protocole",
              "resultats": "Résultats", "conclusion": "Conclusion",
              "h_essais": ["Configuration", "Indicateur", "Objectif", "Mesuré", "Statut"],
              "conf": "Configuration", "statuts": ("Atteint", "Partiel", "Non atteint"),
              "virgule": True},
    },
    "en": {
        "roles": ["R&D Engineer", "Project Manager", "Test Manager", "Technical Director",
                  "PhD Student", "Quality Engineer"],
        "lieux": ["Meeting room 2", "Video call", "Test laboratory", "Innovation room"],
        "contexte": ["Project {code} aims to design {objet}.",
                     "This phase of project {code} aims to demonstrate the technical feasibility of {objet}.",
                     "As part of project {code}, the team is developing {objet}."],
        "contexte2": ["Requirements were formalised in a specification validated with stakeholders.",
                      "The scope of the period covers design, prototype construction and its characterisation.",
                      "The challenge is to reach a performance level higher than that of available solutions."],
        "verrou": ("The main technological barrier is to reconcile {m1} and {m2}, two criteria "
                   "that move in opposite directions in known solutions."),
        "incertitude": ("To our knowledge, no published solution achieves the targeted objectives "
                        "simultaneously. This uncertainty justifies an experimental approach."),
        "params": ["the prototype geometry", "the processing temperature",
                   "the solution architecture", "the calibration protocol",
                   "the material composition", "the sampling frequency"],
        "hypothese": ("Hypothesis H{n}: changing {param} would improve the indicator "
                      "\"{nom}\" by at least {x}%."),
        "travaux": ["A first prototype was designed and a campaign of {n} tests was carried out.",
                    "Three design iterations were compared on a dedicated test bench.",
                    "A review of the scientific literature and patents was carried out to identify existing approaches.",
                    "Measurements were taken under controlled conditions, with three repetitions per configuration.",
                    "A test protocol was written and then validated by the quality manager.",
                    "Raw data was archived and analysed using a dedicated processing script."],
        "difficultes": ["A large dispersion of the measurements required recalibrating the test bench.",
                        "The first results do not confirm hypothesis H1: a new approach must be studied.",
                        "The delivery delay of components postponed the second test campaign.",
                        "The instability of the prototype under high load remains unexplained at this stage.",
                        "The reproducibility of results from one series to the next is not yet satisfactory."],
        "suites": ["Launch a second test campaign with the selected configuration.",
                   "Evaluate an alternative solution to remove the identified barrier.",
                   "Document negative results, useful for the technical file.",
                   "Present the results to the steering committee.",
                   "Write the summary of the work of the period.",
                   "Improve the measurement protocol to reduce dispersion."],
        "decisions": ["Continue with configuration {conf} for the next campaign.",
                      "Drop the initial approach in favour of an alternative solution.",
                      "Approve the move to the pre-industrialisation stage.",
                      "Extend the experimentation phase by a few weeks."],
        "titres": {"reunion": ["R&D MEETING MINUTES", "R&D PROGRESS MEETING MINUTES",
                               "MINUTES - R&D PROJECT MEETING"],
                   "rapport": ["TECHNICAL PROGRESS REPORT", "INTERIM TECHNICAL REPORT",
                               "R&D SUMMARY NOTE"],
                   "fiche": ["EXPERIMENT SHEET", "TEST REPORT", "R&D TEST TRACKING SHEET"]},
        "L": {"projet": "Project", "date": "Date", "lieu": "Place", "participants": "Attendees",
              "ordre": "Agenda",
              "ordre_items": ["Recap of context and objectives", "Update on the tests carried out",
                              "Difficulties encountered", "Decisions and next steps"],
              "points": "Topics discussed", "decisions": "Decisions", "actions": "Action items",
              "h_actions": ["Action", "Owner", "Due date"],
              "s1": "1. Context and objectives", "s2": "2. Technological barriers and hypotheses",
              "s3": "3. Work carried out", "s4": "4. Results", "s5": "5. Difficulties encountered",
              "s6": "6. Outlook", "objectif": "Objective of the test", "protocole": "Protocol",
              "resultats": "Results", "conclusion": "Conclusion",
              "h_essais": ["Configuration", "Indicator", "Target", "Measured", "Status"],
              "conf": "Configuration", "statuts": ("Achieved", "Partial", "Not achieved"),
              "virgule": False},
    },
}
POLICES = [("Helvetica", "Helvetica-Bold"), ("Times-Roman", "Times-Bold")]
COULEURS = ["#1F3A5F", "#6A1B9A", "#00695C", "#8B1E3F", "#333333"]


# ----------------------------------------------------------------------
# Fonctions utilitaires
# ----------------------------------------------------------------------
def propre(texte):
    """Remplace les caractères que les polices de base ne savent pas écrire."""
    return texte.encode("cp1252", errors="replace").decode("cp1252")


def nombre(x, virgule):
    """12.5 -> '12,5' (français) ou '12.5' (anglais) ; 1200.0 -> '1200'."""
    if abs(x - round(x)) < 0.05 or abs(x) >= 100:
        return str(int(round(x)))
    s = f"{x:.1f}"
    return s.replace(".", ",") if virgule else s


def tirer_valeur(mini, maxi):
    return round(random.uniform(mini, maxi), 1 if maxi < 100 else 0)


def creer_contenu():
    """Invente tout le contenu d'un document (sans le mettre en page)."""
    langue = "fr" if random.random() < PART_FRANCAIS else "en"
    tx, L, fake = T[langue], T[langue]["L"], FAKERS[langue]
    projet = random.choice(PROJETS)
    idx_nom = 0 if langue == "fr" else 1
    objet = projet[langue]
    metriques = [(m[idx_nom], m[2], m[3], m[4], m[5]) for m in projet["metriques"]]

    code = f"{random.choice(NOMS_CODE)}-{random.randint(2024, 2026)}-{random.randint(1, 99):02d}"
    date = fake.date_between(start_date="-2y", end_date="today")
    fmt_date = (lambda d: d.strftime("%d/%m/%Y")) if langue == "fr" else (lambda d: d.strftime("%Y-%m-%d"))

    cibles = {m[0]: tirer_valeur(m[2], m[3]) for m in metriques}
    configs = sorted(random.sample(["A", "B", "C", "D"], k=random.randint(2, 3)))
    atteint, partiel, non_atteint = L["statuts"]
    essais = []
    for conf in configs:
        for nom, unite, mini, maxi, sens in metriques:
            cible = cibles[nom]
            mesure = cible * random.uniform(0.8, 1.2)
            ratio = mesure / cible if sens == 1 else cible / mesure
            statut = atteint if ratio >= 0.98 else partiel if ratio >= 0.9 else non_atteint
            essais.append((f"{L['conf']} {conf}", nom,
                           f"{nombre(cible, L['virgule'])} {unite}",
                           f"{nombre(mesure, L['virgule'])} {unite}", statut))

    participants = [(propre(fake.name()), random.choice(tx["roles"]))
                    for _ in range(random.randint(3, 5))]
    suites = random.sample(tx["suites"], k=3)
    actions = [(s, random.choice(participants)[0],
                fmt_date(date + timedelta(days=random.randint(7, 60)))) for s in suites]
    hypotheses = [tx["hypothese"].format(n=n, param=random.choice(tx["params"]),
                                         nom=m[0], x=random.randint(5, 30))
                  for n, m in enumerate(metriques, start=1)]
    return {
        "langue": langue, "tx": tx, "L": L, "code": code, "date": fmt_date(date),
        "lieu": random.choice(tx["lieux"]), "participants": participants,
        "contexte": " ".join([random.choice(tx["contexte"]).format(code=code, objet=objet),
                              random.choice(tx["contexte2"])]),
        "verrou": tx["verrou"].format(m1=metriques[0][0], m2=metriques[1][0]) + " " + tx["incertitude"],
        "hypotheses": hypotheses, "travaux": random.sample(tx["travaux"], k=3),
        "n_essais": random.randint(6, 40), "essais": essais,
        "difficultes": random.sample(tx["difficultes"], k=2),
        "decisions": [random.choice(tx["decisions"]).format(conf=random.choice(configs)),
                      random.choice(tx["decisions"]).format(conf=random.choice(configs))],
        "actions": actions,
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


def titre(d, genre, S):
    return Paragraph(random.choice(d["tx"]["titres"][genre]).replace("&", "&amp;"), S["titre"])


def liste(elements, S):
    return [Paragraph("- " + escape(e), S["p"]) for e in elements]


def tableau(entetes, lignes, largeurs_cm, S):
    donnees = [[Paragraph(f"<b>{escape(e)}</b>", S["cell"]) for e in entetes]]
    donnees += [[P(str(c), S["cell"]) for c in ligne] for ligne in lignes]
    t = Table(donnees, colWidths=[w * cm for w in largeurs_cm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EAF0")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def tableau_essais(d, S):
    return tableau(d["L"]["h_essais"], d["essais"], [3.2, 4.6, 3.0, 3.0, 3.2], S)


def doc_reunion(d, S):
    L = d["L"]
    noms = ", ".join(f"{n} ({r})" for n, r in d["participants"])
    story = [titre(d, "reunion", S),
             P(f"{L['projet']} : {d['code']}", S["p"]),
             P(f"{L['date']} : {d['date']} - {L['lieu']} : {d['lieu']}", S["p"]),
             P(f"{L['participants']} : {noms}", S["p"]),
             P(L["ordre"], S["h"])]
    story += liste(L["ordre_items"], S)
    story += [P(L["points"], S["h"]), P(d["contexte"], S["p"]),
              P(d["travaux"][0].format(n=d["n_essais"]), S["p"]),
              P(d["difficultes"][0], S["p"]),
              P(L["decisions"], S["h"])] + liste(d["decisions"], S)
    story += [P(L["actions"], S["h"]),
              tableau(L["h_actions"], d["actions"], [9.0, 4.5, 3.5], S)]
    return story


def doc_rapport(d, S):
    L = d["L"]
    story = [titre(d, "rapport", S),
             P(f"{L['projet']} {d['code']} - {d['date']}", S["p"]),
             P(L["s1"], S["h"]), P(d["contexte"], S["p"]),
             P(L["s2"], S["h"]), P(d["verrou"], S["p"])]
    story += [P(h, S["p"]) for h in d["hypotheses"]]
    story += [P(L["s3"], S["h"])]
    story += [P(t.format(n=d["n_essais"]), S["p"]) for t in d["travaux"]]
    story += [P(L["s4"], S["h"]), tableau_essais(d, S), P(L["s5"], S["h"])]
    story += liste(d["difficultes"], S)
    story += [P(L["s6"], S["h"])] + liste([a[0] for a in d["actions"]], S)
    return story


def doc_fiche(d, S):
    L = d["L"]
    story = [titre(d, "fiche", S),
             P(f"{L['projet']} : {d['code']} - {L['date']} : {d['date']}", S["p"]),
             P(L["objectif"], S["h"]), P(d["hypotheses"][0], S["p"]),
             P(L["protocole"], S["h"])]
    story += liste([t.format(n=d["n_essais"]) for t in d["travaux"]], S)
    story += [P(L["resultats"], S["h"]), tableau_essais(d, S),
              P(L["conclusion"], S["h"]), P(d["decisions"][0], S["p"]),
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
        story = random.choice(FORMATS)(d, S)

        chemin = SORTIE / f"compte_rendu_rd_{i:04d}.pdf"
        doc = SimpleDocTemplate(str(chemin), pagesize=A4, invariant=1,
                                leftMargin=2 * cm, rightMargin=2 * cm,
                                topMargin=2 * cm, bottomMargin=2 * cm)
        doc.build(story)
    print(f"{NB_DOCUMENTS} comptes-rendus R&D créés dans {SORTIE}")


if __name__ == "__main__":
    main()