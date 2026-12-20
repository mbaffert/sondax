"""Génère les pages statiques de second tour.

Lit data/sondages.json et data/candidats.json, produit :
- site/second-tour/index.html         page d'entrée listant tous les duels
- site/second-tour/{slug}.html        une page par duel « frais » (dernière mesure
                                      de moins de FRAICHEUR_JOURS jours)
- site/second-tour/{slug-inv}.html    redirection vers le slug canonique
"""

import datetime, json, pathlib, re, sys, html as html_mod

ROOT = pathlib.Path(__file__).resolve().parent.parent
SONDAGES_PATH = ROOT / "data" / "sondages.json"
CANDIDATS_PATH = ROOT / "data" / "candidats.json"
DEFAULT_OUT = ROOT / "site" / "second-tour"

TITRE_MAX = 60  # Google coupe vers 60 caractères (même règle que l'accueil et les pages candidat)
MOIS_COURTS_TITRE = ['janv.', 'fév.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août',
                     'sept.', 'oct.', 'nov.', 'déc.']

SEUIL = 5  # mesures à partir desquelles un duel a un graphique (et une carte sur l'index)

# Un duel n'a de page (ni de lien, ni de ligne dans le sélecteur de l'accueil) que
# si sa dernière mesure date de moins de FRAICHEUR_JOURS jours : un duel qu'aucun
# institut ne teste plus (candidat remplacé, retiré…) sort du site tout seul.
FRAICHEUR_JOURS = 120
BASE_URL = "https://sondax.fr"

sys.path.insert(0, str(ROOT / "scripts"))
from instituts import charger_referentiel, lien_institut
from balise_time import time_tag
from site_template import head_commun
from sondages_io import charger as charger_sondages

# ---------------------------------------------------------------------------
# Données
# ---------------------------------------------------------------------------

def duel_slug(cid_a, cid_b):
    """Slug canonique d'un duel : les deux identifiants triés, joints par « - »."""
    return "-".join(sorted((cid_a, cid_b)))


def duel_frais(entries, aujourdhui=None):
    """Vrai si la mesure la plus récente du duel a moins de FRAICHEUR_JOURS jours."""
    aujourdhui = aujourdhui or datetime.date.today()
    derniere = max(datetime.date.fromisoformat(e["terrain_fin"]) for e in entries)
    return (aujourdhui - derniere).days < FRAICHEUR_JOURS


def duels_frais(duels, aujourdhui=None):
    """Sous-ensemble de `duels` (slug → mesures) qui a une page."""
    return {slug: entries for slug, entries in duels.items()
            if duel_frais(entries, aujourdhui)}


def page_duel(cid_a, cid_b, out_dir=DEFAULT_OUT):
    """Slug du duel si sa page existe (duel frais, déjà générée), sinon None."""
    slug = duel_slug(cid_a, cid_b)
    return slug if (out_dir / f"{slug}.html").exists() else None


def load_duels():
    sondages = charger_sondages(SONDAGES_PATH)
    candidats = json.loads(CANDIDATS_PATH.read_text())

    duels = {}  # "a-b" → [{"institut", "terrain_fin", "terrain_debut", "echantillon", "url_source", "scores"}]
    for s in sondages:
        for h in s["hypotheses"]:
            if h["tour"] != 2 or len(h["scores"]) != 2:
                continue
            slug = duel_slug(*h["scores"].keys())
            entry = {
                "institut": s["institut"],
                "terrain_debut": s["terrain_debut"],
                "terrain_fin": s["terrain_fin"],
                "echantillon": s["echantillon"],
                "url_source": s.get("url_source"),
                "scores": h["scores"],
            }
            duels.setdefault(slug, []).append(entry)

    # Trier chaque duel par date décroissante
    for entries in duels.values():
        entries.sort(key=lambda e: e["terrain_fin"], reverse=True)

    return duels, candidats


def nom_court(cid, candidats):
    c = candidats.get(cid)
    return c["nom"] if c else cid


def couleur(cid, candidats):
    c = candidats.get(cid)
    return c["couleur"] if c and "couleur" in c else "#888"


