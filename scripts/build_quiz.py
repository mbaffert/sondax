#!/usr/bin/env python3
"""Génère le « Quiz d'affinité avec les candidats » (site/quiz/).

- site/quiz/index.html : le jeu. Gabarit statique + site/assets/quiz.{css,js} ;
  les données utiles sont écrites au build dans <script id="quiz-data"> :
  thèmes, propositions jouables (texte, porteurs, liens), candidats (nom
  affiché, portrait, crédit photo). Tout le calcul se fait dans le navigateur ;
  seuls les thèmes choisis et le candidat final sont comptés, anonymement, dans
  Umami (événements quiz-theme et quiz-resultat, envoyés par quiz.js).
- site/quiz/propositions.html : toutes les propositions de la base, par thème,
  avec leurs candidats et leurs sources (filtre par candidat en JS).
- site/quiz/methode.html : « Comment ça marche ? » (sources par candidat issues
  de data/quiz/programmes.json).

Sources : data/quiz/propositions.json, data/quiz/programmes.json,
data/candidats.json, data/photos.json (+ site/photos/<id>-240.webp).
Le build échoue si une proposition cite un candidat ou une source inconnus.
"""

import html as html_mod
import json
import pathlib
import sys
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "scripts"))

from balise_time import time_tag
from site_template import render_page
import partage_quiz

QUIZ = ROOT / "data" / "quiz"
PROPOSITIONS_PATH = QUIZ / "propositions.json"
PROGRAMMES_PATH = QUIZ / "programmes.json"
CANDIDATS_PATH = ROOT / "data" / "candidats.json"
PHOTOS_PATH = ROOT / "data" / "photos.json"
OUT = SITE / "quiz"
BASE_URL = "https://sondax.fr/quiz/"

NB_THEMES, NB_CHOIX, NB_ECRAN = 5, 3, 10
BAREME = (3, 2, 1)
VERSION_ASSETS = 6

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]

e = html_mod.escape


def date_longue(iso):
    y, m, d = iso.split("-")
    jour = "1er" if d == "01" else str(int(d))
    return time_tag(iso, f"{jour} {MOIS[int(m) - 1]} {y}")


def nom_affiche(c):
    return f"{c.get('prenom', '')} {c['nom']}".strip()


def initiales(c):
    return (c.get("prenom", c["nom"])[:1] + c["nom"].removeprefix("de ")[:1]).upper()


def cle_tri(c):
    """Ordre alphabétique : nom de famille sans particule, puis prénom."""
    import unicodedata
    brut = f"{c['nom'].removeprefix('de ')} {c.get('prenom', '')}".lower()
    return "".join(ch for ch in unicodedata.normalize("NFD", brut) if unicodedata.category(ch) != "Mn")


def charger():
    props = json.loads(PROPOSITIONS_PATH.read_text(encoding="utf-8"))
    progs = json.loads(PROGRAMMES_PATH.read_text(encoding="utf-8"))
    candidats = json.loads(CANDIDATS_PATH.read_text(encoding="utf-8"))
    photos = json.loads(PHOTOS_PATH.read_text(encoding="utf-8"))

    themes = {t["id"] for t in props["themes"]}
    sources = {s["id"] for c in progs["candidats"] for s in c["sources"]}
    erreurs, ids = [], Counter(p["id"] for p in props["propositions"])
    erreurs += [f"identifiant en double : {i}" for i, n in ids.items() if n > 1]
    for p in props["propositions"]:
        if p["theme"] not in themes:
            erreurs.append(f"{p['id']} : thème inconnu {p['theme']}")
        if not p["porteurs"]:
            erreurs.append(f"{p['id']} : aucun porteur")
        for po in p["porteurs"]:
            if po["candidat"] not in candidats:
                erreurs.append(f"{p['id']} : candidat absent de data/candidats.json : {po['candidat']}")
            if po["source"] not in sources:
                erreurs.append(f"{p['id']} : source absente de programmes.json : {po['source']}")
            if not po.get("url", "").startswith("http"):
                erreurs.append(f"{p['id']} : url manquante pour {po['candidat']}")
    for c in progs["candidats"]:
        if c["id"] not in candidats:
            erreurs.append(f"programmes.json : candidat absent de data/candidats.json : {c['id']}")
    if erreurs:
        sys.exit("ERREUR build_quiz :\n  " + "\n  ".join(erreurs))
    return props, progs, candidats, photos


