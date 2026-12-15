#!/usr/bin/env python3
"""Mise en ligne automatique d'une collecte : faut-il continuer, peut-on fusionner ?

Lancé par collecte.yml, après collecte_wikipedia.py et validation.py :

    python scripts/publication_auto.py --nouveautes [--comparer REF ...]
        sortie `continuer=true|false` : data/sondages.json apporte-t-il quelque chose
        par rapport à HEAD et aux pull requests de collecte déjà ouvertes (REF) ?

    python scripts/publication_auto.py --decider
        sortie `auto=true|false` : la collecte peut-elle être mise en ligne sans
        relecture ? Les motifs de refus vont dans data/derived/publication_auto.txt
        (repris dans la pull request et dans le mail).

validation.py bloque les données inutilisables ; ici on ne retient que ce qui mérite
un coup d'œil avant d'être publié et annoncé par mail aux abonnés (page Wikipédia
vandalisée, colonne décalée, faute de frappe). Un refus ne fait pas échouer le run :
la pull request reste ouverte et se fusionne à la main, comme avant.
"""

import argparse
import datetime
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import veille  # noqa: E402
from sondages_io import actifs, charger_tous  # noqa: E402

MOTIFS_PATH = ROOT / "data" / "derived" / "publication_auto.txt"

# --- Réglages ---------------------------------------------------------------
MAX_AJOUTS = 4            # au-delà : probable erreur d'import
TERRAIN_MAX_JOURS = 21    # sondage ajouté dont le terrain est plus ancien : à relire
FENETRE_JOURS = 30        # sondages auxquels un nouveau score est comparé
ECART_MAX = 4.0           # points au-delà de la fourchette de ces sondages
MODIF_MAX = 3.0           # correction d'un score déjà en ligne
SOMMES = {1: (98, 102), 2: (99.5, 100.5)}   # plus strict que validation.py


# --- Comparaisons -----------------------------------------------------------

def _sans_dates_internes(sondages):
    """Contenu comparable : sans `integre_le` ni `revid`, qui changent d'un run à l'autre."""
    return {s["id"]: {k: v for k, v in s.items() if k not in ("integre_le", "revid")}
            for s in sondages}


def identiques(a, b):
    return _sans_dates_internes(a) == _sans_dates_internes(b)


def ajouts_et_modifs(avant, apres):
    """(sondages ajoutés, [(ancien, nouveau)] modifiés)."""
    anciens, va, vb = {s["id"]: s for s in avant}, _sans_dates_internes(avant), _sans_dates_internes(apres)
    ajoutes = [s for s in apres if s["id"] not in va]
    modifies = [(anciens[s["id"]], s) for s in apres if s["id"] in va and va[s["id"]] != vb[s["id"]]]
    return ajoutes, modifies


def _jour(iso):
    return datetime.date.fromisoformat(iso)


def fourchette(candidat, hyp, sondage, reference):
    """(min, max) des scores du candidat dans les sondages de `reference` terminés dans
    les FENETRE_JOURS jours avant celui-ci ; None s'il y a moins de deux valeurs.
    Au second tour, seuls les mêmes duels comptent."""
    fin, valeurs = _jour(sondage["terrain_fin"]), []
    for s in reference:
        if s["id"] == sondage["id"] or not 0 <= (fin - _jour(s["terrain_fin"])).days <= FENETRE_JOURS:
            continue
        for h in s["hypotheses"]:
            if h["tour"] != hyp["tour"] or candidat not in h["scores"]:
                continue
            if h["tour"] == 2 and set(h["scores"]) != set(hyp["scores"]):
                continue
            valeurs.append(h["scores"][candidat])
    return (min(valeurs), max(valeurs)) if len(valeurs) >= 2 else None


def controler_hypothese(hyp, sondage, reference):
    motifs = []
    total = sum(hyp["scores"].values()) + (hyp.get("vote_blanc") or 0)
    bas, haut = SOMMES[hyp["tour"]]
    if not bas <= total <= haut:
        motifs.append(f"{sondage['id']} T{hyp['tour']} : total de {total:g} %")
    for c, v in hyp["scores"].items():
        f = fourchette(c, hyp, sondage, reference)
        if f and max(f[0] - v, v - f[1]) > ECART_MAX:
            motifs.append(f"{sondage['id']} T{hyp['tour']} : {c} à {v:g} %, contre {f[0]:g} à "
                          f"{f[1]:g} % dans les sondages des {FENETRE_JOURS} jours précédents")
    return motifs


