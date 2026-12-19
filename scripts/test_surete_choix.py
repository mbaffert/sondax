"""Tests de la rubrique « sûreté du choix » (surete_choix.py, build_index_surete_choix.py).

Même convention que test_modele.py et test_fusion.py : fonctions test_* sans
dépendance, sortie 1 au premier échec. Lancé par `python scripts/test_surete_choix.py`
et par `python scripts/validation.py --modele`.
"""

import copy, datetime as dt, json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import surete_choix as sc
import build_index_surete_choix as bi

ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATS = json.loads((ROOT / "data" / "candidats.json").read_text(encoding="utf-8"))
REEL = sc.charger()
# La vague de novembre seule : instantané figé sur lequel portent les tests de forme
# (une seule vague, donc ni évolution ni colonne d'évolution).
NOV = {**REEL, "vagues": [REEL["vagues"][0]]}

FICHES = ["attal", "glucksmann", "le-pen", "melenchon", "philippe",
          "retailleau", "roussel", "tondelier", "zemmour"]


def vague(id_="v1", fin="2026-11-16", cands=None, ensemble=50, config="premier-tour-1", **extra):
    v = copy.deepcopy(REEL["vagues"][-1])
    v.update({"id": id_, "terrain_debut": fin, "terrain_fin": fin, "publiee_le": fin,
              "configuration": config, "ensemble": ensemble,
              "candidats": cands if cands is not None else {"le-pen": 80, "philippe": 30},
              "omis": []})
    v.update(extra)
    return v


def fichier(*vagues):
    d = copy.deepcopy(REEL)
    d["vagues"] = list(vagues)
    return d


def rejette(data, morceau):
    try:
        sc.valider(data, CANDIDATS)
    except ValueError as e:
        assert morceau in str(e), f"message sans « {morceau} » : {e}"
        return
    raise AssertionError(f"fichier accepté alors que « {morceau} » attendu")


# --- intégrité des données saisies -------------------------------------------

def test_donnees_reelles_valides():
    assert sc.valider(REEL, CANDIDATS)
    assert [v["id"] for v in REEL["vagues"]] == ["ifop-2026-11-16", "ifop-2026-12-09", "ifop-2026-12-16"]
    v = REEL["vagues"][0]
    assert v["institut"] == "ifop" and v["commanditaires"] == ["tf1", "lci", "le-figaro", "sud-radio"]
    assert (v["terrain_debut"], v["terrain_fin"], v["publiee_le"]) == ("2026-11-13", "2026-11-16", "2026-11-18")
    assert (v["echantillon"], v["dont_inscrits"], v["ensemble"]) == (1823, 1690, 69)
    assert v["effectifs_utiles"] is None and v["base"] is None and v["notice"] is None
    assert v["nb_configurations_t1"] == 6 and v["page_pdf"] == 14
    assert v["omis"] == ["arthaud"]
    assert v["candidats"] == {"zemmour": 95, "le-pen": 88, "melenchon": 85, "retailleau": 59,
                              "dupont-aignan": 52, "attal": 47, "philippe": 47, "lisnard": 44,
                              "glucksmann": 41, "tondelier": 35, "roussel": 29}


def test_vague_ifop_decembre():
    v = REEL["vagues"][1]
    assert v["institut"] == "ifop" and v["commanditaires"] == ["lci", "sud-radio"]
    assert (v["terrain_debut"], v["terrain_fin"], v["publiee_le"]) == ("2026-12-07", "2026-12-09", "2026-12-10")
    assert (v["echantillon"], v["dont_inscrits"], v["ensemble"]) == (2020, 1884, 70)
    assert v["configuration"] == REEL["vagues"][0]["configuration"] and v["page_pdf"] == 9
    assert v["omis"] == ["arthaud"]
    assert v["candidats"] == {"le-pen": 86, "melenchon": 85, "dupont-aignan": 84, "zemmour": 82,
                              "attal": 55, "glucksmann": 54, "retailleau": 53, "lisnard": 53,
                              "philippe": 44, "villepin": 40, "roussel": 37}


