"""Tests des chiffres de la moyenne dans les extraits Google (chiffres_moyenne.py,
build_dates.description_accueil, maj_datagouv.py).

Même convention que test_modele.py : fonctions test_* sans dépendance, sortie 1
au premier échec. Lancé par `python scripts/test_chiffres_moyenne.py`.
"""

import datetime as dt, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import build_dates as bd
import chiffres_moyenne as cm
import maj_datagouv as md

TOP = [("Le Pen", 32), ("Mélenchon", 18), ("Lisnard", 12)]
LONGS = [("Dupont-Aignan de la République", 32), ("Mélenchon-Villepin Saint-Germain", 18),
         ("Retailleau-Lagarde du Sud-Ouest", 12)]
DATES = ["30 septembre", "30 sept.", "30/09"]
SERIES = {"date_fin": "2026-11-30", "fenetre_jours": 30,
          "points_bruts": [{"d": "2026-11-30", "scores": {"a": 1, "b": 1, "c": 1, "d": 1}}],
          "series": {"a": [{"v": 31.5}], "b": [{"v": 17.4}], "c": [{"v": 12.49}],
                     "d": [{"v": 3.0}], "vieux": [{"v": 40.0}]}}
CANDIDATS = {"a": {"nom": "Le Pen", "prenom": "Marine"}, "b": {"nom": "Mélenchon"},
             "c": {"nom": "Lisnard"}, "d": {"nom": "Attal"}}


def test_top_moyenne():
    top = cm.top_moyenne(SERIES, CANDIDATS)
    assert top == [("Le Pen", 32), ("Mélenchon", 17), ("Lisnard", 12)], top   # nom seul, 3 premiers, arrondi
    assert "vieux" not in dict(top)            # hors fenêtre de 30 jours : écarté
    assert cm.phrase_chiffres(top) == "Le Pen 32 %, Mélenchon 17 %, Lisnard 12 %"


def test_description_accueil_normale():
    t = bd.description_accueil(TOP, "4/12", "Ifop", ["30 novembre", "30 nov.", "30/11"])
    assert t.startswith("Sondage présidentielle 2027 : Le Pen 32 %, Mélenchon 18 %, Lisnard 12 %"), t
    assert "(moyenne Sondax au 4/12)" in t and t.endswith("seconds tours, marchés."), t
    assert len(t) <= bd.DESCRIPTION_MAX, len(t)


def test_description_accueil_jamais_trop_longue_ni_tronquee():
    for top in (TOP, LONGS):
        for maxi in range(95, 161):
            t = bd.description_accueil(top, "30/12", "Harris Interactive", DATES, maxi)
            chiffres = cm.phrase_chiffres(top)
            assert chiffres in t, (maxi, t)                      # chiffres jamais tronqués
            if maxi >= len(f"Sondage présidentielle 2027 : {chiffres} (moyenne Sondax au 30/12)."):
                assert len(t) <= maxi, (maxi, len(t), t)


def test_description_accueil_ordre_des_concessions():
    long = bd.description_accueil(TOP, "4/12", "Ifop", DATES)
    sans_suite = bd.description_accueil(TOP, "4/12", "Ifop", DATES, len(long) - 1)
    assert ", seconds tours, marchés" not in sans_suite and "30 septembre" in sans_suite, sans_suite
    court = bd.description_accueil(TOP, "4/12", "Ifop", DATES, len(sans_suite) - 1)
    assert "30 sept." in court, court
    assert cm.phrase_chiffres(TOP) in court


def test_description_courte_datagouv():
    t = md.description_courte(TOP, dt.date(2026, 12, 4))
    assert t == ("En tête au 4 décembre 2026 (moyenne Sondax) : Le Pen 32 %, Mélenchon 18 %, "
                 "Lisnard 12 %. Tous les sondages de la présidentielle 2027, mis à jour chaque jour, "
                 "sur sondax.fr."), t
    for top in (TOP, LONGS):
        for jour in (dt.date(2026, 12, 1), dt.date(2026, 9, 30)):
            t = md.description_courte(top, jour)
            assert "sondax.fr" in t and cm.phrase_chiffres(top) in t and len(t) <= md.SHORT_MAX, t
    t = md.description_courte(TOP, dt.date(2026, 12, 14), 65, 9)
    assert t == ("En tête au 14 décembre 2026 (moyenne Sondax) : " + cm.phrase_chiffres(TOP)
                 + ". 65\u00a0sondages de 9\u00a0instituts, premier et second tours, "
                 "mis à jour chaque jour sur sondax.fr."), t
    for top in (TOP, LONGS):                                      # volume abandonné s'il ne tient pas
        for jour in (dt.date(2026, 12, 1), dt.date(2026, 9, 30)):
            t = md.description_courte(top, jour, 1234, 12)
            assert "sondax.fr" in t and cm.phrase_chiffres(top) in t and len(t) <= md.SHORT_MAX, t
    assert md.date_lettres(dt.date(2027, 1, 1)) == "1er janvier 2027"
    assert "sondax.fr" in md.description_courte([], dt.date(2026, 12, 4))      # veille : sans chiffres


