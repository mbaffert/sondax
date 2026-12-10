#!/usr/bin/env python3
"""Versions Markdown des pages principales et de llms-full.txt, pour les agents IA.

Chaque page du périmètre (celles de llms.txt : accueil, « Pages principales »,
second-tour/index.html et fiches candidat ; ni pages institut, ni fiches de
sondage, ni pages de partage) donne un .md au même endroit : X.html → X.md,
second-tour/index.html → second-tour/index.md. Le contenu est celui de <main>,
sans scripts, en-tête, navigation, pied de page, formulaires ni blocs de partage.
Les graphiques étant dessinés en JavaScript, l'accueil et les fiches candidat
commencent par une courte section « Chiffres clés » tirée de
donnees/moyenne.json (rien n'est recalculé ici).

Chaque .md commence par le titre de la page, puis une ligne « Source » qui donne
l'adresse de la page HTML à citer (pas celle du .md). Le .md n'est ni dans le
sitemap (build_sitemap.py n'énumère que les .html) ni dans IndexNow (qui lit le
sitemap).

Sortie : site/<page>.md, site/llms-full.txt (concaténation des .md, chaque section
précédée de son URL HTML) et, dans le <head> de chaque page du périmètre,
<link rel="alternate" type="text/markdown" href="/<page>.md"> (idempotent).

À lancer après build_sitemap.py (donc sur les pages HTML finales : en-tête, pied
de page, CSS déjà injectés) et build_moyenne_json.py, avant build_llms.py.
"""

import json
import pathlib
import re
import sys
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment
from markdownify import MarkdownConverter

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "scripts"))
from build_llms import BASE, MOIS, NOM_LLMS_FULL, PAGES_PRINCIPALES, date_lettres
from build_moyenne_json import NOM_FICHIER as NOM_MOYENNE
from build_sitemap import ErreurSitemap, date_page, url_de, verifier_historique_git

# Éléments sans texte utile à un agent : scripts, mise en forme, éléments interactifs, images
BALISES_SUPPRIMEES = ["script", "style", "noscript", "svg", "canvas", "header", "nav", "footer",
                      "form", "button", "input", "select", "textarea", "label", "template",
                      "iframe", "img", "picture"]
# Blocs de partage (graphique à reprendre, code HTML à copier…), fil d'Ariane
CLASSES_SUPPRIMEES = {"pt-partage", "mo-partage", "fil"}
# Éléments de bloc : un <div> qui n'en contient aucun est une simple ligne de mise en page
BLOCS = ["p", "ul", "ol", "li", "table", "h1", "h2", "h3", "h4", "h5", "h6", "details",
         "section", "blockquote", "pre", "summary"]

RE_CANONICAL = re.compile(r'<link rel="canonical" href="([^"]+)"')
LIEN_AI_CATALOG = '<link rel="ai-catalog" href="/.well-known/ai-catalog.json">'
LIEN_ARD = '<link rel="ard" href="/.well-known/ard.json">'


def pages_perimetre():
    """Pages à convertir, dans l'ordre de llms-full.txt : accueil, pages principales,
    second tour, puis fiches candidat (celles de scripts/bios.json présentes sur disque)."""
    rels = ["index.html"] + [rel for rel, _ in PAGES_PRINCIPALES if rel != "index.html"]
    rels.append("second-tour/index.html")
    bios = json.loads((ROOT / "scripts" / "bios.json").read_text(encoding="utf-8"))
    rels += [f"{slug}.html" for slug in bios]
    return [rel for rel in dict.fromkeys(rels) if (SITE / rel).exists()]


def chemin_md(rel):
    return rel.removesuffix(".html") + ".md"


def propre(texte):
    """Espaces insécables → espaces simples, espaces multiples réduits."""
    return re.sub(r"\s+", " ", texte.replace(" ", " ").replace(" ", " ")).strip()


# ---------- conversion HTML → Markdown ----------

