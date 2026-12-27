"""Pipeline de traitement d'un document, orchestré avec LangGraph.

Le pipeline est un GRAPHE dont chaque noeud est une étape :

    lire -> classer -> extraire -> valider --+-- confiance haute, aucune anomalie --> finaliser
                                             |
                                             +-- confiance basse ou anomalie ------> revue_humaine -> finaliser
                                                  (le graphe se met en PAUSE
                                                   et attend la décision d'un consultant)

La brique de machine learning est le noeud "classer" (TF-IDF + régression
logistique, entraîné par train_baseline.py). LangGraph ne fait que relier
les étapes, gérer la branche conditionnelle et la pause "humain dans la boucle".

Utilisation :
    python src/pipeline_graph.py data/raw/facture/facture_0001.pdf
    python src/pipeline_graph.py fichier1.pdf fichier2.pdf --seuil 0.8
    python src/pipeline_graph.py document.pdf --decision accepter   # sans question
    python src/pipeline_graph.py --schema                           # écrit docs/pipeline_graph.mmd

Prérequis : pip install langgraph  (et avoir lancé train_baseline.py)
"""
import argparse
import json
import logging
import operator
import os
import re
import shutil
import sys
import uuid
from pathlib import Path
from typing import Annotated, Callable, Optional, TypedDict

import joblib
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from extraction_externe import chercher_date, chercher_total
from read_documents import CLASSES, MAX_CARACTERES, RACINE, lire_pdf

logging.getLogger("pypdf").setLevel(logging.ERROR)  # coupe les avertissements sur les vieux PDF

CHEMIN_MODELE = RACINE / "models" / "baseline_tfidf_logreg.joblib"
SEUIL_CONFIANCE = 0.70      # en dessous : revue humaine
COTE_MIN_OCR = 1600         # image plus petite (en pixels) : agrandie 2 fois avant l'OCR
MIN_CARACTERES = 30         # en dessous : document considéré comme vide ou illisible
TOLERANCE_MONTANT = 0.02    # écart accepté dans les contrôles de totaux (arrondis)
TESSERACT_WINDOWS = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")   # emplacement habituel
EXTENSIONS_IMAGE = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}


# ----------------------------------------------------------------------
# L'ÉTAT : le "dossier" qui circule de noeud en noeud
# ----------------------------------------------------------------------
class Etat(TypedDict, total=False):
    chemin: str                                  # fichier à traiter
    seuil: float                                 # seuil de confiance utilisé
    texte: str                                   # texte lu dans le document
    methode_lecture: str                         # texte_natif, ocr, aucune
    type_predit: str                             # facture, contrat...
    confiance: float                             # probabilité du type prédit
    probabilites: dict                           # probabilité de chaque type
    mots_cles: list                              # mots qui ont pesé dans la décision
    champs: dict                                 # montant, date, numéro...
    anomalies: Annotated[list, operator.add]     # problèmes détectés (la liste s'allonge)
    type_final: str                              # type retenu (prédit ou corrigé)
    decision_humaine: dict                       # réponse du consultant, s'il y en a eu une
    statut: str                                  # résultat final
    journal: Annotated[list, operator.add]       # trace de ce qui s'est passé


# ----------------------------------------------------------------------
# Outils : lecture, nombres, extraction
# ----------------------------------------------------------------------
def lire_image(chemin):
    """OCR d'une image avec Tesseract (doit être installé sur la machine)."""
    import pytesseract
    from PIL import Image

    if os.environ.get("TESSERACT_CMD"):
        pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]
    elif not shutil.which("tesseract") and TESSERACT_WINDOWS.exists():
        pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_WINDOWS)
    disponibles = set(pytesseract.get_languages(config=""))
    langues = "+".join(l for l in ("fra", "eng") if l in disponibles) or "eng"
    with Image.open(chemin) as fichier:
        image = fichier.convert("L")                # niveaux de gris
    if max(image.size) < COTE_MIN_OCR:              # petits caractères : Tesseract lit mieux en grand
        image = image.resize((image.width * 2, image.height * 2), Image.LANCZOS)
    texte = pytesseract.image_to_string(image, lang=langues)
    return " ".join(texte.split())[:MAX_CARACTERES]


