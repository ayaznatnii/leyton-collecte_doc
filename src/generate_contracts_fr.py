"""Génère des contrats FRANÇAIS fictifs (PDF) dans data/raw/contrat/.

Ils complètent les contrats anglais de CUAD : une même classe "contrat"
contient ainsi les deux langues, pour que le modèle n'apprenne pas
"anglais = contrat". Tout le contenu est inventé.

Sept types : prestation de services, fourniture, sous-traitance, licence de
logiciel, partenariat de recherche, accord de confidentialité, contrat de travail.

Lancer depuis n'importe quel dossier :
    python src/generate_contracts_fr.py
"""
import random
from pathlib import Path
from xml.sax.saxutils import escape

from faker import Faker
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

# ----------------------------------------------------------------------
# Réglages
# ----------------------------------------------------------------------
SEED = 46
NB_CONTRATS = 75       # la moitié de la classe "contrat" (l'autre moitié vient de CUAD)

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "data" / "raw" / "contrat"

random.seed(SEED)
Faker.seed(SEED)
fake = Faker("fr_FR")

PAYS = {
    "français": {"villes": ["Paris", "Lyon", "Marseille", "Lille", "Bordeaux"], "monnaie": "EUR"},
    "marocain": {"villes": ["Casablanca", "Rabat", "Fès", "Tanger", "Marrakech"], "monnaie": "MAD"},
}
QUALITES = ["gérant", "directeur général", "président", "directeur"]

# ----------------------------------------------------------------------
# Clauses communes. Placeholders : {r1}/{r2} (rôles, ex. "le Client"),
# {R1}/{R2} (même chose avec majuscule), {objet}, {montant}, {monnaie},
# {n_mois}, {preavis}, {jours}, {droit}, {ville}, {date}
# ----------------------------------------------------------------------
COMMUNES = {
    "duree": ("Durée", [
        "Le présent contrat prend effet à la date de sa signature pour une durée de {n_mois} mois. "
        "Il est renouvelable par tacite reconduction pour des périodes identiques, sauf dénonciation "
        "par lettre recommandée avec un préavis de {preavis} jours avant l'échéance.",
        "Le contrat est conclu pour une durée de {n_mois} mois à compter du {date}. "
        "À son terme, il pourra être prolongé par avenant écrit signé des deux parties.",
    ]),
    "confidentialite": ("Confidentialité", [
        "Chacune des parties s'engage à garder strictement confidentielles les informations "
        "techniques, commerciales et financières communiquées par l'autre partie dans le cadre du "
        "contrat, et à ne pas les divulguer à des tiers sans accord écrit préalable.",
        "Les parties s'interdisent de divulguer les informations confidentielles échangées pendant "
        "l'exécution du contrat et pendant les trois années qui suivent son terme, sauf obligation "
        "légale ou décision d'une autorité compétente.",
    ]),
    "propriete": ("Propriété intellectuelle", [
        "Chaque partie conserve la propriété des droits de propriété intellectuelle qu'elle détenait "
        "avant la signature du contrat. Aucune cession de droits n'est consentie, sauf stipulation "
        "expresse contraire.",
        "Les créations réalisées spécifiquement dans le cadre du contrat font l'objet d'une cession "
        "des droits d'exploitation, dans les conditions définies par les parties et dans la limite "
        "de ce qui est nécessaire à leur usage.",
    ]),
    "resiliation": ("Résiliation", [
        "En cas de manquement grave de l'une des parties à ses obligations, non réparé dans un délai "
        "de {preavis} jours après mise en demeure par lettre recommandée, l'autre partie pourra "
        "résilier le contrat de plein droit, sans préjudice de tous dommages et intérêts.",
        "Chaque partie peut mettre fin au contrat de manière anticipée en cas d'inexécution par "
        "l'autre partie de l'une de ses obligations essentielles, après un préavis écrit de "
        "{preavis} jours resté sans effet.",
    ]),
    "loi": ("Droit applicable et litiges", [
        "Le présent contrat est soumis au droit {droit}. En cas de difficulté d'interprétation ou "
        "d'exécution, les parties s'efforceront de trouver une solution amiable. À défaut, le litige "
        "sera porté devant le tribunal compétent de {ville}.",
        "Le contrat est régi par le droit {droit}. Tout litige qui n'aurait pu être réglé à l'amiable "
        "relèvera de la compétence exclusive des juridictions de {ville}.",
    ]),
}

