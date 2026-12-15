#!/usr/bin/env python3
"""Partage du résultat du quiz : une page et une image par candidat.

Appelé par build_quiz.py. Pour chaque candidat du quiz, écrit dans
site/quiz/resultat/ (dossier généré, ignoré par git) :
- <id>.jpg : image 1200 × 630, portrait pop art (même traitement que les
  vignettes du quiz : 4 cases gris contrasté sur fonds vifs, trame de points),
  « Selon le test Sondax, je suis le plus proche de X. Et toi ? » ;
- <id>.html : la page qu'on partage. Elle porte og:image et og:title propres au
  candidat, pour l'aperçu sur WhatsApp, X, Bluesky, Facebook…, puis renvoie
  aussitôt le visiteur vers /quiz/?r=<id>. Redirection noindex, hors sitemap,
  canonical vers /quiz/.

Le bouton « Partager mon résultat » de quiz.js partage cette page, et l'image
elle-même quand le téléphone sait partager un fichier.
"""

import html as html_mod
import pathlib

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
SORTIE = SITE / "quiz" / "resultat"
POLICES = pathlib.Path(__file__).resolve().parent / "fonts"
BASE_URL = "https://sondax.fr/quiz/"

W, H = 1200, 630
NUIT, ENCRE, JAUNE, BLANC = (11, 46, 111), (32, 38, 50), (255, 225, 77), (255, 255, 255)
FONDS = [(255, 225, 77), (255, 106, 77), (127, 211, 247), (155, 227, 138)]   # POP_FONDS de quiz.js

e = html_mod.escape


def police(nom, taille):
    fichiers = {"titre": "space-grotesk-latin-700-normal.woff",
                "titre2": "space-grotesk-latin-600-normal.woff",
                "corps": "ibm-plex-sans-latin-400-normal.woff"}
    return ImageFont.truetype(str(POLICES / fichiers[nom]), taille)


