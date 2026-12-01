"""Sûreté du choix par candidat (Ifop pour TF1, LCI, Le Figaro et Sud Radio).

Lit data/surete_choix.json (saisie manuelle, relevée dans les rapports PDF de l'institut),
le valide, calcule les évolutions entre vagues et fournit les textes communs aux
deux affichages : la ligne des fiches candidat (generer.py) et le tableau de la
page d'accueil (build_index_surete_choix.py).

Ce n'est PAS un agrégat Sondax : une source unique, un institut. Et ce n'est pas la
certitude d'aller voter, qui est une autre donnée.

Règle de péremption : si la vague la plus récente a plus de dix semaines, tout
l'affichage se masque (fiches et accueil). La cadence observée est de quatre
semaines. Ifop publie un baromètre environ toutes les deux semaines : dix semaines
sans nouvelle vague veut dire que la série s'est arrêtée.

La question, les items, la base et le nombre de configurations de 1er tour sont portés
par chaque vague : une autre source ou une question reformulée ne casse rien.

Sans argument, le script valide le fichier et affiche les évolutions calculées.
"""

import datetime as dt
import html as html_mod
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SURETE_PATH = DATA / "surete_choix.json"

sys.path.insert(0, str(ROOT / "scripts"))

PEREMPTION_JOURS = 70          # dix semaines
UN_MOIS = range(21, 39)        # écart de jours qu'on appelle « un mois »
MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
               "sept.", "oct.", "nov.", "déc."]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]

CHAMPS_VAGUE = ("id", "terrain_debut", "terrain_fin", "publiee_le", "echantillon",
                "dont_inscrits", "effectifs_utiles", "institut", "commanditaires",
                "question", "items", "base", "configuration", "configuration_libelle",
                "configuration_note", "nb_configurations_t1", "omis", "omis_motif",
                "ensemble", "candidats", "url_publication", "url_rapport", "page_pdf",
                "notice")


# ---------------------------------------------------------------------------
# Lecture et validation
# ---------------------------------------------------------------------------

def charger(chemin=None):
    return json.loads(pathlib.Path(chemin or SURETE_PATH).read_text(encoding="utf-8"))


def _json(nom):
    return json.loads((DATA / nom).read_text(encoding="utf-8"))


def _date(valeur):
    try:
        return dt.date.fromisoformat(valeur)
    except (TypeError, ValueError):
        return None


