#!/usr/bin/env python3
"""Relève quotidienne des métriques publiques data.gouv.fr des fiches suivies.

Pourquoi : l'API data.gouv.fr ne publie les visites qu'au mois (cumul du mois en
cours). En la relevant chaque jour et en différenciant, on reconstitue une série
quotidienne — seul moyen de savoir si une chute du trafic venu de data.gouv.fr
vient de la fiche qui perd son audience, ou du clic sortant vers sondax.fr.

La fiche de Swipe Your President est relevée à côté de la nôtre : c'est le
concurrent le plus proche sur les sondages, et sa courbe dit si une baisse est
propre à Sondax ou commune à tout le sujet sur la plateforme.

Écrit data/datagouv/metrics.csv, une ligne par (date de relevé, fiche) :
  date_releve, dataset_id, nom, mois, visites_cumul, telechargements_cumul,
  visites_jour, telechargements_jour

Les colonnes *_cumul sont la valeur brute rendue par l'API (cumul du mois) ;
les colonnes *_jour sont l'écart avec le relevé précédent de la même fiche, et
valent le cumul lui-même au premier relevé d'un mois. Un jour sans run laisse un
trou : l'écart du relevé suivant couvre alors plusieurs jours.

L'historique n'est jamais réécrit : un deuxième run le même jour remplace
seulement la ligne du jour. Aucune clé d'API : ces métriques sont publiques.

Usage : python scripts/collecte_datagouv_metrics.py [--dry-run]
"""

import csv
import datetime
import json
import pathlib
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "datagouv" / "metrics.csv"
API = "https://metric-api.data.gouv.fr/api/datasets/data/"

# Fiches suivies : identifiant data.gouv.fr -> nom lisible dans le CSV.
FICHES = {
    "6ab6292e71cdcf398a7d62ed": "Sondax",
    "6af8afcd5bd4944aec0aa9b0": "Swipe Your President",
}

COLONNES = ["date_releve", "dataset_id", "nom", "mois", "visites_cumul",
            "telechargements_cumul", "visites_jour", "telechargements_jour"]


def mois_courant(dataset_id):
    """Dernier mois publié par l'API pour cette fiche : (mois, visites, téléch.).

    L'API trie par mois décroissant ; on prend la première ligne.
    """
    url = (f"{API}?metric_month__sort=desc&dataset_id__exact={dataset_id}"
           "&page_size=1")
    req = urllib.request.Request(url, headers={
        "Accept": "application/json", "User-Agent": "sondax-metriques-datagouv"})
    with urllib.request.urlopen(req, timeout=30) as r:
        lignes = json.loads(r.read().decode("utf-8")).get("data") or []
    if not lignes:
        raise ValueError(f"aucune métrique pour la fiche {dataset_id}")
    d = lignes[0]
    return (d["metric_month"], int(d.get("monthly_visit") or 0),
            int(d.get("monthly_download_resource") or 0))


def lire_csv():
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def dernier_releve(lignes, dataset_id, sauf_date):
    """Relevé le plus récent de cette fiche, en ignorant la date du jour."""
    precedents = [l for l in lignes if l["dataset_id"] == dataset_id
                  and l["date_releve"] != sauf_date]
    return max(precedents, key=lambda l: l["date_releve"], default=None)


def ecart(cumul, precedent, mois, champ):
    """Écart avec le relevé précédent. Au premier relevé d'un mois — ou sans
    précédent — le cumul est lui-même l'écart. Jamais négatif : data.gouv.fr
    peut corriger un cumul à la baisse, ce n'est pas un trafic négatif."""
    if precedent is None or precedent["mois"] != mois:
        return cumul
    return max(0, cumul - int(precedent[champ] or 0))


def main():
    dry = "--dry-run" in sys.argv[1:]
    aujourdhui = datetime.date.today().isoformat()
    lignes = lire_csv()
    nouvelles = []

    for dataset_id, nom in FICHES.items():
        try:
            mois, visites, telech = mois_courant(dataset_id)
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            print(f"ERREUR collecte_datagouv_metrics : fiche {nom} ({e})")
            return 1
        precedent = dernier_releve(lignes, dataset_id, aujourdhui)
        nouvelles.append({
            "date_releve": aujourdhui,
            "dataset_id": dataset_id,
            "nom": nom,
            "mois": mois,
            "visites_cumul": visites,
            "telechargements_cumul": telech,
            "visites_jour": ecart(visites, precedent, mois, "visites_cumul"),
            "telechargements_jour": ecart(telech, precedent, mois,
                                          "telechargements_cumul"),
        })

    for l in nouvelles:
        print(f"{l['date_releve']} {l['nom']:<22} {l['mois']} "
              f"cumul {l['visites_cumul']:>7} visites "
              f"(+{l['visites_jour']} depuis le relevé précédent)")
    if dry:
        print("(--dry-run : rien n'est écrit)")
        return 0

    # Réécriture : l'historique est conservé, seule la ligne du jour est remplacée.
    gardees = [l for l in lignes
               if not (l["date_releve"] == aujourdhui and l["dataset_id"] in FICHES)]
    toutes = sorted(gardees + nouvelles,
                    key=lambda l: (l["date_releve"], l["nom"]))
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLONNES)
        w.writeheader()
        w.writerows(toutes)
    print(f"{CSV_PATH.relative_to(ROOT)} : {len(toutes)} ligne(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