# ----------------------------------------------------------------------
# Les 7 types : titre, rôles (minuscule, majuscule), objets, articles propres
# ----------------------------------------------------------------------
TYPES = {
    "prestation": {
        "titres": ["CONTRAT DE PRESTATION DE SERVICES", "CONVENTION DE PRESTATION DE SERVICES"],
        "roles": (("le Prestataire", "Le Prestataire"), ("le Client", "Le Client")),
        "objets": ["le développement d'une application web", "la maintenance du parc informatique",
                   "des prestations de conseil en organisation", "la réalisation d'une étude de marché",
                   "la formation du personnel aux outils numériques", "l'audit des systèmes d'information"],
        "articles": [
            ("Objet", [
                "{R1} s'engage à réaliser, pour le compte de {r2}, la mission suivante : {objet}. "
                "Les prestations sont détaillées dans le cahier des charges annexé au présent contrat.",
                "Le présent contrat définit les conditions dans lesquelles {r1} réalise pour {r2} "
                "la prestation suivante : {objet}.",
            ]),
            ("Exécution de la mission", [
                "{R1} exécute la mission avec diligence, conformément aux règles de l'art, et rend "
                "compte de l'avancement des travaux lors de points réguliers. Il est tenu d'une "
                "obligation de moyens.",
                "{R1} affecte à la mission des collaborateurs qualifiés et respecte les délais "
                "convenus. Tout retard prévisible doit être signalé sans délai et par écrit.",
            ]),
            ("Collaboration entre les parties", [
                "{R2} met à disposition les informations, accès et documents nécessaires à "
                "l'exécution de la mission, dans des délais raisonnables.",
                "{R2} désigne un interlocuteur unique chargé de valider les livrables et de répondre "
                "aux demandes de {r1} dans un délai de cinq jours ouvrés.",
            ]),
            ("Prix et paiement", [
                "En contrepartie de la mission, {r2} verse un prix forfaitaire de {montant} {monnaie} "
                "hors taxes, payable dans un délai de {jours} jours à compter de la réception de la facture.",
                "Le prix de la mission est fixé à {montant} {monnaie} hors taxes. Les factures sont "
                "payables à {jours} jours ; tout retard donne lieu à des pénalités au taux de 10 % par an.",
            ]),
        ],
        "communes": ["duree", "propriete", "confidentialite", "resiliation", "loi"],
    },
    "fourniture": {
        "titres": ["CONTRAT DE FOURNITURE", "CONTRAT DE VENTE ET DE LIVRAISON"],
        "roles": (("le Fournisseur", "Le Fournisseur"), ("l'Acheteur", "L'Acheteur")),
        "objets": ["des composants électroniques", "du matériel de bureau", "des matières premières",
                   "des équipements de laboratoire", "des pièces détachées industrielles"],
        "articles": [
            ("Objet", [
                "Le présent contrat définit les conditions dans lesquelles {r1} vend et livre les "
                "produits suivants : {objet}, selon les quantités fixées dans les bons de commande émis par {r2}.",
                "{R1} s'engage à fournir de manière régulière {objet}, conformément aux spécifications "
                "techniques annexées au contrat.",
            ]),
            ("Commandes et livraison", [
                "La livraison est effectuée dans un délai de {jours} jours ouvrés suivant la réception "
                "de chaque commande. Les risques sont transférés à la livraison.",
                "{R1} livre les produits à l'adresse indiquée sur le bon de commande. {R2} vérifie la "
                "conformité des produits à la réception et formule toute réserve dans un délai de huit jours.",
            ]),
            ("Prix et paiement", [
                "Les produits sont facturés aux tarifs de la grille annexée, pour un montant estimé de "
                "{montant} {monnaie} hors taxes. Le paiement intervient à {jours} jours à compter de la date de facture.",
                "Le prix des produits est fixé par commande. Le montant annuel prévisionnel est de "
                "{montant} {monnaie} hors taxes, payable à {jours} jours fin de mois.",
            ]),
            ("Garantie", [
                "Les produits sont garantis contre tout vice de fabrication pendant une durée de "
                "{n_mois} mois à compter de la livraison. La garantie couvre le remplacement ou la "
                "réparation des produits défectueux.",
                "{R1} garantit la conformité des produits livrés. Les produits non conformes sont "
                "repris et remplacés sans frais dans un délai de {jours} jours.",
            ]),
        ],
        "communes": ["duree", "confidentialite", "resiliation", "loi"],
    },
    "sous-traitance": {
        "titres": ["CONTRAT DE SOUS-TRAITANCE", "CONVENTION DE SOUS-TRAITANCE INDUSTRIELLE"],
        "roles": (("le Donneur d'ordre", "Le Donneur d'ordre"), ("le Sous-traitant", "Le Sous-traitant")),
        "objets": ["l'usinage de pièces mécaniques", "l'assemblage de cartes électroniques",
                   "le conditionnement de produits cosmétiques", "la découpe de tôles métalliques"],
        "articles": [
            ("Objet", [
                "{R1} confie à {r2} la réalisation de l'opération suivante : {objet}, selon les plans "
                "et spécifications qu'il lui remet.",
                "Le présent contrat a pour objet la sous-traitance de {objet} par {r1} auprès de {r2}.",
            ]),
            ("Qualité et contrôle", [
                "{R2} s'engage à respecter les normes de qualité définies dans le cahier des charges. "
                "{R1} peut procéder à des audits sur site après un préavis raisonnable.",
                "Chaque lot fait l'objet d'un contrôle de conformité. Les pièces non conformes sont "
                "refaites aux frais de {r2} dans un délai de {jours} jours.",
            ]),
            ("Prix et paiement", [
                "Les prestations sont rémunérées sur la base du tarif unitaire annexé, pour un montant "
                "annuel estimé à {montant} {monnaie} hors taxes. Les factures sont payables à {jours} jours.",
                "Le prix global de l'opération est de {montant} {monnaie} hors taxes, payable à {jours} jours.",
            ]),
            ("Responsabilité et assurance", [
                "{R2} est seul responsable des dommages causés dans l'exécution des travaux et "
                "justifie d'une assurance de responsabilité civile professionnelle en cours de validité.",
                "{R2} répond de la bonne exécution des opérations sous-traitées et ne peut les confier "
                "à un tiers sans l'accord écrit de {r1}.",
            ]),
        ],
        "communes": ["duree", "propriete", "confidentialite", "resiliation", "loi"],
    },
    "licence": {
        "titres": ["CONTRAT DE LICENCE D'UTILISATION DE LOGICIEL", "CONTRAT DE LICENCE LOGICIEL"],
        "roles": (("le Concédant", "Le Concédant"), ("le Licencié", "Le Licencié")),
        "objets": ["GestDoc", "DataVision", "AutoPlan", "SecuCloud", "FactoPro"],
        "articles": [
            ("Objet", [
                "{R1} concède à {r2} une licence non exclusive et non transférable d'utilisation du "
                "logiciel {objet}, ainsi que de sa documentation.",
                "Le présent contrat définit les conditions dans lesquelles {r2} peut utiliser le "
                "logiciel {objet} édité par {r1}.",
            ]),
            ("Étendue de la licence", [
                "La licence est accordée pour une utilisation sur {jours} postes de travail, pour les "
                "besoins internes de {r2}. Toute sous-licence, copie ou ingénierie inverse est interdite.",
                "{R2} peut installer le logiciel sur ses propres serveurs. Il s'interdit de le "
                "modifier, de le décompiler ou de le mettre à disposition de tiers.",
            ]),
            ("Redevances", [
                "En contrepartie de la licence, {r2} verse une redevance annuelle de {montant} {monnaie} "
                "hors taxes, payable à {jours} jours à compter de la facture.",
                "La redevance de licence s'élève à {montant} {monnaie} hors taxes par an, révisable "
                "chaque année selon l'indice des prix.",
            ]),
            ("Maintenance et support", [
                "{R1} assure la maintenance corrective du logiciel et fournit les mises à jour "
                "pendant la durée du contrat. Le support est joignable les jours ouvrés.",
                "Le support technique est inclus dans la redevance. Les anomalies bloquantes sont "
                "prises en charge dans un délai de quatre heures ouvrées.",
            ]),
        ],
        "communes": ["duree", "propriete", "confidentialite", "resiliation", "loi"],
    },
    "partenariat": {
        "titres": ["CONTRAT DE PARTENARIAT DE RECHERCHE", "ACCORD DE COLLABORATION R&D"],
        "roles": (("la Partie A", "La Partie A"), ("la Partie B", "La Partie B")),
        "objets": ["un système de gestion thermique pour batterie", "un procédé de séchage basse température",
                   "un algorithme d'inspection visuelle par apprentissage profond",
                   "un matériau composite biosourcé", "un capteur portable de suivi médical"],
        "articles": [
            ("Objet", [
                "Les parties s'engagent à collaborer à un programme de recherche et développement "
                "portant sur : {objet}. Le programme de travail est décrit en annexe.",
                "Le présent accord a pour objet de définir les conditions de la collaboration entre "
                "les parties pour la conception et l'évaluation de {objet}.",
            ]),
            ("Contributions des parties", [
                "{R1} met à disposition son équipe de recherche et son laboratoire. {R2} apporte son "
                "expertise industrielle, ses données et un financement de {montant} {monnaie}.",
                "Chaque partie affecte au programme les moyens humains et matériels nécessaires. Un "
                "comité de pilotage se réunit tous les trois mois pour suivre l'avancement.",
            ]),
            ("Résultats et publications", [
                "Les résultats obtenus conjointement sont la propriété commune des parties. Toute "
                "publication scientifique est soumise à l'accord préalable des deux parties, qui "
                "disposent d'un délai de {jours} jours pour s'y opposer.",
                "Chaque partie reste propriétaire des résultats qu'elle obtient seule. Les résultats "
                "communs peuvent être exploités par chacune selon des modalités définies par avenant.",
            ]),
        ],
        "communes": ["duree", "propriete", "confidentialite", "resiliation", "loi"],
    },
    "confidentialite": {
        "titres": ["ACCORD DE CONFIDENTIALITÉ", "CONTRAT DE NON-DIVULGATION"],
        "roles": (("la Partie Divulgatrice", "La Partie Divulgatrice"),
                  ("la Partie Réceptrice", "La Partie Réceptrice")),
        "objets": ["un projet de développement logiciel", "des négociations commerciales",
                   "une étude de faisabilité technique", "un projet d'acquisition d'entreprise"],
        "articles": [
            ("Objet", [
                "Dans le cadre de discussions relatives à {objet}, {r1} est amenée à communiquer à "
                "{r2} des informations confidentielles. Le présent accord fixe les règles de protection de ces informations.",
                "Les parties souhaitent échanger des informations sensibles à propos de {objet} et "
                "conviennent des conditions de leur protection.",
            ]),
            ("Informations confidentielles", [
                "Sont confidentielles toutes les informations, sous quelque forme que ce soit, "
                "communiquées par {r1}, notamment les données techniques, financières, commerciales, "
                "les plans, le savoir-faire et les listes de clients.",
                "Constitue une information confidentielle toute information non publique transmise "
                "oralement, par écrit ou sous forme électronique, et identifiée comme telle ou dont "
                "le caractère confidentiel est raisonnablement évident.",
            ]),
            ("Obligations de confidentialité", [
                "{R2} s'engage à n'utiliser les informations que pour l'objet défini, à ne pas les "
                "divulguer à des tiers, et à limiter leur accès aux seuls collaborateurs qui ont besoin d'en connaître.",
                "{R2} protège les informations avec le même soin que ses propres informations "
                "confidentielles, et au minimum avec un soin raisonnable. Toute fuite doit être signalée sans délai.",
            ]),
            ("Restitution", [
                "À la demande écrite de {r1}, ou à l'issue des discussions, {r2} restitue ou détruit "
                "l'ensemble des documents et copies contenant des informations confidentielles, dans un délai de {jours} jours.",
                "Dans un délai de {jours} jours après la fin des échanges, toutes les informations "
                "confidentielles et leurs copies sont restituées ou détruites, et la destruction est attestée par écrit.",
            ]),
        ],
        "communes": ["duree", "resiliation", "loi"],
    },
    "travail": {
        "titres": ["CONTRAT DE TRAVAIL À DURÉE INDÉTERMINÉE", "CONTRAT DE TRAVAIL À DURÉE DÉTERMINÉE"],
        "roles": (("la Société", "La Société"), ("le Salarié", "Le Salarié")),
        "objets": [""],
        "articles": [
            ("Engagement et fonctions", [
                "{R2} est engagé en qualité de {poste}. Il exerce ses fonctions sous l'autorité de la "
                "direction et s'engage à respecter le règlement intérieur de {r1}.",
                "{R1} engage {r2} en qualité de {poste}. Les fonctions pourront évoluer en fonction "
                "des besoins de l'organisation, dans le respect de sa qualification.",
            ]),
            ("Durée du travail", [
                "La durée hebdomadaire de travail est fixée à 35 heures, réparties du lundi au vendredi. "
                "Des heures supplémentaires peuvent être demandées dans le respect de la réglementation.",
                "{R2} travaille à temps plein, selon un horaire collectif de 35 heures par semaine. "
                "Un repos hebdomadaire d'au moins vingt-quatre heures consécutives est garanti.",
            ]),
            ("Rémunération", [
                "En contrepartie de son travail, {r2} perçoit une rémunération mensuelle brute de "
                "{montant} {monnaie}, versée en douze mensualités à la fin de chaque mois.",
                "Le salaire mensuel brut est fixé à {montant} {monnaie}. Il est révisé chaque année "
                "dans le cadre des négociations salariales.",
            ]),
            ("Période d'essai", [
                "Le contrat est conclu avec une période d'essai de {n_mois} mois, pendant laquelle "
                "chacune des parties peut y mettre fin sans indemnité, sous réserve du respect du préavis légal.",
                "Les {n_mois} premiers mois constituent une période d'essai, renouvelable une fois "
                "par accord écrit des parties.",
            ]),
            ("Congés payés", [
                "{R2} bénéficie de congés payés dans les conditions prévues par la loi, soit "
                "deux jours et demi ouvrables par mois de travail effectif.",
                "Les congés payés sont acquis et pris conformément à la législation en vigueur ; "
                "les dates sont fixées d'un commun accord avec la direction.",
            ]),
        ],
        "communes": ["confidentialite", "resiliation", "loi"],
    },
}