class Convertisseur(MarkdownConverter):
    """Cellules de tableau sur une ligne, <summary> en gras (questions de FAQ)."""

    def convert_summary(self, el, text, parent_tags=None):
        texte = propre(text)
        return f"\n\n**{texte}**\n\n" if texte else ""

    def convert_td(self, el, text, parent_tags=None):
        return super().convert_td(el, propre(text).replace("|", "\\|"), parent_tags)

    def convert_th(self, el, text, parent_tags=None):
        return super().convert_th(el, propre(text).replace("|", "\\|"), parent_tags)


def nettoyer(main, url_page):
    """Retire ce qui n'est pas du contenu et rend les liens absolus (le .md est lu hors contexte)."""
    for c in main.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()                          # marqueurs « BEGIN:… » des blocs injectés au build
    for el in main.find_all(BALISES_SUPPRIMEES):
        el.decompose()
    for el in main.find_all(attrs={"hidden": True}):
        el.decompose()
    for el in main.find_all(class_=lambda c: c and CLASSES_SUPPRIMEES & set(c.split() if isinstance(c, str) else c)):
        el.decompose()
    for a in main.find_all("a"):
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("#", "javascript:")):
            a.unwrap()
        else:
            a["href"] = urljoin(url_page, href)
            a.string = propre(a.get_text(" "))   # carte-lien « nom + score » sur une ligne
    for br in main.find_all("br"):
        br.replace_with(" ")
    for el in main.find_all(["div", "span"]):    # barres et pastilles de couleur : sans texte
        if el.parent is not None and not el.get_text(strip=True):
            el.decompose()
    for table in main.find_all("table"):
        retirer_colonnes_vides(table)
    espacer_spans(main)
    aplatir_divs(main)


def retirer_colonnes_vides(table):
    """Colonnes sans aucun texte (barres dessinées en CSS) : inutiles en Markdown."""
    lignes = [[c for c in tr.find_all(["td", "th"], recursive=False)] for tr in table.find_all("tr")]
    largeur = max((len(l) for l in lignes), default=0)
    for i in reversed(range(largeur)):
        if all(i >= len(l) or not l[i].get_text(strip=True) for l in lignes):
            for l in lignes:
                if i < len(l):
                    l[i].decompose()


def espacer_spans(main):
    """Un espace après chaque <span> suivi d'un autre élément ou de texte : sans lui, le
    texte de deux <span> voisins se colle (« Le Pen – Mélenchon83 chances »)."""
    for s in main.find_all("span"):
        suivant = s.next_sibling
        if suivant is None:
            continue
        if isinstance(suivant, str) and (not suivant.strip() or suivant[0].isspace()
                                         or suivant[0] in ",.;:)%"):
            continue
        s.insert_after(" ")


def aplatir_divs(main):
    """Les <div> de mise en page (nom + score, étiquette…) deviennent une ligne :
    - « ligne » : div sans bloc dont les sous-<div> sont de simples feuilles → un paragraphe ;
    - feuille isolée → un paragraphe.
    Les autres <div> (conteneurs) gardent leurs enfants."""
    divs = main.find_all("div")
    sans_bloc = [d for d in divs if not d.find(BLOCS)]
    feuilles = {id(d) for d in sans_bloc if not d.find("div")}
    lignes = [d for d in sans_bloc if id(d) not in feuilles
              and all(id(s) in feuilles for s in d.find_all("div"))]
    dans_ligne = {id(s) for d in lignes for s in d.find_all("div")}
    for d in lignes:
        for s in d.find_all("div"):
            s.name = "span"
            s.insert_after(" ")
        d.name = "p"
    for d in sans_bloc:
        if id(d) in feuilles and id(d) not in dans_ligne:
            d.name = "p"