def test_vue_decembre_evolutions_contre_novembre():
    dec9 = {**REEL, "vagues": REEL["vagues"][:2]}
    vue = sc.vue(dec9, dt.date(2026, 12, 12), CANDIDATS)
    assert vue["vague"]["id"] == "ifop-2026-12-09"
    assert vue["precedente"]["id"] == "ifop-2026-11-16"
    ev = vue["evolutions"]
    assert (ev["le-pen"], ev["melenchon"], ev["lisnard"], ev["philippe"], ev["ensemble"]) == (-2, 0, 9, -3, 1)
    assert ev["villepin"] is None, "absent en novembre : pas d'évolution, pas de zéro"
    f = sc.ligne_fiche(vue, "le-pen", CANDIDATS["le-pen"]["genre"])
    assert f == ("Parmi les électeurs qui la placent en tête au 1er tour, 86\u00a0% "
                 "se disent sûrs de leur choix (−2 en un mois)."), f
    # Tondelier ne figure plus dans l'hypothèse : sa fiche n'affiche rien
    assert sc.ligne_fiche(vue, "tondelier", "f") == ""
    bloc = bi.generate_bloc(vue, CANDIDATS)
    assert "Évolution" in bloc and "LCI et Sud Radio, 7-9 déc." in bloc


def test_vague_ifop_mi_decembre_hypothese_elargie():
    v = REEL["vagues"][2]
    assert v["configuration"] == "ifop-t1-elargie" and v["page_pdf"] == 8
    assert (v["terrain_debut"], v["terrain_fin"], v["echantillon"], v["dont_inscrits"]) == (
        "2026-12-14", "2026-12-16", 1703, 1605)
    assert v["commanditaires"] == ["lci", "le-figaro", "sud-radio"] and v["omis"] == ["arthaud"]
    assert v["ensemble"] == 70 and len(v["candidats"]) == 13
    assert (v["candidats"]["le-pen"], v["candidats"]["villepin"], v["candidats"]["riner"]) == (87, 24, 55)
    vue = sc.vue(REEL, dt.date(2026, 12, 19), CANDIDATS)
    assert vue["vague"]["id"] == "ifop-2026-12-16"
    assert vue["precedente"] is None, "autre hypothèse : pas d'évolution"
    assert "Évolution" not in bi.generate_bloc(vue, CANDIDATS)
    assert sc.ligne_fiche(vue, "riner", "m") and sc.ligne_fiche(vue, "polony", "f")
    assert sc.ligne_fiche(vue, "tondelier", "f") == ""


def test_aucune_evolution_stockee():
    for v in REEL["vagues"]:
        assert not any("evol" in k for k in v), "une évolution est stockée dans le JSON"
    assert not any(k in REEL for k in ("question", "items", "base")), "ces champs sont par vague"


# --- validation ---------------------------------------------------------------

def test_id_candidat_inconnu_rejete():
    rejette(fichier(vague(cands={"le-pen": 80, "inconnu": 10})), "inconnu")


def test_id_omis_inconnu_rejete():
    rejette(fichier(vague(omis=["fantome"])), "fantome")


def test_vagues_non_triees_rejetees():
    rejette(fichier(vague("a", "2026-11-13"), vague("b", "2026-10-16")), "terrain_fin croissant")


def test_meme_terrain_fin_rejete():
    rejette(fichier(vague("a", "2026-11-13"), vague("b", "2026-11-13")), "terrain_fin croissant")


def test_effectifs_utiles_null_accepte():
    d = fichier(vague(effectifs_utiles=None))
    assert sc.valider(d, CANDIDATS)
    assert sc.vue(d, dt.date(2026, 11, 20), CANDIDATS)["vague"]["effectifs_utiles"] is None
    assert "effectifs utiles" not in sc.mentions_html(d["vagues"][0])


def test_base_null_acceptee_et_dite_non_precisee():
    d = fichier(vague(base=None, notice=None))
    assert sc.valider(d, CANDIDATS)
    assert "Base non précisée par l’institut" in sc.mentions_html(d["vagues"][0])
    d = fichier(vague(base="En % des intentions de vote"))
    assert "Base&nbsp;: en % des intentions de vote" in sc.mentions_html(d["vagues"][0])