POLICES = [("Times-Roman", "Times-Bold"), ("Helvetica", "Helvetica-Bold")]


# ----------------------------------------------------------------------
# Fonctions utilitaires
# ----------------------------------------------------------------------
def propre(texte):
    """Remplace les caractères que les polices de base ne savent pas écrire."""
    return texte.encode("cp1252", errors="replace").decode("cp1252")


def creer_valeurs(type_contrat):
    pays = random.choice(list(PAYS))
    ville = random.choice(PAYS[pays]["villes"])
    modele = TYPES[type_contrat]
    (r1_min, r1_maj), (r2_min, r2_maj) = modele["roles"]
    date = fake.date_between(start_date="-2y", end_date="today")
    return {
        "r1": r1_min, "R1": r1_maj, "r2": r2_min, "R2": r2_maj,
        "objet": random.choice(modele["objets"]),
        "montant": f"{random.randrange(2000, 90000, 500):,}".replace(",", " "),
        "monnaie": PAYS[pays]["monnaie"],
        "n_mois": random.choice([3, 6, 12, 24, 36]),
        "preavis": random.choice([15, 30, 60, 90]),
        "jours": random.choice([10, 15, 30, 45, 60]),
        "droit": pays, "ville": ville,
        "date": date.strftime("%d/%m/%Y"),
        "poste": propre(fake.job()).lower(),
    }


