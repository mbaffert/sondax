"""Tests de indexnow (comparaison avec le sitemap en ligne, repli) sur des sitemaps factices.

Aucun appel réseau.

Même convention que test_modele.py : `python scripts/test_indexnow.py`, sortie 1
au premier échec.
"""

import contextlib, datetime, io, pathlib, sys, tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import indexnow


def sitemap(d, nom, pages):
    """Écrit un sitemap {loc: lastmod ou None} et retourne son chemin."""
    lignes = "".join(
        f"<url><loc>{loc}</loc>" + (f"<lastmod>{lm}</lastmod>" if lm else "") + "</url>\n"
        for loc, lm in pages.items())
    f = pathlib.Path(d) / nom
    f.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                 '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                 + lignes + "</urlset>", encoding="utf-8")
    return f


def test_urls_recentes():
    aujourdhui = datetime.date.today().isoformat()
    with tempfile.TemporaryDirectory() as d:
        f = sitemap(d, "s.xml", {"https://sondax.fr/recente": aujourdhui,
                                 "https://sondax.fr/ancienne": "2026-09-12",
                                 "https://sondax.fr/sans-date": None})
        assert indexnow.urls_recentes(f) == ["https://sondax.fr/recente"]


def test_comparaison():
    with tempfile.TemporaryDirectory() as d:
        neuf = sitemap(d, "neuf.xml", {"https://sondax.fr/a": "2026-11-28",
                                       "https://sondax.fr/modifiee": "2026-11-28",
                                       "https://sondax.fr/identique": "2026-11-20",
                                       "https://sondax.fr/nouvelle": "2026-11-28"})
        vieux = sitemap(d, "vieux.xml", {"https://sondax.fr/a": "2026-11-28",
                                         "https://sondax.fr/modifiee": "2026-11-20",
                                         "https://sondax.fr/identique": "2026-11-20",
                                         "https://sondax.fr/retiree": "2026-11-20"})
        urls = indexnow.urls_changees(neuf, indexnow.lire_sitemap(vieux))
        # nouvelle et modifiée notifiées ; identique et retirée non ; « a » déjà notifiée avant
        assert urls == ["https://sondax.fr/modifiee", "https://sondax.fr/nouvelle"], urls


def test_sitemap_en_ligne_inutilisable():
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        (d / "vide.xml").write_text("", encoding="utf-8")
        (d / "casse.xml").write_text("<urlset", encoding="utf-8")
        sitemap(d, "sans_url.xml", {})
        assert indexnow.lire_sitemap_en_ligne(None) is None
        assert indexnow.lire_sitemap_en_ligne(d / "absent.xml") is None
        assert indexnow.lire_sitemap_en_ligne(d / "vide.xml") is None
        assert indexnow.lire_sitemap_en_ligne(d / "casse.xml") is None
        assert indexnow.lire_sitemap_en_ligne(d / "sans_url.xml") is None


def lancer(argv):
    """Exécute main() sans appel réseau ; retourne (sortie, URL envoyées ou None)."""
    envoyees = []
    indexnow.notifier = lambda urls: envoyees.append(urls) or 200
    sortie = io.StringIO()
    with contextlib.redirect_stdout(sortie):
        indexnow.main(argv)
    return sortie.getvalue(), (envoyees[0] if envoyees else None)


def test_repli_sans_sitemap_en_ligne():
    aujourdhui = datetime.date.today().isoformat()
    with tempfile.TemporaryDirectory() as d:
        neuf = sitemap(d, "neuf.xml", {"https://sondax.fr/recente": aujourdhui,
                                       "https://sondax.fr/ancienne": "2026-09-12"})
        sortie, envoyees = lancer([str(neuf), str(pathlib.Path(d) / "absent.xml")])
        assert "REPLI" in sortie
        assert envoyees == ["https://sondax.fr/recente"]
        sortie, envoyees = lancer([str(neuf)])
        assert "REPLI" in sortie and envoyees == ["https://sondax.fr/recente"]


def test_dry_run_et_liste_vide():
    with tempfile.TemporaryDirectory() as d:
        pages = {"https://sondax.fr/a": "2026-11-20"}
        neuf = sitemap(d, "neuf.xml", {**pages, "https://sondax.fr/b": "2026-11-28"})
        vieux = sitemap(d, "vieux.xml", pages)
        sortie, envoyees = lancer(["--dry-run", str(neuf), str(vieux)])
        assert envoyees is None and "https://sondax.fr/b" in sortie
        sortie, envoyees = lancer([str(neuf), str(vieux)])
        assert envoyees == ["https://sondax.fr/b"]
        # rien de changé : aucun envoi
        sortie, envoyees = lancer([str(vieux), str(vieux)])
        assert envoyees is None and "aucune page" in sortie


if __name__ == "__main__":
    for nom, fn in list(globals().items()):
        if nom.startswith("test_"):
            try:
                fn()
            except AssertionError:
                print(f"ÉCHEC {nom}")
                sys.exit(1)
            print(f"ok {nom}")