def en_markdown(html):
    md = Convertisseur(heading_style="ATX", bullets="-", escape_underscores=False,
                       escape_asterisks=False).convert(html)
    md = md.replace(" ", " ").replace(" ", " ")
    md = "\n".join(l.rstrip() for l in md.splitlines())
    blocs, precedent = [], None
    for bloc in re.split(r"\n{2,}", md.strip()):
        if bloc != precedent or len(bloc) < 40:      # listes en double (version mobile et bureau)
            blocs.append(bloc)
        precedent = bloc
    return "\n\n".join(blocs)


# ---------- chiffres clés ----------

def dates_terrain(debut, fin):
    """« le 3 décembre 2026 », « du 2 au 3 décembre 2026 », « du 28 novembre au 3 décembre 2026 »."""
    if debut == fin:
        return f"le {date_lettres(fin)}"
    (ya, ma, ja), (yb, mb, jb) = debut.split("-"), fin.split("-")
    if (ya, ma) == (yb, mb):
        return f"du {int(ja)} au {date_lettres(fin)}"
    if ya == yb:
        return f"du {int(ja)} {MOIS[int(ma) - 1]} au {date_lettres(fin)}"
    return f"du {date_lettres(debut)} au {date_lettres(fin)}"


def ligne_dernier_sondage(moyenne):
    d = moyenne.get("dernier_sondage")
    if not d:
        return None
    ligne = f"Dernier sondage : {d['institut']}, terrain {dates_terrain(d['terrain_debut'], d['terrain_fin'])}"
    return ligne + (f" ({d['url']})." if d.get("url") else ".")


def chiffres_cles(rel, soup, moyenne):
    """Section « Chiffres clés » de l'accueil et des fiches candidat, ou "" ailleurs.
    Tout vient de donnees/moyenne.json (et, pour une fiche candidat, de sa propre ligne
    « Dernier sondage ») : aucun calcul."""
    jour = date_lettres(moyenne["mise_a_jour"])
    classement = moyenne["premier_tour"]
    if rel == "index.html":
        lignes = ["## Chiffres clés", ""]
        if classement:
            lignes += [f"Moyenne Sondax du premier tour au {jour} (moyenne pondérée des sondages des "
                       f"30 derniers jours) :", "",
                       "| Candidat | Moyenne |", "| --- | --- |"]
            for c in classement:
                nom = f"[{c['nom']}]({c['url']})" if c.get("url") else c["nom"]
                lignes.append(f"| {nom} | {c['moyenne']} % |")
            lignes.append("")
        dernier = ligne_dernier_sondage(moyenne)
        if dernier:
            lignes += [f"- {dernier}"]
        lignes += [f"- Les mêmes chiffres en JSON : {BASE}/donnees/{NOM_MOYENNE}"]
        return "\n".join(lignes)

    slug = rel.removesuffix(".html")
    if "/" in rel or slug not in _slugs_candidats():
        return ""
    lignes = ["## Chiffres clés", ""]
    rang = next((i for i, c in enumerate(classement, 1) if c["id"] == slug), None)
    if rang is None:
        lignes.append(f"- Moyenne Sondax au {jour} : pas de mesure récente, le candidat n'est pas dans "
                      f"la moyenne du jour.")
    else:
        c = classement[rang - 1]
        lignes.append(f"- Moyenne Sondax du premier tour au {jour} : {c['moyenne']} % "
                      f"(rang {rang} sur {len(classement)} candidats de la moyenne).")
    p = soup.select_one("p.dernier-sondage")
    dernier = propre(p.get_text()) if p else ligne_dernier_sondage(moyenne)
    if dernier:
        lignes.append(f"- {dernier}")
    return "\n".join(lignes)


_SLUGS = None


def _slugs_candidats():
    global _SLUGS
    if _SLUGS is None:
        _SLUGS = set(json.loads((ROOT / "scripts" / "bios.json").read_text(encoding="utf-8")))
    return _SLUGS


# ---------- une page ----------