def test_champs_de_vague_valides():
    rejette(fichier(vague(question="")), "question")
    rejette(fichier(vague(items=[])), "items")
    rejette(fichier(vague(nb_configurations_t1=0)), "nb_configurations_t1")


def test_valeur_hors_bornes_rejetee():
    rejette(fichier(vague(cands={"le-pen": 120})), "le-pen")


def test_commanditaire_inconnu_rejete():
    rejette(fichier(vague(commanditaires=["tf1", "nulle-part"])), "nulle-part")


# --- évolutions ---------------------------------------------------------------

def test_candidat_absent_de_la_vague_precedente_sans_evolution():
    a = vague("a", "2026-10-16", {"le-pen": 79, "philippe": 38})
    b = vague("b", "2026-11-13", {"le-pen": 82, "philippe": 28, "tondelier": 31})
    ev = sc.evolutions([a, b])[1]
    assert ev["tondelier"] is None, "absent de la vague précédente : pas d'évolution"
    assert ev["tondelier"] != 0
    assert ev["le-pen"] == 3 and ev["philippe"] == -10


def test_premiere_vague_sans_evolution():
    ev = sc.evolutions([vague()])[0]
    assert ev["le-pen"] is None and ev["ensemble"] is None


def test_evolution_contre_la_meme_configuration():
    a = vague("a", "2026-09-18", {"le-pen": 70}, config="premier-tour-1")
    b = vague("b", "2026-10-16", {"le-pen": 99}, config="premier-tour-2")
    c = vague("c", "2026-11-13", {"le-pen": 82}, config="premier-tour-1")
    evs = sc.evolutions([a, b, c])
    assert evs[1]["le-pen"] is None, "première vague de la configuration 2"
    assert evs[2]["le-pen"] == 12, "comparé à la vague de la même configuration, pas à la précédente"


def test_evolution_nulle_est_un_zero_et_pas_un_tiret():
    a = vague("a", "2026-10-16", {"le-pen": 80})
    b = vague("b", "2026-11-13", {"le-pen": 80})
    assert sc.evolutions([a, b])[1]["le-pen"] == 0


# --- règle de péremption --------------------------------------------------------

def test_peremption_dix_semaines():
    fin = dt.date.fromisoformat(REEL["vagues"][-1]["terrain_fin"])
    assert not sc.est_perimee(REEL, fin + dt.timedelta(days=70)), "70 jours : encore affiché"
    assert sc.est_perimee(REEL, fin + dt.timedelta(days=71)), "71 jours : masqué"
    assert sc.vue(REEL, fin + dt.timedelta(days=70), CANDIDATS) is not None
    assert sc.vue(REEL, fin + dt.timedelta(days=71), CANDIDATS) is None


def test_peremption_regarde_la_vague_la_plus_recente():
    # une vague ancienne ne masque rien tant qu'une vague récente existe
    assert not sc.est_perimee(NOV, dt.date(2026, 11, 22))
    a = vague("a", "2026-01-10", {"le-pen": 70})
    b = vague("b", "2026-11-13", {"le-pen": 80})
    assert not sc.est_perimee(fichier(a, b), dt.date(2026, 11, 22))


# --- fiches ---------------------------------------------------------------------

def test_phrase_fiche_et_accord_genre():
    vue = sc.vue(NOV, dt.date(2026, 11, 22), CANDIDATS)
    f = sc.ligne_fiche(vue, "le-pen", CANDIDATS["le-pen"]["genre"])
    m = sc.ligne_fiche(vue, "melenchon", CANDIDATS["melenchon"]["genre"])
    assert f == ("Parmi les électeurs qui la placent en tête au 1er tour, 88\u00a0% "
                 "se disent sûrs de leur choix."), f
    assert "qui le placent en tête" in m and "85\u00a0%" in m and "(" not in m, m


def test_neuf_fiches_sur_neuf():
    vue = sc.vue(NOV, dt.date(2026, 11, 22), CANDIDATS)
    avec = [c for c in FICHES if sc.ligne_fiche(vue, c, CANDIDATS[c].get("genre", "m"))]
    assert avec == FICHES, avec
    assert set(FICHES) - set(avec) == set()