def parse_montant(brut):
    """'1 234,56' ou '1,234.56' -> 1234.56 ; renvoie None si illisible."""
    s = brut.replace("\u202f", "").replace("\xa0", "").replace(" ", "").strip()
    if "," in s and "." in s:                       # le dernier séparateur est la décimale
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


NOMBRE = r"(-?\s?\d[\d \u202f\xa0.,]*\d)"          # un montant, avec séparateurs
DEVISE = r"\s*(EUR|MAD)"


def _montant(texte, libelles):
    """Cherche 'libellé  1 234,56 EUR' et renvoie (montant, devise)."""
    m = re.search(rf"(?:{libelles})\s*:?\s*{NOMBRE}{DEVISE}", texte, flags=re.IGNORECASE)
    return (parse_montant(m.group(1)), m.group(2).upper()) if m else (None, None)


def _date(texte):
    m = re.search(r"\b(\d{2}/\d{2}/\d{4})\b", texte) or re.search(r"\b(\d{4}-\d{2}-\d{2})\b", texte)
    return m.group(1) if m else None


def extraire_facture(texte):
    champs = {}
    m = re.search(r"(?:Facture n°|Invoice no\.)\s*([A-Z0-9/\-]+)", texte)
    champs["numero"] = m.group(1) if m else None
    champs["date"] = _date(texte)
    champs["total_ht"], devise = _montant(texte, "Total HT|Subtotal")
    champs["total_ttc"], devise2 = _montant(texte, "Total TTC|Total due")
    m = re.search(rf"(?:TVA|VAT)\s*([\d.,]+)\s*%\s*{NOMBRE}{DEVISE}", texte)
    champs["tva"] = parse_montant(m.group(2)) if m else None
    champs["devise"] = devise2 or devise
    if champs["total_ttc"] is None:                 # pas une de nos factures générées
        champs["date"], date_sure = chercher_date(texte)
        champs["total_ttc"], devise3, total_sur = chercher_total(texte)
        champs["devise"] = champs["devise"] or devise3
        champs["a_verifier"] = [nom for nom, sur in (("date", date_sure), ("total_ttc", total_sur))
                                if champs[nom] is not None and not sur]
    return champs


def extraire_fiche_paie(texte):
    champs = {}
    m = re.search(r"(?:Période|Period)\s*:\s*([A-Za-zÀ-ÿ]+ \d{4})", texte)
    champs["periode"] = m.group(1) if m else None
    champs["brut"], devise = _montant(texte, "SALAIRE BRUT|GROSS PAY")
    champs["cotisations"], _ = _montant(texte, r"Total des cotisations\s*-|Total deductions\s*-")
    champs["net"], devise2 = _montant(texte, "NET À PAYER|NET PAY")
    champs["devise"] = devise2 or devise
    return champs


def extraire_compte_rendu(texte):
    m = re.search(r"\b([A-Z]{3,}-\d{4}-\d{1,2})\b", texte)
    return {"projet": m.group(1) if m else None, "date": _date(texte)}


def extraire_contrat(texte):
    return {"date": _date(texte)}


EXTRACTEURS = {"facture": extraire_facture, "fiche_de_paie": extraire_fiche_paie,
               "compte_rendu_rd": extraire_compte_rendu, "contrat": extraire_contrat}


def extraire_champs(type_, texte):
    """Renvoie (champs du type demandé, noms des champs seulement devinés)."""
    extracteur = EXTRACTEURS.get(type_)
    champs = extracteur(texte) if extracteur else {}
    a_verifier = champs.pop("a_verifier", [])       # valeurs devinées : un humain doit les confirmer
    return champs, a_verifier


# Champs obligatoires par type : s'il en manque un, le document part en revue humaine
OBLIGATOIRES = {"facture": ["date", "total_ttc"], "fiche_de_paie": ["periode", "net"],
                "compte_rendu_rd": ["projet"], "contrat": []}


# ----------------------------------------------------------------------
# Le modèle (chargé une seule fois)
# ----------------------------------------------------------------------
_MODELE = None