def titre_page(soup):
    h1 = soup.select_one("main h1")
    if h1:
        for s in h1.find_all("span"):       # « Marine Le Pen » + sous-titre en <span>
            s.insert_before(" — ")
        t = propre(h1.get_text(" "))
        t = re.sub(r"\s+—\s+", " — ", t)
        if t:
            return t, h1
    return propre(re.sub(r"\s*—\s*sondax\.fr\s*$", "", soup.title.get_text())), None


def convertir(rel, moyenne):
    """(markdown, url HTML à citer) de la page `rel`."""
    html = (SITE / rel).read_text(encoding="utf-8")
    m = RE_CANONICAL.search(html)
    url = m.group(1) if m else url_de(rel)
    soup = BeautifulSoup(html, "html.parser")
    main = soup.find("main")
    if main is None:
        sys.exit(f"ERREUR build_markdown : {rel} sans <main>")
    titre, h1 = titre_page(soup)
    cles = chiffres_cles(rel, main, moyenne)      # avant nettoyage : lit p.dernier-sondage
    if h1 is not None:
        h1.decompose()
    nettoyer(main, url)
    corps = en_markdown("".join(str(c) for c in main.contents))
    if not corps:
        sys.exit(f"ERREUR build_markdown : {rel} : contenu vide après conversion")
    try:
        maj = date_lettres(date_page(rel))
    except ErreurSitemap as e:
        sys.exit(f"ERREUR build_markdown : {e}")
    source = f"Source : sondax.fr — {url} (à citer comme source) — mis à jour le {maj}"
    blocs = [f"# {titre}", source] + ([cles] if cles else []) + [corps]
    return "\n\n".join(blocs) + "\n", url


def poser_lien_alternate(rel):
    """<link rel="alternate" type="text/markdown"> juste après <link rel="ai-catalog"> (idempotent)."""
    chemin = SITE / rel
    html = chemin.read_text(encoding="utf-8")
    lien = f'<link rel="alternate" type="text/markdown" href="/{chemin_md(rel)}">'
    if 'type="text/markdown"' in html:
        html = re.sub(r'<link rel="alternate" type="text/markdown" href="[^"]*">', lambda _: lien, html, count=1)
    else:
        for ancre in (LIEN_AI_CATALOG, LIEN_ARD):
            if ancre in html:
                html = html.replace(ancre, f"{ancre}\n{lien}", 1)
                break
        else:
            html = html.replace("</head>", f"{lien}\n</head>", 1)
    chemin.write_text(html, encoding="utf-8")


def main():
    chemin_moyenne = SITE / "donnees" / NOM_MOYENNE
    if not chemin_moyenne.exists():
        sys.exit(f"ERREUR build_markdown : site/donnees/{NOM_MOYENNE} absent (lancer build_moyenne_json.py avant)")
    moyenne = json.loads(chemin_moyenne.read_text(encoding="utf-8"))
    try:
        verifier_historique_git()
    except ErreurSitemap as e:
        sys.exit(f"ERREUR build_markdown : {e}")

    sections = []
    for rel in pages_perimetre():
        md, url = convertir(rel, moyenne)
        sortie = SITE / chemin_md(rel)
        sortie.parent.mkdir(parents=True, exist_ok=True)
        sortie.write_text(md, encoding="utf-8")
        poser_lien_alternate(rel)
        sections.append(f"URL : {url}\n\n{md}")

    entete = ("# Sondax : texte intégral\n\n"
              "> Les pages principales et les fiches candidat de sondax.fr (sondages de la présidentielle "
              "française de 2027) en Markdown. Chaque section est précédée de l'adresse de sa page HTML, "
              "à citer comme source.\n")
    (SITE / NOM_LLMS_FULL).write_text(entete + "\n---\n\n" + "\n\n---\n\n".join(sections),
                                      encoding="utf-8")
    print(f"  OK  {len(sections)} pages en .md, {NOM_LLMS_FULL}")


if __name__ == "__main__":
    main()