def fiches_candidats(ids, candidats, photos, prefixe="../"):
    fiches = {}
    for cid in ids:
        c = candidats[cid]
        fiche = {"nom": nom_affiche(c), "tri": cle_tri(c), "init": initiales(c), "photo": None}
        ph = photos.get(cid)
        if ph and (SITE / f"photos/{cid}-240.webp").exists():
            fiche["photo"] = f"{prefixe}photos/{cid}-240.webp"
            fiche["credit"] = {"auteur": ph.get("auteur", ""), "licence": ph.get("licence", ""),
                               "url": ph.get("source", "")}
        fiches[cid] = fiche
    return fiches


def porteurs_uniques(p):
    vus, res = set(), []
    for po in p["porteurs"]:
        if po["candidat"] not in vus:
            vus.add(po["candidat"])
            res.append(po)
    return res


# ---------------------------------------------------------------- page du jeu

def donnees_jeu(props, candidats, photos):
    jouables = [p for p in props["propositions"] if p.get("jouable")]
    ids = sorted({po["candidat"] for p in jouables for po in p["porteurs"]})
    return {
        "maj": props["mis_a_jour"],
        "regles": {"themes": NB_THEMES, "choix": NB_CHOIX, "ecran": NB_ECRAN, "bareme": list(BAREME)},
        "themes": [{"id": t["id"], "nom": t["nom"]} for t in props["themes"]],
        "props": [{"id": p["id"], "t": p["theme"], "x": p["texte"],
                   "p": [{"c": po["candidat"], "u": po["url"], "o": 1 if po.get("officiel", True) else 0}
                         for po in porteurs_uniques(p)]}
                  for p in jouables],
        "cands": fiches_candidats(ids, candidats, photos),
    }


def corps_jeu(nb_props, nb_cands):
    return f'''<main class="quiz" id="quiz">
  <section class="qz-ecran is-on" id="qz-accueil" aria-labelledby="qz-titre">
    <div class="qz-hero">
      <span class="qz-sticker">Le quiz Sondax</span>
      <h1 id="qz-titre" tabindex="-1">Pour qui voter en 2027&nbsp;? <span class="qz-mark">Le test</span></h1>
      <p class="qz-lead">Vous ne savez pas encore pour qui voter&nbsp;? Choisissez les propositions qui vous parlent, sans savoir qui les porte. À la fin, on révèle de quel candidat vous êtes vraiment proche.</p>
      <ul class="qz-stats" aria-label="Le quiz en bref">
        <li><b>5</b><span>thèmes</span></li>
        <li><b>15</b><span>propositions</span></li>
        <li><b>3</b><span>minutes</span></li>
      </ul>
      <button type="button" class="qz-btn qz-btn-grand" id="qz-commencer" disabled>Commencer</button>
      <p class="qz-liens"><a href="methode.html">Comment ça marche&nbsp;?</a><span aria-hidden="true">·</span><a href="propositions.html">Les {nb_props} propositions</a></p>
    </div>
    <noscript><p class="qz-noscript">Le quiz a besoin de JavaScript. Vous pouvez consulter <a href="propositions.html">toutes les propositions et leurs candidats</a>.</p></noscript>
    <section class="qz-apropos" aria-labelledby="qz-apropos-titre">
      <h2 id="qz-apropos-titre">Un test pour savoir pour qui voter, sans étiquette</h2>
      <p>Ce quiz ne vous demande pas si vous êtes d'accord avec un candidat&nbsp;: il vous montre ses idées sans son nom.
      Vous choisissez 5 thèmes parmi 10, puis vos 3 propositions préférées sur chacun, tirées des programmes des
      {nb_cands} candidats déclarés à la présidentielle 2027. Le test dure environ 3 minutes et chaque proposition renvoie à sa source.
      C'est un point de départ pour découvrir les programmes, pas une consigne de vote.</p>
    </section>
  </section>
  <section class="qz-ecran" id="qz-themes" aria-labelledby="qz-themes-titre" hidden></section>
  <section class="qz-ecran" id="qz-jeu" aria-labelledby="qz-jeu-titre" hidden></section>
  <section class="qz-ecran" id="qz-resultat" aria-labelledby="qz-res-titre" hidden></section>
  <p class="qz-annonce" id="qz-annonce" aria-live="polite"></p>
  <p class="qz-pied">Propositions tirées des programmes et sites officiels des {nb_cands} candidats déclarés. <a href="methode.html">Méthode</a></p>
</main>'''


