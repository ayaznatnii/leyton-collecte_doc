"""Cherche la date et le montant total dans des factures dont on ne connaît pas la mise en page.

Les règles de pipeline_graph.py sont faites pour nos factures générées. Celles-ci prennent
le relais sur les autres factures, souvent anglaises et lues par OCR.

Chaque recherche renvoie (valeur, sûr) :
  - sûr = True  : la valeur est confirmée. Pour un total, il faut un libellé clair
    ("Total amount due $2,600.00") ET une preuve dans la facture : les lignes s'additionnent
    ou le montant est répété. L'OCR peut en effet lire 226.00 au lieu de 225.00.
  - sûr = False : la valeur est seulement devinée. Elle est montrée à l'humain, jamais
    acceptée automatiquement.
En cas de doute entre plusieurs valeurs, on ne renvoie rien : un champ vide vaut mieux qu'un champ faux.
"""
import re

# ----------------------------------------------------------------------
# Dates
# ----------------------------------------------------------------------
MOIS = (r"(?:jan(?:uary|vier)?|feb(?:ruary)?|f[ée]v(?:rier)?|mar(?:ch|s)?|apr(?:il)?|avr(?:il)?|may|mai|june?|juin|"
        r"july?|juil(?:let)?|aug(?:ust)?|ao[uû]t|sept?(?:ember|embre)?|oct(?:ober|obre)?|nov(?:ember|embre)?|"
        r"dec(?:ember)?|d[ée]c(?:embre)?)")
ANNEE = r"(?:19|20)\d{2}"
DATE = re.compile(
    rf"\b{MOIS}\.?\s*\d{{1,2}}\s*[,.]?\s*{ANNEE}\b"              # October 4, 1995
    rf"|\b\d{{1,2}}\s*{MOIS}\s*[,.]?\s*{ANNEE}\b"                # 21 March, 1974
    rf"|(?<![\d/.\-])\d{{1,2}}([/\-])\d{{1,2}}\1(?:{ANNEE}|\d{{2}})(?![\d/\-])"   # 11/05/92, 1-20-1989
    rf"|\b{ANNEE}-\d{{2}}-\d{{2}}\b", re.IGNORECASE)             # 1995-10-04
LIBELLE_DATE = re.compile(r"(?:inv(?:oice|\.)?\s*date|date\s+of\s+invoice|billing\s+date|date\s+de\s+(?:la\s+)?facture)"
                          r"[\s:.|_\-]*$", re.IGNORECASE)
# Juste avant une date, ces mots annoncent une période ou une échéance, pas la date de la facture.
PAS_LA_DATE = re.compile(r"(?:[\-–]|\b(?:to|thru|through|until|ended|ending|from|by|before|due|due\s+date|au|du|"
                         r"[ée]ch[ée]ance))[\s:.]*$", re.IGNORECASE)


def _date_possible(texte):
    """Écarte les erreurs de lecture comme 45/82/20 ou 00 January 1985."""
    iso = re.fullmatch(r"\d{4}-(\d{2})-(\d{2})", texte)
    if iso:
        return 1 <= int(iso.group(1)) <= 12 and 1 <= int(iso.group(2)) <= 31
    m = re.fullmatch(r"(\d{1,2})[/\-](\d{1,2})[/\-]\d+", texte)
    if not m:                                           # mois en lettres : on vérifie le jour
        return 1 <= int(re.search(r"\d{1,2}", texte).group(0)) <= 31
    a, b = int(m.group(1)), int(m.group(2))
    return 1 <= min(a, b) <= 12 and max(a, b) <= 31


def chercher_date(texte):
    """La date est rendue telle qu'elle est écrite : 04/05/92 peut être le 4 mai ou le 5 avril."""
    trouvees = [(m.start(), " ".join(m.group(0).split())) for m in DATE.finditer(texte)]
    trouvees = [(debut, d) for debut, d in trouvees if _date_possible(d)]
    if not trouvees:
        return None, False
    avec_libelle = {d.lower(): d for debut, d in trouvees if LIBELLE_DATE.search(texte[max(0, debut - 40):debut])}
    if len(avec_libelle) == 1:
        return next(iter(avec_libelle.values())), True
    debut, premiere = trouvees[0]
    seule = len({d.lower() for _, d in trouvees}) == 1
    en_tete = debut < len(texte) / 2                    # la date d'une facture est en général en haut
    # Sinon (plusieurs dates, période, bas de page) : on propose la première, à vérifier.
    return premiere, seule and en_tete and not PAS_LA_DATE.search(texte[max(0, debut - 25):debut])