def charger_modele():
    global _MODELE
    if _MODELE is None:
        if not CHEMIN_MODELE.exists():
            raise SystemExit(f"Modèle introuvable : {CHEMIN_MODELE}\n"
                             "Lance d'abord : python src/train_baseline.py")
        _MODELE = joblib.load(CHEMIN_MODELE)
    return _MODELE


def mots_decisifs(modele, texte, classe, n=5):
    """Les mots du document qui ont le plus poussé vers la classe prédite."""
    tfidf, clf = modele.named_steps["tfidf"], modele.named_steps["clf"]
    ligne = tfidf.transform([texte])
    poids = ligne.multiply(clf.coef_[list(clf.classes_).index(classe)]).tocoo()
    mots = tfidf.get_feature_names_out()
    meilleurs = sorted(zip(poids.data, poids.col), reverse=True)[:n]
    return [mots[c] for v, c in meilleurs if v > 0]


# ----------------------------------------------------------------------
# LES NOEUDS DU GRAPHE (chacun reçoit l'état et renvoie ce qu'il modifie)
# ----------------------------------------------------------------------
def noeud_lire(etat: Etat):
    chemin = Path(etat["chemin"])
    if not chemin.exists():
        return {"texte": "", "methode_lecture": "aucune", "anomalies": ["fichier_introuvable"],
                "journal": [f"lire : fichier introuvable ({chemin.name})"]}
    suffixe = chemin.suffix.lower()
    try:
        if suffixe == ".pdf":
            texte, methode = lire_pdf(chemin), "texte_natif"
        elif suffixe in EXTENSIONS_IMAGE:
            texte, methode = lire_image(chemin), "ocr"
        else:
            return {"texte": "", "methode_lecture": "aucune", "anomalies": ["format_non_supporte"],
                    "journal": [f"lire : format {suffixe} non supporté"]}
    except Exception as erreur:   # OCR absent, PDF corrompu...
        return {"texte": "", "methode_lecture": "aucune",
                "anomalies": [f"lecture_impossible ({type(erreur).__name__})"],
                "journal": [f"lire : échec ({erreur})"]}

    anomalies = [] if len(texte) >= MIN_CARACTERES else ["document_vide_ou_illisible"]
    return {"texte": texte, "methode_lecture": methode, "anomalies": anomalies,
            "journal": [f"lire : {len(texte)} caractères ({methode})"]}


def noeud_classer(etat: Etat):
    texte = etat.get("texte", "")
    if len(texte) < MIN_CARACTERES:
        return {"type_predit": "inconnu", "confiance": 0.0, "probabilites": {}, "mots_cles": [],
                "journal": ["classer : rien à classer, confiance 0"]}
    modele = charger_modele()
    probas = modele.predict_proba([texte])[0]
    classes = list(modele.named_steps["clf"].classes_)
    i = int(probas.argmax())
    return {"type_predit": classes[i], "confiance": round(float(probas[i]), 3),
            "probabilites": {c: round(float(p), 3) for c, p in zip(classes, probas)},
            "mots_cles": mots_decisifs(modele, texte, classes[i]),
            "journal": [f"classer : {classes[i]} ({probas[i]:.0%})"]}


def noeud_extraire(etat: Etat):
    champs, a_verifier = extraire_champs(etat["type_predit"], etat["texte"])
    trouves = sum(v is not None for v in champs.values())
    anomalies = ["champs_a_verifier : " + ", ".join(a_verifier)] if a_verifier else []
    return {"champs": champs, "anomalies": anomalies, "journal": [f"extraire : {trouves}/{len(champs)} champs trouvés"]}


def noeud_valider(etat: Etat):
    """Contrôles métier. Ce noeud AJOUTE des anomalies ; il ne décide pas du chemin."""
    type_, champs, nouvelles = etat["type_predit"], etat.get("champs", {}), []

    manquants = [c for c in OBLIGATOIRES.get(type_, []) if champs.get(c) is None]
    if manquants:
        nouvelles.append("champs_manquants : " + ", ".join(manquants))

    if type_ == "facture" and None not in (champs.get("total_ht"), champs.get("tva"), champs.get("total_ttc")):
        if abs(champs["total_ht"] + champs["tva"] - champs["total_ttc"]) > TOLERANCE_MONTANT:
            nouvelles.append("incoherence_totaux : HT + TVA different de TTC")
    if type_ == "fiche_de_paie" and None not in (champs.get("brut"), champs.get("cotisations"), champs.get("net")):
        if abs(champs["brut"] - champs["cotisations"] - champs["net"]) > TOLERANCE_MONTANT:
            nouvelles.append("incoherence_totaux : brut - cotisations different du net")

    return {"anomalies": nouvelles,
            "journal": [f"valider : {len(nouvelles)} nouvelle(s) anomalie(s)"]}


