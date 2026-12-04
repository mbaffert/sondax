#!/usr/bin/env python3
"""Génère une page HTML par candidat dans site/<slug>.html.

Utilise generer.py (fonction page()) avec les données de :
- data/derived/series-t1.json (séries lissées + points bruts)
- data/candidats.json (couleurs, slugs)
- data/croisements.json
- scripts/bios.json (fiches biographiques)
- data/photos.json (portraits)
- data/sondages.json (duels de second tour, via pages_second_tour.load_duels,
  même source que la home et les pages /second-tour/)

generer.page() renvoie un document HTML autonome. Ce script en extrait
le contenu <main> et les balises SEO du <head>, puis les injecte dans
le gabarit du site (header, footer, feuille de style du site).
"""

import json, pathlib, datetime, re

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
SITE = ROOT / "site"

import sys, html as html_mod
sys.path.insert(0, str(SCRIPTS))
import build_faq
import generer
from balise_time import time_tag
from site_template import head_commun
from instituts import charger_referentiel, lien_institut, est_notice
from sondages_io import charger as charger_sondages
import surete_choix

# ---------- chargement ----------

series_data = json.loads((ROOT / "data" / "derived" / "series-t1.json").read_text())
candidats = json.loads((ROOT / "data" / "candidats.json").read_text())
bios = json.loads((SCRIPTS / "bios.json").read_text())
croisements_raw = json.loads((ROOT / "data" / "croisements.json").read_text())
photos_meta = json.loads((ROOT / "data" / "photos.json").read_text())


def duels_pour_generer():
    """Duels de sondages.json au format de generer.py : clé « a|b » triée,
    mesures en ordre chronologique [{d, inst, n, s}]. La clé est tirée des
    scores (les identifiants peuvent contenir « - », donc pas du slug « a-b »)."""
    from pages_second_tour import load_duels
    res = {}
    for entries in load_duels()[0].values():
        cle = "|".join(sorted(entries[0]["scores"]))
        res[cle] = [{"d": e["terrain_fin"], "inst": e["institut"],
                     "n": e["echantillon"], "s": e["scores"]}
                    for e in sorted(entries, key=lambda e: e["terrain_fin"])]
    return res


duels = duels_pour_generer()

MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
           "septembre", "octobre", "novembre", "décembre"]

# Duels face à Jordan Bardella (testé par les instituts de mars à mai 2026,
# avant que Marine Le Pen ne redevienne la candidate du RN) : écartés des pages
# candidat, où ils côtoieraient des mesures bien plus récentes. Ils restent sur
# la home et sur les pages /second-tour/.
ADVERSAIRES_EXCLUS = {"bardella"}
duels = {cle: v for cle, v in duels.items()
         if not ADVERSAIRES_EXCLUS & set(cle.split("|"))}

# ---------- noms et pages ----------
noms = {slug: c.get("nom", slug) for slug, c in candidats.items()}
pages = {slug: fiche["nom"] for slug, fiche in bios.items()}

# ---------- photos & crédits ----------

for slug, info in photos_meta.items():
    generer.PHOTOS[slug] = info["fichier"]
    generer.CREDITS[slug] = {
        "auteur": info["auteur"],
        "licence": info["licence"],
        "page": info["source"],
    }

# ---------- croisements ----------
# generer.py attend l'hypothèse correspondant à HYP_CROIS
crois = croisements_raw.get(generer.HYP_CROIS, {})

date_fin = series_data["date_fin"]

# Score de référence : scores d'ensemble du sondage dont viennent les
# croisements (et non la moyenne Sondax, qui mélange d'autres instituts).
source_id = croisements_raw.get("_source")
if not source_id:
    sys.exit("croisements.json : clé \"_source\" absente (identifiant du sondage des croisements)")
sondages = charger_sondages(ROOT / "data" / "sondages.json")
sondage = next((s for s in sondages if s["id"] == source_id), None)
if sondage is None:
    sys.exit(f"croisements.json : sondage source « {source_id} » introuvable dans data/sondages.json")
cands_crois = {cid for dim, groupes in crois.items() if not dim.startswith("_")
               for scores in groupes.values() for cid in scores}
hyps = [h for h in sondage["hypotheses"]
        if h.get("tour") == 1 and cands_crois <= set(h["candidats"])]