def fmt_date(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def fmt_pct(v):
    return f"{v:.1f}".replace(".", ",") + "\u00a0%"


MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def jour_mois(iso, annee=True):
    """'2026-09-01' → '1er septembre 2026'"""
    y, m, d = iso.split("-")
    jour = "1er" if int(d) == 1 else str(int(d))
    return f"{jour} {MOIS[int(m) - 1]}" + (f" {y}" if annee else "")


def terrain_court(debut, fin):
    """'22–24 septembre 2026', '28 août–3 septembre 2026', '24 septembre 2026',
    chaque borne dans une balise <time>."""
    fin_t = time_tag(fin, jour_mois(fin))
    if not debut or debut == fin:
        return fin_t
    if debut[:4] != fin[:4]:
        texte_debut = jour_mois(debut)
    elif debut[:7] != fin[:7]:
        texte_debut = jour_mois(debut, annee=False)
    else:
        texte_debut = jour_mois(debut).split(" ")[0]
    return f"{time_tag(debut, texte_debut)}\u2013{fin_t}"


def fmt_score(v):
    """57.0 → '57 %', 57.5 → '57,5 %'"""
    v = round(v, 1)
    txt = str(int(v)) if v == int(v) else f"{v:.1f}".replace(".", ",")
    return f"{txt}\u00a0%"


def phrase_dernier_sondage(entries, cid_a, cid_b, candidats):
    """« Dans le dernier sondage (Harris, 22–24 septembre 2026), Le Pen obtient
    57 % contre 43 % pour Philippe. » — vainqueur en premier ; « le seul
    sondage » quand le duel n'a été mesuré qu'une fois."""
    e = entries[0]
    sa, sb = e["scores"][cid_a], e["scores"][cid_b]
    if sb > sa:
        cid_a, cid_b, sa, sb = cid_b, cid_a, sb, sa
    nom_a = html_mod.escape(nom_court(cid_a, candidats))
    nom_b = html_mod.escape(nom_court(cid_b, candidats))
    quel = "le dernier sondage" if len(entries) > 1 else "le seul sondage publié"
    source = f"{html_mod.escape(e['institut'])}, {terrain_court(e['terrain_debut'], e['terrain_fin'])}"
    if sa == sb:
        feminin = all(candidats.get(c, {}).get("genre") == "f" for c in (cid_a, cid_b))
        resultat = f"{nom_a} et {nom_b} obtiennent {'chacune' if feminin else 'chacun'} {fmt_score(sa)}"
    else:
        resultat = f"{nom_a} obtient {fmt_score(sa)} contre {fmt_score(sb)} pour {nom_b}"
    return f"Dans {quel} ({source}), {resultat}."


def date_titre(iso):
    """'2026-12-17' → '17 déc.'"""
    y, m, d = iso.split("-")
    return f"{int(d)}{'er' if int(d) == 1 else ''} {MOIS_COURTS_TITRE[int(m) - 1]}"


def score_titre(v):
    """57.0 → '57 %', 57.5 → '57,5 %' (espace simple : texte brut du <title>)."""
    return fmt_score(v).replace("\u00a0", " ")


def titre_duel(entries, cid_a, cid_b, candidats):
    """<title> d'une page de duel, texte brut. Les scores du dernier sondage y
    figurent, vainqueur en premier (« Sondage second tour 2027 : Le Pen 66 % –
    Mélenchon 34 % (Harris, 17 déc.) »), pour que le résultat de recherche dise
    d'emblée le rapport de force ; on garde le premier gabarit qui tient en
    TITRE_MAX. En veille électorale (loi de 1977) : l'ancien titre sans chiffre."""
    import veille
    nom_a, nom_b = nom_court(cid_a, candidats), nom_court(cid_b, candidats)
    sans_chiffre = f"Sondages second tour 2027 : {nom_a} – {nom_b} — sondax.fr"
    if not entries or veille.en_veille():
        return sans_chiffre
    e = entries[0]
    sa, sb = e["scores"][cid_a], e["scores"][cid_b]
    if sb > sa:
        nom_a, nom_b, sa, sb = nom_b, nom_a, sb, sa
    duel = f"{nom_a} {score_titre(sa)} – {nom_b} {score_titre(sb)}"
    date = date_titre(e["terrain_fin"])
    essais = [f"Sondage second tour 2027 : {duel} ({e['institut']}, {date})",
              f"Sondage second tour 2027 : {duel} ({date})",
              f"Sondage second tour 2027 : {duel}",
              f"Second tour 2027 : {duel} ({date})",
              f"Second tour 2027 : {duel}"]
    return next((t for t in essais if len(t) <= TITRE_MAX), essais[-1])


def titre_index(duels, candidats):
    """<title> de /second-tour/ : le duel le plus testé (puis le plus récent),
    avec ses scores, s'il tient en TITRE_MAX ; sinon l'ancien titre."""
    import veille
    defaut = "Sondages second tour présidentielle 2027 — sondax.fr"
    if not duels or veille.en_veille():
        return defaut
    slug = max(duels, key=lambda s: (len(duels[s]), duels[s][0]["terrain_fin"]))
    cid_a, cid_b = find_pair_from_slug(slug, candidats)
    e = duels[slug][0]
    sa, sb = e["scores"][cid_a], e["scores"][cid_b]
    nom_a, nom_b = nom_court(cid_a, candidats), nom_court(cid_b, candidats)
    if sb > sa:
        nom_a, nom_b, sa, sb = nom_b, nom_a, sb, sa
    duel = f"{nom_a} {score_titre(sa)} – {nom_b} {score_titre(sb)}"
    essais = [f"Sondages second tour 2027 : {duel} et autres duels",
              f"Sondages second tour 2027 : {duel}"]
    return next((t for t in essais if len(t) <= TITRE_MAX), defaut)


# ---------------------------------------------------------------------------
# Templates HTML
# ---------------------------------------------------------------------------

def header(title_text, depth=1):
    prefix = "../" * depth
    return f"""\
<div id="site-header" class="sh"></div>
<script defer src="{prefix}assets/header-data.js"></script>
<script defer src="{prefix}assets/header.js?v=10"></script>"""


def footer(depth=1):
    prefix = "../" * depth
    return f"""\
<footer class="site-footer">
  <div class="footer-inner">
    <div>
      <div style="margin-bottom:10px;">
        <img src="{prefix}assets/logo-sondax-blanc.svg" alt="Sondax" width="71" height="22" style="height:22px;">
      </div>
    </div>
    <div>
      <div class="footer-col-title">Données</div>
      <div style="display:flex;flex-direction:column;gap:5px;">
        <a href="https://fr.wikipedia.org/wiki/Liste_de_sondages_sur_l%27%C3%A9lection_pr%C3%A9sidentielle_fran%C3%A7aise_de_2027" target="_blank">Sondages · Wikipédia (CC BY-SA 4.0)</a>
        Cotes · Polymarket
      </div>
    </div>
    <div>
      <div class="footer-col-title">Le site</div>
      <div style="display:flex;flex-direction:column;gap:5px;">
        <a href="{prefix}methodologie.html">Méthode</a>
        <a href="{prefix}sondages.html">Tous les sondages</a>
        <a href="{prefix}second-tour/">Second tour</a>
        <a href="{prefix}donnees.html">Données</a>
        <a href="{prefix}a-propos.html">À propos</a>
      </div>
    </div>
    <div>
      <div id="footer-run"></div>
      <div><a href="mailto:contact@sondax.fr">Contact</a></div>
      <div>Hébergeur · <a href="https://pages.github.com" target="_blank">GitHub Pages</a></div>
    </div>
  </div>
</footer>"""


CSS = """\
  :root {
    --bleu-vif: #0A62DC;
    --bleu-nuit: #0B2E6F;
    --fond: #F7F8F5;
    --texte: #202632;
    --gris: #66707D;
    --titre: 'Space Grotesk', system-ui, sans-serif;
    --corps: 'IBM Plex Sans', system-ui, sans-serif;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: var(--corps); background: var(--fond); color: var(--texte); font-size: 15px; line-height: 1.5; }
  a { color: var(--bleu-vif); text-decoration: none; }
  a:hover { color: var(--bleu-nuit); text-decoration: underline; }

  main { max-width: 1180px; margin: 0 auto; padding: 26px 28px 40px; }

  footer.site-footer { background: var(--bleu-nuit); color: rgba(255,255,255,0.72); padding: 34px 28px 26px; font-size: 13px; }
  footer.site-footer .footer-inner { max-width: 1180px; margin: 0 auto; display: grid;
    grid-template-columns: 1.2fr 1fr 1fr 1fr; gap: 16px 32px; }
  footer.site-footer .footer-col-title { color: #fff; font-weight: 600; margin-bottom: 9px; font-size: 12.5px; }
  footer.site-footer a { color: rgba(255,255,255,0.72); text-decoration: none; }
  footer.site-footer a:hover { color: #fff; text-decoration: none; }
  footer.site-footer a[href^="mailto:"] { display: inline-block; padding: 2px 0; }
  footer.site-footer .disclaimer { font-size: 12.5px; line-height: 1.6; }
  @media (max-width: 900px) {
    footer.site-footer { padding: 24px 16px; }
    footer.site-footer .footer-inner { grid-template-columns: 1fr; gap: 20px; }
  }

  h1 { font-family: var(--titre); font-size: 1.8em; font-weight: 700; letter-spacing: -0.02em; margin-bottom: 0.3em; }
  h2 { font-family: var(--titre); font-size: 1.3em; font-weight: 700; margin: 1.5em 0 0.5em; }
  .subtitle { font-size: 14px; color: var(--gris); margin-bottom: 1.5em; }
  .phrase-duel { margin: -1em 0 1.5em; }

  .chart-wrap { position: relative; width: 100%; height: 420px; margin-bottom: 1.5em; }

  .t2-table { border-collapse: collapse; width: 100%; font-size: 14px; margin-top: 0.5em; margin-bottom: 1.5em; }
  .t2-table th, .t2-table td { border-bottom: 1px solid #EEF0EC; padding: 10px 12px; text-align: left; }
  .t2-table th { font-family: var(--mono, 'IBM Plex Mono', monospace); font-weight: 600; font-size: 11px;
    letter-spacing: .06em; text-transform: uppercase; color: var(--gris); }
  .t2-table td { font-variant-numeric: tabular-nums; }
  .t2-table a { color: var(--bleu-vif); text-decoration: none; }

  .duel-card { display: block; background: #fff; border: 1px solid #E3E5E0; border-radius: 12px;
    padding: 18px 22px; margin-bottom: 10px; text-decoration: none; color: var(--texte);
    transition: box-shadow 0.15s; }
  .duel-card:hover { box-shadow: 0 2px 8px rgba(32,38,50,0.1); text-decoration: none; }
  .duel-card .duel-noms { font-family: var(--titre); font-size: 1.1em; font-weight: 600; }
  .duel-card .duel-count { font-size: 13px; color: var(--gris); margin-top: 2px; }

  .bloc-faq { background: #fff; border: 1px solid #E3E5E0; border-radius: 12px;
    padding: 6px 22px 14px; margin-top: 1.5em; }
  .bloc-faq h2 { margin-top: 0.8em; }
  .bloc-faq details { margin-top: 12px; }
  .bloc-faq summary { cursor: pointer; font-size: 13.5px; font-weight: 500;
    color: var(--bleu-vif); padding: 8px 0; list-style: none; }
  .bloc-faq summary::-webkit-details-marker { display: none; }
  .bloc-faq summary::before { content: '▸ '; }
  .bloc-faq details[open] summary::before { content: '▾ '; }
  .bloc-faq details p { margin: 0 0 10px 18px; }

  @media (max-width: 600px) {
    main { padding: 14px 12px 30px; }
    .chart-wrap { height: 300px; }
  }"""


HEAD_COMMON = """\
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48">
<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="/icon-512.png">
{polices}
<link rel="stylesheet" href="{prefix}assets/header.css?v=6">
<script data-goatcounter="https://sondax.goatcounter.com/count"
        async src="//gc.zgo.at/count.js"></script>
<script defer src="https://cloud.umami.is/script.js" data-website-id="205c9a15-ea11-4c8f-a575-e932120d1306"></script>
<script defer src="{prefix}assets/premiere-visite.js"></script>"""


# ---------------------------------------------------------------------------
# Génération des pages de duel
# ---------------------------------------------------------------------------

def render_table_html(entries, cid_a, cid_b, candidats):
    referentiel = charger_referentiel()
    rows = []
    for e in entries:
        ech = f'{round(e["echantillon"]):,}'.replace(",", "\u202f") if e["echantillon"] else "—"
        source = f'<a href="{html_mod.escape(e["url_source"])}" target="_blank">Notice</a>' if e["url_source"] else "—"
        rows.append(
            f"<tr><td>{lien_institut(e['institut'], referentiel, '../')}</td>"
            f"<td>{time_tag(e['terrain_debut'], fmt_date(e['terrain_debut']))} → "
            f"{time_tag(e['terrain_fin'], fmt_date(e['terrain_fin']))}</td>"
            f"<td>{ech}</td>"
            f"<td>{fmt_pct(e['scores'][cid_a])}</td>"
            f"<td>{fmt_pct(e['scores'][cid_b])}</td>"
            f"<td>{source}</td></tr>"
        )
    nom_a = html_mod.escape(nom_court(cid_a, candidats))
    nom_b = html_mod.escape(nom_court(cid_b, candidats))
    return (
        f'<table class="t2-table"><tr><th>Institut</th><th>Terrain</th>'
        f"<th>Échantillon</th><th>{nom_a}</th><th>{nom_b}</th><th>Source</th></tr>\n"
        + "\n".join(rows)
        + "\n</table>"
    )


def chart_js(entries, cid_a, cid_b, candidats):
    """JS pour dessiner le graphique Chart.js du duel (même rendu que l'accueil :
    points bruts pâles, courbe de tendance, nom et score au bout de la courbe)."""
    sorted_entries = sorted(entries, key=lambda e: e["terrain_fin"])
    pts = json.dumps([
        {"d": e["terrain_fin"], "a": e["scores"][cid_a], "b": e["scores"][cid_b],
         "i": e.get("institut", "")}
        for e in sorted_entries
    ], ensure_ascii=False)
    nom_a = json.dumps(nom_court(cid_a, candidats), ensure_ascii=False)
    nom_b = json.dumps(nom_court(cid_b, candidats), ensure_ascii=False)
    col_a = json.dumps(couleur(cid_a, candidats))
    col_b = json.dumps(couleur(cid_b, candidats))

    ecart = max(abs(v - 50) for e in sorted_entries for v in (e["scores"][cid_a], e["scores"][cid_b]))
    demi = max(5, -(-int(ecart + 1) // 5) * 5)

    js = """\
<script src="https://cdn.jsdelivr.net/npm/chart.js@4/dist/chart.umd.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-adapter-date-fns@3/dist/chartjs-adapter-date-fns.bundle.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/date-fns@3/locale/fr/cdn.min.js"></script>
<script src="../assets/end-labels.js?v=1"></script>
<script>
(function() {
  var PTS = __PTS__;
  var mobile = window.innerWidth < 600;
  function parseD(s) { var p = s.split('-').map(Number); return new Date(p[0], p[1]-1, p[2]); }
  function pct(v) { return v.toFixed(1).replace('.', ',') + '\\u00a0%'; }
  function brut(k) { return PTS.map(function(p) { return { x: parseD(p.d), y: p[k], i: p.i, d: p.d }; }); }
  // Tendance : moyenne des mesures des 30 jours précédents (au moins les 3 dernières)
  function tendance(pts) {
    var F = 30 * 86400000, out = [], vues = {};
    pts.forEach(function(p) {
      var t = +p.x; if (vues[t]) return; vues[t] = 1;
      var avant = pts.filter(function(q) { return +q.x <= t; });
      var fen = avant.filter(function(q) { return +q.x > t - F; });
      if (fen.length < 3) fen = avant.slice(-3);
      var m = fen.reduce(function(s, q) { return s + q.y; }, 0) / fen.length;
      out.push({ x: t, y: Math.round(m * 10) / 10 });
    });
    return out;
  }
  function courbe(nom, col, pts) {
    var d = tendance(pts);
    return { label: nom, data: d, borderColor: col, borderWidth: mobile ? 2.8 : 2.5,
      pointRadius: 0, pointHoverRadius: 0, tension: 0.35, cubicInterpolationMode: 'monotone',
      fill: false, _label: nom + ' ' + pct(d[d.length - 1].y) };
  }
  function points(nom, col, pts) {
    return { label: nom, data: pts, showLine: false, backgroundColor: col + '55',
      borderWidth: 0, pointRadius: mobile ? 2.5 : 3, pointHoverRadius: 5, _isBrut: true };
  }
  var A = brut('a'), B = brut('b');
  var ligne50 = {
    id: 'ligne50',
    beforeDatasetsDraw: function(chart) {
      var y = chart.scales.y.getPixelForValue(50), ctx = chart.ctx, a = chart.chartArea;
      ctx.save(); ctx.strokeStyle = 'rgba(32,38,50,0.35)'; ctx.lineWidth = 1;
      ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.moveTo(a.left, y); ctx.lineTo(a.right, y);
      ctx.stroke(); ctx.restore();
    }
  };
  var tickCol = mobile ? '#b0b5bc' : '#9aa2ac', gridCol = mobile ? '#f0f1ed' : '#edeee9';
  var locale = window.dateFns && window.dateFns.locale && window.dateFns.locale.fr;
  new Chart(document.getElementById('chart-duel'), {
    type: 'line',
    data: { datasets: [
      points(__NOM_A__, __COL_A__, A), points(__NOM_B__, __COL_B__, B),
      courbe(__NOM_A__, __COL_A__, A), courbe(__NOM_B__, __COL_B__, B)
    ] },
    plugins: [ligne50, SondaxEndLabels.plugin],
    options: {
      responsive: true, maintainAspectRatio: false,
      layout: { padding: SondaxEndLabels.padding({ top: 4 }) },
      interaction: { mode: 'nearest', intersect: true },
      scales: {
        x: { type: 'time', time: { unit: 'month', displayFormats: { month: 'MMM yyyy' }, tooltipFormat: 'd MMMM yyyy' },
             adapters: { date: { locale: locale } },
             ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: mobile ? 5 : 9, color: tickCol, font: { size: mobile ? 10 : 11 } },
             grid: { color: gridCol } },
        y: { min: __YMIN__, max: __YMAX__, border: { display: false },
             ticks: { stepSize: 5, callback: function(v) { return v + '\\u00a0%'; }, color: tickCol, font: { size: mobile ? 10 : 11 } },
             grid: { color: gridCol } }
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          filter: function(item) { return item.dataset._isBrut; },
          callbacks: {
            title: function(items) { var r = items[0].raw, d = r.d.split('-'); return r.i + ' \\u00b7 ' + d[2] + '/' + d[1] + '/' + d[0]; },
            label: function(ctx) { return ctx.dataset.label + '\\u00a0: ' + pct(ctx.parsed.y); }
          }
        }
      }
    }
  });
})();
</script>"""
    return (js.replace("__PTS__", pts)
              .replace("__NOM_A__", nom_a).replace("__NOM_B__", nom_b)
              .replace("__COL_A__", col_a).replace("__COL_B__", col_b)
              .replace("__YMIN__", str(50 - demi)).replace("__YMAX__", str(50 + demi)))


def generate_duel_page(slug, entries, candidats, out_dir):
    pair = slug.split("-", 1)
    # Re-split properly: the slug is two candidate keys joined by '-', but keys themselves
    # can contain '-' (e.g. le-pen, dupont-aignan). We need to find the split point.
    cid_a, cid_b = find_pair_from_slug(slug, candidats)

    nom_a = nom_court(cid_a, candidats)
    nom_b = nom_court(cid_b, candidats)
    title = f"Sondages second tour 2027 : {nom_a} – {nom_b}"   # H1 et fil d'Ariane
    e = entries[0]
    title_seo = titre_duel(entries, cid_a, cid_b, candidats)
    terrain = re.sub(r"<[^>]+>", "", terrain_court(e["terrain_debut"], e["terrain_fin"]))
    description = (f"Dernier sondage\u00a0: {e['institut']}, {terrain}, "
                   f"{nom_a} {fmt_score(e['scores'][cid_a])} – {nom_b} {fmt_score(e['scores'][cid_b])}. "
                   f"Tous les sondages du duel {nom_a} – {nom_b} pour le second tour de la présidentielle 2027. Courbe et tableau.")
    canonical = f"{BASE_URL}/second-tour/{slug}.html"
    prefix = "../"
    import build_faq                       # importé ici : build_faq importe ce module
    faq = build_faq.bloc_page("duel", f"sur le duel {nom_a} – {nom_b}", {
        "slug": slug, "cid_a": cid_a, "cid_b": cid_b, "entries": entries, "candidats": candidats})

    # Graphique seulement si >= SEUIL mesures (SPEC §5)
    if len(entries) >= SEUIL:
        chart_section = (
            f'  <div class="chart-wrap"><canvas id="chart-duel"></canvas></div>\n'
            f'  <h2>Tous les sondages</h2>\n'
        )
        chart_script = chart_js(entries, cid_a, cid_b, candidats)
    else:
        chart_section = ""
        chart_script = ""

    page = f"""\
<!DOCTYPE html>
<html lang="fr">
<head>
{HEAD_COMMON.format(prefix=prefix, polices=head_commun(prefix))}
<title>{html_mod.escape(title_seo)}</title>
<meta name="description" content="{html_mod.escape(description)}">
<link rel="canonical" href="{canonical}">
<style>
{CSS}
</style>
</head>
<body>

{header("Second tour 2027", depth=1)}

<main>
  <div class="fil" style="font-family:var(--mono);font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--gris);padding:0 0 18px;">
    <a href="/" style="color:inherit">Sondax</a> › <a href="./" style="color:inherit">Second tour</a> › {html_mod.escape(nom_a)} – {html_mod.escape(nom_b)}
  </div>
  <h1>{html_mod.escape(title)}</h1>
  <p class="subtitle">{len(entries)} sondage{"s" if len(entries) > 1 else ""} · Dernier : {time_tag(entries[0]["terrain_fin"], fmt_date(entries[0]["terrain_fin"]))}</p>
  <p class="phrase-duel">{phrase_dernier_sondage(entries, cid_a, cid_b, candidats)}</p>

{chart_section}
  {render_table_html(entries, cid_a, cid_b, candidats)}
{faq}
</main>

{footer(depth=1)}

{chart_script}

</body>
</html>
"""
    (out_dir / f"{slug}.html").write_text(page, encoding="utf-8")

    # Redirection pour le slug inversé
    slug_inv = f"{cid_b}-{cid_a}"
    if slug_inv != slug:
        redir = f"""\
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>Redirection</title>
<link rel="canonical" href="{canonical}">
<meta http-equiv="refresh" content="0;url={slug}.html">
</head>
<body>
<p>Redirection vers <a href="{slug}.html">{html_mod.escape(title)}</a>.</p>
</body>
</html>
"""
        (out_dir / f"{slug_inv}.html").write_text(redir, encoding="utf-8")


def find_pair_from_slug(slug, candidats):
    """Retrouve la paire (cid_a, cid_b) à partir du slug canonique."""
    # Les clés candidats peuvent contenir des tirets, on teste toutes les coupures
    for i in range(1, len(slug)):
        if slug[i - 1] == "-":
            continue
        if slug[i] != "-":
            continue
        a, b = slug[:i], slug[i + 1:]
        if a in candidats and b in candidats:
            return a, b
    raise ValueError(f"Impossible de découper le slug '{slug}' en deux candidats")


# ---------------------------------------------------------------------------
# Page d'entrée
# ---------------------------------------------------------------------------

def generate_index_page(duels, candidats, out_dir):
    prefix = "../"
    above = []  # (slug, entries) — ≥ SEUIL mesures
    below = []  # (slug, entries) — < SEUIL mesures

    for slug in sorted(duels, key=lambda s: -len(duels[s])):
        if len(duels[slug]) >= SEUIL:
            above.append((slug, duels[slug]))
        else:
            below.append((slug, duels[slug]))

    # Cartes des duels avec pages dédiées
    cards_html = ""
    for slug, entries in above:
        cid_a, cid_b = find_pair_from_slug(slug, candidats)
        nom_a = html_mod.escape(nom_court(cid_a, candidats))
        nom_b = html_mod.escape(nom_court(cid_b, candidats))
        n = len(entries)
        cards_html += (
            f'  <a class="duel-card" href="{slug}.html">\n'
            f'    <div class="duel-noms">{nom_a} – {nom_b}</div>\n'
            f'    <div class="duel-count">{n} sondage{"s" if n > 1 else ""} · '
            f'Dernier : {time_tag(entries[0]["terrain_fin"], fmt_date(entries[0]["terrain_fin"]))}</div>\n'
            f'  </a>\n'
        )

    # Tableaux des duels sous le seuil
    tables_html = ""
    for slug, entries in below:
        cid_a, cid_b = find_pair_from_slug(slug, candidats)
        nom_a = html_mod.escape(nom_court(cid_a, candidats))
        nom_b = html_mod.escape(nom_court(cid_b, candidats))
        n = len(entries)
        # Chaque duel frais a sa page : le titre y mène (maillage interne)
        tables_html += (f'<h2><a href="{slug}.html">{nom_a} – {nom_b}</a> '
                        f'({n} sondage{"s" if n > 1 else ""})</h2>\n')
        tables_html += render_table_html(entries, cid_a, cid_b, candidats) + "\n"

    canonical = f"{BASE_URL}/second-tour/"

    page = f"""\
<!DOCTYPE html>
<html lang="fr">
<head>
{HEAD_COMMON.format(prefix=prefix, polices=head_commun(prefix))}
<title>{html_mod.escape(titre_index(duels, candidats))}</title>
<meta name="description" content="Tous les duels de second tour testés par les sondages de la présidentielle 2027 : courbes, tableaux par institut et sources. Mis à jour chaque jour.">
<link rel="canonical" href="{canonical}">
<style>
{CSS}
</style>
</head>
<body>

{header("Second tour 2027", depth=1)}

<main>
  <h1>Sondages de second tour de la présidentielle 2027</h1>
  <p class="subtitle">Tous les duels testés pour la présidentielle 2027.</p>

{cards_html}
{f'<h2>Autres duels testés</h2>' if tables_html else ''}
{tables_html}
</main>

{footer(depth=1)}

</body>
</html>
"""
    (out_dir / "index.html").write_text(page, encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    out_dir = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    out_dir.mkdir(parents=True, exist_ok=True)

    # Nettoyer les pages précédemment générées
    for f in out_dir.glob("*.html"):
        f.unlink()

    duels, candidats = load_duels()

    publies = duels_frais(duels)
    perimes = sorted(set(duels) - set(publies))
    print(f"{len(duels)} duels trouvés, {len(perimes)} sans page "
          f"(dernière mesure de {FRAICHEUR_JOURS} jours ou plus) : {', '.join(perimes) or '—'}")
    duels = publies

    generate_index_page(duels, candidats, out_dir)
    print(f"Page d'entrée : {out_dir / 'index.html'}")

    # Pages de duel individuelles
    n_pages = 0
    for slug, entries in duels.items():
        generate_duel_page(slug, entries, candidats, out_dir)
        n_pages += 1

    print(f"{n_pages} pages générées")


if __name__ == "__main__":
    main()
