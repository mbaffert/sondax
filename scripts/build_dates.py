#!/usr/bin/env python3
"""Injecte les dates de build dans le HTML de toutes les pages.

Remplace :
- le contenu de <div id="footer-run"> dans le footer de toutes les pages
- le contenu de <p id="compteur-sondages"> sous le H1 de l'accueil
- dans sondages.html : <title>, meta description, og:title, og:description et
  h1#titre-sondages, qui portent le nombre de sondages, ainsi que le paragraphe
  d'introduction p#intro-sondages
- dans index.html : <title>, meta description, og:title et og:description, qui
  portent le dernier sondage (institut et date de fin de terrain). Le sondage est
  celui du bloc « Dernier sondage » (build_index_premier_tour.sondage_affiche) ;
  sans sondage, les textes écrits à la main sont laissés tels quels

Données :
- Nombre de sondages : entrées de sondages.json
- Nombre d'instituts : clés distinctes du référentiel (alias regroupés)
- Dernier sondage intégré : terrain_fin max de sondages.json
- Revid Wikipédia : revid max de sondages.json
- Date de vérification : date du build (aujourd'hui)
"""

import json, pathlib, datetime, re, html as html_mod

from instituts import charger_referentiel, compter_instituts, slug_institut
from balise_time import time_tag
from build_header import load_all_sondages
from build_index_premier_tour import sondage_affiche, load_json, CANDIDATS_PATH, SERIES_PATH, MOIS_ABBREV
from chiffres_moyenne import top_moyenne, phrase_chiffres
import veille
from sondages_io import charger as charger_sondages

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def date_lettres(iso):
    y, m, d = iso.split("-")
    return f"{int(d)} {MOIS[int(m) - 1]} {y}"


def compute_dates():
    sondages = charger_sondages(ROOT / "data" / "sondages.json")

    # Dernier sondage
    last_sondage = max(sondages, key=lambda s: s["terrain_fin"])
    last_date = last_sondage["terrain_fin"]

    # Dernier revid
    revids = [s.get("revid") for s in sondages if s.get("revid")]
    last_revid = max(revids) if revids else None

    # Date du build
    build_date = datetime.date.today().isoformat()

    return {
        "n_sondages": len(sondages),
        "n_instituts": compter_instituts(sondages, charger_referentiel()),
        "last_date": last_date,
        "last_revid": last_revid,
        "build_date": build_date,
    }


def compteur_html(n_sondages, n_instituts, build_date, **_):
    date = date_lettres(build_date).replace(" ", "\u00a0")  # pas de « 2026 » seul à la ligne
    return (f"{n_sondages}\u00a0sondages · {n_instituts}\u00a0instituts · "
            f"mis à jour le {time_tag(build_date, date)}")


def footer_html(n_sondages, last_date, last_revid, build_date, **_):
    parts = [f"{n_sondages}\u00a0sondages agrégés"]
    parts.append(f"Dernier sondage intégré\u00a0: {time_tag(last_date, date_lettres(last_date))}")
    parts.append(f"Données vérifiées le {time_tag(build_date, date_lettres(build_date))}")
    if last_revid:
        parts.append(
            f'revid\u00a0: <a href="https://fr.wikipedia.org/w/index.php?oldid={last_revid}" '
            f'target="_blank" style="color:inherit">{last_revid}</a>'
        )
    return " · ".join(parts)


def sondages_page_textes(n_sondages, n_instituts, last_date, **_):
    """Textes de sondages.html qui portent le nombre de sondages."""
    titre = f"Sondages présidentielle 2027 : les {n_sondages} sondages"
    description = (f"Les {n_sondages} sondages de la présidentielle 2027, listés par institut "
                   f"et par date, avec le détail de chaque sondage : scores, marges "
                   f"d’erreur et configurations testées.")
    return {
        r'<title>.*?</title>': f'<title>{titre} — sondax.fr</title>',
        r'<meta name="description" content="[^"]*">': f'<meta name="description" content="{description}">',
        r'<meta property="og:title" content="[^"]*">': f'<meta property="og:title" content="{titre}">',
        r'<meta property="og:description" content="[^"]*">': f'<meta property="og:description" content="{description}">',
        r'<h1 id="titre-sondages">.*?</h1>': (f'<h1 id="titre-sondages">Les {n_sondages}\u00a0sondages '
                                              f'de la présidentielle 2027, un par un</h1>'),
        r'<p id="intro-sondages"[^>]*>.*?</p>': (
            f'<p id="intro-sondages" style="font-size:14.5px;color:var(--gris);margin:0 0 18px;">Tous les sondages des présidentielles 2027, institut par '
            f'institut\u00a0: {n_sondages}\u00a0sondages publiés par {n_instituts}\u00a0instituts, le plus récent '
            f'terminé le {time_tag(last_date, date_lettres(last_date))}. Tous les chiffres dans un seul tableau\u00a0: '
            f'<a href="liste-sondages.html">liste complète des sondages</a>.</p>'),
    }


