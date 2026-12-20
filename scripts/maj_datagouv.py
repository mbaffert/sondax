#!/usr/bin/env python3
"""Met à jour les chiffres de la moyenne Sondax sur la fiche data.gouv.fr du jeu
des sondages (jeu 6ab6292e71cdcf398a7d62ed, organisation Sondax).

Ne modifie que trois champs, jamais le slug, les ressources, les tags ni la licence
(le PUT renvoie la valeur actuelle des autres champs : voir CHAMPS_CONSERVES) :
- title : valeur fixe TITRE ci-dessous, réaffirmée à chaque PUT ;
- description_short (texte brut, c'est elle qui sort dans Google) ;
- description (Markdown) : entièrement écrite par ce script. Le bloc entre
  <!-- CHIFFRES:DEBUT --> et <!-- CHIFFRES:FIN --> (chiffres, dernier sondage,
  évolution sur un mois, liens vers le site) change chaque jour ; il est suivi du
  texte fixe A_PROPOS. Toute retouche faite à la main sur data.gouv.fr est donc
  écrasée au passage suivant : modifier A_PROPOS ici.

Chaque lien vers sondax.fr porte utm_source=datagouv et un utm_content propre,
pour savoir dans Umami lequel est cliqué.

Les chiffres viennent de chiffres_moyenne.top_moyenne (même source que le bloc
premier tour de l'accueil et que sa meta description). Pendant la veille
électorale (loi de 1977), aucun chiffre n'est publié.

Le PUT n'est envoyé que si le texte a changé. Sans DATAGOUV_API_KEY, l'API n'est
pas appelée en écriture et le script se termine sans erreur.

Usage : python scripts/maj_datagouv.py [--dry-run]
  --dry-run : affiche les deux textes générés, n'envoie rien (lit la fiche en
  lecture publique pour construire la description).
"""

import datetime
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from chiffres_moyenne import top_moyenne, phrase_chiffres  # noqa: E402
import veille  # noqa: E402
from instituts import charger_referentiel, compter_instituts  # noqa: E402
from sondages_io import charger as charger_sondages  # noqa: E402
from build_index_premier_tour import sondage_affiche, scores_tries  # noqa: E402

DATASET_ID = "6ab6292e71cdcf398a7d62ed"
# Titre de la fiche. Les mots recherchés ouvrent le titre, la marque ferme entre
# parenthèses : les fiches concurrentes mieux classées sur Google font toutes
# ainsi, l'ancien titre commençait par « Sondax » et sortait 6e. Ne jamais
# remettre la marque en tête. Le slug, lui, ne bouge pas : il est indexé, le site
# pointe dessus, il n'est pas envoyé dans le PUT et reste dans CHAMPS_CONTROLES.
TITRE = ("Sondages présidentielle 2027 : tous les sondages d'intentions de vote, "
         "premier tour et duels de second tour, par institut et par date (Sondax)")
URL = f"https://www.data.gouv.fr/api/1/datasets/{DATASET_ID}/"
SERIES_PATH = ROOT / "data" / "derived" / "series-t1.json"
CANDIDATS_PATH = ROOT / "data" / "candidats.json"
SONDAGES_PATH = ROOT / "data" / "sondages.json"

DEBUT, FIN = "<!-- CHIFFRES:DEBUT -->", "<!-- CHIFFRES:FIN -->"
SHORT_MAX = 200          # limite de description_short côté data.gouv.fr
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
SUITE_SHORT = " Tous les sondages de la présidentielle 2027, mis à jour chaque jour, sur sondax.fr."
SUITE_SHORT_COURTE = " Tous les sondages de la présidentielle 2027 sur sondax.fr."
SITE = "https://sondax.fr/"
# Liens de la liste « Sur sondax.fr », dans l'ordre d'affichage : (libellé, chemin,
# utm_content). Le premier est celui que Maxime veut en tête (20/12/2026).
LIENS = [
    ("Les sondages candidat par candidat", "candidats/", "candidats"),
    ("Qui gagnerait au second tour ? Tous les duels testés", "second-tour/", "duels"),
    ("Simulez le second tour avec vos propres reports de voix", "simulateur.html", "simulateur"),
    ("Pour qui voter ? Le quiz des programmes", "quiz/", "quiz"),
]
A_PROPOS = (
    "**À propos des données**\n\n"
    "Tous les sondages publiés pour l'élection présidentielle 2027, premier et second tours, "
    "depuis février 2026. Une ligne par candidat et par configuration testée : un sondage qui "
    "teste plusieurs listes de candidats ou plusieurs duels occupe plusieurs blocs de lignes. "
    "Les mesures sont celles publiées par les instituts, pas une moyenne. Chaque sondage renvoie "
    "vers sa notice déposée à la Commission des sondages.\n\n"
    "Voir aussi : [les sondages par institut]({instituts}) · "
    "[les sondages des précédentes élections]({historique})"
)
EVOLUTION_JOURS = 30