def choisir_suite(etat: Etat) -> str:
    """ARÊTE CONDITIONNELLE : automatique si le modèle est sûr et que tout est correct."""
    sur_de_lui = etat.get("confiance", 0.0) >= etat.get("seuil", SEUIL_CONFIANCE)
    return "finaliser" if sur_de_lui and not etat.get("anomalies") else "revue_humaine"


def noeud_revue_humaine(etat: Etat):
    """PAUSE : le graphe s'arrête ici jusqu'à la réponse d'un consultant.

    Attention : quand on reprend, ce noeud est rejoué depuis le début. Il ne doit donc
    rien modifier AVANT l'appel à interrupt().
    """
    reponse = interrupt({
        "fichier": Path(etat["chemin"]).name,
        "type_predit": etat["type_predit"],
        "confiance": etat["confiance"],
        "probabilites": etat.get("probabilites", {}),
        "mots_cles": etat.get("mots_cles", []),
        "champs": etat.get("champs", {}),
        "anomalies": etat.get("anomalies", []),
        "choix_possibles": ["accepter", "corriger", "rejeter"],
        "types_possibles": CLASSES,
    })
    decision = reponse.get("decision")
    champs = reponse.get("champs")                  # champs relus par l'humain (facultatif)
    if decision == "corriger" and reponse.get("type") in CLASSES:
        if champs is None:                          # le type change : on cherche les champs du bon type
            champs, _ = extraire_champs(reponse["type"], etat["texte"])
        return {"decision_humaine": reponse, "type_final": reponse["type"], "champs": champs,
                "journal": [f"revue_humaine : type corrigé en {reponse['type']}"]}
    if decision == "accepter":
        return {"decision_humaine": reponse, "type_final": etat["type_predit"],
                "champs": etat.get("champs", {}) if champs is None else champs,
                "journal": ["revue_humaine : proposition de l'IA acceptée"]}
    return {"decision_humaine": reponse, "type_final": "rejete",
            "journal": [f"revue_humaine : document rejeté ({reponse})"]}


def noeud_finaliser(etat: Etat):
    if etat.get("decision_humaine") is None:
        statut, type_final = "valide_automatiquement", etat["type_predit"]
    elif etat["type_final"] == "rejete":
        statut, type_final = "rejete_par_un_humain", "rejete"
    elif etat["type_final"] != etat["type_predit"]:
        statut, type_final = "corrige_par_un_humain", etat["type_final"]
    else:
        statut, type_final = "valide_par_un_humain", etat["type_final"]
    return {"statut": statut, "type_final": type_final, "journal": [f"finaliser : {statut}"]}


# ----------------------------------------------------------------------
# CONSTRUCTION DU GRAPHE
# ----------------------------------------------------------------------
def construire_graphe():
    g = StateGraph(Etat)
    g.add_node("lire", noeud_lire)
    g.add_node("classer", noeud_classer)
    g.add_node("extraire", noeud_extraire)
    g.add_node("valider", noeud_valider)
    g.add_node("revue_humaine", noeud_revue_humaine)
    g.add_node("finaliser", noeud_finaliser)

    g.add_edge(START, "lire")
    g.add_edge("lire", "classer")
    g.add_edge("classer", "extraire")
    g.add_edge("extraire", "valider")
    g.add_conditional_edges("valider", choisir_suite,
                            {"finaliser": "finaliser", "revue_humaine": "revue_humaine"})
    g.add_edge("revue_humaine", "finaliser")
    g.add_edge("finaliser", END)
    # Le "checkpointer" mémorise l'état : c'est lui qui permet la pause puis la reprise.
    return g.compile(checkpointer=MemorySaver())


