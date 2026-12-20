"""Tests de reseaux_sociaux (textes des posts, longueurs, mouvement du modèle) sur des données factices.

Aucun appel réseau, aucun accès à git.

Même convention que test_alertes_mail.py : `python scripts/test_reseaux_sociaux.py`,
sortie 1 au premier échec.
"""

import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import reseaux_sociaux as rs

CANDIDATS = {"a": {"nom": "Alpha"}, "b": {"nom": "Bravo"}, "c": {"nom": "Charlie"},
             "d": {"nom": "Delta"}, "e": {"nom": "Echo"}}


def sondage(commanditaire=None):
    return {"id": "ifop-2026-12-16", "institut": "Ifop", "commanditaire": commanditaire,
            "terrain_debut": "2026-12-14", "terrain_fin": "2026-12-16",
            "hypotheses": [
                {"tour": 1, "principale": False, "scores": {"e": 90.0}},
                {"tour": 1, "principale": True,
                 "scores": {"a": 31.5, "b": 19.0, "c": 17.0, "d": 11.5, "e": 3.0, "autre": 18.0}},
                {"tour": 2, "principale": True, "scores": {"a": 55.0, "b": 45.0}}]}


def test_pct_et_periode():
    assert rs.pct(31.0) == "31\u00a0%" and rs.pct(10.5) == "10,5\u00a0%"
    assert rs.periode("2026-12-14", "2026-12-16") == "14-16 déc."
    assert rs.periode("2026-11-28", "2026-12-02") == "28 nov.-2 déc."
    assert rs.periode("2026-12-16", "2026-12-16") == "16 déc."


def test_post_sondage():
    t = rs.post_sondage(sondage("LCI, Le Figaro et Sud Radio"), CANDIDATS)
    assert t.startswith("Nouveau sondage Ifop pour LCI, Le Figaro et Sud Radio"), t
    assert "Alpha 31,5\u00a0% · Bravo 19\u00a0% · Charlie 17\u00a0% · Delta 11,5\u00a0%" in t, t
    assert "Echo" not in t and "autre" not in t
    assert t.endswith("https://sondax.fr/sondages/ifop-2026-12-16.html")
    assert rs.tient(t)


def test_post_sondage_raccourci():
    long = "Un commanditaire au nom vraiment très long " * 8
    t = rs.post_sondage(sondage(long), CANDIDATS)
    assert t and rs.tient(t) and "commanditaire" not in t, t


def test_longueurs():
    t = "a" * 250 + " https://sondax.fr/" + "x" * 200
    assert rs.longueur_x(t) == 251 + 23
    affiche, liens = rs.texte_bluesky("Voir https://sondax.fr/é.html !")
    assert affiche == "Voir sondax.fr/é.html !"
    d, f, u = liens[0]
    assert affiche.encode("utf-8")[d:f].decode("utf-8") == "sondax.fr/é.html" and u == "https://sondax.fr/é.html"


def entree(date, q, reconstitue=False):
    return {"date": date, "reconstitue": reconstitue, "qualification": q}


def test_mouvement_modele():
    base = [entree("2026-12-01T12:00:00Z", {"a": 90.0, "b": 20.0}),
            entree("2026-12-08T12:00:00Z", {"a": 90.0, "b": 22.0})]
    apres = base + [entree("2026-12-09T12:00:00Z", {"a": 89.0, "b": 28.0})]
    assert rs.mouvement_modele(base, apres) == ["b"]
    # Déjà franchi avant ce push : pas de second post.
    encore = apres + [entree("2026-12-09T18:00:00Z", {"a": 89.0, "b": 29.0})]
    assert rs.mouvement_modele(apres, encore) == []
    # Entrées reconstituées ignorées, historique trop court : rien.
    assert rs.mouvement_modele([], [entree("2026-12-09T12:00:00Z", {"a": 1.0})]) == []


def test_post_modele():
    t = rs.post_modele({"titre": "Bravo gagne 8 chances d’être au second tour en une semaine.",
                        "phrase": "Bravo a 30&nbsp;chances sur 100 d’y être, contre 22 il y a une semaine."})
    assert t.startswith("Bravo gagne 8") and "&nbsp;" not in t and t.endswith("modele-sondax.html"), t
    assert rs.tient(t)


def test_post_retro():
    def el(n1, v1, n2, v2):
        return {"candidats": {"x": {"nom_court": n1}, "y": {"nom_court": n2}},
                "jours": {"119": {"top": [{"id": "x", "v": v1}, {"id": "y", "v": v2}]}}}
    retro = {"elections": {"2027": el("Alpha", 31.3, "Bravo", 18.0), "2022": el("Macron", 24.0, "Pécresse", 17.1),
                           "2017": el("Fillon", 26.7, "Le Pen", 23.9), "2012": el("Hollande", 28.7, "Sarkozy", 24.7),
                           "2007": el("Sarkozy", 30.1, "Royal", 29.0)}}
    t = rs.post_retro(retro, 119)
    assert "J-119" in t and "2027 : Alpha 31,3\u00a0% devant Bravo 18\u00a0%" in t and rs.tient(t), t
    assert rs.post_retro({"elections": {}}, 119) is None


def test_images():
    import images_reseaux as ir
    cands = {k: {"nom": v["nom"], "couleur": "#123456"} for k, v in CANDIDATS.items()}
    ancien = dict(sondage(), id="ifop-2026-12-09", terrain_debut="2026-12-08", terrain_fin="2026-12-09")
    png = ir.image_sondage(sondage("Le Figaro"), [ancien, sondage("Le Figaro")], cands)
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) < 900_000   # Bluesky : 1 Mo au plus
    assert ir.precedent(sondage(), [ancien])["id"] == "ifop-2026-12-09"
    def el(n):
        return {"candidats": {k: {"nom_court": k.upper(), "couleur": "#999999"} for k in "xyz"},
                "jours": {"119": {"top": [{"id": "x", "v": 30.0}, {"id": "y", "v": 20.0}, {"id": "z", "v": 10.0}]}}}
    png = ir.image_retro({"elections": {a: el(a) for a in ("2027", "2022", "2017", "2012")}}, 119)
    assert png[:4] == b"\x89PNG" and len(png) < 900_000
    assert ir.image_retro({"elections": {}}, 119) is None


if __name__ == "__main__":
    for nom, fn in list(globals().items()):
        if nom.startswith("test_"):
            try:
                fn()
            except AssertionError as e:
                print(f"ÉCHEC {nom} : {e}")
                sys.exit(1)
            print(f"ok {nom}")