def url_suivie(chemin, contenu, ancre=""):
    """URL de sondax.fr marquée pour Umami (utm_source=datagouv)."""
    return f"{SITE}{chemin}?utm_source=datagouv&utm_content={contenu}{ancre}"


def texte_a_propos():
    return A_PROPOS.format(instituts=url_suivie("instituts.html", "instituts"),
                           historique=url_suivie("precedentes-elections.html", "historique"))


def _jour_lettres_court(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}"


def periode_terrain(debut, fin):
    """« du 15 au 17 décembre », « du 28 novembre au 2 décembre », « le 17 décembre »."""
    if debut == fin:
        return f"le {_jour_lettres_court(fin)}"
    d, f = datetime.date.fromisoformat(debut), datetime.date.fromisoformat(fin)
    if (d.year, d.month) == (f.year, f.month):
        return f"du {'1er' if d.day == 1 else d.day} au {_jour_lettres_court(fin)}"
    return f"du {_jour_lettres_court(debut)} au {_jour_lettres_court(fin)}"


def ligne_dernier_sondage(dernier):
    """dernier = {"id", "institut", "commanditaire", "terrain_debut", "terrain_fin",
    "top": [(nom, score)]} ; None : pas de ligne."""
    if not dernier or not dernier.get("top"):
        return None
    pour = f" pour {dernier['commanditaire']}" if dernier.get("commanditaire") else ""
    scores = ", ".join(f"{nom} {fmt_pct(v)}" for nom, v in dernier["top"])
    return (f"**Dernier sondage :** {dernier['institut']}{pour}, terrain "
            f"{periode_terrain(dernier['terrain_debut'], dernier['terrain_fin'])} : {scores}. "
            f"→ [Voir le sondage et ses duels de second tour]"
            f"({url_suivie('sondages/' + dernier['id'] + '.html', 'dernier')})")


def fmt_pct(v):
    """31 → « 31 % », 31.5 → « 31,5 % » (espace insécable)."""
    s = f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{s}\u00a0%"


def ligne_evolution(evolutions):
    """evolutions = [(nom, écart en points)] ; écarts arrondis à l'entier, ceux qui
    bougent le plus d'abord, « stable » sous un demi-point. None : pas de ligne."""
    if not evolutions:
        return None
    parts = []
    for nom, e in sorted(evolutions, key=lambda x: -abs(x[1])):
        n = int(abs(e) + 0.5)
        parts.append(f"{nom} stable" if n == 0 else
                     f"{nom} {'+' if e > 0 else '−'}{n}\u00a0pt{'s' if n > 1 else ''}")
    return (f"**En un mois :** {', '.join(parts)}. "
            f"→ [Voir les courbes]({url_suivie('', 'courbes', '#bloc-sondages')})")


def ligne_liens():
    return "**Sur sondax.fr :**\n\n" + "\n".join(
        f"- [{libelle}]({url_suivie(chemin, contenu)})" for libelle, chemin, contenu in LIENS)


def date_lettres(jour):
    return f"{'1er' if jour.day == 1 else jour.day} {MOIS[jour.month - 1]} {jour.year}"


def suite_volume(n_sondages, n_instituts):
    """Volume de la base, affiché après les chiffres : la fiche concurrente la
    mieux classée sur Google met son volume en avant, on fait de même. Vide si
    inconnu."""
    if not n_sondages or not n_instituts:
        return ""
    return (f" {n_sondages}\u00a0sondages de {n_instituts}\u00a0instituts, premier et second "
            "tours, mis à jour chaque jour sur sondax.fr.")


