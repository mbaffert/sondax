"""Injecte le bloc #second-tour statique dans site/index.html.

Lit data/sondages.json, data/candidats.json et data/config.json,
génère le HTML du bloc et le remplace entre les marqueurs
<!-- BEGIN:second-tour --> et <!-- END:second-tour -->.

Tout le contenu est rendu au build et présent dans le HTML servi.
Le JavaScript ne sert qu'à l'interaction (sélecteur de duel).
"""

import json, pathlib, sys, html as html_mod

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX_PATH = ROOT / "site" / "index.html"
CONFIG_PATH = ROOT / "data" / "config.json"

sys.path.insert(0, str(ROOT / "scripts"))
from pages_second_tour import (
    load_duels, nom_court, fmt_date, fmt_pct, find_pair_from_slug, page_duel, SEUIL,
    duels_frais,
)
from build_header import JSONLD_T2
from balise_time import time_tag
from instituts import charger_referentiel, lien_institut

BEGIN_MARKER = "<!-- BEGIN:second-tour -->"
END_MARKER = "<!-- END:second-tour -->"

MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]

NOMBRES_LETTRES = {
    1: "un", 2: "deux", 3: "trois", 4: "quatre", 5: "cinq",
    6: "six", 7: "sept", 8: "huit", 9: "neuf", 10: "dix",
    11: "onze", 12: "douze",
}


def date_longue(iso):
    y, m, d = iso.split("-")
    return f"{int(d)} {MOIS[int(m) - 1]} {y}"


def load_config():
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {}


def pair(slug, candidats):
    return find_pair_from_slug(slug, candidats)


def nombre_lettres(n):
    return NOMBRES_LETTRES.get(n, str(n))


def genre(cid, candidats):
    """Retourne 'm' ou 'f' pour l'accord grammatical."""
    c = candidats.get(cid, {})
    return c.get("genre", "m")


# ---------------------------------------------------------------------------
# Texte factuel
# ---------------------------------------------------------------------------

def generate_factual_text():
    ld = json.dumps(JSONLD_T2, ensure_ascii=False)
    # Les repères (date, règle du scrutin) sont dans la FAQ de l'accueil.
    return f'<script type="application/ld+json">{ld}</script>'


# ---------------------------------------------------------------------------
# Chapeau
# ---------------------------------------------------------------------------

def meneur_des_duels(duels, candidats):
    """(candidat, duels gagnés, duels testés) pour le candidat qui l'emporte dans le
    plus de duels (dernière mesure de chaque duel), ou None si aucun duel n'a de
    vainqueur. Source unique du chapeau du bloc second tour et de la FAQ."""
    appearances = {}  # cid → nombre de duels
    wins = {}  # cid → nombre de duels gagnés (dernière mesure)
    for slug, entries in duels.items():
        cid_a, cid_b = pair(slug, candidats)
        appearances[cid_a] = appearances.get(cid_a, 0) + 1
        appearances[cid_b] = appearances.get(cid_b, 0) + 1
        latest = entries[0]["scores"]
        sa, sb = latest.get(cid_a, 0), latest.get(cid_b, 0)
        if sa > sb:
            wins[cid_a] = wins.get(cid_a, 0) + 1
        elif sb > sa:
            wins[cid_b] = wins.get(cid_b, 0) + 1
    if not wins:
        return None
    leader = max(wins, key=lambda c: wins[c])
    return leader, wins[leader], appearances[leader]