def _pct(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 100


def valider(data, candidats=None, instituts=None, commanditaires=None):
    """Lève ValueError (toutes les anomalies d'un coup) si le fichier est invalide.

    Chaque clé de `candidats` (et d'`omis`) doit exister comme id dans
    data/candidats.json ; les vagues sont triées par terrain_fin croissant ;
    `base`, `notice` et `effectifs_utiles` peuvent être null."""
    candidats = _json("candidats.json") if candidats is None else candidats
    instituts = _json("instituts.json") if instituts is None else instituts
    commanditaires = _json("commanditaires.json") if commanditaires is None else commanditaires
    err = []
    vagues = data.get("vagues")
    if not isinstance(vagues, list) or not vagues:
        err.append("« vagues » doit être une liste non vide")
        raise ValueError("; ".join(err))

    ids, precedente = set(), None
    for i, v in enumerate(vagues):
        nom = v.get("id", f"vague #{i + 1}")
        manquants = [c for c in CHAMPS_VAGUE if c not in v]
        if manquants:
            err.append(f"{nom} : champs absents {manquants}")
            continue
        if v["id"] in ids:
            err.append(f"{nom} : id en double")
        ids.add(v["id"])
        debut, fin, pub = _date(v["terrain_debut"]), _date(v["terrain_fin"]), _date(v["publiee_le"])
        if not (debut and fin and pub):
            err.append(f"{nom} : date illisible")
        elif not debut <= fin <= pub:
            err.append(f"{nom} : il faut terrain_debut ≤ terrain_fin ≤ publiee_le")
        if fin and precedente and fin <= precedente:
            err.append(f"{nom} : vagues à trier par terrain_fin croissant "
                       f"({fin} ne suit pas {precedente})")
        precedente = fin or precedente
        if v["institut"] not in instituts:
            err.append(f"{nom} : institut inconnu « {v['institut']} »")
        for c in v["commanditaires"]:
            if c not in commanditaires:
                err.append(f"{nom} : commanditaire inconnu « {c} »")
        for c in list(v["candidats"]) + list(v["omis"]):
            if c not in candidats:
                err.append(f"{nom} : « {c} » n'est pas un id de data/candidats.json")
        for c in set(v["candidats"]) & set(v["omis"]):
            err.append(f"{nom} : « {c} » à la fois mesuré et omis")
        if not v["candidats"]:
            err.append(f"{nom} : aucun candidat")
        for c, val in v["candidats"].items():
            if not _pct(val):
                err.append(f"{nom} : valeur invalide pour {c} ({val!r}), entier 0-100 attendu")
        if not _pct(v["ensemble"]):
            err.append(f"{nom} : ensemble invalide ({v['ensemble']!r})")
        eff = v["effectifs_utiles"]
        if eff is not None and not (isinstance(eff, int) and not isinstance(eff, bool) and eff > 0):
            err.append(f"{nom} : effectifs_utiles doit être null ou un entier positif")
        if not (isinstance(v["echantillon"], int) and v["echantillon"] > 0):
            err.append(f"{nom} : echantillon invalide")
        if not (isinstance(v["question"], str) and v["question"].strip()):
            err.append(f"{nom} : question invalide")
        if not (isinstance(v["items"], list) and v["items"]
                and all(isinstance(x, str) and x.strip() for x in v["items"])):
            err.append(f"{nom} : items doit être une liste non vide de textes")
        if v["base"] is not None and not (isinstance(v["base"], str) and v["base"].strip()):
            err.append(f"{nom} : base doit être null ou un texte")
        if v["notice"] is not None and not (isinstance(v["notice"], str) and v["notice"].strip()):
            err.append(f"{nom} : notice doit être null ou un texte")
        n = v["nb_configurations_t1"]
        if not (isinstance(n, int) and not isinstance(n, bool) and n >= 1):
            err.append(f"{nom} : nb_configurations_t1 doit être un entier positif")
    if err:
        raise ValueError("; ".join(err))
    return True


# ---------------------------------------------------------------------------
# Calculs
# ---------------------------------------------------------------------------

def evolutions(vagues):
    """Pour chaque vague, {candidat: écart en points ou None, "ensemble": ...}.

    L'écart se calcule contre la vague précédente de la MÊME configuration. Un
    candidat absent de cette vague précédente n'a pas d'évolution (None), pas une
    évolution de zéro ; la première vague d'une configuration n'en a aucune."""
    resultats, vues = [], []
    for v in vagues:
        prec = next((p for p in reversed(vues)
                     if p["configuration"] == v["configuration"]), None)
        ev = {}
        for cid, val in v["candidats"].items():
            ev[cid] = (val - prec["candidats"][cid]
                       if prec is not None and cid in prec["candidats"] else None)
        ev["ensemble"] = v["ensemble"] - prec["ensemble"] if prec is not None else None
        resultats.append(ev)
        vues.append(v)
    return resultats


def precedente_meme_configuration(vagues, indice):
    v = vagues[indice]
    return next((p for p in reversed(vagues[:indice])
                 if p["configuration"] == v["configuration"]), None)


def est_perimee(data, aujourdhui=None):
    """Vrai si la vague la plus récente date de plus de dix semaines (terrain_fin)."""
    aujourdhui = aujourdhui or dt.date.today()
    derniere = max(_date(v["terrain_fin"]) for v in data["vagues"])
    return (aujourdhui - derniere).days > PEREMPTION_JOURS


def vue(data=None, aujourdhui=None, candidats=None):
    """Ce que les affichages montrent, ou None s'il faut tout masquer.

    {"vague", "precedente", "evolutions", "ensemble_evolution", "lignes"} où
    `lignes` = [(id, part, évolution ou None)] trié par part décroissante (puis
    par nom, pour un ordre stable). Valide le fichier avant de l'utiliser."""
    data = charger() if data is None else data
    candidats = _json("candidats.json") if candidats is None else candidats
    valider(data, candidats)
    if est_perimee(data, aujourdhui):
        return None
    vagues = data["vagues"]
    i = len(vagues) - 1
    v = vagues[i]
    ev = evolutions(vagues)[i]
    lignes = sorted(((c, p, ev[c]) for c, p in v["candidats"].items()),
                    key=lambda t: (-t[1], candidats[t[0]]["nom"]))
    return {"vague": v, "precedente": precedente_meme_configuration(vagues, i),
            "evolutions": ev, "ensemble_evolution": ev["ensemble"], "lignes": lignes,
            "question": v["question"], "base": v["base"]}


# ---------------------------------------------------------------------------
# Formatage (partagé par les fiches et l'accueil)
# ---------------------------------------------------------------------------

def signe(n):
    """+3, −1 (vrai signe moins), 0."""
    return f"+{n}" if n > 0 else f"−{-n}" if n < 0 else "0"


def date_jour_mois(iso):
    d = _date(iso)
    return f"{d.day} {MOIS[d.month - 1]}"


def phrase_evolution(evol, vague, precedente):
    """« +3 en un mois », « stable en un mois », ou « +3 depuis le 16 octobre » si
    l'écart entre les deux vagues n'est pas d'environ un mois. Vide sans évolution."""
    if evol is None or precedente is None:
        return ""
    jours = (_date(vague["terrain_fin"]) - _date(precedente["terrain_fin"])).days
    corps = "stable" if evol == 0 else signe(evol)
    if jours in UN_MOIS:
        return f"{corps} en un mois"
    return f"{corps} depuis le {date_jour_mois(precedente['terrain_fin'])}"


def phrase_fiche(genre, part, evol, vague, precedente):
    """La ligne de la fiche candidat. Accord de « le/la » sur le genre du candidat."""
    pronom = "la" if genre == "f" else "le"
    suite = phrase_evolution(evol, vague, precedente)
    suite = f" ({suite})" if suite else ""
    return (f"Parmi les électeurs qui {pronom} placent en tête au 1er tour, "
            f"{part} % se disent sûrs de leur choix{suite}.")


def ligne_fiche(vue, cid, genre="m"):
    """Ligne de la fiche candidat, ou chaîne vide : affichage masqué (vue None) ou
    candidat absent de la dernière vague. Un candidat non mesuré n'est pas un
    candidat à 0 % : ni ligne, ni tiret, ni zéro."""
    if vue is None:
        return ""
    ligne = next((l for l in vue["lignes"] if l[0] == cid), None)
    if ligne is None:
        return ""
    _, part, evol = ligne
    return phrase_fiche(genre, part, evol, vue["vague"], vue["precedente"])


def _nombre(n):
    return f"{n:,}".replace(",", " ")


def libelle_commanditaires(vague, table=None):
    table = _json("commanditaires.json") if table is None else table
    noms = [table[c] for c in vague["commanditaires"]]
    return " et ".join([", ".join(noms[:-1]), noms[-1]] if len(noms) > 1 else noms)


def nom_institut(vague, referentiel=None):
    referentiel = _json("instituts.json") if referentiel is None else referentiel
    return referentiel[vague["institut"]]["nom"]


def terrain_abrege(debut, fin):
    """« 13-16 nov. », « 28 oct.-3 nov. », « 13 nov. »."""
    d, f = _date(debut), _date(fin)
    fin_t = f"{f.day} {MOIS_COURTS[f.month - 1]}"
    if d == f:
        return fin_t
    if (d.year, d.month) == (f.year, f.month):
        return f"{d.day}-{fin_t}"
    return f"{d.day} {MOIS_COURTS[d.month - 1]}-{fin_t}"


def ligne_source(vague, prefix=""):
    """Ligne de source du bloc d'accueil : « Ifop pour TF1, LCI, Le Figaro et Sud Radio,
    13-16 nov. · Méthode ». « Ifop » renvoie au rapport, « Méthode » à la page Méthode."""
    esc = html_mod.escape
    return (f'<a href="{esc(vague["url_rapport"])}" rel="noopener" target="_blank">'
            f'{esc(nom_institut(vague))}</a> pour {esc(libelle_commanditaires(vague))}, '
            f'{terrain_abrege(vague["terrain_debut"], vague["terrain_fin"])} · '
            f'<a href="{prefix}methodologie.html#surete-choix">Méthode</a>')


def mentions_html(vague, base=None, prefix=""):
    """Mentions sous la ligne des fiches candidat : institut et commanditaires, dates de
    terrain, base, configuration testée, périmètre de la ventilation. Génériques : tout
    vient de la vague. `base` (ancien paramètre) est ignoré au profit de vague["base"]."""
    from pages_second_tour import terrain_court
    from instituts import charger_referentiel, lien_institut
    esc = html_mod.escape
    nom = nom_institut(vague)
    institut = lien_institut(nom, charger_referentiel(), prefix)
    echant = (f"{_nombre(vague['echantillon'])} personnes, dont "
              f"{_nombre(vague['dont_inscrits'])} inscrites sur les listes électorales")
    if vague["effectifs_utiles"]:
        echant += f" ; {_nombre(vague['effectifs_utiles'])} effectifs utiles à cette question"
    mesures = len(vague["candidats"])
    total = mesures + len(vague["omis"])
    candidats = _json("candidats.json")
    omis = [candidats[c]["nom"].split()[-1] for c in vague["omis"]]
    motif = esc(vague["omis_motif"])
    if len(omis) == 1:
        omis_t = f"{esc(omis[0])} n’étant pas publié par l’institut" \
            if vague["omis_motif"] == "non publié par l'institut" \
            else f"{esc(omis[0])} écarté ({motif})"
    else:
        omis_t = f"{esc(', '.join(omis))} écartés ({motif})"
    sur_n = (f"Périmètre&nbsp;: {mesures} candidats sur {total}, {omis_t}, et une seule des "
             f"{vague['nb_configurations_t1']} hypothèses de 1er tour&nbsp;; aucune pour le 2nd tour.")
    base_t = ("Base non précisée par l’institut" if vague["base"] is None
              else f"Base&nbsp;: {esc(vague['base'][0].lower() + vague['base'][1:])}")
    return (
        f'<p><strong>{institut}</strong> pour {esc(libelle_commanditaires(vague))}, '
        f'terrain du {terrain_court(vague["terrain_debut"], vague["terrain_fin"])}, '
        f'{echant}. Ces chiffres sont ceux d’{esc(nom)}, pas une moyenne Sondax.</p>'
        f'<p>{base_t}. '
        f'Hypothèse testée&nbsp;: {esc(vague["configuration_libelle"])} '
        f'({esc(vague["configuration_note"])}). {sur_n}</p>'
        f'<p><a href="{esc(vague["url_rapport"])}" rel="noopener" target="_blank">Rapport {esc(nom)}</a>, '
        f'page&nbsp;{vague["page_pdf"]} · '
        f'<a href="{prefix}methodologie.html#surete-choix">Méthode et limites</a></p>'
    )


def main():
    data = charger()
    valider(data)
    vagues = data["vagues"]
    for v, ev in zip(vagues, evolutions(vagues)):
        print(v["id"], "ensemble", v["ensemble"], signe(ev["ensemble"]) if ev["ensemble"] is not None else "—")
        for c, p in v["candidats"].items():
            print(f"  {c:12} {p:3}  {signe(ev[c]) if ev[c] is not None else '—'}")
    print("périmée" if est_perimee(data) else "affichée")


if __name__ == "__main__":
    main()
