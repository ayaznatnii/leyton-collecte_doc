"""Interface web de la plateforme (première version).

    streamlit run src/app.py

Trois parties : déposer des documents, suivre le dossier, vérifier les documents douteux.
Les documents restent en mémoire : ils disparaissent quand on ferme ou recharge la page.
La base de données (SQLite) les conservera dans une prochaine version.
"""
import hashlib
import io
import sys
import tempfile
import threading
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pipeline_graph import (EXTENSIONS_IMAGE, construire_graphe, extraire_champs, reprendre,  # noqa: E402
                            traiter)
from read_documents import CLASSES  # noqa: E402

NOMS_TYPES = {"facture": "Facture", "fiche_de_paie": "Fiche de paie", "contrat": "Contrat",
              "compte_rendu_rd": "Compte rendu R&D", "inconnu": "Inconnu", "rejete": "—"}
NOMS_STATUTS = {"valide_automatiquement": "✅ Accepté automatiquement",
                "valide_par_un_humain": "✅ Validé par un humain",
                "corrige_par_un_humain": "✅ Type corrigé par un humain",
                "rejete_par_un_humain": "❌ Rejeté",
                "en_attente_revue": "🟠 À vérifier"}
NOMS_CHAMPS = {"numero": "Numéro", "date": "Date", "total_ht": "Total HT", "tva": "TVA",
               "total_ttc": "Total TTC", "devise": "Devise", "periode": "Période", "brut": "Salaire brut",
               "cotisations": "Cotisations", "net": "Net à payer", "projet": "Projet"}
MONTANTS = {"total_ht", "tva", "total_ttc", "brut", "cotisations", "net"}


# ----------------------------------------------------------------------
# Traitement
# ----------------------------------------------------------------------
def analyser(nom, contenu, graphe, identifiant):
    """Passe un fichier déposé dans le pipeline. Le fichier temporaire est effacé aussitôt."""
    with tempfile.TemporaryDirectory() as dossier:
        chemin = Path(dossier) / f"document{Path(nom).suffix.lower()}"
        chemin.write_bytes(contenu)
        return traiter(chemin, graphe=graphe, identifiant=identifiant)


@st.cache_resource
def _verrou_pdf():
    return threading.Lock()                 # pypdfium2 ne supporte pas deux lectures en même temps


@st.cache_data(show_spinner=False, max_entries=50)
def apercu(nom, contenu):
    """Image de la première page, ou None si elle ne peut pas être affichée."""
    from PIL import Image
    try:
        if Path(nom).suffix.lower() == ".pdf":
            import pypdfium2 as pdfium
            with _verrou_pdf(), pdfium.PdfDocument(contenu) as pdf:
                return pdf[0].render(scale=1.5).to_pil()
        return Image.open(io.BytesIO(contenu)).convert("RGB")
    except Exception:                       # fichier abîmé : la vérification reste possible
        return None


def expliquer(anomalie):
    """Traduit une anomalie du pipeline en phrase."""
    code, _, detail = anomalie.partition(" : ")
    champs = ", ".join(NOMS_CHAMPS.get(c, c) for c in detail.split(", "))
    return {"champs_manquants": f"Information introuvable : {champs}",
            "champs_a_verifier": f"Information peu sûre, à comparer avec le document : {champs}",
            "incoherence_totaux": "Les montants ne s'additionnent pas correctement",
            "document_vide_ou_illisible": "Le texte du document n'a pas pu être lu"}.get(
                code, "Le document n'a pas pu être lu" if code.startswith("lecture_impossible") else anomalie)


# ----------------------------------------------------------------------
# Les trois parties de la page
# ----------------------------------------------------------------------
def partie_depot(documents):
    st.header("1. Déposer des documents")
    extensions = ["pdf"] + sorted(e.lstrip(".") for e in EXTENSIONS_IMAGE)
    fichiers = st.file_uploader("Factures, fiches de paie, contrats ou comptes rendus R&D (PDF ou images)",
                                type=extensions, accept_multiple_files=True,
                                key=f"depot_{st.session_state.numero_depot}")
    st.caption("Utilisez uniquement des documents fictifs ou anonymisés.")
    if not st.button("Analyser", type="primary", disabled=not fichiers):
        return
    deja_la = []
    barre = st.progress(0.0)
    for i, fichier in enumerate(fichiers):
        barre.progress(i / len(fichiers), text=f"Lecture de {fichier.name}…")
        contenu = fichier.getvalue()
        identifiant = hashlib.sha256(contenu).hexdigest()      # même contenu = même document
        if identifiant in documents:
            deja_la.append(fichier.name)
            continue
        etat = analyser(fichier.name, contenu, st.session_state.graphe, identifiant)
        documents[identifiant] = {"nom": fichier.name, "contenu": contenu, "etat": etat}
    st.session_state.message = f"Déjà dans le dossier, non ajouté : {', '.join(deja_la)}" if deja_la else None
    st.session_state.numero_depot += 1                         # vide la zone de dépôt
    st.rerun()