def inject_textes(html_content, textes, page):
    for motif, remplacement in textes.items():
        html_content, n = re.subn(motif, lambda _: remplacement, html_content)
        if n != 1:
            raise ValueError(f"{page} : {motif} trouvé {n} fois (1 attendu)")
    return html_content


def inject_sondages_page(html_content, textes):
    return inject_textes(html_content, textes, "sondages.html")


def inject_accueil(html_content, textes):
    return inject_textes(html_content, textes, "index.html")


TITRE_ACCUEIL = "Sondage présidentielle 2027 : moyenne et derniers sondages (màj {maj}) — sondax.fr"
# Titre avec les chiffres : les deux premiers de la moyenne, pour que le résultat
# Google montre d'emblée « qui est à combien » (meilleur taux de clic). Google coupe
# vers 60 caractères : l'ancien titre « … : Le Pen 32 %, Mélenchon 18 % (au 17/12)
# — sondax.fr » s'affichait « … Mélenchon 18 ... », date perdue. On garde donc le
# premier gabarit qui tient dans TITRE_MAX : avec la date si elle tient, sinon sans
# (la date ouvre alors la phrase du bloc premier tour, que Google prend pour
# extrait). Pas de suffixe « — sondax.fr » : Google affiche déjà le nom du site
# au-dessus du titre. Sans chiffres ou en veille : TITRE_ACCUEIL, avec suffixe.
TITRES_ACCUEIL_CHIFFRES = ("Sondage présidentielle 2027 au {maj} : {chiffres}",
                           "Sondage présidentielle 2027 : {chiffres}")
TITRE_NB = 2
TITRE_MAX = 60
DESCRIPTION_MAX = 160
# Gabarit de la description : les chiffres de la moyenne Sondax d'abord, jamais retirés.
DESCRIPTION_ACCUEIL = ("Sondage présidentielle 2027 : {chiffres} (moyenne Sondax au {maj}). "
                       "Dernier sondage {dernier}")
SUITE_ACCUEIL = ", seconds tours, marchés"
# Pendant la veille électorale (loi de 1977), aucun chiffre n'est publié.
DESCRIPTION_ACCUEIL_VEILLE = ("Moyenne des sondages présidentielle 2027, dernier sondage {dernier}, "
                              "duels de second tour et cotes des marchés de prédiction. "
                              "Mise à jour quotidienne.")


def description_accueil(top, maj, institut, dates, maxi=DESCRIPTION_MAX):
    """Meta description de l'accueil, au plus `maxi` caractères, chiffres toujours
    présents. Ordre des concessions : on retire d'abord « , seconds tours, marchés »,
    puis on raccourcit la date du dernier sondage (`dates`, de la plus longue à la
    plus courte) ; en dernier recours, on retire la mention du dernier sondage."""
    chiffres = phrase_chiffres(top)
    def texte(date, suite):
        return DESCRIPTION_ACCUEIL.format(chiffres=chiffres, maj=maj,
                                          dernier=f"{institut} du {date}") + suite + "."
    essais = [texte(dates[0], SUITE_ACCUEIL)] + [texte(d, "") for d in dates]
    for t in essais:
        if len(t) <= maxi:
            return t
    return f"Sondage présidentielle 2027 : {chiffres} (moyenne Sondax au {maj})."


def dates_courtes(iso):
    """Date de terrain de la plus longue à la plus courte : « 29 septembre »,
    « 29 sept. », « 29/09 »."""
    _, m, d = iso.split("-")
    jour = "1er" if int(d) == 1 else str(int(d))
    return [f"{jour} {MOIS[int(m) - 1]}", f"{jour} {MOIS_ABBREV[int(m) - 1]}",
            f"{int(d):02d}/{m}"]


def image_partage_accueil():
    """URL de l'image datée du graphique du premier tour (partage_premier_tour.py,
    1200 × 630, chiffres du jour), ou None si elle n'a pas été produite (veille
    électorale). Image de partage de l'accueil : un lien partagé, et Google Discover,
    montrent les courbes du jour au lieu du logo. Datée, elle échappe aux caches
    des réseaux, qui ne rechargent pas une image sous la même URL."""
    images = sorted((SITE / "partage").glob("premier-tour-*.png"))
    return f"https://sondax.fr/partage/{images[-1].name}" if images else None