def phrases_synthese(duels, candidats, nom=None):
    """Deux premières phrases du chapeau : volume des duels testés, puis meneur sur
    l'ensemble des duels. Source unique du bloc second tour de l'accueil et de la
    FAQ. `nom(cid)` donne le nom affiché d'un candidat (nom court par défaut)."""
    if nom is None:
        def nom(cid):
            return nom_court(cid, candidats)
    n_duels = len(duels)
    n_mesures = sum(len(e) for e in duels.values())
    # Nombre de sondages distincts portant au moins un duel
    sondage_ids = set()
    for entries in duels.values():
        for e in entries:
            sondage_ids.add(e["terrain_fin"] + "|" + e["institut"])
    n_sondages_distincts = len(sondage_ids)

    meneur = meneur_des_duels(duels, candidats)

    phrases = []

    # Phrase 1 : volume
    if n_duels == 1:
        slug = list(duels.keys())[0]
        cid_a, cid_b = pair(slug, candidats)
        nom_a = nom(cid_a)
        nom_b = nom(cid_b)
        mes = "mesure" if n_mesures == 1 else "mesures"
        phrases.append(
            f"Un seul duel a été testé\u00a0: {nom_a} contre {nom_b}, "
            f"avec {n_mesures}\u00a0{mes}."
        )
    else:
        phrases.append(
            f"{n_duels}\u00a0duels de second tour testés dans "
            f"{n_sondages_distincts}\u00a0sondages, "
            f"pour un total de {n_mesures}\u00a0mesures."
        )

    # Phrase 2 : leader avec dénominateur explicite
    if meneur and n_duels > 1:
        leader_cid, nw, na = meneur
        nom_leader = nom(leader_cid)
        g = genre(leader_cid, candidats)
        e_accord = "e" if g == "f" else ""
        na_lettres = nombre_lettres(na)

        if nw == na:
            if na == 1:
                phrases.append(
                    f"{nom_leader} l\u2019emporte dans le seul duel "
                    f"où {('elle' if g == 'f' else 'il')} est testé{e_accord}."
                )
            else:
                phrases.append(
                    f"{nom_leader} l\u2019emporte dans les {na_lettres}\u00a0duels "
                    f"où {('elle' if g == 'f' else 'il')} est testé{e_accord}."
                )
        else:
            phrases.append(
                f"{nom_leader} l\u2019emporte dans "
                f"{nombre_lettres(nw)} des {na_lettres}\u00a0duels "
                f"où {('elle' if g == 'f' else 'il')} est testé{e_accord}."
            )

    return phrases


def generate_chapeau(duels, candidats):
    if not duels:
        return (
            '<p class="subtitle">'
            'Aucun duel de second tour n\u2019a été testé par les instituts.'
            '</p>'
        )

    n_duels = len(duels)

    # Duel le plus serré
    tightest_slug = None
    min_ecart = float("inf")
    for slug, entries in duels.items():
        cid_a, cid_b = pair(slug, candidats)
        latest = entries[0]["scores"]
        ecart = abs(latest.get(cid_a, 0) - latest.get(cid_b, 0))
        if ecart < min_ecart:
            min_ecart = ecart
            tightest_slug = slug

    # Inversions
    reversals = []
    for slug, entries in duels.items():
        if len(entries) < 2:
            continue
        cid_a, cid_b = pair(slug, candidats)
        first = entries[-1]["scores"]
        last = entries[0]["scores"]
        first_leader = cid_a if first.get(cid_a, 0) >= first.get(cid_b, 0) else cid_b
        last_leader = cid_a if last.get(cid_a, 0) >= last.get(cid_b, 0) else cid_b
        if first_leader != last_leader:
            reversals.append(slug)

    phrases = phrases_synthese(duels, candidats)
    # Accueil allégé : seule la phrase du meneur est gardée quand elle existe.
    if len(phrases) > 1:
        return f'<p class="subtitle">{phrases[1]}</p>'

    # Phrase 3 : inversion ou duel le plus serré
    if reversals and n_duels > 1:
        cid_a, cid_b = pair(reversals[0], candidats)
        nom_a = nom_court(cid_a, candidats)
        nom_b = nom_court(cid_b, candidats)
        # Qui menait d'abord, et qui mène maintenant
        first = duels[reversals[0]][-1]["scores"]
        last = duels[reversals[0]][0]["scores"]
        first_leader = nom_a if first.get(cid_a, 0) >= first.get(cid_b, 0) else nom_b
        last_leader = nom_a if last.get(cid_a, 0) >= last.get(cid_b, 0) else nom_b
        # Mois de la première et de la dernière mesure
        first_date = duels[reversals[0]][-1]["terrain_fin"]
        first_mois = time_tag(first_date[:7], MOIS[int(first_date.split("-")[1]) - 1])
        # Depuis quand le leader actuel mène-t-il sans interruption ?
        entries = duels[reversals[0]]
        streak_start = entries[0]["terrain_fin"]
        for e in entries[1:]:
            e_leader = cid_a if e["scores"].get(cid_a, 0) >= e["scores"].get(cid_b, 0) else cid_b
            current_leader_cid = cid_a if last.get(cid_a, 0) >= last.get(cid_b, 0) else cid_b
            if e_leader == current_leader_cid:
                streak_start = e["terrain_fin"]
            else:
                break
        streak_mois = time_tag(streak_start[:7], MOIS[int(streak_start.split("-")[1]) - 1])
        phrases.append(
            f"{first_leader} menait le duel {nom_a}\u00a0\u2013\u00a0{nom_b} "
            f"en {first_mois}\u00a0; {last_leader} l\u2019emporte dans toutes "
            f"les mesures depuis {streak_mois}."
        )
    elif tightest_slug and n_duels > 1:
        cid_a, cid_b = pair(tightest_slug, candidats)
        nom_a = nom_court(cid_a, candidats)
        nom_b = nom_court(cid_b, candidats)
        ecart_fmt = f"{min_ecart:.1f}".replace(".", ",")
        pts = "point" if min_ecart < 1.5 else "points"
        phrases.append(
            f"Le duel le plus serré oppose {nom_a} à {nom_b} "
            f"({ecart_fmt}\u00a0{pts} d\u2019écart)."
        )

    return f'<p class="subtitle">{" ".join(phrases)}</p>'


