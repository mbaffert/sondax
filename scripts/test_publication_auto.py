"""Tests de publication_auto (mise en ligne automatique d'une collecte) sur données factices.

Aucun appel réseau. `python scripts/test_publication_auto.py`, sortie 1 au premier échec.
"""

import copy, datetime, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import publication_auto as pa

JOUR = datetime.date(2026, 12, 15)


def sondage(id_, fin, scores=None, institut="Ifop", duel=None, **plus):
    hyp = [{"tour": 1, "scores": scores or {"a": 34.0, "b": 18.0, "c": 16.0, "d": 32.0}}]
    if duel:
        hyp.append({"tour": 2, "scores": duel})
    return {"id": id_, "institut": institut, "terrain_debut": fin, "terrain_fin": fin,
            "echantillon": 1000.0, "revid": 1, "integre_le": fin, "hypotheses": hyp, **plus}


AVANT = [sondage("x1", "2026-12-09"), sondage("x2", "2026-12-11", {"a": 32.0, "b": 19.0, "c": 18.0, "d": 31.0})]


def refus(apres, jour=JOUR):
    return pa.motifs_de_refus(AVANT, apres, jour, lambda nom: nom == "Ifop")


def test_rien_de_neuf():
    apres = copy.deepcopy(AVANT)
    apres[0].update(revid=2, integre_le="2026-12-15")
    assert pa.identiques(AVANT, apres)
    assert refus(apres) == []


def test_sondage_normal():
    assert refus(AVANT + [sondage("x3", "2026-12-15", {"a": 32.0, "b": 19.0, "c": 20.0, "d": 29.0})]) == []


def test_score_aberrant():
    m = refus(AVANT + [sondage("x3", "2026-12-15", {"a": 18.0, "b": 34.0, "c": 18.0, "d": 30.0})])
    assert len(m) == 2 and "a à 18 %" in m[0]


def test_total():
    assert "total" in refus(AVANT + [sondage("x3", "2026-12-15", {"a": 34.0, "b": 18.0, "c": 16.0, "d": 35.0})])[0]


def test_duel_sans_reference():
    """Un duel jamais testé ne bloque pas ; un total faux, si."""
    assert refus(AVANT + [sondage("x3", "2026-12-15", duel={"a": 49.0, "c": 51.0})]) == []
    assert refus(AVANT + [sondage("x3", "2026-12-15", duel={"a": 49.0, "c": 52.0})])


def test_institut_dates_nombre():
    assert "inconnu" in refus(AVANT + [sondage("x3", "2026-12-15", institut="Bidon")])[0]
    assert "futur" in refus(AVANT + [sondage("x3", "2026-12-16")])[0]
    assert "terminé" in refus(AVANT + [sondage("x3", "2026-11-01")])[0]
    assert "d'un coup" in refus(AVANT + [sondage(f"y{i}", "2026-12-15") for i in range(5)])[0]


def test_corrections():
    petite, grosse = copy.deepcopy(AVANT), copy.deepcopy(AVANT)
    petite[0]["hypotheses"][0]["scores"].update(a=33.0, b=19.0)
    grosse[0]["hypotheses"][0]["scores"].update(a=30.0, b=22.0)
    assert refus(petite) == []
    assert len(refus(grosse)) == 2


def test_veille_electorale():
    assert refus(AVANT, datetime.date(2027, 4, 10)) and refus(AVANT, datetime.date(2027, 4, 11))


def main():
    for nom, f in sorted(globals().items()):
        if nom.startswith("test_"):
            f()
            print(f"  ok {nom}")


if __name__ == "__main__":
    main()
