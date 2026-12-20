#!/usr/bin/env python3
"""Génère site/candidats/index.html — index de tous les candidats.

Grille de cartes : portrait, nom, parti et dernier score (hypothèse principale
du sondage le plus récent où ils apparaissent), triés par score décroissant ;
les candidats absents du dernier sondage suivent, grisés, avec leur date.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

sys.path.insert(0, str(ROOT / "scripts"))
from site_template import render_page, photo_attrs
from balise_time import time_tag
from sondages_io import charger as charger_sondages
from retraits import retires

# ---------- chargement ----------

candidats = json.loads((ROOT / "data" / "candidats.json").read_text(encoding="utf-8"))
series_data = json.loads((ROOT / "data" / "derived" / "series-t1.json").read_text(encoding="utf-8"))
sondages = charger_sondages(ROOT / "data" / "sondages.json")
bios = json.loads((ROOT / "scripts" / "bios.json").read_text(encoding="utf-8"))

# ---------- helpers ----------

MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def date_lettres(iso):
    """'2026-09-10' → '10 septembre 2026'"""
    y, m, d = iso.split("-")
    return f"{int(d)} {MOIS[int(m) - 1]} {y}"


def fmt_pct(v):
    return f"{v:.1f}".replace(".", ",") + "\u00a0%"


def candidate_display_name(slug, cand):
    """Retourne le nom d'affichage du candidat."""
    if cand.get("type") == "parti":
        return cand.get("label", cand.get("nom", slug))
    prenom = cand.get("prenom", "")
    nom = cand.get("nom", slug)
    if prenom:
        return f"{prenom} {nom}"
    return nom


def candidate_parti(slug, cand):
    """Retourne le parti du candidat."""
    return cand.get("parti", "")


# ---------- calcul du dernier score par candidat ----------
# Pour chaque candidat, cherche le sondage le plus récent (terrain_fin)
# contenant une hypothèse principale de T1 avec ce candidat.

sondages_sorted = sorted(sondages, key=lambda s: s["terrain_fin"], reverse=True)

# Candidats de l'hypothèse principale du dernier sondage
latest_principale_cids = set()
for s in sondages_sorted:
    for h in s["hypotheses"]:
        if h.get("tour") == 1 and h.get("principale"):
            latest_principale_cids = set(h.get("scores", {}).keys()) - {"autre"}
            break
    if latest_principale_cids:
        break

# Collecter les données par candidat
all_rows = {}
for slug, cand in candidats.items():
    last_score = None
    last_date = None

    for s in sondages_sorted:
        for h in s["hypotheses"]:
            if h.get("tour") != 1 or not h.get("principale"):
                continue
            scores = h.get("scores", {})
            if slug not in scores:
                continue
            last_score = scores[slug]
            last_date = s["terrain_fin"]
            break
        if last_score is not None:
            break

    # Exclure les candidats jamais mesurés
    if last_score is None:
        continue

    all_rows[slug] = {
        "slug": slug,
        "display_name": candidate_display_name(slug, cand),
        "parti": candidate_parti(slug, cand),
        "score": last_score,
        "date": last_date,
        "has_page": slug in bios,
    }

# Groupe 3 : candidats qui ont retiré leur candidature (`retire_le`), retrait le plus récent d'abord
hors_course = retires(candidats)
group3 = [all_rows[s] for s in hors_course if s in all_rows]
group3.sort(key=lambda r: candidats[r["slug"]]["retire_le"], reverse=True)

# Groupe 1 : candidats de l'hypothèse principale du dernier sondage, par score desc
group1 = [all_rows[s] for s in sorted(latest_principale_cids - hors_course) if s in all_rows]
group1.sort(key=lambda r: -r["score"])

# Groupe 2 : les autres, par date de dernière mesure décroissante
group2 = [r for s, r in all_rows.items() if s not in latest_principale_cids and s not in hors_course]
group2.sort(key=lambda r: r["date"], reverse=True)

# ---------- construction du HTML ----------

def initiales(nom):
    return "".join(m[0] for m in nom.replace("-", " ").split()[:2]).upper()