# ---------------------------------------------------------------------------
# Tableau des duels
# ---------------------------------------------------------------------------

HEADER_ROW = (
    '      <tr>'
    '<th scope="col">En t\u00eate</th>'
    '<th scope="col" class="t2-score-col" aria-label="Score du candidat en t\u00eate">Score</th>'
    '<th scope="col">Face \u00e0</th>'
    '<th scope="col" class="t2-score-col" aria-label="Score du candidat adverse">Score</th>'
    '<th scope="col">Sondages</th>'
    '<th scope="col">Derni\u00e8re mesure</th>'
    '</tr>'
)


def format_duel_row(slug, entries, candidats):
    """Génère une ligne <tr> pour un duel.

    Colonnes : En tête | Score | Face à | Score | Mesures | Dernière mesure.
    """
    cid_a, cid_b = pair(slug, candidats)
    latest = entries[0]
    sa = latest["scores"].get(cid_a, 0)
    sb = latest["scores"].get(cid_b, 0)

    # Vainqueur en premier (en cas d'égalité, conserver l'ordre de la clé)
    if sb > sa:
        cid_1, s1, cid_2, s2 = cid_b, sb, cid_a, sa
    else:
        cid_1, s1, cid_2, s2 = cid_a, sa, cid_b, sb

    nom_1 = html_mod.escape(nom_court(cid_1, candidats))
    nom_2 = html_mod.escape(nom_court(cid_2, candidats))
    # Nom du duel cliquable vers sa page, si elle existe (≥ SEUIL mesures)
    slug_page = page_duel(cid_a, cid_b)
    if slug_page:
        href = f"second-tour/{slug_page}.html"
        nom_1 = f'<a href="{href}">{nom_1}</a>'
        nom_2 = f'<a href="{href}">{nom_2}</a>'

    n = len(entries)
    date_str = time_tag(latest["terrain_fin"], fmt_date(latest["terrain_fin"]))
    institut = lien_institut(latest["institut"], charger_referentiel())

    return (
        f'      <tr>'
        f'<td>{nom_1}</td>'
        f'<td class="t2-score-cell">{fmt_pct(s1)}</td>'
        f'<td>{nom_2}</td>'
        f'<td class="t2-score-cell">{fmt_pct(s2)}</td>'
        f'<td>{n}</td>'
        f'<td>{date_str} ({institut})</td>'
        f'</tr>'
    )


def sorted_duel_slugs(duels):
    """Tri : date DESC, sondages DESC, clé interne ASC (stable)."""
    return sorted(
        duels.keys(),
        key=lambda s: (
            "".join(chr(255 - ord(c)) for c in duels[s][0]["terrain_fin"]),
            -len(duels[s]),
            s,
        ),
    )


