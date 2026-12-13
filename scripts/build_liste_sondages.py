#!/usr/bin/env python3
"""Génère site/liste-sondages.html : la liste complète des sondages de la
présidentielle 2027 en deux grands tableaux.

- Premier tour : une ligne par sondage (hypothèse principale, la même que partout
  sur le site), une colonne par candidat. Colonnes dans l'ordre de la moyenne
  Sondax, puis les candidats qui n'y sont plus, par meilleur score.
- Second tour : une ligne par duel testé, du plus récent au plus ancien.

Page pensée pour les recherches « liste des sondages présidentielle 2027 » :
tous les chiffres sont dans le HTML statique, sans JavaScript.
À lancer après pages_second_tour.py (liens vers les pages de duel existantes)
et series.py (ordre de la moyenne).
"""

import json, pathlib, sys, html as html_mod

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from site_template import render_page
from instituts import charger_referentiel, lien_institut
from balise_time import time_tag
from build_header import select_hypothesis
from build_index_premier_tour import load_json, CANDIDATS_PATH, SERIES_PATH
from chiffres_moyenne import classement_moyenne
from pages_second_tour import page_duel
from sondages_io import charger as charger_sondages

SITE = ROOT / "site"
OUT = SITE / "liste-sondages.html"
URL = "https://sondax.fr/liste-sondages.html"
BIOS_PATH = ROOT / "scripts" / "bios.json"

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


def date_lettres(iso):
    y, m, d = iso.split("-")
    return f"{int(d)} {MOIS[int(m) - 1]} {y}"


def date_courte(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y[2:]}"


def fmt_score(v):
    """30 → « 30 », 14.5 → « 14,5 »."""
    return (f"{v:.1f}".rstrip("0").rstrip(".")).replace(".", ",")


def nom(cid, candidats):
    return candidats.get(cid, {}).get("nom", cid)


def colonnes_premier_tour(lignes, series, candidats):
    """Candidats présents dans au moins une hypothèse principale : d'abord dans
    l'ordre de la moyenne Sondax, puis les autres par meilleur score."""
    presents = {cid for _, h in lignes for cid in h["scores"] if cid != "autre"}
    ordre = [cid for cid, _ in classement_moyenne(series) if cid in presents]
    reste = sorted(presents - set(ordre),
                   key=lambda c: -max(h["scores"].get(c, 0) for _, h in lignes))
    return ordre + reste


def cellule_sondage(s, referentiel):
    """Institut (lien page institut) et date de fin de terrain (lien fiche)."""
    inst = lien_institut(s["institut"], referentiel)
    date = time_tag(s["terrain_fin"], date_courte(s["terrain_fin"]))
    return (f'<th scope="row" class="ls-sond">{inst} '
            f'<a class="ls-date" href="sondages/{html_mod.escape(s["id"])}.html">{date}</a></th>')


def tableau_premier_tour(lignes, cols, candidats, referentiel, slugs):
    tete = ['<th class="ls-sond">Sondage</th>']
    for cid in cols:
        c = candidats.get(cid, {})
        label = html_mod.escape(nom(cid, candidats))
        if cid in slugs:
            label = f'<a href="{html_mod.escape(cid)}.html">{label}</a>'
        tete.append(f'<th class="ls-cand" style="--c:{c.get("couleur", "#888")}">{label}</th>')
    corps = []
    for s, h in lignes:
        scores = {k: v for k, v in h["scores"].items() if k != "autre"}
        tete_ligne = max(scores.values()) if scores else None
        cells = [cellule_sondage(s, referentiel)]
        for cid in cols:
            v = scores.get(cid)
            if v is None:
                cells.append('<td class="ls-vide">–</td>')
            elif v == tete_ligne:
                cells.append(f'<td class="ls-tete">{fmt_score(v)}</td>')
            else:
                cells.append(f"<td>{fmt_score(v)}</td>")
        corps.append("<tr>" + "".join(cells) + "</tr>")
    return ('<div class="ls-defile"><table class="ls-table ls-t1">\n<thead><tr>'
            + "".join(tete) + "</tr></thead>\n<tbody>\n" + "\n".join(corps)
            + "\n</tbody></table></div>")


def tableau_second_tour(sondages, candidats, referentiel):
    corps = []
    for s in sondages:
        for h in s["hypotheses"]:
            if h.get("tour") != 2 or len(h.get("scores", {})) != 2:
                continue
            (a, va), (b, vb) = sorted(h["scores"].items(), key=lambda kv: -kv[1])
            duel = f"{html_mod.escape(nom(a, candidats))} – {html_mod.escape(nom(b, candidats))}"
            slug = page_duel(a, b)
            if slug:
                duel = f'<a href="second-tour/{slug}.html">{duel}</a>'
            corps.append(
                f"<tr>{cellule_sondage(s, referentiel)}<td class=\"ls-duel\">{duel}</td>"
                f'<td class="ls-tete">{fmt_score(va)}</td><td>{fmt_score(vb)}</td></tr>')
    if not corps:
        return "", 0
    return ('<div class="ls-defile"><table class="ls-table ls-t2">\n<thead><tr>'
            '<th class="ls-sond">Sondage</th><th>Duel</th><th>1er</th><th>2e</th>'
            "</tr></thead>\n<tbody>\n" + "\n".join(corps) + "\n</tbody></table></div>"), len(corps)


