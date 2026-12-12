#!/usr/bin/env python3
"""Génère site/simulateur.html (version simple) et site/simulateur-complet.html.

« Simulez le second tour », en deux versions qui partagent le même gabarit et
les mêmes données :

- simple (/simulateur.html) : premier tour fixé au dernier sondage, reports de
  voix réglés par famille politique, parcours en 3 étapes ;
- complète (/simulateur-complet.html) : premier tour modifiable, reports réglés
  candidat par candidat, parcours en 4 étapes.

Le visiteur règle le premier tour, les reports de voix des éliminés et le
comportement des abstentionnistes, puis lit le second tour qu'il a construit.
La page est un gabarit statique (site/assets/simulateur.{css,js}) ; toutes les
données sont écrites ici, au build, dans <script id="sim-data"> :

- scores par défaut du premier tour : hypothèse principale du dernier sondage,
  la même que le bloc « Dernier sondage » de l'accueil (sondage_affiche), arrondis
  à l'entier au plus fort reste pour totaliser 100 ;
- duels sondés : load_duels() (hypothèses de second tour de data/sondages.json),
  référence = moyenne des 4 dernières mesures ;
- noms, couleurs : data/candidats.json ; portraits : site/photos/<id>-240.webp ;
- position gauche-droite : data/simulateur_positions.json (le build échoue si un
  candidat de l'hypothèse par défaut n'en a pas) ;
- corps électoral : INSCRITS ci-dessous.

Écrit aussi l'image Open Graph fixe site/partage/simulateur-og.png. En veille
électorale (loi de 1977), la page ne montre qu'un avis, comme le modèle Sondax.
"""

import html as html_mod
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "scripts"))

from balise_time import time_tag, time_periode
from build_index_premier_tour import sondage_affiche
from instituts import charger_referentiel, lien_institut
from pages_second_tour import load_duels
from site_template import render_page
from sondages_io import charger as charger_sondages
import veille

SONDAGES_PATH = ROOT / "data" / "sondages.json"
CANDIDATS_PATH = ROOT / "data" / "candidats.json"
PHOTOS_PATH = ROOT / "data" / "photos.json"
POSITIONS_PATH = ROOT / "data" / "simulateur_positions.json"
PAGE_PATH = SITE / "simulateur.html"
PAGE_COMPLET_PATH = SITE / "simulateur-complet.html"
OG_PATH = SITE / "partage" / "simulateur-og.png"
URL_PAGE = "https://sondax.fr/simulateur.html"
URL_PAGE_COMPLET = "https://sondax.fr/simulateur-complet.html"
URL_OG = "https://sondax.fr/partage/simulateur-og.png"

# Corps électoral de la présidentielle : 50 033 412 inscrits.
# Source : Insee, corps électoral au 11/02/2026 = listes électorales principales
# 48 154 748 + listes consulaires 1 658 664 + Nouvelle-Calédonie environ 220 000.
# Hors ressortissants de l'Union européenne, qui ne votent pas à la présidentielle.
INSCRITS = 50_033_412
# Blancs et nuls du premier tour, en part des votants.
BN_T1 = 0.022
PARTICIPATION, MOB, SPLIT = 74, 6, 50      # défauts : participation T1 (%), part des abstentionnistes qui votent (%), partage A/B (%)
MESURES_REFERENCE = 4                      # duels sondés : moyenne des 4 dernières mesures

TITRE = "Simulez le second tour de la présidentielle 2027 — sondax.fr"
DESCRIPTION = ("Réglez le premier tour, les reports de voix et l'abstention, puis découvrez "
               "le second tour de la présidentielle 2027 que vous avez construit.")
DESCRIPTION_SIMPLE = ("Réglez les reports de voix et l'abstention, puis découvrez le second tour "
                      "de la présidentielle 2027 que vous avez construit.")
CHAPO = ("À vous de tester différentes hypothèses d'abstention et de report de voix "
         "pour découvrir qui peut gagner au second tour.")
