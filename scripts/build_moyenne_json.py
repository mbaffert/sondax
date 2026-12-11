#!/usr/bin/env python3
"""Génère site/donnees/moyenne.json : la moyenne du jour, en quelques lignes de JSON.

Fichier pensé pour les agents et les outils qui veulent le chiffre du jour sans
lire la page d'accueil : moyenne du premier tour par candidat et dernier sondage
mis en avant. Aucun calcul propre : les chiffres sortent de
chiffres_moyenne.classement_moyenne() (le même arrondi que la meta description de
l'accueil) et le sondage de sondage_affiche() (le bloc « Dernier sondage » de
l'accueil). Ni modèle Sondax ni cotes Polymarket ici.

À lancer après build_donnees.py, avant build_jsonld_dataset.py et build_llms.py
(qui référencent ce fichier). Le même contenu sert de source au « Chiffres clés »
des versions Markdown (build_markdown.py), qui relit ce fichier.
"""

import datetime
import json
import pathlib
import sys
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA = ROOT / "data"
BASE = "https://sondax.fr"
NOM_FICHIER = "moyenne.json"

sys.path.insert(0, str(ROOT / "scripts"))
from build_index_premier_tour import sondage_affiche, load_json, CANDIDATS_PATH, SERIES_PATH
from chiffres_moyenne import classement_moyenne
from instituts import charger_referentiel, slug_institut
from sondages_io import charger as charger_sondages

LICENCE = "CC BY-SA 4.0"
URL_LICENCE = "https://creativecommons.org/licenses/by-sa/4.0/deed.fr"
MENTION = "Sondax, d'après Wikipédia"


def nom_complet(cid, candidats):
    c = candidats.get(cid, {})
    return " ".join(x for x in (c.get("prenom"), c.get("nom", cid)) if x)


def url_si_existe(rel):
    """URL publique d'un fichier de site/ s'il existe, sinon None."""
    return f"{BASE}/{rel}" if (SITE / rel).exists() else None


def construire():
    series = load_json(SERIES_PATH)
    candidats = load_json(CANDIDATS_PATH)
    sondages = charger_sondages(DATA / "sondages.json")
    premier_tour = [
        {"id": cid,
         "nom": nom_complet(cid, candidats),
         "moyenne": score,
         "url": url_si_existe(f"{cid}.html")}
        for cid, score in classement_moyenne(series)]

    dernier = None
    choix = sondage_affiche(sondages, candidats)
    if choix:
        s = choix[0]
        referentiel = charger_referentiel()
        slug = slug_institut(s["institut"], referentiel)
        dernier = {"institut": referentiel[slug]["nom"] if slug else s["institut"],
                   "terrain_debut": s["terrain_debut"],
                   "terrain_fin": s["terrain_fin"],
                   "url": url_si_existe(f"sondages/{s['id']}.html")}

    return {
        "mise_a_jour": datetime.datetime.now(ZoneInfo("Europe/Paris")).date().isoformat(),
        "source": "sondax.fr",
        "page": f"{BASE}/",
        "methode": f"{BASE}/methodologie.html",
        "licence": {"nom": LICENCE, "url": URL_LICENCE},
        "mention": MENTION,
        "premier_tour": premier_tour,
        "dernier_sondage": dernier,
    }


def main():
    data = construire()
    sortie = SITE / "donnees" / NOM_FICHIER
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    d = data["dernier_sondage"]
    print(f"  OK  donnees/{NOM_FICHIER} ({len(data['premier_tour'])} candidats, "
          f"dernier sondage : {d['institut'] if d else 'aucun'})")


if __name__ == "__main__":
    main()