def page_jeu(data):
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    titre = "Pour qui voter en 2027 ? Le test : quel candidat vous correspond — sondax.fr"
    desc = ("Vous ne savez pas pour qui voter ? Ce test vous fait choisir des propositions anonymes "
            "sur 5 thèmes, puis révèle le candidat 2027 dont vous êtes le plus proche.")
    extra = f'<link rel="stylesheet" href="../assets/quiz.css?v={VERSION_ASSETS}">'
    body = (corps_jeu(len(data["props"]), len(data["cands"]))
            + f'\n<script type="application/json" id="quiz-data">{payload}</script>'
            + f'\n<script defer src="../assets/quiz.js?v={VERSION_ASSETS}"></script>')
    return render_page(title=titre, meta_description=e(desc), canonical=BASE_URL,
                       body_content=body, extra_head=extra, depth=1)


# ------------------------------------------------- page « Toutes les propositions »

def lien_source(po, nom):
    presse = "" if po.get("officiel", True) else " (presse)"
    return (f'<a class="qz-src" href="{e(po["url"])}" target="_blank" rel="noopener" '
            f'aria-label="Source{presse} : {e(nom)} (nouvel onglet)">Source{presse}</a>')


def page_propositions(props, candidats):
    par_theme = defaultdict(list)
    for p in props["propositions"]:
        par_theme[p["theme"]].append(p)
    ids = sorted({po["candidat"] for p in props["propositions"] for po in p["porteurs"]},
                 key=lambda c: cle_tri(candidats[c]))
    n_total = len(props["propositions"])
    n_jouables = sum(1 for p in props["propositions"] if p.get("jouable"))

    options = "".join(f'<option value="{c}">{e(nom_affiche(candidats[c]))}</option>' for c in ids)
    sommaire = "".join(
        f'<a class="qz-puce" href="#theme-{t["id"]}">{e(t["nom"])} <span>{len(par_theme[t["id"]])}</span></a>'
        for t in props["themes"])

    sections = []
    for t in props["themes"]:
        items = []
        for p in sorted(par_theme[t["id"]], key=lambda p: p["texte"].lower()):
            pors = porteurs_uniques(p)
            qui = "".join(
                f'<li><span class="qz-qui">{e(nom_affiche(candidats[po["candidat"]]))}</span>'
                f'{lien_source(po, nom_affiche(candidats[po["candidat"]]))}</li>' for po in pors)
            hors = '' if p.get("jouable") else '<span class="qz-tag">Non tirée dans le jeu</span>'
            items.append(f'<li class="qz-pcard" data-c="{" ".join(po["candidat"] for po in pors)}">'
                         f'<p class="qz-ptexte">{e(p["texte"])}{hors}</p><ul class="qz-porteurs">{qui}</ul></li>')
        sections.append(f'<section class="qz-tsec" id="theme-{t["id"]}"><h2>{e(t["nom"])} '
                        f'<span class="qz-nb">{len(items)}</span></h2><ul class="qz-plist">{"".join(items)}</ul></section>')

    body = f'''<main class="quiz qz-doc">
  <nav class="fil" aria-label="Fil d'Ariane"><a href="../">Sondax</a> › <a href="./">Pour qui voter en 2027&nbsp;?</a> › Toutes les propositions</nav>
  <h1>Toutes les propositions du quiz</h1>
  <p class="qz-chapo">{n_total} propositions courtes, réécrites à partir des programmes et sites officiels des candidats,
  dont {n_jouables} sont tirées au hasard dans le <a href="./">quiz</a>. Chacune renvoie vers sa source.</p>
  <p class="qz-maj">Base mise à jour le {date_longue(props["mis_a_jour"])}. Elle est complétée chaque semaine au fil de la publication
  des programmes&nbsp;; pour la plupart des candidats, ces programmes sont encore incomplets.</p>
  <div class="qz-filtre">
    <label for="qz-filtre">Filtrer par candidat</label>
    <select id="qz-filtre"><option value="">Tous les candidats</option>{options}</select>
    <output id="qz-filtre-nb" aria-live="polite"></output>
  </div>
  <nav class="qz-sommaire" aria-label="Thèmes">{sommaire}</nav>
  {"".join(sections)}
  <p class="qz-fin"><a class="qz-btn" href="./">Jouer au quiz</a> <a class="qz-btn qz-btn-ghost" href="methode.html">Comment ça marche&nbsp;?</a></p>
</main>'''
    titre = "Toutes les propositions des candidats à la présidentielle 2027 — Test pour qui voter, sondax.fr"
    desc = (f"Les {n_total} propositions du quiz Sondax, classées par thème, avec le ou les candidats "
            "qui les portent et le lien vers leur source.")
    extra = f'<link rel="stylesheet" href="../assets/quiz.css?v={VERSION_ASSETS}">'
    body += f'\n<script defer src="../assets/quiz.js?v={VERSION_ASSETS}"></script>'
    return render_page(title=titre, meta_description=e(desc), canonical=BASE_URL + "propositions.html",
                       body_content=body, extra_head=extra, depth=1)