def test_candidat_non_mesure_n_affiche_rien():
    vue = sc.vue(NOV, dt.date(2026, 11, 22), CANDIDATS)
    assert sc.ligne_fiche(vue, "arthaud") == "", "omis : ni ligne, ni tiret, ni zéro"
    d = fichier(vague(cands={"le-pen": 80}, omis=["philippe"]))
    vue = sc.vue(d, dt.date(2026, 11, 20), CANDIDATS)
    assert sc.ligne_fiche(vue, "philippe") == ""
    assert "Philippe" not in bi.generate_bloc(vue, CANDIDATS)


def test_fiches_masquees_si_perime():
    assert sc.ligne_fiche(None, "le-pen") == ""


def test_pas_d_evolution_pas_de_parenthese():
    d = fichier(vague())
    vue = sc.vue(d, dt.date(2026, 11, 20), CANDIDATS)
    ligne = sc.ligne_fiche(vue, "le-pen", "f")
    assert "(" not in ligne and ligne.endswith("de leur choix."), ligne


def test_ecart_non_mensuel_cite_la_date():
    a = vague("a", "2026-09-04", {"le-pen": 70})
    b = vague("b", "2026-11-13", {"le-pen": 82})
    vue = sc.vue(fichier(a, b), dt.date(2026, 11, 20), CANDIDATS)
    assert "(+12 depuis le 4 septembre)" in sc.ligne_fiche(vue, "le-pen", "f")


# --- bloc d'accueil ---------------------------------------------------------------

FAUSSE_PAGE = ("<body>\n<!-- BEGIN:bloc-modele -->\n<div>modèle</div>\n<!-- END:bloc-modele -->\n\n"
               "  <!-- BEGIN:second-tour -->\n  <div>second tour</div>\n<!-- END:second-tour -->\n\n"
               "  <!-- Bloc 2 -->\n</body>\n")


def test_bloc_place_apres_modele_avant_second_tour():
    vue = sc.vue(NOV, dt.date(2026, 11, 22), CANDIDATS)
    page = bi.inject(FAUSSE_PAGE, bi.generate_bloc(vue, CANDIDATS))
    i_modele = page.index("<!-- END:bloc-modele -->")
    i_bloc = page.index(bi.BEGIN_MARKER)
    i_t2 = page.index("<!-- BEGIN:second-tour -->")
    assert i_modele < i_bloc < page.index(bi.END_MARKER) < i_t2


def _bloc():
    vue = sc.vue(NOV, dt.date(2026, 11, 22), CANDIDATS)
    return bi.generate_bloc(vue, CANDIDATS)


def test_bloc_reduit_au_titre_au_tableau_et_a_la_source():
    bloc = _bloc()
    for absent in ("Diriez-vous", "certitude d’aller voter", "moyenne Sondax",
                   "Question posée", "Base ", "Configuration", "<caption", "sc-mentions",
                   "sc-def", "sc-question"):
        assert absent not in bloc, absent
    assert bloc.count("<p") == 1, "une seule ligne de texte : la source"
    assert "Sûreté du choix</div>" in bloc and "<h2>Les électeurs de chaque candidat" in bloc
    assert bloc.index("<h2>") < bloc.index("<table") < bloc.index('class="sc-source"')


def test_ligne_de_source_avec_les_deux_liens():
    bloc = _bloc()
    v = REEL["vagues"][0]
    assert (f'<a href="{v["url_rapport"]}" rel="noopener" target="_blank">Ifop</a> '
            "pour TF1, LCI, Le Figaro et Sud Radio, 13-16 nov. · "
            '<a href="methodologie.html#surete-choix">Méthode</a>') in bloc


def test_pas_de_colonne_evolution_avec_une_seule_vague():
    bloc = _bloc()
    assert "Évolution" not in bloc
    assert bloc.count('<td class="sc-num">') == 12  # 11 candidats + ensemble : pourcentages seuls
    assert bloc.count("<td") == 12 + 12            # + la colonne des barres


