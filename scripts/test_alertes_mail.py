"""Tests de alertes_mail (détection des nouveaux sondages, filtres, objet) sur des données factices.

Aucun appel réseau, aucun accès à git.

Même convention que test_indexnow.py : `python scripts/test_alertes_mail.py`,
sortie 1 au premier échec.
"""

import datetime, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import alertes_mail as am

AUJOURDHUI = datetime.date(2026, 12, 4)
CANDIDATS = {"a": {"nom": "Alpha"}, "b": {"nom": "Bravo"}, "c": {"nom": "Charlie"},
             "d": {"nom": "Delta"}, "e": {"nom": "Echo"}, "f": {"nom": "Foxtrot"}}


def sondage(id_, fin="2026-12-01", retire=False, scores=None, **plus):
    s = {"id": id_, "institut": "Ifop", "commanditaire": None,
         "terrain_debut": fin, "terrain_fin": fin, "echantillon": 1500.0,
         "hypotheses": [{"tour": 1, "principale": True,
                         "scores": scores or {"a": 30.0, "b": 25.5, "c": 20.0, "d": 10.0,
                                              "e": 5.0, "f": 3.0, "autre": 6.5}}]}
    if retire:
        s["retire"] = True
    s.update(plus)
    return s


def test_nouveaux_detectes():
    avant = [sondage("x1")]
    apres = [sondage("x1"), sondage("x2")]
    assert [s["id"] for s in am.nouveaux_sondages(avant, apres)] == ["x2"]
    assert am.nouveaux_sondages(apres, apres) == []


def test_retires_exclus():
    avant = [sondage("x1")]
    apres = [sondage("x1"), sondage("x2", retire=True)]
    assert am.nouveaux_sondages(avant, apres) == []


def test_modifies_ne_comptent_pas():
    avant = [sondage("x1")]
    apres = [sondage("x1", scores={"a": 40.0, "b": 20.0}, echantillon=2000.0)]
    assert am.nouveaux_sondages(avant, apres) == []
    # un sondage retiré après coup n'est pas non plus « nouveau » ailleurs
    assert am.nouveaux_sondages(avant, [sondage("x1", retire=True)]) == []


def test_filtre_14_jours():
    neufs = [sondage("recent", fin="2026-11-25"), sondage("limite", fin="2026-11-20"),
             sondage("vieux", fin="2026-11-19")]
    recents, anciens = am.trop_anciens(neufs, AUJOURDHUI)
    assert [s["id"] for s in recents] == ["recent", "limite"]
    assert [s["id"] for s in anciens] == ["vieux"]
    sondages, alerte = am.a_alerter([], neufs, AUJOURDHUI)
    assert [s["id"] for s in sondages] == ["recent", "limite"] and alerte is None


def test_garde_fou_des_5():
    cinq = [sondage(f"n{i}") for i in range(5)]
    sondages, alerte = am.a_alerter([], cinq, AUJOURDHUI)
    assert len(sondages) == 5 and alerte is None
    six = [sondage(f"n{i}") for i in range(6)]
    sondages, alerte = am.a_alerter([], six, AUJOURDHUI)
    assert sondages == [] and "erreur d'import" in alerte


def test_objet_un_sondage():
    assert am.objet([sondage("x2")]) == "Nouveau sondage sur Sondax"


def test_objet_plusieurs_sondages():
    assert am.objet([sondage("x2"), sondage("x3")]) == "2 nouveaux sondages sur Sondax"


def test_corps_un_sondage():
    s = sondage("ifop-2026-12-01", commanditaire="Le <Figaro>")
    sujet = am.objet([s])
    html = am.corps_html([s], sujet)
    texte = am.corps_texte([s])
    assert "Un nouveau sondage Ifop vient d’être publié sur Sondax." in html
    assert "Voir les résultats" in html
    assert 'href="https://sondax.fr/sondages/ifop-2026-12-01.html"' in html
    assert "{{ unsubscribe }}" in html and "<img" not in html
    assert texte == ("Un nouveau sondage Ifop vient d’être publié sur Sondax.\n\n"
                     "Voir les résultats : https://sondax.fr/sondages/ifop-2026-12-01.html\n\n"
                     "Se désabonner : {{ unsubscribe }}\n")


def test_corps_plusieurs_sondages():
    s = [sondage("x2"), sondage("x3", institut="Elabe")]
    html = am.corps_html(s, am.objet(s))
    assert "2 nouveaux sondages viennent d’être publiés sur Sondax (Ifop, Elabe)." in html
    assert 'href="https://sondax.fr/"' in html and "/sondages/" not in html
    assert "https://sondax.fr/\n" in am.corps_texte(s)


def test_aucun_resultat_dans_le_mail():
    """Ni chiffre, ni nom de candidat, ni commanditaire, ni date, ni échantillon."""
    import re
    for sondages in ([sondage("x2", commanditaire="Le Figaro")],
                     [sondage("x2", commanditaire="Le Figaro"), sondage("x3")]):
        sujet = am.objet(sondages)
        textes = [sujet, am.corps_texte(sondages),
                  re.sub(r"<[^>]+>", " ", am.corps_html(sondages, sujet))]
        for t in textes:
            sans_liens = re.sub(r"https?://\S+", "", t)
            sans_n = re.sub(r"\b\d+ nouveaux sondages", "", sans_liens)
            assert not re.search(r"\d", sans_n.replace("{{ unsubscribe }}", "")), t
            for mot in ("Alpha", "Bravo", "Charlie", "Figaro", "personnes", "décembre", "%"):
                assert mot not in t, (mot, t)


def test_sha_vide():
    assert am.sha_vide("") and am.sha_vide("0" * 40) and not am.sha_vide("abc123")


def _faux_brevo(statuts):
    """Remplace appel_brevo : rend successivement les statuts donnés pour la campagne."""
    suite = iter(statuts)
    return lambda chemin, cle, donnees=None: {"status": next(suite)}


def test_statut_brouillon_detecte():
    vrai = am.appel_brevo
    try:
        am.appel_brevo = _faux_brevo(["draft"] * am.ESSAIS_STATUT)
        assert am.statut_final("cle", 12, attendre=lambda s: None) == "draft"
        am.appel_brevo = _faux_brevo(["draft", "in_process"])
        assert am.statut_final("cle", 12, attendre=lambda s: None) == "in_process"
    finally:
        am.appel_brevo = vrai


def test_credits_restants():
    assert am.credits_restants({"plan": [{"type": "free", "creditsType": "sendLimit", "credits": 0},
                                         {"type": "sms", "credits": 50}]}) == 0
    assert am.credits_restants({"plan": [{"type": "free", "credits": 300}]}) == 300
    assert am.credits_restants({}) is None


if __name__ == "__main__":
    for nom, fn in list(globals().items()):
        if nom.startswith("test_"):
            try:
                fn()
            except AssertionError:
                print(f"ÉCHEC {nom}")
                sys.exit(1)
            print(f"ok {nom}")
