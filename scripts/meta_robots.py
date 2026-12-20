#!/usr/bin/env python3
"""Balise <meta name="robots" content="max-image-preview:large"> dans toutes les pages.

Sans elle, Google ne montre que des vignettes dans Discover et dans les résultats
mobiles : la grande image n'est autorisée qu'avec max-image-preview:large. Les
pages qui portent déjà une balise robots (noindex des pages de partage) sont
laissées telles quelles. Idempotent ; à lancer une fois toutes les pages écrites.

Usage : python scripts/meta_robots.py
"""

import pathlib
import re

SITE = pathlib.Path(__file__).resolve().parent.parent / "site"
BALISE = '<meta name="robots" content="max-image-preview:large">'
RE_ROBOTS = re.compile(r'<meta\s[^>]*name=["\']robots["\']', re.I)
RE_ANCRE = re.compile(r'(<meta name="viewport"[^>]*>|<meta charset="utf-8">)', re.I)


def ajouter(html):
    """Le HTML avec la balise après la meta viewport (ou charset), ou inchangé."""
    if RE_ROBOTS.search(html):
        return html
    return RE_ANCRE.sub(lambda m: m.group(1) + "\n" + BALISE, html, count=1)


def main():
    n = 0
    for page in sorted(SITE.rglob("*.html")):
        html = page.read_text(encoding="utf-8")
        nouveau = ajouter(html)
        if nouveau != html:
            page.write_text(nouveau, encoding="utf-8")
            n += 1
    print(f"meta robots max-image-preview:large ajoutée dans {n} page(s)")


if __name__ == "__main__":
    main()
