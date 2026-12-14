#!/usr/bin/env python3
"""Publie les métriques data.gouv.fr sous forme de JSON servi par le site.

Lit data/datagouv/metrics.csv (écrit chaque jour par collecte_datagouv_metrics.py)
et écrit site/donnees/datagouv.json, consommé par le relevé quotidien du tableau
de bord « Sondax — audience et référencement », bloc data.gouv.fr.

Même principe que build_gsc_public.py : le dépôt dépose les lignes, rien de plus.
Le taux de conversion — part des visiteurs de la fiche data.gouv.fr qui arrivent
jusqu'à sondax.fr — n'est PAS calculé ici : il croise ces chiffres avec Umami,
que le dépôt n'interroge pas. Il est calculé au moment du relevé.

Aucune authentification : ce script ne lit qu'un fichier déjà collecté.

Usage : python scripts/build_datagouv_public.py
"""

import csv
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "datagouv" / "metrics.csv"
SORTIE = ROOT / "site" / "donnees" / "datagouv.json"


def main():
    if not SOURCE.exists():
        # Premier déploiement avant la première collecte : le site part sans le
        # fichier, le bloc du tableau de bord reste en attente. Pas une erreur.
        print(f"  datagouv.json : non publié — {SOURCE.relative_to(ROOT)} absent")
        return 0

    with SOURCE.open(encoding="utf-8", newline="") as f:
        lignes = list(csv.DictReader(f))
    if not lignes:
        print("  datagouv.json : non publié — aucun relevé")
        return 0

    fiches = {}
    for l in lignes:
        fiches.setdefault(l["dataset_id"], {"nom": l["nom"], "jours": []})
        fiches[l["dataset_id"]]["jours"].append({
            "d": l["date_releve"],
            "mois": l["mois"],
            "cumul": int(l["visites_cumul"]),
            "v": int(l["visites_jour"]),
            "dl": int(l["telechargements_jour"]),
        })
    for f in fiches.values():
        f["jours"].sort(key=lambda j: j["d"])

    sortie = {
        "maj": datetime.date.today().isoformat(),
        "source": "https://metric-api.data.gouv.fr",
        "fiches": [{"id": i, **f} for i, f in fiches.items()],
    }
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
    total = sum(len(f["jours"]) for f in fiches.values())
    print(f"  datagouv.json : {len(fiches)} fiche(s), {total} relevé(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