def test_remplacement_entre_marqueurs():
    bloc1 = md.bloc_chiffres(TOP, dt.date(2026, 12, 4))
    bloc2 = md.bloc_chiffres([("X", 40), ("Y", 20), ("Z", 10)], dt.date(2026, 12, 5))
    reste = "## Les données\n\nLiens vers [sondax.fr](https://sondax.fr), candidats, instituts.\n"
    # sans marqueurs : bloc inséré au tout début, le reste intact
    d1 = md.remplacer_bloc(reste, bloc1)
    assert d1.startswith(md.DEBUT) and d1.endswith(reste), d1
    # avec marqueurs : seul le bloc change
    d2 = md.remplacer_bloc(d1, bloc2)
    assert d2.endswith(reste) and "X 40" in d2 and "Le Pen" not in d2, d2
    assert d2.count(md.DEBUT) == 1 and d2.count(md.FIN) == 1
    # idempotent
    assert md.remplacer_bloc(d2, bloc2) == d2
    # texte de part et d'autre des marqueurs conservé
    milieu = "avant\n" + bloc1 + "\naprès"
    assert md.remplacer_bloc(milieu, bloc2) == "avant\n" + bloc2 + "\naprès"
    assert md.remplacer_bloc("", bloc1).startswith(md.DEBUT)


FICHE = {"title": "Sondax", "acronym": None, "tags": ["sondages", "présidentielle"], "license": "cc-by-sa",
         "frequency": "daily", "private": False, "extras": {"a": 1}, "temporal_coverage": None,
         "slug": "sondax", "resources": [{"id": "r1"}, {"id": "r2"}], "description": "x", "description_short": "y"}


def test_put_conserve_les_tags_et_autres_champs():
    corps = md.corps_put(FICHE, "court", "longue")
    assert corps["tags"] == ["sondages", "présidentielle"]            # jamais effacés
    assert corps["title"] == md.TITRE and corps["license"] == "cc-by-sa" and corps["extras"] == {"a": 1}
    assert "acronym" not in corps and "temporal_coverage" not in corps  # None : non envoyés
    assert corps["description_short"] == "court" and corps["description"] == "longue"
    assert "resources" not in corps


def test_garde_fou_ecarts():
    apres = dict(FICHE, description="z", description_short="w")
    assert md.ecarts(FICHE, apres) == []                               # seules les descriptions changent
    assert md.ecarts(FICHE, dict(apres, tags=[])) == ["tags"]
    assert md.ecarts(FICHE, dict(apres, resources=[{"id": "r1"}])) == ["resources"]


def test_bloc_veille_sans_chiffres():
    bloc = md.bloc_chiffres([], dt.date(2026, 12, 4))
    assert "En tête" not in bloc and "sondax.fr" in bloc and bloc.startswith(md.DEBUT)
    dernier = {"id": "x-2026-12-17", "institut": "X", "commanditaire": None,
               "terrain_debut": "2026-12-15", "terrain_fin": "2026-12-17", "top": [("A", 31)]}
    bloc = md.bloc_chiffres([], dt.date(2026, 12, 4), dernier, [("A", 3.0)])
    assert "Dernier sondage" not in bloc and "En un mois" not in bloc      # veille : aucun chiffre


DERNIER = {"id": "harris-2026-12-17", "institut": "Harris", "commanditaire": "M6, RTL et L'Express",
           "terrain_debut": "2026-12-15", "terrain_fin": "2026-12-17",
           "top": [("Le Pen", 31.0), ("Mélenchon", 19.5), ("Lisnard", 17.0)]}


def test_bloc_complet_datagouv():
    bloc = md.bloc_chiffres(TOP, dt.date(2026, 12, 20), DERNIER, [("Le Pen", -0.4), ("Lisnard", 7.7)])
    lignes = bloc.split("\n\n")
    assert lignes[0].endswith(f"**En tête au 20 décembre 2026 (moyenne Sondax) : {cm.phrase_chiffres(TOP)}.**"), lignes[0]
    assert "Harris pour M6, RTL et L'Express, terrain du 15 au 17 décembre" in lignes[1], lignes[1]
    assert "Mélenchon 19,5\u00a0%" in lignes[1] and "sondages/harris-2026-12-17.html?utm_source=datagouv&utm_content=dernier" in lignes[1]
    assert "**En un mois :** Lisnard +8\u00a0pts, Le Pen stable." in lignes[2], lignes[2]
    assert bloc.index("candidat par candidat") < bloc.index("second tour ? Tous")     # candidats en tête
    assert bloc.count("utm_source=datagouv") == 2 + len(md.LIENS)
    d = md.description_complete(bloc)
    assert d.startswith(md.DEBUT) and "À propos des données" in d and "utm_content=historique" in d


def test_evolution_et_periodes():
    assert md.ligne_evolution([]) is None
    assert "Attal −1\u00a0pt," in md.ligne_evolution([("Attal", -1.2), ("B", 0.1)])
    assert md.periode_terrain("2026-11-28", "2026-12-02") == "du 28 novembre au 2 décembre"
    assert md.periode_terrain("2026-12-01", "2026-12-01") == "le 1er décembre"
    series = {"date_fin": "2026-12-31", "series": {
        "a": [{"d": "2026-11-30", "v": 10.0}, {"d": "2026-12-01", "v": 11.0}, {"d": "2026-12-31", "v": 14.0}],
        "b": [{"d": "2026-12-15", "v": 5.0}, {"d": "2026-12-31", "v": 6.0}]}}
    ev = md.evolutions_moyenne(series, [("Le Pen", 14), ("Mélenchon", 6)], CANDIDATS)
    assert ev == [("Le Pen", 3.0)], ev          # b sans valeur il y a 30 jours : omis


if __name__ == "__main__":
    for nom, f in sorted(globals().items()):
        if nom.startswith("test_") and callable(f):
            try:
                f()
            except AssertionError as e:
                print(f"ÉCHEC {nom} : {e}")
                sys.exit(1)
            print(f"OK    {nom}")
