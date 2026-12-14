"""Injecte le contenu statique du premier tour dans site/index.html.

Lit data/derived/series-t1.json, data/sondages.json et data/candidats.json.
Génère le chapeau et le bloc « Dernier sondage », et les remplace entre leurs
marqueurs respectifs. Le tableau des derniers sondages agrégés a été retiré de
l'accueil (lien « Voir tous les sondages » sous la carte, dans le gabarit).

Tout le contenu est rendu au build et présent dans le HTML servi.
"""

import json, pathlib, sys, html as html_mod
from datetime import date, timedelta

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX_PATH = ROOT / "site" / "index.html"
SERIES_PATH = ROOT / "data" / "derived" / "series-t1.json"
SONDAGES_PATH = ROOT / "data" / "sondages.json"
CANDIDATS_PATH = ROOT / "data" / "candidats.json"
PHOTOS_PATH = ROOT / "data" / "photos.json"

sys.path.insert(0, str(ROOT / "scripts"))
from instituts import charger_referentiel, lien_institut, slug_institut
import build_alertes
from retraits import retires
from balise_time import time_tag, time_periode
from site_template import photo_attrs
from build_header import (
    select_hypothesis, candidate_full_name, load_all_sondages,
    JSONLD_T1, CANDIDATS_PAGES,
)

MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]

PT_BEGIN = "<!-- BEGIN:premier-tour -->"
PT_END = "<!-- END:premier-tour -->"
SRC_BEGIN = "<!-- BEGIN:source-premier-tour -->"
SRC_END = "<!-- END:source-premier-tour -->"
BLOC_DS_BEGIN = "<!-- BEGIN:bloc-dernier-sondage -->"
BLOC_DS_END = "<!-- END:bloc-dernier-sondage -->"