def traiter(chemin, decider: Optional[Callable[[dict], dict]] = None, seuil=SEUIL_CONFIANCE, graphe=None,
            identifiant=None):
    """Traite un document de bout en bout et renvoie l'état final.

    decider : fonction appelée quand le graphe attend un humain. Elle reçoit les
    informations du document et renvoie par exemple {"decision": "accepter"}.
    Sans decider, le document reste en attente de revue (statut 'en_attente_revue').
    Pour répondre plus tard, garder le graphe et l'identifiant, puis appeler reprendre().
    """
    graphe = graphe or construire_graphe()
    config = {"configurable": {"thread_id": identifiant or str(uuid.uuid4())}}
    resultat = graphe.invoke({"chemin": str(chemin), "seuil": seuil, "anomalies": [], "journal": []}, config)
    while "__interrupt__" in resultat:
        demande = resultat["__interrupt__"][0].value
        if decider is None:
            etat = graphe.get_state(config).values
            return {**etat, "statut": "en_attente_revue", "demande_revue": demande}
        resultat = graphe.invoke(Command(resume=decider(demande)), config)
    return resultat


def reprendre(graphe, identifiant, reponse):
    """Donne la décision humaine d'un document en attente et renvoie l'état final."""
    config = {"configurable": {"thread_id": identifiant}}
    if not graphe.get_state(config).next:
        raise ValueError("Ce document n'attend pas de décision.")
    return graphe.invoke(Command(resume=reponse), config)


# ----------------------------------------------------------------------
# Ligne de commande
# ----------------------------------------------------------------------
def decider_au_clavier(demande):
    print("\n--- Revue humaine demandée ---")
    print(f"Fichier   : {demande['fichier']}")
    print(f"Proposition de l'IA : {demande['type_predit']} (confiance {demande['confiance']:.0%})")
    print(f"Probabilités : {demande['probabilites']}")
    print(f"Mots qui ont pesé : {', '.join(demande['mots_cles']) or '-'}")
    print(f"Champs extraits : {demande['champs']}")
    print(f"Anomalies : {demande['anomalies'] or 'aucune'}")
    choix = ""
    while choix not in ("a", "c", "r"):
        choix = input("[a]ccepter / [c]orriger / [r]ejeter ? ").strip().lower()[:1]
    if choix == "a":
        return {"decision": "accepter"}
    if choix == "r":
        return {"decision": "rejeter"}
    type_ = ""
    while type_ not in CLASSES:
        type_ = input(f"Bon type {CLASSES} : ").strip()
    return {"decision": "corriger", "type": type_}


def main():
    parser = argparse.ArgumentParser(description="Traite des documents avec le pipeline LangGraph.")
    parser.add_argument("fichiers", nargs="*", help="PDF ou images à traiter")
    parser.add_argument("--seuil", type=float, default=SEUIL_CONFIANCE, help="seuil de confiance (0 à 1)")
    parser.add_argument("--decision", choices=["accepter", "rejeter"],
                        help="répondre automatiquement aux revues humaines (sans question)")
    parser.add_argument("--schema", action="store_true", help="écrire le schéma du graphe dans docs/")
    args = parser.parse_args()

    if args.schema:
        sortie = RACINE / "docs" / "pipeline_graph.mmd"
        sortie.parent.mkdir(exist_ok=True)
        sortie.write_text(construire_graphe().get_graph().draw_mermaid(), encoding="utf-8")
        print(f"Schéma écrit dans {sortie} (à coller sur mermaid.live pour le voir)")
    if not args.fichiers:
        return

    graphe = construire_graphe()
    decider = (lambda demande: {"decision": args.decision}) if args.decision else decider_au_clavier
    for fichier in args.fichiers:
        etat = traiter(fichier, decider=decider, seuil=args.seuil, graphe=graphe)
        print(f"\n=== {Path(fichier).name} ===")
        print(json.dumps({k: etat.get(k) for k in ("statut", "type_final", "type_predit", "confiance",
                                                   "champs", "anomalies", "methode_lecture")},
                         ensure_ascii=False, indent=2))
        print("Journal : " + " | ".join(etat.get("journal", [])))


if __name__ == "__main__":
    main()