if len(hyps) != 1:
    sys.exit(f"sondage « {source_id} » : {len(hyps)} hypothèse(s) de premier tour contenant "
             f"les candidats des croisements « {generer.HYP_CROIS} » "
             f"({', '.join(sorted(cands_crois))}), une seule attendue")
crois["_national"] = dict(hyps[0]["scores"])

# ---------- séries et bruts par candidat ----------

def serie_et_bruts(cid):
    """Retourne (serie, bruts, n_sondages) pour un candidat."""
    # Série lissée : [(date_iso, valeur)]
    raw_serie = series_data["series"].get(cid, [])
    serie = [(p["d"], p["v"]) for p in raw_serie if p["v"] is not None]

    # Points bruts : [(date_iso, score)]
    bruts = []
    for pb in series_data["points_bruts"]:
        if cid in pb["scores"]:
            bruts.append((pb["d"], pb["scores"][cid]))

    # Nombre de sondages dans la fenêtre de 30 jours
    fin = datetime.date.fromisoformat(date_fin)
    debut = fin - datetime.timedelta(days=30)
    n = sum(1 for pb in series_data["points_bruts"]
            if pb["d"] >= debut.isoformat() and cid in pb["scores"])

    return serie, bruts, n


def rangs_et_ecart(cid):
    """Calcule les rangs quotidiens et l'écart avec le candidat devant.

    Les rangs quotidiens viennent des séries lissées (position dans la tendance).
    L'écart avec le candidat devant vient du dernier sondage réel où le candidat
    figure dans l'hypothèse principale — pas des moyennes lissées, pour éviter
    de comparer des candidats qui ne sont jamais testés ensemble.
    """
    all_series = series_data["series"]

    # Exclure prédécesseurs/successeurs du classement (même créneau, jamais testés ensemble)
    exclude = set()
    c_data = candidats.get(cid, {})
    if c_data.get("succede_a"):
        exclude.add(c_data["succede_a"])
    # Aussi exclure les successeurs de ce candidat
    for s, sc in candidats.items():
        if sc.get("succede_a") == cid:
            exclude.add(s)

    # Rangs quotidiens depuis les séries lissées
    pts = all_series.get(cid, [])
    rangs = []
    for i, p in enumerate(pts):
        if p["v"] is None:
            continue
        d = p["d"]
        scores_jour = {}
        for c2, pts2 in all_series.items():
            if c2 in exclude:
                continue
            if i < len(pts2) and pts2[i]["v"] is not None:
                scores_jour[c2] = pts2[i]["v"]
        if cid not in scores_jour:
            continue
        sorted_cids = sorted(scores_jour, key=lambda c: -scores_jour[c])
        rang = sorted_cids.index(cid) + 1
        rangs.append((d, rang))

    # Écart : depuis le dernier sondage réel (hypothèse principale)
    ecart_devant = None
    sondages_raw = charger_sondages(ROOT / "data" / "sondages.json")
    # Parcourir les sondages du plus récent au plus ancien
    sondages_raw.sort(key=lambda s: s["terrain_fin"], reverse=True)
    for s in sondages_raw:
        # Trouver l'hypothèse principale T1 contenant ce candidat
        for h in s["hypotheses"]:
            if h.get("tour") != 1 or not h.get("principale"):
                continue
            if cid not in h.get("scores", {}):
                continue
            # Classer les scores de cette hypothèse
            scores = {k: v for k, v in h["scores"].items() if k != "autre"}
            sorted_cids = sorted(scores, key=lambda c: -scores[c])
            rang_ici = sorted_cids.index(cid) + 1
            if rang_ici > 1:
                devant_cid = sorted_cids[rang_ici - 2]
                devant_nom = (bios.get(devant_cid, {}).get("nom")
                              or candidats.get(devant_cid, {}).get("nom", devant_cid))
                ecart = scores[devant_cid] - scores[cid]
                ecart_devant = (devant_nom, round(ecart, 1))
            break
        if ecart_devant is not None or any(
            h.get("tour") == 1 and h.get("principale") and cid in h.get("scores", {})
            for h in s["hypotheses"]
        ):
            break  # On a trouvé le dernier sondage avec ce candidat

    return rangs, ecart_devant


# ---------- derniers sondages ----------

N_DERNIERS = 5
sondages_t1 = charger_sondages(ROOT / "data" / "sondages.json")
referentiel = charger_referentiel()