def accueil_textes(sondages, candidats, referentiel, build_date, top=None):
    """Textes de index.html qui portent le dernier sondage, ou None sans sondage.

    Le titre porte les deux premiers de la moyenne et la date de mise à jour
    (build_date, celle du compteur sous le H1) ; sans chiffres ou en veille
    électorale, il reprend TITRE_ACCUEIL. La description porte le dernier sondage, celui du
    bloc « Dernier sondage » ; sa date est raccourcie pour tenir en
    DESCRIPTION_MAX. Elle commence par les chiffres de la moyenne Sondax (`top`,
    de chiffres_moyenne.top_moyenne) ; sans eux, ou en veille électorale, elle
    reprend le texte sans chiffres.
    """
    choix = sondage_affiche(sondages, candidats)
    if not choix:
        return None
    sondage = choix[0]
    slug = slug_institut(sondage["institut"], referentiel)
    institut = referentiel[slug]["nom"] if slug else sondage["institut"]
    dates = dates_courtes(sondage["terrain_fin"])

    def premier_qui_tient(modele, maxi):
        for d in dates:
            texte = modele.format(dernier=f"{institut} du {d}")
            if len(texte) <= maxi:
                return texte
        return modele.format(dernier=f"{institut} du {dates[-1]}")

    _, m, d = build_date.split("-")
    titre = TITRE_ACCUEIL.format(maj=f"{d}/{m}").removesuffix(" — sondax.fr")
    suffixe = " — sondax.fr"
    if top and not veille.en_veille():
        essais = [g.format(chiffres=phrase_chiffres(top[:nb]), maj=f"{int(d)}/{m}")
                  for nb in range(TITRE_NB, 0, -1) for g in TITRES_ACCUEIL_CHIFFRES]
        titre = next((t for t in essais if len(t) <= TITRE_MAX), essais[-1])
        suffixe = ""
        description = description_accueil(top, f"{int(d)}/{m}", institut, dates)
    else:
        description = premier_qui_tient(DESCRIPTION_ACCUEIL_VEILLE, DESCRIPTION_MAX)
    titre, description = html_mod.escape(titre), html_mod.escape(description)
    image = image_partage_accueil() if top and not veille.en_veille() else None
    return {
        **({r'<meta property="og:image" content="[^"]*">':
            f'<meta property="og:image" content="{image}">'} if image else {}),
        r'<title>.*?</title>': f'<title>{titre}{suffixe}</title>',
        r'<meta name="description" content="[^"]*">': f'<meta name="description" content="{description}">',
        r'<meta property="og:title" content="[^"]*">': f'<meta property="og:title" content="{titre}">',
        r'<meta property="og:description" content="[^"]*">': f'<meta property="og:description" content="{description}">',
    }


def inject_into_footer(html_content, footer_text):
    """Injecte les dates dans le div#footer-run de chaque page."""
    replacement = f'<div id="footer-run">{footer_text}</div>'
    # Remplacer le div vide ou déjà rempli
    return re.sub(r'<div id="footer-run">.*?</div>', replacement, html_content)


def inject_compteur(html_content, compteur_text):
    """Injecte le compteur dans le p#compteur-sondages (accueil)."""
    replacement = f'<p id="compteur-sondages">{compteur_text}</p>'
    return re.sub(r'<p id="compteur-sondages">.*?</p>', replacement, html_content)


def main():
    stats = compute_dates()
    footer_text = footer_html(**stats)
    compteur_text = compteur_html(**stats)
    textes_sondages = sondages_page_textes(**stats)
    candidats = load_json(CANDIDATS_PATH)
    top = top_moyenne(load_json(SERIES_PATH), candidats)
    textes_accueil = accueil_textes(load_all_sondages(), candidats,
                                    charger_referentiel(), stats["build_date"], top)

    # Injecter dans toutes les pages HTML du site
    count = 0
    for html_path in sorted(SITE.rglob("*.html")):
        content = html_path.read_text(encoding="utf-8")
        new_content = inject_compteur(inject_into_footer(content, footer_text), compteur_text)
        if html_path == SITE / "sondages.html":
            new_content = inject_sondages_page(new_content, textes_sondages)
        if html_path == SITE / "index.html" and textes_accueil:
            new_content = inject_accueil(new_content, textes_accueil)
        if new_content != content:
            html_path.write_text(new_content, encoding="utf-8")
            count += 1

    print(f"Dates injectées dans {count} pages "
          f"({stats['n_sondages']} sondages, {stats['n_instituts']} instituts)")


if __name__ == "__main__":
    main()