def partie_dossier(documents):
    st.header("2. Suivre le dossier")
    for colonne, classe in zip(st.columns(len(CLASSES)), CLASSES):
        etats = [d["etat"] for d in documents.values()]
        valides = sum(e["statut"] not in ("en_attente_revue", "rejete_par_un_humain")
                      and e["type_final"] == classe for e in etats)
        attente = sum(e["statut"] == "en_attente_revue" and e["type_predit"] == classe for e in etats)
        with colonne.container(border=True):
            st.markdown(f"**{NOMS_TYPES[classe]}**")
            st.markdown(f"✅ {valides} validé(s)" if valides else "🟠 À vérifier" if attente else "⚪ Manquant")
            if valides and attente:
                st.caption(f"et {attente} à vérifier")
    if not documents:
        st.info("Aucun document pour l'instant.")
        return
    st.dataframe(pd.DataFrame([{
        "Document": d["nom"],
        "Type": NOMS_TYPES.get(d["etat"].get("type_final") or d["etat"]["type_predit"]),
        "Confiance de l'IA": f"{d['etat']['confiance']:.0%}",
        "Statut": NOMS_STATUTS[d["etat"]["statut"]],
        "Informations": " · ".join(f"{NOMS_CHAMPS.get(c, c)} : {v:.2f}" if c in MONTANTS else
                                   f"{NOMS_CHAMPS.get(c, c)} : {v}"
                                   for c, v in d["etat"].get("champs", {}).items() if v is not None),
    } for d in documents.values()]), hide_index=True, width="stretch")


def partie_verification(documents):
    en_attente = {i: d for i, d in documents.items() if d["etat"]["statut"] == "en_attente_revue"}
    st.header(f"3. Vérifier ({len(en_attente)})")
    if not en_attente:
        st.success("Aucun document à vérifier.")
        return
    identifiant = st.selectbox("Document", list(en_attente), format_func=lambda i: en_attente[i]["nom"])
    document = en_attente[identifiant]
    etat = document["etat"]
    gauche, droite = st.columns(2)

    with gauche:
        image = apercu(document["nom"], document["contenu"])
        if image is None:
            st.warning("Aperçu impossible pour ce fichier.")
        else:
            st.image(image, width="stretch")

    with droite:
        st.markdown(f"L'IA propose : **{NOMS_TYPES[etat['type_predit']]}**, avec {etat['confiance']:.0%} de confiance.")
        raisons = [expliquer(a) for a in etat.get("anomalies", [])]
        if etat["confiance"] < etat["seuil"]:
            raisons.insert(0, f"Confiance trop basse (minimum {etat['seuil']:.0%})")
        st.markdown("Pourquoi vérifier :\n" + "\n".join(f"- {r}" for r in raisons))

        predit = etat["type_predit"]
        type_ = st.selectbox("Type du document", CLASSES, format_func=NOMS_TYPES.get,
                             index=CLASSES.index(predit) if predit in CLASSES else None,
                             placeholder="Choisir le type", key=f"type_{identifiant}")
        proposes, _ = extraire_champs(type_, etat["texte"])
        champs = {}
        for nom, valeur in proposes.items():
            cle, libelle = f"champ_{identifiant}_{type_}_{nom}", NOMS_CHAMPS.get(nom, nom)
            if nom in MONTANTS:
                champs[nom] = st.number_input(libelle, value=valeur, format="%.2f", step=None, key=cle)
            else:
                champs[nom] = st.text_input(libelle, value=valeur or "", key=cle).strip() or None

        valider, rejeter = st.columns(2)
        reponse = None
        if valider.button("Valider", type="primary", disabled=type_ is None, width="stretch"):
            reponse = {"decision": "accepter" if type_ == predit else "corriger", "type": type_, "champs": champs}
        if rejeter.button("Rejeter", width="stretch"):
            reponse = {"decision": "rejeter"}
        if reponse:
            document["etat"] = reprendre(st.session_state.graphe, identifiant, reponse)
            st.rerun()


def main():
    st.set_page_config(page_title="Collecte documentaire", page_icon="📄", layout="wide")
    st.title("Collecte documentaire")
    st.caption("L'IA propose, l'expert décide.")
    if "documents" not in st.session_state:
        st.session_state.update(documents={}, graphe=construire_graphe(), numero_depot=0, message=None)
    documents = st.session_state.documents
    partie_depot(documents)
    if st.session_state.message:
        st.warning(st.session_state.message)
    partie_dossier(documents)
    if documents:
        partie_verification(documents)


if __name__ == "__main__":
    main()