def case_pop(photo, fond, cote, initiales):
    """Une case de la mosaïque : portrait gris contrasté multiplié sur le fond."""
    if photo is not None:
        g = ImageOps.fit(photo, (cote, cote), Image.LANCZOS)
        g = ImageOps.grayscale(g)
        g = ImageEnhance.Contrast(g).enhance(1.6)
        g = ImageEnhance.Brightness(g).enhance(1.15).convert("RGB")
        case = ImageChops.multiply(Image.new("RGB", (cote, cote), fond), g).convert("RGBA")
    else:
        case = Image.new("RGBA", (cote, cote), fond + (255,))
        d = ImageDraw.Draw(case)
        d.text((cote / 2, cote / 2), initiales, font=police("titre", cote // 3), fill=ENCRE, anchor="mm")
    trame = Image.new("RGBA", (cote, cote), (0, 0, 0, 0))
    d = ImageDraw.Draw(trame)
    pas = max(5, cote // 40)
    r = pas * 0.26
    for y in range(0, cote, pas):
        for x in range(0, cote, pas):
            d.ellipse([x + pas / 2 - r, y + pas / 2 - r, x + pas / 2 + r, y + pas / 2 + r], fill=ENCRE + (55,))
    return Image.alpha_composite(case, trame)


def mosaique(photo, initiales, cote=205, ecart=10, bord=12):
    taille = 2 * cote + ecart + 2 * bord
    m = Image.new("RGBA", (taille, taille), ENCRE + (255,))
    for i, fond in enumerate(FONDS):
        x = bord + (i % 2) * (cote + ecart)
        y = bord + (i // 2) * (cote + ecart)
        m.paste(case_pop(photo, fond, cote, initiales), (x, y))
    return m.rotate(2.5, resample=Image.BICUBIC, expand=True)


def lignes(texte, fnt, largeur, draw):
    """Découpe `texte` en lignes de moins de `largeur` px."""
    mots, out, cour = texte.split(), [], ""
    for m in mots:
        essai = f"{cour} {m}".strip()
        if draw.textlength(essai, font=fnt) <= largeur or not cour:
            cour = essai
        else:
            out.append(cour)
            cour = m
    out.append(cour)
    return out


def image_resultat(nom, photo, initiales):
    im = Image.new("RGB", (W, H), NUIT)
    # halo bleu en bas à droite, comme la carte résultat du quiz
    halo = Image.new("L", (W, H), 0)
    ImageDraw.Draw(halo).ellipse([W - 380, H - 260, W + 180, H + 300], fill=140)
    halo = halo.filter(ImageFilter.GaussianBlur(90))
    im = Image.composite(Image.new("RGB", (W, H), (10, 98, 220)), im, halo)

    mos = mosaique(photo, initiales)
    im.paste(mos, (52, (H - mos.height) // 2), mos)

    d = ImageDraw.Draw(im)
    x, larg = 590, W - 590 - 56
    d.text((x, 108), "Selon le test Sondax,", font=police("corps", 34), fill=BLANC)
    d.text((x, 152), "je suis le plus proche de", font=police("corps", 34), fill=BLANC)
    taille = 76
    while True:
        fnt = police("titre", taille)
        ls = lignes(nom, fnt, larg, d)
        if len(ls) <= 2 and all(d.textlength(l, font=fnt) <= larg for l in ls) or taille <= 44:
            break
        taille -= 4
    y = 222
    for l in ls:
        d.text((x, y), l, font=fnt, fill=BLANC)
        y += int(taille * 1.08)
    # pastille « Et toi ? » (le texte partagé tutoie : c'est le joueur qui écrit à ses amis)
    fnt = police("titre", 36)
    tw = d.textlength("Et toi ?", font=fnt)
    y += 26
    d.rounded_rectangle([x, y, x + tw + 52, y + 64], radius=32, fill=JAUNE)
    d.text((x + 26, y + 32), "Et toi ?", font=fnt, fill=ENCRE, anchor="lm")
    d.text((W - 56, H - 46), "sondax.fr/quiz", font=police("titre2", 28), fill=JAUNE, anchor="rs")
    return im


def page_redirection(cid, nom):
    titre = f"Selon le test Sondax, je suis le plus proche de {nom}. Et toi, tu es plus proche de qui ?"
    desc = ("Pour qui voter en 2027 ? Le test : choisissez des propositions anonymes sur 5 thèmes "
            "et découvrez de quel candidat à la présidentielle vous êtes le plus proche.")
    cible = f"../?r={cid}"
    return f'''<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>{e(titre)}</title>
<meta name="robots" content="noindex">
<link rel="canonical" href="{BASE_URL}">
<meta name="description" content="{e(desc)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="sondax.fr">
<meta property="og:locale" content="fr_FR">
<meta property="og:url" content="{BASE_URL}resultat/{cid}.html">
<meta property="og:title" content="{e(titre)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{BASE_URL}resultat/{cid}.jpg">
<meta property="og:image:width" content="{W}">
<meta property="og:image:height" content="{H}">
<meta name="twitter:card" content="summary_large_image">
<meta http-equiv="refresh" content="0;url={cible}">
<script>location.replace("{cible}");</script>
</head>
<body>
<p>Redirection vers <a href="{cible}">le test Sondax « Pour qui voter en 2027 ? »</a>.</p>
</body>
</html>
'''


def generer(cands):
    """`cands` : {id: {"nom", "init", "photo"(webp relatif à site/quiz/) …}} (donnees_jeu)."""
    SORTIE.mkdir(parents=True, exist_ok=True)
    for f in SORTIE.iterdir():
        f.unlink()
    for cid, c in cands.items():
        photo = None
        jpg = SITE / "photos" / f"{cid}.jpg"
        if c.get("photo") and jpg.exists():
            photo = Image.open(jpg).convert("RGB")
        image_resultat(c["nom"], photo, c["init"]).save(SORTIE / f"{cid}.jpg", quality=86, optimize=True)
        (SORTIE / f"{cid}.html").write_text(page_redirection(cid, c["nom"]), encoding="utf-8")
    return len(cands)