VEILLE_TEXTE = ("En application de la loi du 19 juillet 1977, aucun sondage n’est publié ni "
                "commenté la veille et le jour du scrutin. Le simulateur reprendra après le vote.")
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
COCHE = ('<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7" fill="none" '
         'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
ETAPES = [("p1", "Premier tour", "1er tour"), ("p2", "Reports de voix", "Reports"),
          ("p3", "Abstentionnistes du 1er tour", "Abstention"), ("p4", "Résultats du second tour", "Résultat")]
ETAPES_SIMPLE = ETAPES[1:]                 # la version simple n'a pas d'étape « Premier tour »


def arrondi_100(scores):
    """Arrondi à l'entier au plus fort reste, pour un total de 100."""
    total = sum(scores.values())
    exact = {k: v / total * 100 for k, v in scores.items()}
    res = {k: int(v) for k, v in exact.items()}
    reste = 100 - sum(res.values())
    for k in sorted(exact, key=lambda k: -(exact[k] - int(exact[k])))[:reste]:
        res[k] += 1
    return res


def initiales(c):
    return (c.get("prenom", c["nom"])[:1] + c["nom"].removeprefix("de ")[:1]).upper()


def dates_terrain(s):
    td, tf = s["terrain_debut"], s["terrain_fin"]
    (_, md, dd), (yf, mf, df) = td.split("-"), tf.split("-")
    if td == tf:
        return time_tag(tf, f"{int(df)} {MOIS[int(mf) - 1]} {yf}")
    if td[:7] == tf[:7]:
        return time_periode(td, tf, f"{int(dd)}", f"{int(df)} {MOIS[int(mf) - 1]} {yf}", "–")
    return time_periode(td, tf, f"{int(dd)} {MOIS[int(md) - 1]}", f"{int(df)} {MOIS[int(mf) - 1]} {yf}", " – ")


def donnees(simple=False):
    sondages = charger_sondages(SONDAGES_PATH)
    candidats = json.loads(CANDIDATS_PATH.read_text(encoding="utf-8"))
    positions = json.loads(POSITIONS_PATH.read_text(encoding="utf-8"))
    photos = json.loads(PHOTOS_PATH.read_text(encoding="utf-8"))

    choix = sondage_affiche(sondages, candidats)
    if not choix:
        sys.exit("ERREUR build_simulateur : aucun sondage de premier tour à afficher")
    sondage, hyp = choix
    bruts = {c: v for c, v in hyp["scores"].items() if c != "autre" and v > 0}
    manquants = sorted(c for c in bruts if c not in positions)
    if manquants:
        sys.exit("ERREUR build_simulateur : pas de position gauche-droite pour "
                 f"{', '.join(manquants)} (data/simulateur_positions.json)")
    hors_referentiel = sorted(c for c in bruts if c not in candidats)
    if hors_referentiel:
        sys.exit(f"ERREUR build_simulateur : candidats absents de data/candidats.json : {hors_referentiel}")
    defaut = {c: v for c, v in arrondi_100(bruts).items() if v > 0}   # 0 % : retiré de la liste

    fiche = {}
    for cid in defaut:
        c = candidats[cid]
        photo = f"photos/{cid}-240.webp"
        fiche[cid] = {"prenom": c.get("prenom", ""), "nom": c["nom"], "couleur": c["couleur"],
                      "pos": positions[cid], "initiales": initiales(c),
                      "photo": photo if cid in photos and (SITE / photo).exists() else None}

    duels = {}
    for entries in load_duels()[0].values():      # entrées triées de la plus récente à la plus ancienne
        a, b = sorted(entries[0]["scores"])
        if a not in fiche or b not in fiche:      # seuls les candidats de la liste peuvent être qualifiés
            continue
        parts = [e["scores"][a] / (e["scores"][a] + e["scores"][b]) * 100
                 for e in entries[:MESURES_REFERENCE]]
        duels[f"{a}|{b}"] = {"a": a, "p": round(sum(parts) / len(parts), 2)}

    data = {"inscrits": INSCRITS, "bn_t1": BN_T1, "url": URL_PAGE if simple else URL_PAGE_COMPLET,
            "simple": simple,
            "defaut": {"scores": defaut, "participation": PARTICIPATION, "mob": MOB, "split": SPLIT},
            "candidats": fiche, "duels": duels}
    source = (f"{lien_institut(sondage['institut'], charger_referentiel())}, {dates_terrain(sondage)}")
    return data, source


def stepper(simple=False):
    etapes = ETAPES_SIMPLE if simple else ETAPES
    items = "".join(
        f'<li><button type="button" data-p="{p}" role="tab"{" class=\"on\" aria-selected=\"true\"" if i == 0 else ""}>'
        f'<span class="dot"><span class="num">{i + 1}</span>{COCHE}</span>'
        f'<span class="lab"><span class="long">{long}</span><span class="court">{court}</span></span></button></li>'
        for i, (p, long, court) in enumerate(etapes))
    return f'<ol class="stepper{" s3" if simple else ""}" role="tablist" aria-label="Étapes">{items}</ol>'


def pane_abstention(retour):
    return f'''<div class="pane" id="p3" role="tabpanel">
      <h2 class="ptitle">Que font ceux qui n'ont pas voté au premier tour ?</h2>
      <div class="rep">
        <div class="hd"><b>Abstentionnistes du 1er tour</b><span id="hAbs"></span></div>
        <div class="bar" id="barAbs"></div>
        <div class="leg" id="legAbs"></div>
        <div class="sl"><label for="mob">Restent chez eux <b class="sv" id="vMob"></b></label><input type="range" id="mob" min="0" max="100" step="1" style="accent-color:var(--grisfonce)"></div>
        <div class="sl"><label for="split">Parmi ceux qui viennent voter <b class="sv" id="vSplit"></b></label><input type="range" id="split" min="0" max="100" step="1" class="duel-sl"></div>
      </div>
      <div class="next"><button class="btn ghost" type="button" data-go="p2">← Reports de voix</button><button class="btn" type="button" data-go="p4">Voir le résultat →</button></div>
    </div>'''


def corps_simple(source):
    """Version simple : premier tour fixé au dernier sondage, reports par famille, 3 étapes.

    Les champs du premier tour (#part, #t1, #total) restent dans la page, masqués :
    le script les met à jour sans les afficher.
    """
    return f'''<main class="sim">
  <h1>Simulez le second tour</h1>
  <p class="chapo">{CHAPO}</p>
  <div class="card" id="sim">
    {stepper(True)}
    <input type="range" id="part" hidden><span id="vPart" hidden></span><div id="t1" hidden></div><div id="total" hidden></div>
    <div class="pane on" id="p2" role="tabpanel">
      <h2 class="ptitle" id="tDuel"></h2>
      <p class="sub" id="qualif">Qualifiés d'après le dernier sondage ({source}) : <span id="qualifTxt"></span></p>
      <div id="reps"></div>
      <div class="next"><button class="btn" type="button" data-go="p3">Étape suivante : les abstentionnistes →</button></div>
    </div>
    {pane_abstention(True)}
    <div class="pane" id="p4" role="tabpanel"><div id="result" aria-live="polite"></div></div>
  </div>
  <div class="complet"><a href="simulateur-complet.html">Version complète : modifier le premier tour et régler chaque candidat →</a></div>
</main>'''


def corps(source):
    return f'''<main class="sim">
  <h1>Simulez le second tour</h1>
  <p class="chapo">{CHAPO}</p>
  <div class="card" id="sim">
    {stepper(False)}
    <div class="pane on" id="p1" role="tabpanel">
      <h2 class="ptitle">Résultats du premier tour</h2>
      <div class="part1"><label for="part">Participation au premier tour (en %) <span class="v" id="vPart"></span></label>
        <input type="range" id="part" min="55" max="90" step="1"></div>
      <div id="t1"></div>
      <div class="total" id="total"></div>
      <p class="sub">Par défaut, scores du dernier sondage : {source}.</p>
      <div class="next"><button class="btn" type="button" data-go="p2">Étape suivante : les reports de voix →</button></div>
    </div>
    <div class="pane" id="p2" role="tabpanel">
      <h2 class="ptitle" id="tDuel"></h2>
      <div id="reps"></div>
      <div class="next"><button class="btn ghost" type="button" data-go="p1">← Premier tour</button><button class="btn" type="button" data-go="p3">Étape suivante : les abstentionnistes →</button></div>
    </div>
    {pane_abstention(False)}
    <div class="pane" id="p4" role="tabpanel"><div id="result" aria-live="polite"></div></div>
  </div>
  <div class="complet"><a href="simulateur-complet.html">Version complète : modifier le premier tour et régler chaque candidat →</a></div>
</main>'''


def corps(source):
    return f'''<main class="sim">
  <h1>Simulez le second tour</h1>
  <p class="chapo">{CHAPO}</p>
  <div class="card" id="sim">
    {stepper(False)}
    <div class="pane on" id="p1" role="tabpanel">
      <h2 class="ptitle">Résultats du premier tour</h2>
      <div class="part1"><label for="part">Participation au premier tour (en %) <span class="v" id="vPart"></span></label>
        <input type="range" id="part" min="55" max="90" step="1"></div>
      <div id="t1"></div>
      <div class="total" id="total"></div>
      <p class="sub">Par défaut, scores du dernier sondage : {source}.</p>
      <div class="next"><button class="btn" type="button" data-go="p2">Étape suivante : les reports de voix →</button></div>
    </div>
    <div class="pane" id="p2" role="tabpanel">
      <h2 class="ptitle" id="tDuel"></h2>
      <div id="reps"></div>
      <div class="next"><button class="btn ghost" type="button" data-go="p1">← Premier tour</button><button class="btn" type="button" data-go="p3">Étape suivante : les abstentionnistes →</button></div>
    </div>
    <div class="pane" id="p3" role="tabpanel">
      <h2 class="ptitle">Que font ceux qui n'ont pas voté au premier tour ?</h2>
      <div class="rep">
        <div class="hd"><b>Abstentionnistes du 1er tour</b><span id="hAbs"></span></div>
        <div class="bar" id="barAbs"></div>
        <div class="leg" id="legAbs"></div>
        <div class="sl"><label for="mob">Restent chez eux <b class="sv" id="vMob"></b></label><input type="range" id="mob" min="0" max="100" step="1" style="accent-color:var(--grisfonce)"></div>
        <div class="sl"><label for="split">Parmi ceux qui viennent voter <b class="sv" id="vSplit"></b></label><input type="range" id="split" min="0" max="100" step="1" class="duel-sl"></div>
      </div>
      <div class="next"><button class="btn ghost" type="button" data-go="p2">← Reports de voix</button><button class="btn" type="button" data-go="p4">Voir le résultat →</button></div>
    </div>
    <div class="pane" id="p4" role="tabpanel"><div id="result" aria-live="polite"></div></div>
  </div>
</main>'''


def page(data, source):
    simple = data["simple"]
    url = URL_PAGE if simple else URL_PAGE_COMPLET
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = ('<link rel="stylesheet" href="assets/simulateur.css?v=2">\n'
             f'<meta property="og:image:alt" content="Simulez le second tour de la présidentielle 2027">')
    body = ((corps_simple(source) if simple else corps(source))
            + f'\n<script type="application/json" id="sim-data">{payload}</script>'
            + '\n<script defer src="assets/simulateur.js?v=3"></script>')
    return render_page(title=TITRE, meta_description=html_mod.escape(DESCRIPTION_SIMPLE if simple else DESCRIPTION),
                       canonical=url, body_content=body, extra_head=extra, og_image=URL_OG)


def page_veille(url):
    body = (f'<main class="sim"><h1>Simulez le second tour</h1>'
            f'<p class="chapo">{VEILLE_TEXTE}</p></main>')
    extra = '<link rel="stylesheet" href="assets/simulateur.css?v=2">'
    return render_page(title=TITRE, meta_description=html_mod.escape(VEILLE_TEXTE), canonical=url,
                       body_content=body, extra_head=extra, og_image=URL_OG)


def image_og():
    """Image Open Graph fixe (1200 × 630), sur le modèle de site/partage/."""
    from PIL import Image, ImageDraw
    from partage_modele import police, FOND, TEXTE, GRIS, BLEU, BLEU_NUIT, RAIL
    img = Image.new("RGB", (1200, 630), FOND)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 1200, 14), fill=BLEU_NUIT)
    d.text((70, 120), "Simulez", font=police("titre", 110), fill=TEXTE)
    d.text((70, 240), "le second tour", font=police("titre", 110), fill=TEXTE)
    d.text((70, 392), "Reports de voix, abstention : à vous de jouer.", font=police("corps", 32), fill=GRIS)
    d.rounded_rectangle((70, 470, 1130, 510), radius=8, fill=RAIL)
    d.rounded_rectangle((70, 470, 600, 510), radius=8, fill=BLEU)
    d.rectangle((598, 458, 602, 522), fill=TEXTE)
    d.text((70, 562), "sondax.fr/simulateur", font=police("titre2", 30), fill=BLEU_NUIT)
    OG_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OG_PATH, optimize=True)


def main():
    if veille.en_veille():
        PAGE_PATH.write_text(page_veille(URL_PAGE), encoding="utf-8")
        PAGE_COMPLET_PATH.write_text(page_veille(URL_PAGE_COMPLET), encoding="utf-8")
        print("Veille électorale : simulateur masqué")
    else:
        for chemin, simple in ((PAGE_PATH, True), (PAGE_COMPLET_PATH, False)):
            data, source = donnees(simple)
            chemin.write_text(page(data, source), encoding="utf-8")
            print(f"Écrit {chemin.relative_to(ROOT)} : {len(data['defaut']['scores'])} candidats, "
                  f"{len(data['duels'])} duels sondés")
    image_og()
    print(f"Écrit {OG_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