def make_card(r, score_max):
    """Carte d'un candidat : portrait (ou initiales), nom, parti, dernier score et
    barre à ses couleurs. Les candidats plus testés récemment (groupe 2) sont
    grisés et indiquent la date de leur dernière mesure."""
    slug = r["slug"]
    couleur = candidats[slug].get("couleur", "#9AA2AC")
    photo = SITE / "photos" / f"{slug}.jpg"
    if photo.exists():
        visuel = f'<img {photo_attrs(f"photos/{slug}.jpg", 56, "../")} alt="" width="56" height="56" loading="lazy">'
    else:
        visuel = f'<span class="cg-ini">{initiales(r["display_name"])}</span>'
    largeur = max(2, round(100 * r["score"] / score_max)) if score_max else 0
    date = ""
    retrait = candidats[slug].get("retire_le")
    if r.get("retire") and retrait:
        date = f'<span class="cg-date">Candidature retirée le\u00a0{time_tag(retrait, date_lettres(retrait))}</span>'
    elif r.get("ancien"):
        date = f'<span class="cg-date">Dernière mesure\u00a0: {time_tag(r["date"], date_lettres(r["date"]))}</span>'
    contenu = (
        f'<span class="cg-photo" style="border-color:{couleur}">{visuel}</span>'
        f'<span class="cg-txt"><span class="cg-nom">{r["display_name"]}</span>'
        f'<span class="cg-parti">{r["parti"]}</span>'
        f'<span class="cg-score"><b>{fmt_pct(r["score"])}</b>'
        f'<span class="cg-bar"><span style="width:{largeur}%;background:{couleur}"></span></span></span>'
        f'{date}</span>'
    )
    classe = "cg-carte cg-ancien" if r.get("ancien") or r.get("retire") else "cg-carte"
    if r["has_page"]:
        return f'      <a class="{classe}" href="../{slug}.html">{contenu}</a>'
    return f'      <div class="{classe}">{contenu}</div>'


for r in group2:
    r["ancien"] = True
score_max = max([r["score"] for r in group1] or [0])
cartes = [make_card(r, score_max) for r in group1]
if group2:
    cartes.append('      <h2 class="cg-sep">Plus testés récemment</h2>')
    cartes.extend(make_card(r, score_max) for r in group2)
for r in group3:
    r["retire"] = True
if group3:
    cartes.append('      <h2 class="cg-sep">Candidatures retirées</h2>')
    cartes.extend(make_card(r, score_max) for r in group3)

CSS_GRILLE = """<style>
.cg { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; }
.cg-carte { display: flex; gap: 12px; align-items: center; background: #fff; border: 1px solid #E3E5E0;
  border-radius: 14px; padding: 12px 14px; color: var(--texte); text-decoration: none; }
a.cg-carte:hover { border-color: var(--bleu-vif); text-decoration: none; }
.cg-photo { flex: none; width: 56px; height: 56px; border-radius: 50%; border: 3px solid; overflow: hidden;
  display: grid; place-items: center; background: #F2F3F0; }
.cg-photo img { width: 100%; height: 100%; object-fit: cover; }
.cg-ini { font: 600 18px var(--titre); color: var(--gris); }
.cg-txt { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.cg-nom { font-weight: 600; font-size: 15px; line-height: 1.3; }
.cg-parti { font-size: 12px; color: var(--gris); }
.cg-score { display: flex; align-items: center; gap: 8px; margin-top: 4px; }
.cg-score b { font: 600 16px var(--titre); min-width: 54px; }
.cg-bar { flex: 1; height: 6px; background: #EEF0EC; border-radius: 3px; overflow: hidden; }
.cg-bar span { display: block; height: 100%; }
.cg-ancien { opacity: .6; }
.cg-date { font-size: 11.5px; color: var(--gris); }
h2.cg-sep { grid-column: 1 / -1; font-size: 14px; font-family: var(--corps); font-weight: 500; color: var(--gris); margin: 12px 0 0; }
</style>"""

grille_html = CSS_GRILLE + '\n    <div class="cg">\n' + "\n".join(cartes) + "\n    </div>"

body_content = f"""<main>
  <p class="fil"><a href="/">Sondax</a> › Candidats</p>
  <h1>Candidats</h1>
{grille_html}
</main>"""

html = render_page(
    title="Candidats — sondax.fr",
    meta_description=(
        "Liste de tous les candidats à l'élection présidentielle française de 2027 "
        "avec leurs derniers scores dans les sondages du premier tour."
    ),
    canonical="https://sondax.fr/candidats/",
    body_content=body_content,
    depth=1,
)

# ---------- écriture ----------

out_dir = SITE / "candidats"
out_dir.mkdir(parents=True, exist_ok=True)
out_file = out_dir / "index.html"
out_file.write_text(html, encoding="utf-8")
print(f"  OK  {out_file.relative_to(ROOT)}")