CSS = """<style>
.ls-intro { color: var(--gris); font-size: 14.5px; margin: 0 0 18px; max-width: 760px; }
.ls-intro a, .ls-note a { text-decoration: underline; text-underline-offset: 2px; }
.ls-defile { overflow-x: auto; -webkit-overflow-scrolling: touch; background: #fff;
  border: 1px solid var(--bord); border-radius: 14px; margin: 0 0 10px; max-height: 80vh; }
.ls-table { border-collapse: separate; border-spacing: 0; width: max-content; min-width: 100%; font-size: 13.5px; }
.ls-table th, .ls-table td { padding: 7px 10px; border-bottom: 1px solid var(--bord); white-space: nowrap; }
.ls-table thead th { position: sticky; top: 0; z-index: 2; background: #fff; text-transform: none;
  letter-spacing: 0; font-family: var(--corps); font-size: 12.5px; color: var(--texte); vertical-align: bottom; }
.ls-table td { text-align: center; }
.ls-table thead .ls-cand { box-shadow: inset 0 4px 0 var(--c); padding-top: 11px; }
.ls-cand a { color: inherit; }
.ls-table .ls-sond { position: sticky; left: 0; z-index: 1; background: #fff; text-align: left;
  font-family: var(--corps); font-size: 13px; font-weight: 600; letter-spacing: 0; text-transform: none;
  color: var(--texte); border-right: 1px solid var(--bord); }
.ls-table thead .ls-sond { z-index: 3; }
.ls-sond a { color: inherit; }
.ls-date { display: block; font-weight: 400; color: var(--gris) !important; font-size: 12px; }
.ls-tete { font-weight: 700; }
.ls-vide { color: #C5C9C2; }
.ls-duel { text-align: left !important; }
.ls-table tbody tr:hover td, .ls-table tbody tr:hover th { background: #F2F6FD; }
.ls-note { color: var(--gris); font-size: 13px; margin: 0 0 28px; }
@media (max-width: 700px) {
  main { padding: 18px 12px 48px; }
  h1 { font-size: 23px; }
  .ls-table { font-size: 12.5px; }
  .ls-table th, .ls-table td { padding: 6px 7px; }
}
</style>"""


def main():
    sondages = sorted(charger_sondages(ROOT / "data" / "sondages.json"),
                      key=lambda s: (s["terrain_fin"], s["id"]), reverse=True)
    candidats = load_json(CANDIDATS_PATH)
    series = load_json(SERIES_PATH)
    referentiel = charger_referentiel()
    slugs = set(json.loads(BIOS_PATH.read_text(encoding="utf-8")))

    lignes = [(s, h) for s in sondages if (h := select_hypothesis(s, candidats))]
    cols = colonnes_premier_tour(lignes, series, candidats)
    t1 = tableau_premier_tour(lignes, cols, candidats, referentiel, slugs)
    t2, n_duels = tableau_second_tour(sondages, candidats, referentiel)

    n = len(sondages)
    dernier = sondages[0]["terrain_fin"]
    intro = (f'{n} sondages publiés depuis {MOIS[int(sondages[-1]["terrain_fin"][5:7]) - 1]} '
             f'{sondages[-1]["terrain_fin"][:4]}, le plus récent terminé le '
             f'{time_tag(dernier, date_lettres(dernier))}. Scores en % des intentions de vote exprimées. '
             f'Pour suivre la tendance plutôt que chaque sondage, voir la '
             f'<a href="/">moyenne des sondages</a>.')

    section_t2 = ""
    if t2:
        section_t2 = (f'\n  <h2 id="second-tour">Sondages du second tour</h2>\n  {t2}\n'
                      f'  <p class="ls-note">{n_duels} duels testés. Toutes les courbes '
                      f'par duel : <a href="second-tour/">second tour</a>.</p>')

    body = f"""<main>
  <p class="fil"><a href="/">Sondax</a> › <a href="sondages.html">Sondages</a> › Liste complète</p>
  <h1>Liste des sondages de la présidentielle 2027</h1>
  <p class="ls-intro">{intro}</p>
{CSS}
  <h2 id="premier-tour">Sondages du premier tour</h2>
  {t1}
  <p class="ls-note">Une ligne par sondage, avec son hypothèse principale (celle qui teste les candidats les plus probables). Les autres hypothèses de chaque sondage sont sur sa fiche, en cliquant sur la date. En gras, le candidat en tête.</p>{section_t2}
</main>"""

    titre = "Liste des sondages présidentielle 2027 : tableau complet"
    description = (f"Tous les sondages de la présidentielle 2027 dans un seul tableau : "
                   f"{n} sondages, premier et second tour, candidat par candidat, "
                   f"le plus récent du {date_lettres(dernier)}.")
    OUT.write_text(render_page(title=f"{titre} — sondax.fr", meta_description=description,
                               canonical=URL, body_content=body, depth=0), encoding="utf-8")
    print(f"  OK  liste-sondages.html ({n} sondages, {len(cols)} candidats, {n_duels} duels)")


if __name__ == "__main__":
    main()
