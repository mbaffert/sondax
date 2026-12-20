"""Tests du bloc « Qui vote pour qui ? » (build_index_electorats.py, data/electorats.json).

Même convention que test_surete_choix.py : fonctions test_* sans dépendance, sortie 1
au premier échec. Lancé par `python scripts/test_electorats.py` et par
`python scripts/validation.py --modele`.
"""

import copy, datetime as dt, json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import build_index_electorats as be

ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATS = json.loads((ROOT / "data" / "candidats.json").read_text(encoding="utf-8"))
SONDAGES = json.loads((ROOT / "data" / "sondages.json").read_text(encoding="utf-8"))
REEL = be.charger()
DEC = dt.date(2026, 12, 20)
MOY = {"le-pen": 31, "melenchon": 18, "lisnard": 16, "glucksmann": 11, "philippe": 6,
       "attal": 3.4, "retailleau": 3, "zemmour": 2.8, "villepin": 1.8, "roussel": 1.6}


def saisie(sid="s1", fin="2026-12-03", age=None, **extra):
    s = copy.deepcopy(REEL["saisies"][0])
    s.update({"sondage": sid, "terrain_debut": fin, "terrain_fin": fin})
    if age is not None:
        s["age"] = age
    s.update(extra)
    return s


def fichier(*saisies):
    return {**REEL, "saisies": list(saisies)}


def test_donnees_reelles_valides():
    assert be.valider(REEL, SONDAGES, CANDIDATS)
    s = REEL["saisies"][0]
    assert s["sondage"] == "ipsos-2026-12-03" and s["base"] == 9376
    assert list(s["age"]) == ["18-24 ans", "25-34 ans", "35-49 ans", "50-59 ans", "60-69 ans", "70 ans et plus"]
    assert len(s["pcs"]) <= 6 and list(s["sexe"]) == ["Hommes", "Femmes"]
    assert s["pcs"]["Ouvriers"]["le-pen"] == 52


def test_rejette_hypothese_non_principale():
    s = copy.deepcopy(REEL["saisies"][0])
    for seg in s["age"].values():
        del seg["attal"]
    try:
        be.valider(fichier(s), SONDAGES, CANDIDATS)
    except ValueError as e:
        assert "hypothèse principale" in str(e)
        return
    raise AssertionError("saisie hors hypothèse principale acceptée")


def test_rejette_total_aberrant():
    s = copy.deepcopy(REEL["saisies"][0])
    s["sexe"]["Hommes"]["le-pen"] = 60
    try:
        be.valider(fichier(s), SONDAGES, CANDIDATS)
    except ValueError as e:
        assert "total" in str(e)
        return
    raise AssertionError("total de 130 % accepté")


def test_moyenne_trois_dernieres_meme_libelle():
    a = saisie("a", "2026-12-10", age={"18-24 ans": {"le-pen": 20, "melenchon": 80}})
    b = saisie("b", "2026-12-01", age={"18-24 ans": {"le-pen": 30, "melenchon": 70},
                                       "50-64 ans": {"le-pen": 50, "melenchon": 50}})
    c = saisie("c", "2026-11-20", age={"18-24 ans": {"le-pen": 40, "melenchon": 60}})
    d = saisie("d", "2026-11-15", age={"18-24 ans": {"le-pen": 90, "melenchon": 10}})
    ret = be.retenues(fichier(d, c, b, a), DEC)
    assert [s["sondage"] for s in ret] == ["a", "b", "c", "d"]
    lignes = be.moyennes(ret, "age")
    # profils de la plus récente seulement ; 50-64 (absent de « a ») n'apparaît pas
    assert [l[0] for l in lignes] == ["18-24 ans"]
    seg, moy, n = lignes[0]
    assert n == 3 and moy["le-pen"] == 30 and moy["melenchon"] == 70


def test_fenetre_et_peremption():
    a = saisie("a", "2026-12-03")
    vieux = saisie("v", "2026-09-09")
    assert [s["sondage"] for s in be.retenues(fichier(vieux, a), DEC)] == ["a"]
    assert be.retenues(fichier(a), dt.date(2027, 3, 10)) == []
    assert be.generate_bloc(fichier(a), dt.date(2027, 3, 10), CANDIDATS, MOY) == ""


def test_autres_et_ordre():
    aff, autres = be.ordre_candidats(MOY, CANDIDATS, set(REEL["saisies"][0]["age"]["18-24 ans"]), "2026-12-20")
    assert aff[:4] == ["le-pen", "melenchon", "lisnard", "glucksmann"]
    assert "tondelier" in autres and "arthaud" in autres and "villepin" in autres
    assert "tondelier" not in aff


def test_bloc_reel():
    bloc = be.generate_bloc(REEL, DEC, CANDIDATS, MOY)
    assert bloc.count('class="qv-ligne"') == 6 + 6 + 2
    assert 'data-vue="age" aria-pressed="true"' in bloc and 'data-vue="pcs" hidden' in bloc
    assert "Mélenchon est en tête chez les 18-24 ans (44 %), Le Pen chez les 70 ans et plus (24 %)." in bloc
    assert "Le Pen fait son meilleur score chez les ouvriers (52 %)." in bloc
    assert "Hommes et femmes votent presque pareil" in bloc
    assert "Tondelier" not in bloc and "Autres" in bloc
    assert 'methodologie.html#qui-vote' in bloc


def test_injection_avant_retro_et_retrait():
    page = "<p>quiz</p>\n<!-- BEGIN:bloc-retro -->\nretro\n<!-- END:bloc-retro -->\n"
    avec = be.inject(page, "BLOC")
    assert avec.index(be.BEGIN_MARKER) < avec.index("<!-- BEGIN:bloc-retro -->")
    assert be.inject(avec, "BLOC2").count(be.BEGIN_MARKER) == 1
    assert be.inject(avec, "") == page


def test_page_methode():
    html = (ROOT / "site" / "methodologie.html").read_text(encoding="utf-8")
    assert 'id="qui-vote"' in html


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]


def main():
    echecs = 0
    for t in TESTS:
        try:
            t()
            print(f"  ok     {t.__name__}")
        except AssertionError as e:
            echecs += 1
            print(f"  ÉCHEC  {t.__name__} : {e}", file=sys.stderr)
    if echecs:
        sys.exit(1)
    print("Tests du bloc qui vote pour qui : OK")


if __name__ == "__main__":
    main()
