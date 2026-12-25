#!/usr/bin/env python3
"""Formulaire d'inscription aux alertes (Brevo) : pied de page de toutes les pages et accueil.

Sur l'accueil, il est aussi sous « Dernier sondage » : build_index_premier_tour.py y place
`bloc_accueil()`. Le reste de ce fichier concerne la colonne « Alertes » du pied de page.

À lancer en fin de build, une fois toutes les pages générées, sur le modèle de
`build_header.py --injecter` (avant inline_css.py, qui intègre alertes.css en <style>) :

    python scripts/build_alertes.py --injecter

Pour chaque page de site/ qui a un <div class="footer-inner">, le script :
- insère (ou remplace, entre les marqueurs BEGIN/END) la colonne #alertes ;
- ajoute le lien vers assets/alertes.css et le script assets/alertes.js (defer).
Idempotent. Le formulaire a une seule source : ce fichier. Il fonctionne aussi sans
JavaScript (POST classique vers Brevo) ; alertes.js l'envoie sans quitter la page.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

# Formulaire Brevo « Visiteurs Sondax » (liste 2), tiré du code d'intégration fourni par Brevo.
URL_BREVO = ("https://0e3faef2.sibforms.com/serve/MUIFAGNvXYmZf3bC18apYwOWxNKLCys-kx8g8ML-mjRZDhxWNhD1eM50QnwVAiQQ1pnQciwdQl6cCllE1c8"
             "NiTVNv3OQtnsfna9DDkQ7d5iSW6__T7qfaUmf7Y96qq-4nAZ7NKmLq6WjHS_P887jcPq7rQSzjxE2N1xYEEC_XM7HtpQ5SHXPIEr98UrCBXbvikMUtb1FuFoQcWT89g==")

DEBUT = "<!-- BEGIN:alertes -->"
FIN = "<!-- END:alertes -->"

FORMULAIRE = f"""      <form action="{URL_BREVO}" method="post">
        <div class="al-ligne">
          <input type="email" name="EMAIL" placeholder="votre e-mail" aria-label="Votre adresse e-mail" autocomplete="email" required>
          <button type="submit">M’abonner</button>
        </div>
        <label class="al-opt"><input type="checkbox" name="OPT_IN" value="1" required> J’accepte de recevoir des e-mails de Sondax</label>
        <div class="al-piege" aria-hidden="true"><input type="text" name="email_address_check" value="" tabindex="-1" autocomplete="off"></div>
        <input type="hidden" name="locale" value="fr">
        <input type="hidden" name="html_type" value="simple">
        <p class="al-msg" role="alert" hidden></p>
      </form>
"""

COLONNE = f"""    {DEBUT}
    <div class="footer-alertes" id="alertes" data-alertes>
      <div class="footer-col-title">Alertes</div>
      <p class="al-intro">Soyez informé de chaque nouveau sondage.</p>
{FORMULAIRE}    </div>
    {FIN}
"""


def bloc_accueil():
    """Formulaire affiché sous le dernier sondage, sur l'accueil."""
    return ('  <div class="ds-alerte" data-alertes data-nosnippet>\n'
            '    <p class="al-intro">Soyez informé de chaque nouveau sondage</p>\n'
            f'{FORMULAIRE}  </div>')


BLOC = re.compile(r"[ ]*" + re.escape(DEBUT) + r".*?" + re.escape(FIN) + r"\n?", re.S)
OUVERTURE = re.compile(r'<div class="footer-inner( al-grille)?">')


def injecter_page(html, prefixe):
    """Page avec la colonne Alertes, le CSS et le script ; inchangée sans pied de page."""
    html = BLOC.sub("", html)                      # idempotence : on repart d'une page sans colonne
    m = OUVERTURE.search(html)
    if not m:
        return html
    debut = m.start()
    fin = html.index("</footer>", debut)
    # Pied de page en colonnes (titres de colonne) : la grille passe à 5 colonnes
    colonnes = "footer-col-title" in html[debut:fin]
    ouverture = '<div class="footer-inner al-grille">' if colonnes else '<div class="footer-inner">'
    html = html[:debut] + ouverture + html[m.end():]
    fin = html.index("</footer>", debut)
    if colonnes:
        # avant la dernière colonne (celle de #footer-run : état de la collecte, contact)
        run = html.index('id="footer-run"', debut)
        i = html.rfind("\n    <div", debut, run) + 1
    else:
        # pied de page simple (pages d'élections) : en fin de bloc
        i = html.rfind("\n  </div>", debut, fin) + 1
    html = html[:i] + COLONNE + html[i:]

    if "assets/alertes.css" not in html:
        lien = f'<link rel="stylesheet" href="{prefixe}assets/alertes.css?v=1">\n'
        html = html.replace("</head>", lien + "</head>", 1)
    html = re.sub(r"assets/alertes\.js\?v=\d+", "assets/alertes.js?v=3", html)
    if "assets/alertes.js" not in html:
        k = html.rindex("</body>")
        html = html[:k] + f'<script defer src="{prefixe}assets/alertes.js?v=3"></script>\n' + html[k:]
    return html


def injecter():
    n = 0
    for chemin in sorted(SITE.rglob("*.html")):
        html = chemin.read_text(encoding="utf-8")
        profondeur = len(chemin.relative_to(SITE).parts) - 1
        nouveau = injecter_page(html, "../" * profondeur)
        if nouveau != html:
            chemin.write_text(nouveau, encoding="utf-8")
        if DEBUT in nouveau:
            n += 1
    print(f"Colonne Alertes injectée dans {n} pages")


if __name__ == "__main__":
    if "--injecter" in sys.argv[1:]:
        injecter()
    else:
        sys.exit(__doc__)