def description_courte(top, jour, n_sondages=None, n_instituts=None):
    """description_short : chiffres d'abord, puis le volume de la base (nombre de
    sondages et d'instituts) quand il tient, « sondax.fr » toujours présent, au plus
    SHORT_MAX caractères. Sans chiffres (veille), texte neutre."""
    if not top:
        return "Tous les sondages de la présidentielle 2027, mis à jour chaque jour, sur sondax.fr."
    tete = f"En tête au {date_lettres(jour)} (moyenne Sondax) : {phrase_chiffres(top)}."
    for suite in (suite_volume(n_sondages, n_instituts), SUITE_SHORT, SUITE_SHORT_COURTE):
        if suite and len(tete + suite) <= SHORT_MAX:
            return tete + suite
    return tete + " sondax.fr"


def bloc_chiffres(top, jour, dernier=None, evolutions=None):
    """Bloc Markdown encadré par les marqueurs : chiffres de la moyenne en gras,
    dernier sondage, évolution sur un mois (ces trois lignes absentes en veille),
    puis la liste des liens vers le site."""
    lignes = []
    if top:
        lignes.append(f"**En tête au {date_lettres(jour)} (moyenne Sondax) : {phrase_chiffres(top)}.**")
        lignes += [l for l in (ligne_dernier_sondage(dernier), ligne_evolution(evolutions)) if l]
    lignes.append(ligne_liens())
    return DEBUT + "\n" + "\n\n".join(lignes) + "\n" + FIN


def description_complete(bloc):
    """Description entière de la fiche : le bloc du jour, puis le texte fixe."""
    return bloc + "\n\n" + texte_a_propos() + "\n"


def evolutions_moyenne(series_data, top, candidats, jours=EVOLUTION_JOURS):
    """[(nom, écart)] entre la dernière valeur de la moyenne et celle d'il y a
    `jours` jours, pour les candidats du top (même série que la moyenne affichée).
    Un candidat sans valeur à cette date est omis."""
    fin = series_data.get("date_fin")
    if not fin or not top:
        return []
    ref = (datetime.date.fromisoformat(fin) - datetime.timedelta(days=jours)).isoformat()
    noms = {c.get("nom", cid): cid for cid, c in candidats.items()}
    res = []
    for nom, _ in top:
        pts = [p for p in series_data.get("series", {}).get(noms.get(nom), []) if p.get("v") is not None]
        avant = [p for p in pts if p.get("d", "") <= ref]
        if pts and avant:
            res.append((nom, pts[-1]["v"] - avant[-1]["v"]))
    return res


def infos_dernier_sondage(sondages, candidats):
    """Dernier sondage tel que le montre le bloc « Dernier sondage » de l'accueil
    (même sélection), avec les trois premiers de son hypothèse principale."""
    choix = sondage_affiche(sondages, candidats)
    if not choix:
        return None
    s, hyp = choix
    return {"id": s["id"], "institut": s["institut"], "commanditaire": s.get("commanditaire"),
            "terrain_debut": s["terrain_debut"], "terrain_fin": s["terrain_fin"],
            "top": [(candidats.get(cid, {}).get("nom", cid), v) for cid, v in scores_tries(hyp)[:3]]}


def remplacer_bloc(description, bloc):
    """Remplace ce qui est entre les marqueurs (marqueurs compris) ; sans
    marqueurs, insère le bloc au tout début. Le reste est conservé à l'identique."""
    description = description or ""
    i, j = description.find(DEBUT), description.find(FIN)
    if i != -1 and j > i:
        return description[:i] + bloc + description[j + len(FIN):]
    return bloc + "\n\n" + description if description else bloc + "\n"


# Champs de la fiche renvoyés tels quels dans le PUT. L'API remet à zéro les champs
# de type liste absents du corps (constaté : les tags avaient été effacés par un PUT
# qui n'envoyait que les deux descriptions) : on renvoie donc la valeur actuelle.
CHAMPS_CONSERVES = ("acronym", "tags", "license", "frequency", "private",
                    "extras", "temporal_coverage")