# ------------------------------------------------------------ page méthode

TYPES_SOURCE = {"programme": "programme", "site_campagne": "site de campagne", "document_parti": "document du parti",
                "discours": "discours", "entretien": "entretien", "tribune": "tribune"}


def page_methode(props, progs, candidats):
    n_props = Counter(po["candidat"] for p in props["propositions"] for po in porteurs_uniques(p))
    declares = [c for c in progs["candidats"] if c.get("statut") == "declare"]
    n_complets = sum(1 for c in declares if c.get("programme_publie"))
    blocs = []
    for c in sorted(progs["candidats"], key=lambda c: cle_tri(candidats[c["id"]])):
        cand = candidats[c["id"]]
        etat = ("Programme complet publié" if c.get("programme_publie") else "Programme encore partiel")
        srcs = "".join(
            f'<li><a href="{e(s["url"])}" target="_blank" rel="noopener">{e(s["titre"])}</a>'
            f'<span class="qz-meta">{e(s.get("editeur", ""))}'
            f'{" · " + TYPES_SOURCE.get(s.get("type"), s.get("type", "")) if s.get("type") else ""}'
            f'{" · presse" if not s.get("officiel", True) else ""}'
            f'{" · " + date_longue(s["date"]) if s.get("date") else ""}</span></li>'
            for s in c["sources"])
        blocs.append(f'<details class="qz-cand"><summary><span class="qz-cnom">{e(nom_affiche(cand))}</span>'
                     f'<span class="qz-cinfo">{n_props.get(c["id"], 0)} propositions · {etat}</span></summary>'
                     f'<ul>{srcs}</ul></details>')

    body = f'''<main class="quiz qz-doc">
  <nav class="fil" aria-label="Fil d'Ariane"><a href="../">Sondax</a> › <a href="./">Pour qui voter en 2027&nbsp;?</a> › Comment ça marche</nav>
  <h1>Comment ça marche&nbsp;?</h1>
  <p class="qz-chapo">Le <a href="./">quiz</a> vous fait choisir des propositions sans vous dire qui les porte.
  Voici d'où elles viennent et comment le résultat est calculé.</p>

  <div class="qz-etapes">
    <section><h2><span class="qz-num">1</span>D'où viennent les propositions&nbsp;?</h2>
    <p>Des programmes et sites officiels des {len(declares)} candidats déclarés au {date_longue("2026-12-12")}&nbsp;:
    programme, site de campagne, documents du parti, discours. Quand un candidat n'a encore rien publié d'officiel sur un sujet,
    un article de presse peut servir de source&nbsp;; il est alors signalé «&nbsp;presse&nbsp;». La liste complète est
    <a href="#sources">en bas de cette page</a>.</p></section>

    <section><h2><span class="qz-num">2</span>Comment sont-elles écrites&nbsp;?</h2>
    <p>Chaque proposition est réécrite en une phrase courte et neutre&nbsp;: une seule idée, aucun nom de candidat ou de parti,
    aucun slogan, les chiffres conservés quand ils font la mesure. Si deux candidats proposent vraiment la même chose,
    ils partagent la même proposition. Toutes s'affichent de la même façon, sans couleur de camp.</p></section>

    <section><h2><span class="qz-num">3</span>Comment sont-elles tirées&nbsp;?</h2>
    <p>Vous choisissez 5 thèmes parmi 10, présentés dans un ordre tiré au hasard. Pour chaque thème, le quiz tire
    {NB_ECRAN} propositions au hasard, en en prenant au plus une par candidat&nbsp;: aucun candidat n'est
    surreprésenté. S'il y a moins de {NB_ECRAN} candidats sur un thème, certains en ont une deuxième, tirée au hasard.
    Le bouton «&nbsp;Autres propositions&nbsp;» refait le tirage.</p></section>

    <section><h2><span class="qz-num">4</span>Comment le score est-il calculé&nbsp;?</h2>
    <p>Sur chaque thème, vous classez vos 3 propositions préférées&nbsp;: la 1<sup>re</sup> rapporte <b>3 points</b>,
    la 2<sup>e</sup> <b>2 points</b>, la 3<sup>e</sup> <b>1 point</b>, à chaque candidat qui la porte. Le total va de 0
    à 30 points. À égalité, passe devant le candidat dont on vous a montré le moins de propositions (il a «&nbsp;marqué&nbsp;»
    plus souvent), puis l'ordre alphabétique.</p></section>

    <section><h2><span class="qz-num">5</span>Les limites</h2>
    <p>Un candidat qui n'a rien publié sur un thème ne peut pas marquer de points sur ce thème. Or les programmes sont encore
    incomplets pour la plupart des candidats ({n_complets} sur {len(declares)} ont publié un programme complet)&nbsp;: la base
    est complétée chaque semaine. Le quiz est un jeu pour découvrir les propositions, pas une consigne de vote.</p></section>

    <section><h2><span class="qz-num">6</span>Vos réponses restent anonymes</h2>
    <p>Le calcul se fait entièrement dans votre navigateur. Pour savoir quels thèmes intéressent et quels résultats sortent,
    Sondax compte de façon anonyme les 5&nbsp;thèmes que vous choisissez et le candidat dont vous êtes le plus proche, avec
    Umami, l'outil de mesure d'audience du site (sans cookie ni compte). Les propositions que vous classez ne sont jamais
    envoyées. Rien n'est gardé en mémoire après la fermeture de la page, ni écrit dans son adresse.</p></section>
  </div>

  <h2 id="sources">Les sources, candidat par candidat</h2>
  <p class="qz-maj">Sources à jour au {date_longue(progs["mis_a_jour"])}&nbsp;; propositions mises à jour le {date_longue(props["mis_a_jour"])}.
  <a href="propositions.html">Voir toutes les propositions</a>.</p>
  <div class="qz-cands">{"".join(blocs)}</div>
  <p class="qz-fin"><a class="qz-btn" href="./">Jouer au quiz</a> <a class="qz-btn qz-btn-ghost" href="propositions.html">Toutes les propositions</a></p>
</main>'''
    titre = "Test « Pour qui voter en 2027 ? » : comment ça marche — sondax.fr"
    desc = ("Origine des propositions, tirage au hasard, barème 3-2-1, limites et confidentialité : "
            "la méthode du test « Pour qui voter en 2027 ? » de Sondax.")
    extra = f'<link rel="stylesheet" href="../assets/quiz.css?v={VERSION_ASSETS}">'
    return render_page(title=titre, meta_description=e(desc), canonical=BASE_URL + "methode.html",
                       body_content=body, extra_head=extra, depth=1)


def main():
    props, progs, candidats, photos = charger()
    OUT.mkdir(parents=True, exist_ok=True)
    data = donnees_jeu(props, candidats, photos)
    (OUT / "index.html").write_text(page_jeu(data), encoding="utf-8")
    (OUT / "propositions.html").write_text(page_propositions(props, candidats), encoding="utf-8")
    (OUT / "methode.html").write_text(page_methode(props, progs, candidats), encoding="utf-8")
    # Partage du résultat : une page (aperçu social) et une image par candidat
    n_partage = partage_quiz.generer(data["cands"])
    sans_photo = sorted(c for c, f in data["cands"].items() if not f["photo"])
    print(f"Écrit site/quiz/ (index, propositions, methode) : {len(data['props'])} propositions jouables, "
          f"{len(data['cands'])} candidats, {len(data['themes'])} thèmes, {n_partage} images de partage"
          + (f" ; sans portrait : {', '.join(sans_photo)}" if sans_photo else ""))


if __name__ == "__main__":
    main()