def load_json(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def date_lettres(iso):
    """'2026-09-10' → '10 septembre 2026'"""
    y, m, d = iso.split("-")
    return f"{int(d)} {MOIS[int(m) - 1]} {y}"


def fmt_pct(v):
    return f"{v:.1f}".replace(".", ",") + "\u00a0%"


def fmt_score(v):
    """Score d'un sondage à la française, sans « % » : « 31,5 »."""
    return f"{v:.1f}".replace(".", ",")


def fmt_pct_entier(v):
    """Score de la moyenne arrondi à l'entier (0,5 vers le haut), comme le
    <title> et la meta description (chiffres_moyenne.classement_moyenne) :
    l'extrait Google et le titre donnent ainsi le même chiffre."""
    return f"{int(v + 0.5)}\u00a0%"


def fmt_ech(n):
    """Échantillon avec séparateur de milliers."""
    return f"{round(n):,}".replace(",", "\u202f")


def enumeration_fr(items):
    """['A', 'B', 'C'] → 'A, B et C'"""
    if len(items) == 0:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " et " + items[-1]


# ---------------------------------------------------------------------------
# Chapeau du premier tour
# ---------------------------------------------------------------------------

def candidates_in_window(series_data, fenetre_jours=30):
    """Retourne le set des candidats ayant au moins un point brut dans la fenêtre."""
    date_fin = series_data.get("date_fin", "")
    if not date_fin:
        return set()
    fin = date.fromisoformat(date_fin)
    debut = (fin - timedelta(days=fenetre_jours)).isoformat()
    cands = set()
    for pb in series_data.get("points_bruts", []):
        if pb["d"] >= debut:
            for cid in pb["scores"]:
                cands.add(cid)
    return cands


def derniers_scores(series_data):
    """{candidat: dernière valeur de tendance} des candidats ayant au moins une
    mesure dans la fenêtre glissante (§4 SPEC)."""
    series = series_data.get("series", {})
    candidats = load_json(CANDIDATS_PATH)
    hors_course = retires(candidats)                 # retirés à ce jour (`retire_le`)
    latest = {}
    for cid in candidates_in_window(series_data, series_data.get("fenetre_jours", 30)) - hors_course:
        for p in reversed(series.get(cid, [])):
            if p["v"] is not None:
                latest[cid] = p["v"]
                break
    return latest


def sondages_dans_fenetre(series_data, sondages):
    """(début de la fenêtre ISO, sondages dont le terrain s'est achevé dedans) :
    ceux que pondère la moyenne affichée."""
    fin = date.fromisoformat(series_data["date_fin"])
    debut = (fin - timedelta(days=series_data.get("fenetre_jours", 30))).isoformat()
    return debut, [s for s in sondages if s["terrain_fin"] >= debut]


def faits_premier_tour(series_data, sondages):
    """Faits de la moyenne du premier tour, source unique du chapeau de l'accueil
    et de la FAQ : les trois premiers (cid, score), la date de fin des séries, le
    début de la fenêtre, le nombre de sondages pondérés et leurs instituts triés.
    None sans donnée."""
    latest = derniers_scores(series_data)
    if not latest:
        return None
    date_fin = series_data.get("date_fin", "")
    debut_fenetre, sondages_fenetre = sondages_dans_fenetre(series_data, sondages)
    return {
        "top": sorted(latest.items(), key=lambda x: -x[1])[:3],
        "date_fin": date_fin,
        "debut_fenetre": debut_fenetre,
        "n_sondages": len(sondages_fenetre),
        "instituts": sorted(set(s["institut"] for s in sondages_fenetre)),
    }


def generate_chapeau(series_data, sondages, candidats, maj=None):
    """Une phrase datée : le leader et ses deux suivants dans la moyenne, puis le
    dernier sondage. Google la reprend comme extrait du résultat de l'accueil :
    elle doit se lire seule et donner les mêmes chiffres que le <title>
    (arrondis à l'entier).

    Seuls les candidats ayant au moins une mesure dans la fenêtre glissante
    de 30 jours (§4 SPEC) sont retenus. `maj` : date ISO de mise à jour (celle
    du compteur sous le H1), aujourd'hui par défaut.
    """
    faits = faits_premier_tour(series_data, sondages)
    if not faits:
        return '<p class="subtitle">Aucune donnée de premier tour disponible.</p>'

    top = faits["top"]
    leader_cid, leader_v = top[0]
    leader_nom = candidate_full_name(leader_cid, candidats)
    others = [f"{candidate_full_name(cid, candidats)} ({fmt_pct_entier(v)})"
              for cid, v in top[1:]]

    maj = maj or date.today().isoformat()
    y, m, d = maj.split("-")
    jour = "1er" if int(d) == 1 else str(int(d))
    phrase1 = (f"Au {time_tag(maj, f'{jour} {MOIS[int(m) - 1]} {y}')}, {leader_nom} "
               f"est en tête de la moyenne des sondages avec {fmt_pct_entier(leader_v)}")
    if others:
        phrase1 += f", devant {enumeration_fr(others)}"
    phrase1 += "."

    choix = sondage_affiche(sondages, candidats)
    if choix:
        latest = choix[0]
        ref = charger_referentiel()
        slug = slug_institut(latest["institut"], ref)
        institut = ref[slug]["nom"] if slug else latest["institut"]
        td, tf = latest["terrain_debut"], latest["terrain_fin"]
        _, tm, tdj = tf.split("-")
        fin = f"{int(tdj)} {MOIS[int(tm) - 1]}"
        if td == tf:
            periode = time_tag(tf, fin)
        elif td[:7] == tf[:7]:
            periode = time_periode(td, tf, str(int(td[8:])), fin, "-")
        else:
            periode = time_periode(td, tf, f"{int(td[8:])} {MOIS[int(td[5:7]) - 1]}",
                                   fin, " - ")
        phrase1 += f" Dernier sondage : {html_mod.escape(institut)}, {periode}."

    return f'<p class="subtitle">{phrase1}</p>'



# ---------------------------------------------------------------------------
# Bloc « Dernier sondage » (nouveau bloc compact en haut de page)
# ---------------------------------------------------------------------------

MOIS_ABBREV = [
    "janv.", "fév.", "mars", "avr.", "mai", "juin",
    "juil.", "août", "sept.", "oct.", "nov.", "déc.",
]


def initiales(nom):
    """Première lettre de chaque mot du nom, deux au maximum : « Le Pen » → « LP »."""
    return "".join(m[0] for m in nom.split())[:2].upper()


def portrait(cid, nom, couleur, photos):
    """Portrait rond de 46 px cerclé de la couleur du candidat : photo de
    photos.json, à défaut monogramme."""
    c = f"--c:{couleur}"
    if cid in photos:
        fichier = html_mod.escape(photos[cid]["fichier"], quote=True)
        img = (f'<img class="ds-photo" style="{c}" {photo_attrs(fichier, 46)} alt="" '
               f'width="46" height="46" loading="lazy">')
    else:
        img = f'<span class="ds-photo ds-mono" style="{c}">{html_mod.escape(initiales(nom))}</span>'
    return f'<div class="ds-ph">{img}</div>'


# Un sondage sort en général 1 à 8 jours après la fin du terrain. Au-delà de ce
# délai, une intégration tardive (ajout après coup sur Wikipédia, saisie
# manuelle d'un vieux sondage) ne fait pas de lui le « dernier sorti ».
DELAI_SORTIE_MAX = 14


def date_sortie(s):
    """Date de sortie approchée par `integre_le` (premier passage de la collecte
    qui l'a vu), plafonnée à terrain_fin + DELAI_SORTIE_MAX. Sans `integre_le` :
    terrain_fin."""
    fin = s["terrain_fin"]
    integre = s.get("integre_le")
    if not integre:
        return fin
    plafond = (date.fromisoformat(fin) + timedelta(days=DELAI_SORTIE_MAX)).isoformat()
    return min(integre, plafond)


def select_dernier_sorti(sondages):
    """Dernier sondage sorti : date de sortie la plus récente, puis terrain_fin,
    puis le plus grand échantillon, puis l'ordre du fichier. Propre au bloc
    « Dernier sondage » de l'accueil ; le reste du site garde
    select_latest_sondage (dernier terrain)."""
    if not sondages:
        return None
    return max(
        enumerate(sondages),
        key=lambda t: (date_sortie(t[1]), t[1]["terrain_fin"],
                       t[1].get("echantillon") or 0, -t[0]),
    )[1]


def sondage_affiche(sondages, candidats):
    """(sondage, hypothèse principale) que montre le bloc « Dernier sondage »,
    ou None. Source unique : le <title> de l'accueil (build_dates.py) s'en sert
    pour ne jamais diverger du bloc."""
    latest = select_dernier_sorti(sondages)
    if not latest:
        return None
    hyp = select_hypothesis(latest, candidats)
    return (latest, hyp) if hyp else None


def scores_tries(hyp):
    """Scores de l'hypothèse par ordre décroissant, sans « autre »."""
    return sorted(
        ((cid, v) for cid, v in hyp.get("scores", {}).items() if cid != "autre"),
        key=lambda kv: -kv[1],
    )


def generate_bloc_dernier_sondage(sondages, candidats, series_data):
    """Génère le bloc compact « Dernier sondage » affiché en haut de page."""
    choix = sondage_affiche(sondages, candidats)
    if not choix:
        return ""
    latest, hyp = choix

    scores = scores_tries(hyp)
    top4 = scores[:4]
    others = scores[4:]
    photos = json.loads(PHOTOS_PATH.read_text(encoding="utf-8"))
    # Pages candidat : liste de build_header, pas le disque (elles sont générées après ce script)
    pages = {slug for slug, _ in CANDIDATS_PAGES}

    institut = lien_institut(latest["institut"], charger_referentiel())

    # Dates
    td = latest["terrain_debut"]
    tf = latest["terrain_fin"]
    td_y, td_m, td_d = td.split("-")
    tf_y, tf_m, tf_d = tf.split("-")
    if td == tf:
        dates_str = time_tag(tf, f"{int(tf_d)} {MOIS[int(tf_m) - 1]} {tf_y}")
    elif td_m == tf_m and td_y == tf_y:
        dates_str = time_periode(td, tf, f"{int(td_d)}", f"{int(tf_d)} {MOIS[int(tf_m) - 1]} {tf_y}",
                                 "\u2013")
    else:
        dates_str = time_periode(td, tf, f"{int(td_d)} {MOIS_ABBREV[int(td_m) - 1]}",
                                 f"{int(tf_d)} {MOIS_ABBREV[int(tf_m) - 1]} {tf_y}", " \u2013 ")

    # Échantillon
    ech = latest.get("echantillon")
    ech_str = fmt_ech(ech) if ech else ""

    # Header
    lines = []
    lines.append('<div class="bloc" id="dernier-sondage" style="padding:22px 28px 20px;">')
    lines.append('  <div class="ds-header">')
    lines.append('    <div class="section-label">Dernier sondage</div>')
    lines.append(f'    <span class="ds-institut">{institut}</span>')
    meta_parts = [dates_str]
    if ech_str:
        meta_parts.append(f"{ech_str}\u00a0personnes")
    lines.append(f'    <span class="ds-meta">{" · ".join(meta_parts)}</span>')
    lines.append(
        f'    <a href="sondages/{html_mod.escape(latest["id"])}.html" class="ds-fiche" data-nosnippet>Voir la fiche \u2192</a>'
    )
    lines.append("  </div>")

    # Top 4
    max_score = top4[0][1] if top4 else 1
    lines.append('  <div class="ds-top4">')
    for cid, v in top4:
        c = candidats.get(cid, {})
        nom = html_mod.escape(c.get("nom", cid))
        couleur = c.get("couleur", "#888")
        pct = v / max_score * 100
        lines.append('    <div class="ds-cand">')
        corps = [portrait(cid, c.get("nom", cid), couleur, photos),
                 f'<div class="ds-cand-name">{nom}</div>',
                 f'<div class="ds-cand-score">{fmt_score(v)}<span class="pct"> %</span></div>']
        if cid in pages:
            lines.append(f'      <a class="ds-lien" href="{cid}.html">')
            lines.extend(f"        {x}" for x in corps)
            lines.append("      </a>")
        else:
            lines.extend(f"      {x}" for x in corps)
        lines.append(
            f'      <div class="ds-bar-wrap"><div class="ds-bar" style="width:{pct:.0f}%;background:{couleur}"></div></div>'
        )
        lines.append("    </div>")
    lines.append("  </div>")

    # Others
    if others:
        lines.append('  <div class="ds-others">')
        for cid, v in others:
            c = candidats.get(cid, {})
            nom = html_mod.escape(c.get("nom", cid))
            couleur = c.get("couleur", "#888")
            contenu = (f'<span class="ds-other-dot" style="background:{couleur}"></span>'
                       f'{nom} <b>{fmt_score(v)}\u00a0%</b>')
            if cid in pages:
                contenu = f'<a class="ds-lien" href="{cid}.html">{contenu}</a>'
            lines.append(f"    <span>{contenu}</span>")
        lines.append("  </div>")

    # Inscription aux alertes par mail (même formulaire que le pied de page)
    lines.append(build_alertes.bloc_accueil())

    lines.append("</div>")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Injection
# ---------------------------------------------------------------------------

def inject(content, begin, end, html_bloc):
    try:
        i_begin = content.index(begin)
        i_end = content.index(end) + len(end)
    except ValueError:
        raise ValueError(f"Marqueurs {begin} / {end} introuvables dans index.html")
    return content[:i_begin] + begin + "\n" + html_bloc + "\n" + end + content[i_end:]


def generate_source_partage(sondages):
    """Ligne de source sous le graphique, avec le bloc « Partager / Reprendre ».
    En veille électorale, sans le bloc : la page de partage n'est alors pas produite."""
    import veille
    # import tardif : partage_premier_tour importe lui-même ce module
    import partage_premier_tour
    f = partage_premier_tour.faits()
    return partage_premier_tour.source_html(f, avec_partage=not veille.en_veille()) if f else ""


def main():
    series_data = load_json(SERIES_PATH)
    candidats = load_json(CANDIDATS_PATH)
    sondages = load_all_sondages()

    content = INDEX_PATH.read_text(encoding="utf-8")

    # 1. Chapeau + repères factuels T1
    chapeau = generate_chapeau(series_data, sondages, candidats)
    ld_t1 = json.dumps(JSONLD_T1, ensure_ascii=False)
    reperes_t1 = (
        f'    {chapeau}\n'
        f'    <script type="application/ld+json">{ld_t1}</script>'
    )
    content = inject(content, PT_BEGIN, PT_END, reperes_t1)

    # 2. Bloc « Dernier sondage » (nouveau bloc compact)
    bloc_ds = generate_bloc_dernier_sondage(sondages, candidats, series_data)
    content = inject(content, BLOC_DS_BEGIN, BLOC_DS_END, bloc_ds)

    # 3. Ligne de source et bloc « Partager / Reprendre » sous le graphique
    content = inject(content, SRC_BEGIN, SRC_END, generate_source_partage(sondages))

    INDEX_PATH.write_text(content, encoding="utf-8")
    print("Premier tour injecté dans index.html")


if __name__ == "__main__":
    main()