# ----------------------------------------------------------------------
# Montants
# ----------------------------------------------------------------------
# Soit des centimes (2,600.00 ; 2 600,00), soit un symbole $ ou € devant un nombre entier ($1,426).
CENTIMES = r"\d{1,3}(?:(?:, ?|\. ?| )\d{3})+ ?[.,] ?\d{2}|\d+[.,]\d{2}"
MONTANT = re.compile(rf"(?P<devise>[$€£])? ?(?P<nombre>{CENTIMES})(?![\d]|[.,/\-]\d)"
                     r"|(?P<devise2>[$€£]) ?(?P<entier>\d{1,3}(?:,\d{3})+|\d+)(?![\d]|[.,/\-] ?\d)")
DEVISES = {"$": "USD", "€": "EUR", "£": "GBP"}

# Du libellé le plus précis au plus vague : on s'arrête au premier niveau qui donne un montant.
SEPARATEUR = r"[\s:.|_=\-]*"
PRECISIONS = r"(?:\s*(?:&\s*payable|upon\s+receipt|this\s+(?:invoice|period)))*"
NIVEAUX = [
    r"(?:total\s+(?:amount\s+)?due|total\s+ttc|net\s+[àa]\s+payer|invoice\s+total|total\s+invoice|grand\s+total)",
    r"(?:(?:amount|balance)\s+due|(?:please\s+)?pay\s+this\s+amount|invoice\s+amount)",
    r"(?<!sub )(?<!sub-)(?<!sub)(?<!job )(?<!net )(?<!gross )total",
]
NIVEAUX = [re.compile(rf"\b{n}{PRECISIONS}{SEPARATEUR}$", re.IGNORECASE) for n in NIVEAUX]


def _valeur(m):
    if m.group("entier"):
        return float(m.group("entier").replace(",", ""))
    chiffres = re.sub(r"\D", "", m.group("nombre"))     # les deux derniers chiffres sont les centimes
    return int(chiffres) / 100


def _confirme(position, montants):
    """Le montant est-il confirmé par le reste de la facture ?"""
    valeurs = [round(v * 100) for _, v, _ in montants]  # en centimes, pour des additions exactes
    total, avant = valeurs[position], valeurs[:position]
    if valeurs.count(total) >= 2:                       # montant répété
        return True
    somme = 0
    for nombre, v in enumerate(reversed(avant), 1):     # les lignes juste au-dessus s'additionnent
        somme += v
        if nombre >= 2 and somme == total:
            return True
    return any(a + b == total for i, a in enumerate(avant) for b in avant[i + 1:])   # sous-total + taxe


def chercher_total(texte):
    """Renvoie (montant, devise, sûr)."""
    montants = [(m.start(), _valeur(m), DEVISES.get(m.group("devise") or m.group("devise2")))
                for m in MONTANT.finditer(texte)]
    montants = [x for x in montants if x[1] > 0]
    for niveau in NIVEAUX:
        trouves = [x for x in montants if niveau.search(texte[max(0, x[0] - 70):x[0]])]
        if trouves:
            valeurs = {v for _, v, _ in trouves}
            if len(valeurs) > 1:                        # deux totaux différents : impossible de trancher
                return None, None, False
            valeur = valeurs.pop()
            # Un total ne peut pas être plus petit qu'un autre montant de la facture :
            # sinon, c'est un sous-total ou une erreur de lecture.
            sur = (valeur >= max(v for _, v, _ in montants)
                   and any(_confirme(montants.index(x), montants) for x in trouves))
            return valeur, next((d for _, _, d in trouves if d), None), sur
    # Un seul montant dans tout le document (les petits nombres isolés sont souvent des erreurs d'OCR)
    if len({v for _, v, _ in montants}) == 1 and montants[0][1] >= 100:
        return montants[0][1], montants[0][2], False
    return None, None, False
