"""Gabarit HTML partagé par tous les scripts de build.

Usage :
    from site_template import render_page
    html = render_page(
        title="Mon titre — sondax.fr",
        meta_description="Description pour le SEO.",
        canonical="https://sondax.fr/ma-page.html",
        body_content="<main>...</main>",
        extra_head="<style>...</style>",  # optionnel
        depth=0,  # 0 = racine, 1 = sous-dossier
    )
"""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


def _prefix(depth):
    """Préfixe de chemin relatif pour les assets."""
    return "../" * depth if depth else ""


# Polices auto-hébergées (assets/fonts/, licence OFL : assets/fonts/LICENSE).
# Seules deux polices sont préchargées : celles visibles dès le haut de page
# (texte courant IBM Plex Sans, titres et logo Space Grotesk), en version variable
# (un fichier pour toutes les graisses).
POLICES_PRELOAD = ("ibm-plex-sans-latin-wght-normal.woff2",
                   "space-grotesk-latin-wght-normal.woff2")


def head_commun(p=""):
    """Balises <head> communes à toutes les pages : polices auto-hébergées
    (préchargement + @font-face) et manifeste pour agents IA (ARD, ai-catalog).
    `p` : préfixe relatif vers la racine du site ("" ou "../")."""
    preload = "\n".join(
        f'<link rel="preload" href="{p}assets/fonts/{f}" as="font" type="font/woff2" crossorigin>'
        for f in POLICES_PRELOAD)
    return (f'{preload}\n'
            f'<link rel="stylesheet" href="{p}assets/fonts.css?v=2">\n'
            f'<link rel="ard" href="/.well-known/ard.json">\n'
            f'<link rel="ai-catalog" href="/.well-known/ai-catalog.json">')


def photo_attrs(chemin, taille, prefixe=""):
    """Attributs src/srcset/sizes d'un portrait de candidat affiché à `taille` px.

    `chemin` : JPEG relatif à la racine du site (« photos/le-pen.jpg »). scripts/photos.py
    écrit à côté <slug>-96.webp et <slug>-240.webp : le navigateur prend le 96 px
    pour un affichage ≤ 48 px (écran normal ou 2x) et le 240 px au-delà. Le JPEG
    reste en src (navigateurs sans srcset) ; si les WebP manquent, seul src est émis."""
    src = f'src="{prefixe}{chemin}"'
    base = chemin[:-4] if chemin.endswith(".jpg") else None
    if base and all((SITE / f"{base}-{t}.webp").exists() for t in (96, 240)):
        return (f'{src} srcset="{prefixe}{base}-96.webp 96w, {prefixe}{base}-240.webp 240w" '
                f'sizes="{taille}px"')
    return src


FOOTER_CSS = """  footer.site-footer { background: var(--bleu-nuit); color: rgba(255,255,255,0.72); padding: 34px 28px 26px; font-size: 13px; }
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
  }"""


def footer_html(p="", sources_extra=""):
    """Pied de page commun à toutes les pages. `sources_extra` : HTML ajouté à la
    colonne « Données » (sources propres à une page)."""
    return f'''<footer class="site-footer">
  <div class="footer-inner">
    <div>
      <div style="margin-bottom:10px;">
        <img src="{p}assets/logo-sondax-blanc.svg" alt="Sondax" width="71" height="22" style="height:22px;">
      </div>
    </div>
    <div>
      <div class="footer-col-title">Données</div>
      <div style="display:flex;flex-direction:column;gap:5px;">
        <a href="https://fr.wikipedia.org/wiki/Liste_de_sondages_sur_l%27%C3%A9lection_pr%C3%A9sidentielle_fran%C3%A7aise_de_2027" target="_blank">Sondages · Wikipédia (CC BY-SA 4.0)</a>
        Cotes · Polymarket{sources_extra}
      </div>
    </div>
    <div>
      <div class="footer-col-title">Le site</div>
      <div style="display:flex;flex-direction:column;gap:5px;">
        <a href="{p}modele-sondax.html">Modèle Sondax</a>
        <a href="{p}methodologie.html">Méthode</a>
        <a href="{p}sondages.html">Tous les sondages</a>
        <a href="{p}second-tour/">Second tour</a>
        <a href="{p}donnees.html">Données</a>
        <a href="{p}a-propos.html">À propos</a>
      </div>
    </div>
    <div>
      <div id="footer-run"></div>
      <div><a href="mailto:contact@sondax.fr">Contact</a></div>
      <div>Hébergeur · <a href="https://pages.github.com" target="_blank">GitHub Pages</a></div>
    </div>
  </div>
</footer>'''


def render_page(*, title, meta_description, canonical, body_content,
                extra_head="", depth=0, og_type="website",
                og_image="https://sondax.fr/assets/og-default.png"):
    p = _prefix(depth)
    return f'''<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{meta_description}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="sondax.fr">
<meta property="og:locale" content="fr_FR">
<meta property="og:url" content="{canonical}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{meta_description}">
<meta property="og:image" content="{og_image}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{canonical}">
<script data-goatcounter="https://sondax.goatcounter.com/count"
        async src="//gc.zgo.at/count.js"></script>
<script defer src="https://cloud.umami.is/script.js" data-website-id="205c9a15-ea11-4c8f-a575-e932120d1306"></script>
<script defer src="{p}assets/premiere-visite.js"></script>
<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48">
<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="/icon-512.png">
{head_commun(p)}
<link rel="stylesheet" href="{p}assets/header.css?v=6">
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

  main {{ max-width: 1180px; margin: 0 auto; padding: 24px 28px 64px; }}
  h1 {{ font-family: var(--titre); font-size: 28px; font-weight: 700; letter-spacing: -0.02em; margin: 0 0 18px; }}
  h2 {{ font-family: var(--titre); font-size: 22px; font-weight: 600; letter-spacing: -0.02em; margin: 24px 0 12px; }}

  .fil {{ font-family: var(--mono); font-size: 10.5px; letter-spacing: .14em;
          text-transform: uppercase; color: var(--gris); padding: 0 0 18px; }}

  table {{ border-collapse: collapse; width: 100%; font-size: 14px; }}
  th, td {{ padding: 8px 12px; text-align: left; border-bottom: 1px solid var(--bord); }}
  th {{ font-weight: 600; font-size: 12px; color: var(--gris); text-transform: uppercase;
       letter-spacing: 0.06em; font-family: var(--mono); }}
  td {{ font-variant-numeric: tabular-nums; }}

  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 4px;
            font-size: 11px; font-weight: 600; }}
  .badge-principale {{ background: #E8F5E9; color: #2E7D32; }}

{FOOTER_CSS}
</style>
{extra_head}
</head>
<body>

<div id="site-header" class="sh"></div>
<script defer src="{p}assets/header-data.js?v=3"></script>
<script defer src="{p}assets/header.js?v=10"></script>

{body_content}

{footer_html(p)}

</body>
</html>'''
