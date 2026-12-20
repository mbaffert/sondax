#!/usr/bin/env python3
"""Encarts de promotion du quiz, entièrement cliquables vers /quiz/.

- Accueil (site/index.html, avant Rétro-Sondax) et page « Tous les sondages »
  (site/sondages.html, au-dessus des filtres) : bannière avec les portraits
  « pop art » des 4 candidats du quiz en tête de la moyenne Sondax du jour
  (dernière entrée de data/modele_history.json, donc à lancer après modele.py).
- Pages candidat (site/<id>.html) : encart personnalisé juste avant le bloc du
  modèle Sondax, pour chaque candidat du quiz (data/quiz/programmes.json) qui a
  une page et un portrait.

Le bloc est écrit entre les marqueurs <!-- BEGIN:promo-quiz --> / <!-- END:promo-quiz -->,
posés au premier passage. Idempotent. Feuille : site/assets/promo-quiz.css
(intégrée en <style> par inline_css.py).

Usage : python scripts/build_promo_quiz.py
"""

import html
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA = ROOT / "data"
BEGIN, END = "<!-- BEGIN:promo-quiz -->", "<!-- END:promo-quiz -->"
ANCRE_ACCUEIL = "<!-- BEGIN:bloc-retro -->"
ANCRE_SONDAGES = '  <div class="filters">'
ANCRE_CANDIDAT = "<!-- BEGIN:modele-candidat -->"
COULEURS = ("#FFE14D", "#FF6A4D", "#7FD3F7", "#9BE38A")   # mêmes fonds que le quiz
LIEN_CSS = '<link rel="stylesheet" href="assets/promo-quiz.css?v=1">'
FLECHE = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" '
          'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>')


def e(s):
    return html.escape(s, quote=True)


def nom(c):
    return f"{c.get('prenom', '')} {c['nom']}".strip()


def a_photo(cid):
    return (SITE / f"photos/{cid}-240.webp").exists()


def case(cid, couleur, alt):
    return (f'<span class="pq-case" style="background:{couleur}">'
            f'<img src="photos/{cid}-240.webp" alt="{e(alt)}" width="120" height="120" loading="lazy"></span>')


def bloc_banniere(top, candidats, emplacement):
    cases = "".join(case(cid, COULEURS[i], f"{nom(candidats[cid])} façon pop art") for i, cid in enumerate(top))
    return (f'{LIEN_CSS}\n<a class="pq" href="/quiz/" data-umami-event="quiz-promo" '
            f'data-umami-event-emplacement="{emplacement}">\n'
            f'  <span class="pq-texte"><span class="pq-tag">Nouveau · le test Sondax</span>'
            f'<span class="pq-titre">De quel candidat êtes&#8209;vous <em>vraiment</em> proche&nbsp;?</span>'
            f'<span class="pq-cta">Faire le test {FLECHE}</span></span>\n'
            f'  <span class="pq-pop">{cases}</span>\n</a>')


def bloc_candidat(cid, candidats):
    n = nom(candidats[cid])
    cases = "".join(case(cid, coul, "" if i else f"Portrait de {n} façon pop art") for i, coul in enumerate(COULEURS))
    return (f'{LIEN_CSS}\n<a class="pq pq--carte" href="/quiz/" data-umami-event="quiz-promo" '
            f'data-umami-event-emplacement="candidat-{cid}">\n'
            f'  <span class="pq-pop">{cases}</span>\n'
            f'  <span class="pq-texte"><span class="pq-tag">Le test Sondax</span>'
            f'<span class="pq-titre">{e(n).replace(" ", "&nbsp;", 1)} est-{"elle" if candidats[cid].get("genre", "").lower() == "f" else "il"} '
            f'<em>votre match</em>&nbsp;?</span>'
            f'<span class="pq-cta">Faire le test {FLECHE}</span></span>\n</a>')


def injecter(chemin, ancre, bloc):
    contenu = chemin.read_text(encoding="utf-8")
    if BEGIN not in contenu:
        if ancre not in contenu:
            return False
        contenu = contenu.replace(ancre, f"{BEGIN}\n{END}\n{ancre}", 1)
    debut, fin = contenu.index(BEGIN) + len(BEGIN), contenu.index(END)
    contenu = contenu[:debut] + "\n" + bloc + "\n" + contenu[fin:]
    chemin.write_text(contenu, encoding="utf-8")
    return True


def main():
    candidats = json.loads((DATA / "candidats.json").read_text(encoding="utf-8"))
    progs = json.loads((DATA / "quiz" / "programmes.json").read_text(encoding="utf-8"))
    quiz = [c["id"] for c in progs["candidats"] if c["id"] in candidats]
    historique = json.loads((DATA / "modele_history.json").read_text(encoding="utf-8"))
    moyennes = historique[-1]["moyennes"]
    top = [cid for cid, _ in sorted(moyennes.items(), key=lambda kv: -kv[1])
           if cid in quiz and a_photo(cid)][:4]
    if len(top) < 4:
        sys.exit(f"build_promo_quiz : moins de 4 candidats du quiz avec portrait dans la moyenne ({top})")

    for page, ancre, emplacement in (("index.html", ANCRE_ACCUEIL, "accueil"),
                                     ("sondages.html", ANCRE_SONDAGES, "sondages")):
        if not injecter(SITE / page, ancre, bloc_banniere(top, candidats, emplacement)):
            sys.exit(f"build_promo_quiz : ancre {ancre!r} introuvable dans {page}")

    faites = []
    for cid in quiz:
        page = SITE / f"{cid}.html"
        if page.exists() and a_photo(cid) and injecter(page, ANCRE_CANDIDAT, bloc_candidat(cid, candidats)):
            faites.append(cid)
    print(f"build_promo_quiz : accueil et sondages ({', '.join(top)}) ; {len(faites)} page(s) candidat : {', '.join(faites)}")


if __name__ == "__main__":
    main()