# --- Décision ---------------------------------------------------------------

def motifs_de_refus(avant, apres, aujourd_hui, instituts_connus):
    """Raisons de laisser la pull request à relire ; liste vide = mise en ligne."""
    if veille.en_veille(aujourd_hui):
        return ["veille ou jour de scrutin : aucune publication automatique"]
    ajoutes, modifies = ajouts_et_modifs(actifs(avant), actifs(apres))
    motifs = []
    if len(ajoutes) > MAX_AJOUTS:
        motifs.append(f"{len(ajoutes)} sondages ajoutés d'un coup (plus de {MAX_AJOUTS})")
    reference = actifs(avant)
    for s in ajoutes:
        age = (aujourd_hui - _jour(s["terrain_fin"])).days
        if age < 0:
            motifs.append(f"{s['id']} : fin de terrain dans le futur")
        elif age > TERRAIN_MAX_JOURS:
            motifs.append(f"{s['id']} : terrain terminé il y a {age} jours")
        if not instituts_connus(s["institut"]):
            motifs.append(f"{s['id']} : institut inconnu ({s['institut']})")
        if not s["hypotheses"]:
            motifs.append(f"{s['id']} : aucune hypothèse")
        for h in s["hypotheses"]:
            motifs += controler_hypothese(h, s, reference)
    for ancien, s in modifies:
        for i, h in enumerate(s["hypotheses"]):
            a = ancien["hypotheses"][i] if i < len(ancien["hypotheses"]) else None
            if a and a["tour"] == h["tour"] and a["scores"] == h["scores"]:
                continue
            if a and a["tour"] == h["tour"]:
                for c in sorted(set(a["scores"]) | set(h["scores"])):
                    va, vn = a["scores"].get(c), h["scores"].get(c)
                    if va is None or vn is None:
                        if (va or vn or 0) > MODIF_MAX:
                            motifs.append(f"{s['id']} hyp.{i+1} : {c} "
                                          f"{'ajouté' if va is None else 'retiré'} ({va or vn:g} %)")
                    elif abs(va - vn) > MODIF_MAX:
                        motifs.append(f"{s['id']} hyp.{i+1} : {c} corrigé de {va:g} à {vn:g} %")
            motifs += controler_hypothese(h, s, reference)
    return motifs


# --- Programme --------------------------------------------------------------

def sondages_de(ref):
    try:
        brut = subprocess.run(["git", "show", f"{ref}:data/sondages.json"], cwd=ROOT, check=True,
                              capture_output=True, text=True, encoding="utf-8").stdout
        return json.loads(brut)
    except (subprocess.CalledProcessError, json.JSONDecodeError):
        return None


def sortie(cle, valeur):
    texte = f"{cle}={'true' if valeur else 'false'}"
    print(texte)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(texte + "\n")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--nouveautes", action="store_true")
    mode.add_argument("--decider", action="store_true")
    p.add_argument("--comparer", nargs="*", default=[], help="références git des collectes en attente")
    a = p.parse_args(argv)
    apres, avant = charger_tous(), sondages_de("HEAD")
    if avant is None:
        sys.exit("data/sondages.json illisible dans HEAD")

    if a.nouveautes:
        neuf = not identiques(avant, apres)
        for ref in a.comparer if neuf else []:
            attente = sondages_de(ref)
            if attente is not None and identiques(attente, apres):
                print(f"Déjà proposé dans {ref}, en attente de relecture")
                neuf = False
                break
        sortie("continuer", neuf)
        return 0

    from instituts import charger_referentiel, slug_institut
    ref = charger_referentiel()
    motifs = motifs_de_refus(avant, apres, veille.aujourdhui(),
                             lambda nom: bool(slug_institut(nom, ref)))
    MOTIFS_PATH.parent.mkdir(parents=True, exist_ok=True)
    MOTIFS_PATH.write_text("".join(f"- {m}\n" for m in motifs), encoding="utf-8")
    for m in motifs:
        print(f"À relire : {m}")
    sortie("auto", not motifs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