# Champs comparés avant/après le PUT : tout écart fait échouer l'étape (non bloquante).
# « title » n'y est plus : il est piloté par TITRE et vérifié à part dans main().
CHAMPS_CONTROLES = CHAMPS_CONSERVES + ("slug", "spatial", "contact_points", "organization")


def corps_put(fiche, court, description):
    """Corps du PUT : les deux descriptions, plus la valeur actuelle des autres
    champs modifiables de la fiche (jamais None)."""
    corps = {k: fiche[k] for k in CHAMPS_CONSERVES if fiche.get(k) is not None}
    corps.update({"title": TITRE, "description_short": court,
                  "description": description})
    return corps


def ecarts(avant, apres):
    """Champs contrôlés qui diffèrent entre deux lectures de la fiche, ressources
    comprises (identifiants et nombre)."""
    diff = [k for k in CHAMPS_CONTROLES if avant.get(k) != apres.get(k)]
    ids = lambda f: [r.get("id") for r in f.get("resources", [])]
    if ids(avant) != ids(apres):
        diff.append("resources")
    return diff


def requete(methode="GET", corps=None, cle=None):
    en_tetes = {"Accept": "application/json", "User-Agent": "sondax-maj-datagouv"}
    donnees = None
    if cle:
        en_tetes["X-API-KEY"] = cle
    if corps is not None:
        donnees = json.dumps(corps, ensure_ascii=False).encode("utf-8")
        en_tetes["Content-Type"] = "application/json"
    req = urllib.request.Request(URL, data=donnees, headers=en_tetes, method=methode)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def textes(jour=None):
    jour = jour or datetime.date.today()
    series = json.loads(SERIES_PATH.read_text(encoding="utf-8"))
    candidats = json.loads(CANDIDATS_PATH.read_text(encoding="utf-8"))
    top = [] if veille.en_veille() else top_moyenne(series, candidats)
    sondages = charger_sondages(SONDAGES_PATH)
    n_instituts = compter_instituts(sondages, charger_referentiel())
    dernier = infos_dernier_sondage(sondages, candidats) if top else None
    evolutions = evolutions_moyenne(series, top, candidats)
    return (description_courte(top, jour, len(sondages), n_instituts),
            bloc_chiffres(top, jour, dernier, evolutions))


def main():
    dry = "--dry-run" in sys.argv[1:]
    cle = os.environ.get("DATAGOUV_API_KEY")
    if not cle and not dry:
        print("DATAGOUV_API_KEY absente : fiche data.gouv.fr non mise à jour")
        return 0
    court, bloc = textes()
    try:
        fiche = requete()
    except (urllib.error.URLError, OSError) as e:
        if dry:       # sans accès à la fiche, on montre les textes générés
            print(f"(fiche inaccessible : {e})\n")
            print("=== description_short ===\n" + court + "\n")
            print("=== bloc de description (entre les marqueurs) ===\n" + bloc)
            return 0
        print(f"ERREUR maj_datagouv : lecture de la fiche impossible ({e})")
        return 1
    description = description_complete(bloc)
    if dry:
        print("=== title ===\n" + TITRE + "\n")
        print("=== description_short ===\n" + court + "\n")
        print("=== description (début) ===\n" + description[:900])
        print(f"\n[description : {len(description)} caractères, dont {len(fiche.get('description') or '')} avant]")
        return 0
    if (court == fiche.get("description_short")
            and description == fiche.get("description")
            and fiche.get("title") == TITRE):
        print("Fiche data.gouv.fr déjà à jour")
        return 0
    try:
        requete("PUT", corps_put(fiche, court, description), cle)
        apres = requete()
    except (urllib.error.URLError, OSError) as e:
        print(f"ERREUR maj_datagouv : mise à jour impossible ({e})")
        return 1
    diff = ecarts(fiche, apres)      # garde-fou : seuls titre et descriptions changent
    if apres.get("title") != TITRE:
        print(f"ATTENTION maj_datagouv : titre inattendu après le PUT : {apres.get('title')!r}")
        return 1
    if diff:
        print(f"ATTENTION maj_datagouv : champs modifiés pendant la mise à jour : {', '.join(diff)}")
        return 1
    print("Fiche data.gouv.fr mise à jour : " + court)
    return 0


if __name__ == "__main__":
    sys.exit(main())