def generate_table_section(duels, candidats):
    """Génère le duel principal (le plus récemment mesuré) en aperçu, et le
    tableau des autres duels, sans repli : generate_bloc les place sous
    « Voir les autres duels ». Renvoie (aperçu, autres)."""
    if not duels:
        return "", ""

    slugs = sorted_duel_slugs(duels)
    n_total = len(slugs)

    # Aperçu : le duel le plus récemment mesuré
    first_slug = slugs[0]
    preview_row = format_duel_row(first_slug, duels[first_slug], candidats)

    preview_table = (
        '    <table class="t2-table t2-duels">\n'
        f'{HEADER_ROW}\n'
        f'{preview_row}\n'
        '    </table>'
    )

    # Pli : les autres duels
    if n_total <= 1:
        return preview_table, ""

    rest_rows = []
    for slug in slugs[1:]:
        rest_rows.append(format_duel_row(slug, duels[slug], candidats))

    n_rest = n_total - 1
    if n_rest == 1:
        summary_text = "L\u2019autre duel testé"
    else:
        summary_text = f"Les {nombre_lettres(n_rest)} autres duels testés"

    fold_table = (
        '      <table class="t2-table t2-duels">\n'
        f'  {HEADER_ROW}\n'
        + "\n".join(rest_rows) + "\n"
        '      </table>'
    )

    autres = (
        f'      <p class="duels-libelle">{summary_text}</p>\n'
        f'{fold_table}'
    )

    return preview_table, autres


# ---------------------------------------------------------------------------
# Sélecteur de détail (hydraté par JS)
# ---------------------------------------------------------------------------

def generate_selector_html(duels_actifs):
    """`duels_actifs` : clés « a|b » (candidats triés) proposées par le sélecteur ;
    le JS écarte les autres duels, présents dans data/sondages.json mais périmés."""
    actifs = html_mod.escape(",".join(sorted(duels_actifs)), quote=True)
    return (
        f'    <div class="t2-selector" data-duels-actifs="{actifs}" style="margin-top:18px;">\n'
        '      <h3 style="font-family:var(--titre);font-size:18px;'
        'font-weight:600;margin-bottom:12px;">Explorer un duel</h3>\n'
        '      <div class="duel-select">\n'
        '        <label for="duel-cand1" style="color:var(--gris);">Candidat\u00a0:</label>\n'
        '        <select id="duel-cand1"></select>\n'
        '        <label for="duel-cand2" style="color:var(--gris);">contre\u00a0:</label>\n'
        '        <select id="duel-cand2"></select>\n'
        '      </div>\n'
        '      <div id="t2-content"></div>\n'
        '    </div>'
    )


# ---------------------------------------------------------------------------
# Assemblage et injection
# ---------------------------------------------------------------------------

def split_bardella_duels(duels, candidats):
    """Sépare les duels impliquant Bardella (prédécesseur RN) des duels actuels."""
    # Trouver les candidats qui ont un successeur (ex. bardella → le-pen)
    predecessors = set()
    for slug, c in candidats.items():
        pred = c.get("succede_a")
        if pred:
            predecessors.add(pred)

    current = {}
    bardella = {}
    for slug, entries in duels.items():
        cids = slug.split("-") if "-" in slug else []
        if any(c in predecessors for c in cids):
            bardella[slug] = entries
        else:
            current[slug] = entries
    return current, bardella


def generate_bardella_section(bardella_duels, candidats):
    """Tableau des duels Bardella et sa phrase d'explication, placés par
    generate_bloc sous « Voir les autres duels »."""
    if not bardella_duels:
        return ""

    # Période couverte
    all_dates = []
    for entries in bardella_duels.values():
        for e in entries:
            all_dates.append(e["terrain_fin"])
    all_dates.sort()
    first_mois = time_tag(all_dates[0][:7], MOIS[int(all_dates[0].split("-")[1]) - 1])
    last_mois = MOIS[int(all_dates[-1].split("-")[1]) - 1]
    first_annee = all_dates[0].split("-")[0]
    last_mois = time_tag(all_dates[-1][:7], f"{last_mois} {first_annee}")

    slugs = sorted_duel_slugs(bardella_duels)
    rows = []
    for slug in slugs:
        rows.append(format_duel_row(slug, bardella_duels[slug], candidats))

    table = (
        '      <table class="t2-table t2-duels">\n'
        f'  {HEADER_ROW}\n'
        + "\n".join(rows) + "\n"
        '      </table>'
    )

    return (
        f'      <p class="duels-libelle">Duels testés avec Jordan Bardella ({first_mois}\u00a0\u2013\u00a0{last_mois})</p>\n'
        f'      <p class="subtitle" style="font-size:13px;margin:0 0 6px;">Les instituts testaient alors Bardella comme candidat du RN. '
        f'Marine Le Pen l\u2019a remplacé à partir de <time datetime="2026-07">juillet 2026</time>.</p>\n'
        f'{table}'
    )