def construire(type_contrat, S):
    modele = TYPES[type_contrat]
    v = creer_valeurs(type_contrat)
    (r1_min, _), (r2_min, _) = modele["roles"]
    nom1 = propre(fake.company())
    nom2 = propre(fake.company())

    # Présentation des parties
    adresse1 = propre(fake.address().replace("\n", ", "))
    adresse2 = propre(fake.address().replace("\n", ", "))
    rcs1, rcs2 = random.randint(300_000_000, 999_999_999), random.randint(300_000_000, 999_999_999)
    if type_contrat == "travail":
        civilite = random.choice(["Monsieur", "Madame"])
        part2 = (f"{civilite} {propre(fake.name())}, né(e) le {fake.date_of_birth(minimum_age=22, maximum_age=55).strftime('%d/%m/%Y')} "
                 f"à {random.choice(PAYS['français']['villes'])}, demeurant {adresse2}, ci-après dénommé(e) « le Salarié ».")
        part1 = (f"La société {nom1}, dont le siège social est situé {adresse1}, immatriculée au registre du "
                 f"commerce et des sociétés de {v['ville']} sous le numéro {rcs1}, représentée par "
                 f"{propre(fake.name())}, en qualité de {random.choice(QUALITES)}, ci-après dénommée « la Société »,")
    else:
        part1 = (f"La société {nom1}, dont le siège social est situé {adresse1}, immatriculée au registre du "
                 f"commerce et des sociétés de {v['ville']} sous le numéro {rcs1}, représentée par "
                 f"{propre(fake.name())}, en qualité de {random.choice(QUALITES)}, ci-après dénommée « {r1_min} »,")
        part2 = (f"La société {nom2}, dont le siège social est situé {adresse2}, immatriculée au registre du "
                 f"commerce et des sociétés de {v['ville']} sous le numéro {rcs2}, représentée par "
                 f"{propre(fake.name())}, en qualité de {random.choice(QUALITES)}, ci-après dénommée « {r2_min} ».")

    histoire = [
        Paragraph(random.choice(modele["titres"]), S["titre"]),
        Paragraph("ENTRE LES SOUSSIGNÉS :", S["h"]),
        Paragraph(escape(part1), S["p"]),
        Paragraph("ET", S["centre"]),
        Paragraph(escape(part2), S["p"]),
        Paragraph("Ci-après dénommées ensemble « les Parties ».", S["p"]),
        Paragraph("IL A ÉTÉ CONVENU CE QUI SUIT :", S["h"]),
    ]

    # Articles propres au type puis clauses communes
    articles = [(titre, random.choice(variantes)) for titre, variantes in modele["articles"]]
    for cle in modele["communes"]:
        titre, variantes = COMMUNES[cle]
        articles.append((titre, random.choice(variantes)))

    style_numero = random.choice(["Article {n} - {t}", "ARTICLE {n} : {t}", "Article {n}. {t}"])
    for n, (titre, texte) in enumerate(articles, start=1):
        histoire.append(Paragraph(escape(style_numero.format(n=n, t=titre)), S["art"]))
        histoire.append(Paragraph(escape(texte.format(**v)), S["p"]))

    # Signatures
    gauche = f"Pour {nom1}<br/>Lu et approuvé"
    droite = "Le Salarié<br/>Lu et approuvé" if type_contrat == "travail" else f"Pour {nom2}<br/>Lu et approuvé"
    signatures = Table([[Paragraph(escape(gauche).replace("&lt;br/&gt;", "<br/>"), S["p"]),
                         Paragraph(escape(droite).replace("&lt;br/&gt;", "<br/>"), S["p"])]],
                       colWidths=[8.5 * cm, 8.5 * cm], rowHeights=[2.2 * cm])
    signatures.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    histoire.append(KeepTogether([
        Spacer(1, 10),
        Paragraph(escape(f"Fait à {v['ville']}, le {v['date']}, en deux exemplaires originaux."), S["p"]),
        signatures]))
    return histoire


