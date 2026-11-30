"""Notification IndexNow (Bing, Yandex, Seznam…) des pages nouvelles ou modifiées.

Lancé par pages.yml après le déploiement, sur les seuls déploiements
déclenchés par un push (merge d'une collecte), pas sur le cron de 0 h 05.

Bing demande de ne notifier une URL que lorsque son contenu change. On compare
donc le sitemap qui vient d'être construit avec celui qui était en ligne avant
le déploiement (téléchargé par pages.yml) : une URL est notifiée si elle est
absente du sitemap en ligne ou si son <lastmod> diffère. Une URL retirée du
sitemap n'est pas notifiée.

Repli : si le sitemap en ligne est absent, vide ou illisible, on retombe sur
l'ancien comportement (pages dont le <lastmod> date de moins de JOURS jours),
et le log l'indique clairement.

Usage : python scripts/indexnow.py [--dry-run] _site/sitemap.xml sitemap_en_ligne.xml
"""
import argparse
import datetime
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET

HOTE = "sondax.fr"
CLE = "53ccbb713b82097d7d5f59998def2bef"  # publique par construction : site/<CLE>.txt
JOURS = 3  # fenêtre du mode repli
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def lire_sitemap(chemin):
    """Retourne {loc: lastmod} (lastmod = '' si absent)."""
    racine = ET.parse(chemin).getroot()
    return {u.findtext("s:loc", namespaces=NS): u.findtext("s:lastmod", default="", namespaces=NS)
            for u in racine.findall("s:url", NS)
            if u.findtext("s:loc", namespaces=NS)}


def lire_sitemap_en_ligne(chemin):
    """Sitemap en ligne, ou None s'il est absent, vide ou illisible."""
    if not chemin:
        return None
    try:
        pages = lire_sitemap(chemin)
    except (OSError, ET.ParseError):
        return None
    return pages or None


def urls_recentes(sitemap):
    """Mode repli : URL dont le lastmod date de moins de JOURS jours."""
    seuil = (datetime.date.today() - datetime.timedelta(days=JOURS)).isoformat()
    return [loc for loc, lastmod in lire_sitemap(sitemap).items() if lastmod[:10] >= seuil]


def urls_changees(sitemap, en_ligne):
    """URL nouvelles ou dont le lastmod diffère de celui en ligne."""
    return [loc for loc, lastmod in lire_sitemap(sitemap).items()
            if loc not in en_ligne or en_ligne[loc] != lastmod]


def notifier(urls):
    corps = json.dumps({
        "host": HOTE,
        "key": CLE,
        "keyLocation": f"https://{HOTE}/{CLE}.txt",
        "urlList": urls,
    }).encode()
    req = urllib.request.Request(
        "https://api.indexnow.org/indexnow", data=corps,
        headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=30) as rep:
        return rep.status


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("sitemap", help="sitemap construit (_site/sitemap.xml)")
    p.add_argument("sitemap_en_ligne", nargs="?", help="sitemap en ligne avant le déploiement")
    p.add_argument("--dry-run", action="store_true",
                   help="affiche les URL qui seraient notifiées, sans appeler l'API")
    a = p.parse_args(argv)

    en_ligne = lire_sitemap_en_ligne(a.sitemap_en_ligne)
    if en_ligne is None:
        print(f"IndexNow : MODE REPLI, sitemap en ligne absent, vide ou illisible "
              f"({a.sitemap_en_ligne or 'non fourni'}) : pages dont le lastmod "
              f"date de moins de {JOURS} jours")
        urls = urls_recentes(a.sitemap)
    else:
        print(f"IndexNow : comparaison avec le sitemap en ligne ({len(en_ligne)} URL)")
        urls = urls_changees(a.sitemap, en_ligne)

    if not urls:
        print("IndexNow : aucune page nouvelle ou modifiée")
        return
    if a.dry_run:
        print(f"IndexNow (dry-run) : {len(urls)} URL seraient notifiées")
    else:
        statut = notifier(urls)
        print(f"IndexNow : {len(urls)} URL notifiées, réponse HTTP {statut}")
    for u in urls:
        print("  ", u)


if __name__ == "__main__":
    main()