def duels_du_bloc(duels, candidats):
    """Duels que montre le bloc de l'accueil (aperçu, chapeau, sélecteur) : ni ceux
    du prédécesseur, ni ceux dont la dernière mesure est périmée
    (pages_second_tour.FRAICHEUR_JOURS). Source unique du bloc et de la FAQ."""
    current_duels, _ = split_bardella_duels(duels, candidats)
    frais = duels_frais(duels)
    return {s: e for s, e in current_duels.items() if s in frais}


def generate_bloc(duels, candidats):
    # Séparer les duels Bardella des duels actuels
    _, bardella_duels = split_bardella_duels(duels, candidats)
    # Critère de fraîcheur : un duel périmé sort de l'aperçu et du sélecteur ; la
    # section historique des duels du prédécesseur reste, avec sa phrase
    # d'explication, mais sans lien de page.
    frais = duels_frais(duels)
    current_duels = duels_du_bloc(duels, candidats)

    factual = generate_factual_text()
    chapeau = generate_chapeau(current_duels, candidats)
    apercu, autres = generate_table_section(current_duels, candidats)
    bardella_section = generate_bardella_section(bardella_duels, candidats)
    selector = generate_selector_html(
        "|".join(sorted(pair(slug, candidats))) for slug in frais)

    # Duel principal visible ; tous les autres duels repliés sous un seul lien,
    # présents dans le HTML servi (référencement).
    replie = "\n".join(x for x in (autres, bardella_section) if x)
    if replie:
        replie = (
            '    <details class="duels-repli">\n'
            '      <summary>Voir les autres duels</summary>\n'
            f'{replie}\n'
            '    </details>'
        )
    table_section = apercu
    return (
        '  <div class="bloc" id="second-tour">\n'
        '    <div class="section-label">Second tour</div>\n'
        '    <h2>Second tour de l\u2019élection présidentielle 2027</h2>\n'
        f'    {factual}\n'
        f'    {chapeau}\n'
        f'{table_section}\n'
        f'{replie}\n'
        f'{selector}\n'
        '    <p class="voir-tous-sondages" style="margin:18px 0 0;">'
        '<a href="second-tour/">Tous les duels de second tour \u2192</a></p>\n'
        '    <p style="margin:8px 0 0;"><a href="simulateur.html">Simulez le second tour \u2192</a></p>\n'
        '  </div>'
    )


def inject_into_index(html_bloc):
    content = INDEX_PATH.read_text(encoding="utf-8")
    try:
        i_begin = content.index(BEGIN_MARKER)
        i_end = content.index(END_MARKER) + len(END_MARKER)
    except ValueError:
        raise ValueError(
            f"Marqueurs {BEGIN_MARKER} / {END_MARKER} introuvables "
            f"dans {INDEX_PATH}"
        )
    new_content = (
        content[:i_begin]
        + BEGIN_MARKER + "\n"
        + html_bloc + "\n"
        + END_MARKER
        + content[i_end:]
    )
    INDEX_PATH.write_text(new_content, encoding="utf-8")


def main():
    config = load_config()
    duels, candidats = load_duels()
    html_bloc = generate_bloc(duels, candidats)
    inject_into_index(html_bloc)

    n = len(duels)
    m = sum(len(e) for e in duels.values())
    print(f"Bloc second-tour injecté : {n} duels, {m} sondages")


if __name__ == "__main__":
    main()