def test_aucun_elabe_dans_la_rubrique():
    assert "elabe" not in _bloc().lower()
    vue = sc.vue(NOV, dt.date(2026, 11, 22), CANDIDATS)
    for cid in FICHES:
        ligne = sc.ligne_fiche(vue, cid, "m") + sc.mentions_html(vue["vague"], prefix="/")
        assert "elabe" not in ligne.lower(), cid


def test_mentions_fiche_generiques():
    m = sc.mentions_html(REEL["vagues"][0], prefix="/")
    assert "Ces chiffres sont ceux d’Ifop, pas une moyenne Sondax" in m
    assert ">Rapport Ifop</a>" in m and "page&nbsp;14" in m
    assert "Base non précisée par l’institut" in m and "effectifs utiles" not in m
    assert ("11 candidats sur 12, Arthaud n’étant pas publié par l’institut, et une seule des "
            "6 hypothèses de 1er tour&nbsp;; aucune pour le 2nd tour.") in m


def test_bloc_onze_candidats_tries_avec_ensemble():
    # le lien dépend des pages présentes dans site/ : on fixe cet état (pas de fiche
    # pour lisnard ni dupont-aignan)
    import tempfile
    avec_fiche = [c for c in REEL["vagues"][0]["candidats"] if c not in ("lisnard", "dupont-aignan")]
    with tempfile.TemporaryDirectory() as d:
        for c in avec_fiche:
            (pathlib.Path(d) / f"{c}.html").write_text("")
        site, bi.SITE = bi.SITE, pathlib.Path(d)
        try:
            bloc = _bloc()
        finally:
            bi.SITE = site
    assert bloc.count('<th scope="row">') == 12  # 11 candidats + ensemble
    parts = [int(x) for x in __import__("re").findall(r'<td class="sc-num">(\d+)\s%</td>', bloc)]
    assert parts == [95, 88, 85, 59, 52, 47, 47, 44, 41, 35, 29, 69], parts
    assert "Lisnard</th>" in bloc and "Dupont-Aignan</th>" in bloc, "sans fiche : nom sans lien"
    assert ">Ensemble</th>" in bloc


def test_bloc_masque_sans_trou():
    vue_perimee = sc.vue(REEL, dt.date(2027, 3, 1), CANDIDATS)
    assert vue_perimee is None
    assert bi.generate_bloc(vue_perimee, CANDIDATS) == ""
    # page sans la rubrique : masquer n'y change rien
    assert bi.inject(FAUSSE_PAGE, "") == FAUSSE_PAGE
    # page avec la rubrique : masquer la rend strictement identique à la page d'origine
    vue = sc.vue(NOV, dt.date(2026, 11, 22), CANDIDATS)
    avec = bi.inject(FAUSSE_PAGE, bi.generate_bloc(vue, CANDIDATS))
    assert avec != FAUSSE_PAGE
    sans = bi.inject(avec, bi.generate_bloc(vue_perimee, CANDIDATS))
    assert sans == FAUSSE_PAGE, "il reste un trou ou un marqueur après le masquage"
    assert "surete" not in sans and "\n\n\n" not in sans


def test_injection_idempotente():
    vue = sc.vue(NOV, dt.date(2026, 11, 22), CANDIDATS)
    bloc = bi.generate_bloc(vue, CANDIDATS)
    une = bi.inject(FAUSSE_PAGE, bloc)
    assert bi.inject(une, bloc) == une
    assert une.count(bi.BEGIN_MARKER) == 1


def test_masquage_sur_la_vraie_page_d_accueil():
    page = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    vue = sc.vue(NOV, dt.date(2026, 11, 22), CANDIDATS)
    avec = bi.inject(page, bi.generate_bloc(vue, CANDIDATS))
    assert bi.inject(avec, "") == bi.inject(page, ""), "la page masquée diffère de la page d'origine"


def test_reperes_absents_declenchent_une_erreur():
    try:
        bi.inject("<body></body>", "<div>x</div>")
    except ValueError:
        return
    raise AssertionError("insertion silencieuse sans repères")


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]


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
    print("Tests de la sûreté du choix : OK")


if __name__ == "__main__":
    main()