def creer_styles(police, gras):
    couleur = colors.HexColor(random.choice(["#000000", "#1F3A5F", "#333333"]))
    return {
        "titre": ParagraphStyle("titre", fontName=gras, fontSize=14, leading=18, alignment=TA_CENTER,
                                textColor=couleur, spaceAfter=14),
        "h": ParagraphStyle("h", fontName=gras, fontSize=10.5, leading=14, spaceBefore=6, spaceAfter=4),
        "centre": ParagraphStyle("centre", fontName=gras, fontSize=10, leading=13, alignment=TA_CENTER),
        "art": ParagraphStyle("art", fontName=gras, fontSize=10.5, leading=14, spaceBefore=8, spaceAfter=2),
        "p": ParagraphStyle("p", fontName=police, fontSize=10, leading=13.5, alignment=TA_JUSTIFY,
                            spaceAfter=4),
    }


# ----------------------------------------------------------------------
# Programme principal
# ----------------------------------------------------------------------
def main():
    SORTIE.mkdir(parents=True, exist_ok=True)
    types = list(TYPES)
    for i in range(1, NB_CONTRATS + 1):
        type_contrat = types[(i - 1) % len(types)]   # on alterne les 7 types
        police, gras = random.choice(POLICES)
        S = creer_styles(police, gras)
        histoire = construire(type_contrat, S)

        chemin = SORTIE / f"contrat_fr_{i:04d}.pdf"
        doc = SimpleDocTemplate(str(chemin), pagesize=A4, invariant=1,
                                leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                                topMargin=2 * cm, bottomMargin=2 * cm)
        doc.build(histoire)
    print(f"{NB_CONTRATS} contrats français créés dans {SORTIE}")


if __name__ == "__main__":
    main()