def fmt_date(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def derniers_sondages(cid):
    """Les N_DERNIERS sondages dont l'hypothèse principale du premier tour
    teste le candidat, du plus récent au plus ancien, avec son score."""
    liste = []
    for s in sondages_t1:
        h = next((h for h in s["hypotheses"] if h.get("tour") == 1 and h.get("principale")), None)
        if h and cid in h["scores"]:
            liste.append((s, h["scores"][cid]))
    liste.sort(key=lambda x: (x[0]["terrain_fin"], x[0].get("terrain_debut") or "",
                              x[0].get("echantillon") or 0), reverse=True)
    return liste[:N_DERNIERS]


def dernier_sondage(cid):
    """(institut, terrain_debut, terrain_fin, score) du dernier sondage dont
    l'hypothèse principale du premier tour teste le candidat, ou None."""
    liste = derniers_sondages(cid)
    if not liste:
        return None
    s, score = liste[0]
    return s["institut"], s.get("terrain_debut"), s["terrain_fin"], score


def tableau_derniers(cid):
    """Tableau HTML des derniers sondages du candidat, puis le lien vers
    tous les sondages. Chaîne vide si le candidat n'est dans aucune
    hypothèse principale."""
    rows = []
    for s, score in derniers_sondages(cid):
        debut, fin = s.get("terrain_debut"), s["terrain_fin"]
        if debut and debut != fin:
            dates = f"{time_tag(debut, fmt_date(debut))} → {time_tag(fin, fmt_date(fin))}"
        else:
            dates = time_tag(fin, fmt_date(fin))
        url = s.get("url_source")
        if url:
            lib = "Notice" if est_notice(url) else "Publication"
            notice = f'<a href="{html_mod.escape(url)}" target="_blank" rel="noopener">{lib}</a>'
        else:
            notice = "—"
        rows.append(
            f'<tr><td>{lien_institut(s["institut"], referentiel, "/")}</td>'
            f'<td class="dates">{dates}</td>'
            f'<td class="num">{generer.fr(score)}&nbsp;%</td>'
            f'<td><a href="/sondages/{html_mod.escape(s["id"])}.html">Voir la fiche</a></td>'
            f'<td>{notice}</td></tr>'
        )
    if not rows:
        return ""
    return (
        '<div class="derniers"><div class="derniers-scroll"><table>'
        '<thead><tr><th>Institut</th><th>Terrain</th><th class="num">Score</th>'
        '<th>Fiche</th><th>Notice</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
        '<p class="derniers-tous"><a href="/sondages.html">Voir tous les sondages</a></p></div>'
    )


def liste_derniers(cid):
    """Bloc « Ses derniers sondages » : une ligne par sondage (institut, fin de
    terrain, score) liée à sa fiche, puis le lien vers tous les sondages.
    Chaîne vide si le candidat n'est dans aucune hypothèse principale."""
    items = "".join(
        f'<li><a href="/sondages/{html_mod.escape(s["id"])}.html">'
        f'<span class="rec-inst">{html_mod.escape(s["institut"])}</span>'
        f'<span class="rec-date">{time_tag(s["terrain_fin"], fmt_date(s["terrain_fin"]))}</span>'
        f'<span class="rec-score">{generer.fr(score)}&nbsp;%</span></a></li>'
        for s, score in derniers_sondages(cid))
    if not items:
        return ""
    return ('<section class="carte"><div class="pad"><h2>Ses derniers sondages</h2>'
            f'<ul class="recents">{items}</ul>'
            '<p class="recents-tous"><a href="/sondages.html">Tous les sondages →</a></p>'
            '</div></section>')


# ---------- sûreté du choix (source unique, cf. data/surete_choix.json) ----------

# None quand la vague la plus récente a plus de dix semaines : aucune fiche n'affiche rien.
SURETE = surete_choix.vue(candidats=candidats)


def bloc_surete(cid):
    """Ligne « sûreté du choix » de la fiche et ses mentions. Chaîne vide si le
    candidat n'est pas dans la dernière vague (attal, roussel) ou si l'affichage
    est masqué."""
    phrase = surete_choix.ligne_fiche(SURETE, cid, candidats[cid].get("genre", "m"))
    if not phrase:
        return ""
    return ('<div class="surete-choix"><p class="surete-ligne">' + phrase + '</p>'
            '<div class="surete-mentions">'
            + surete_choix.mentions_html(SURETE["vague"], SURETE["base"], prefix="/") + '</div></div>')


# ---------- extraction du HTML de generer.py ----------

def extract_seo(head_html):
    """Extrait title, meta description, canonical, OG, twitter et JSON-LD du <head>."""
    tags = []
    # <title>
    m = re.search(r'<title>.*?</title>', head_html, re.S)
    if m: tags.append(m.group())
    # meta description
    m = re.search(r'<meta name="description"[^>]*>', head_html)
    if m: tags.append(m.group())
    # canonical
    m = re.search(r'<link rel="canonical"[^>]*>', head_html)
    if m: tags.append(m.group())
    # OG tags
    for m in re.finditer(r'<meta property="og:[^"]*"[^>]*>', head_html):
        tags.append(m.group())
    # twitter card
    for m in re.finditer(r'<meta name="twitter:[^"]*"[^>]*>', head_html):
        tags.append(m.group())
    # JSON-LD
    m = re.search(r'<script type="application/ld\+json">.*?</script>', head_html, re.S)
    if m: tags.append(m.group())
    return "\n".join(tags)


def extract_main(raw_html):
    """Extrait le contenu de <div class="page-candidat"><main>...</main></div>."""
    # Essayer d'abord le wrapper page-candidat
    m = re.search(r'<div class="page-candidat">\s*<main>(.*?)</main>\s*</div>', raw_html, re.S)
    if m:
        return m.group(1).strip()
    # Fallback sur <main>...</main>
    m = re.search(r'<main>(.*)</main>', raw_html, re.S)
    return m.group(1).strip() if m else raw_html


def extract_head(raw_html):
    """Extrait le contenu entre <head> et </head>."""
    m = re.search(r'<head>(.*?)</head>', raw_html, re.S)
    return m.group(1) if m else ""


# Le CSS candidat (déjà scopé sous .page-candidat), lu une seule fois
_RAW_CANDIDAT_CSS = (SITE / "style-candidat.css").read_text()


def wrap_in_site_template(slug, fiche, raw_html):
    """Injecte le contenu candidat dans le gabarit du site."""
    coul = fiche["couleur"]
    head_html = extract_head(raw_html)
    seo_tags = extract_seo(head_html)
    main_content = extract_main(raw_html)

    # CSS candidat avec la couleur du candidat injectée
    candidat_css = _RAW_CANDIDAT_CSS.replace("__COULEUR__", coul)

    return f'''<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{seo_tags}
<meta property="og:site_name" content="Sondax">
<meta property="og:locale" content="fr_FR">
<meta property="og:image" content="https://sondax.fr/assets/og-default.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<script data-goatcounter="https://sondax.goatcounter.com/count"
        async src="//gc.zgo.at/count.js"></script>
<script defer src="https://cloud.umami.is/script.js" data-website-id="205c9a15-ea11-4c8f-a575-e932120d1306"></script>
<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48">
<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="/icon-512.png">
{head_commun()}
<link rel="stylesheet" href="assets/header.css?v=5">
<style>
  :root {{
    --bleu-vif: #0A62DC;
    --bleu-nuit: #0B2E6F;
    --fond: #F7F8F5;
    --carte: #fff;
    --bord: #E3E5E0;
    --texte: #202632;
    --gris: #66707D;
    --titre: 'Space Grotesk', system-ui, sans-serif;
    --corps: 'IBM Plex Sans', system-ui, sans-serif;
    --mono: 'IBM Plex Mono', monospace;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: var(--corps); background: var(--fond); color: var(--texte);
         font-size: 15px; line-height: 1.55; -webkit-font-smoothing: antialiased; }}
  a {{ color: var(--bleu-vif); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}

  /* Footer du site */
  footer.site-footer {{ background: var(--bleu-nuit); color: rgba(255,255,255,0.72); padding: 34px 28px 26px; font-size: 13px; }}
  footer.site-footer .footer-inner {{ max-width: 1180px; margin: 0 auto; display: grid;
    grid-template-columns: 1.2fr 1fr 1fr 1fr; gap: 16px 32px; }}
  footer.site-footer .footer-col-title {{ color: #fff; font-weight: 600; margin-bottom: 9px; font-size: 12.5px; }}
  footer.site-footer a {{ color: rgba(255,255,255,0.72); text-decoration: none; }}
  footer.site-footer a:hover {{ color: #fff; text-decoration: none; }}
  footer.site-footer a[href^="mailto:"] {{ display: inline-block; padding: 2px 0; }}
  footer.site-footer .disclaimer {{ font-size: 12.5px; line-height: 1.6; }}
  @media (max-width: 900px) {{
    footer.site-footer {{ padding: 24px 16px; }}
    footer.site-footer .footer-inner {{ grid-template-columns: 1fr; gap: 20px; }}
  }}
</style>
<style>
/* CSS candidat (scopé sous .page-candidat) */
{candidat_css}
</style>
</head>
<body>

<div id="site-header" class="sh"></div>
<script defer src="assets/header-data.js?v=3"></script>
<script defer src="assets/header.js?v=8"></script>

<div class="page-candidat">
<main>
{main_content}
</main>
</div>

<footer class="site-footer">
  <div class="footer-inner">
    <div>
      <div style="margin-bottom:10px;">
        <img src="assets/logo-sondax-blanc.svg" alt="Sondax" width="71" height="22" style="height:22px;">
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
        <a href="methodologie.html">Méthode</a>
        <a href="sondages.html">Tous les sondages</a>
        <a href="second-tour/">Second tour</a>
        <a href="donnees.html">Données</a>
        <a href="a-propos.html">À propos</a>
      </div>
    </div>
    <div>
      <div id="footer-run"></div>
      <div><a href="mailto:contact@sondax.fr">Contact</a></div>
      <div>Hébergeur · <a href="https://pages.github.com" target="_blank">GitHub Pages</a></div>
    </div>
  </div>
</footer>

</body>
</html>'''


# ---------- génération ----------

count = 0
for slug, fiche in bios.items():
    serie, bruts, n_sondages = serie_et_bruts(slug)
    if not serie:
        print(f"  skip  {slug} (aucune série)")
        continue

    rangs, ecart_devant = rangs_et_ecart(slug)

    # Succession (ex. Bardella → Le Pen)
    c_data = candidats.get(slug, {})
    pred = c_data.get("succede_a")
    succession = None
    if pred:
        succ_date = c_data.get("succession_le")
        pred_nom = candidats.get(pred, {}).get("prenom", "") + " " + candidats.get(pred, {}).get("nom", pred)
        succ_nom = fiche["nom"]
        succession = (succ_date, pred_nom.strip(), succ_nom)

    raw_html = generer.page(
        slug=slug,
        fiche=fiche,
        serie=serie,
        bruts=bruts,
        n_sondages=n_sondages,
        crois=crois,
        base=None,
        rangs=rangs,
        ecart_devant=ecart_devant,
        duels=duels,
        noms=noms,
        pages=pages,
        succession=succession,
        derniers=tableau_derniers(slug),
        recents=liste_derniers(slug),
        surete=bloc_surete(slug),
        dernier=dernier_sondage(slug),
        faq=build_faq.bloc_page("candidat", f"sur {fiche['nom']}", {
            "slug": slug, "fiche": fiche, "noms": noms, "duels": duels,
            "serie": serie, "n_sondages": n_sondages, "rangs": rangs,
            "ecart_devant": ecart_devant, "derniers": derniers_sondages(slug),
        }),
    )

    retrait = c_data.get("retrait")
    if retrait:
        # Candidat retiré (SPEC §6) : la page reste en ligne, avec la date et le motif.
        d = datetime.date.fromisoformat(retrait["date"])
        bandeau = (f'<p class="retrait" role="note" style="margin:0 0 16px;padding:10px 14px;'
                   f'border-left:4px solid {c_data.get("couleur", "#888")};background:rgba(128,128,128,.12);">'
                   f'<strong>{html_mod.escape(fiche["nom"])} n’est plus candidat</strong> '
                   f'({html_mod.escape(retrait["motif"])}, {d.day}{"er" if d.day == 1 else ""} '
                   f'{MOIS_FR[d.month - 1]} {d.year}). Les courbes s’arrêtent à son dernier sondage ; '
                   f'l’historique est conservé.</p>')
        raw_html = raw_html.replace('<section class="carte hero">', bandeau + '<section class="carte hero">', 1)

    final_html = wrap_in_site_template(slug, fiche, raw_html)

    out = SITE / f"{slug}.html"
    out.write_text(final_html, encoding="utf-8")
    count += 1
    print(f"  OK  {slug}.html")

print(f"\n{count} pages candidat générées dans site/")
