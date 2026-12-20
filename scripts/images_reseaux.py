#!/usr/bin/env python3
"""Images des posts automatiques X et Bluesky (scripts/reseaux_sociaux.py).

Même charte que les images de partage du site (partage_modele.py) : fond clair,
Space Grotesk et IBM Plex Sans, couleurs des candidats. Format 1200 × 675 (16:9),
celui que X et Bluesky affichent sans recadrer.

- image_sondage(sondage, sondages, candidats) : intentions de vote au 1er tour d'un
  nouveau sondage (hypothèse principale), avec l'écart au précédent sondage du même
  institut quand il existe.
- image_retro(retro, x) : Rétro-Sondax, les trois premiers à J-x en 2027 et lors
  des quatre présidentielles précédentes, avec le nom de l'élu.

    python scripts/images_reseaux.py --apercu DOSSIER   écrit des exemples sur les vraies données
"""

import datetime, io, json, pathlib, sys

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from partage_modele import (BLEU, BLEU_NUIT, FOND, GRIS, RAIL, TEXTE,  # noqa: E402
                            couper, police)

W, H = 1200, 675
M = 64
TOP_SONDAGE = 8
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
ELUS = {"2022": "Macron", "2017": "Macron", "2012": "Hollande", "2007": "Sarkozy", "2002": "Chirac"}


def pct(v):
    v = round(float(v), 1)
    return (f"{v:.0f}" if v == int(v) else f"{v:.1f}".replace(".", ",")) + " %"


def date_fr(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def terrain(s):
    d, f = datetime.date.fromisoformat(s["terrain_debut"]), datetime.date.fromisoformat(s["terrain_fin"])
    if d == f:
        return f"Terrain le {date_fr(s['terrain_fin'])}"
    if (d.month, d.year) == (f.month, f.year):
        return f"Terrain du {d.day} au {date_fr(s['terrain_fin'])}"
    return f"Terrain du {date_fr(s['terrain_debut'])} au {date_fr(s['terrain_fin'])}"


def png(img):
    tampon = io.BytesIO()
    img.save(tampon, format="PNG")
    return tampon.getvalue()


def entete(d, etiquette, titre, sous):
    """Bandeau commun ; renvoie l'ordonnée sous le texte."""
    d.text((M, M - 8), etiquette, font=police("gras", 22), fill=BLEU)
    y = M + 30
    ft = police("titre", 46)
    for ligne in couper(d, titre, ft, W - 2 * M)[:2]:
        d.text((M, y), ligne, font=ft, fill=TEXTE)
        y += 54
    if sous:
        d.text((M, y + 4), sous, font=police("corps", 24), fill=GRIS)
        y += 38
    return y


def pied(d, texte):
    d.text((M, H - M + 14), texte, font=police("corps", 20), fill=GRIS)
    marque = "sondax.fr"
    fm = police("titre", 30)
    d.text((W - M - d.textlength(marque, font=fm), H - M + 6), marque, font=fm, fill=BLEU_NUIT)


# --- Nouveau sondage --------------------------------------------------------

def _principale(s):
    hyps = [h for h in s.get("hypotheses", []) if h.get("tour") == 1]
    return next((h for h in hyps if h.get("principale")), hyps[0] if hyps else None)


def precedent(sondage, sondages):
    """Dernier sondage du même institut, terminé avant celui-ci."""
    avant = [s for s in sondages if s["institut"] == sondage["institut"] and s["id"] != sondage["id"]
             and s["terrain_fin"] < sondage["terrain_fin"] and _principale(s)]
    return max(avant, key=lambda s: s["terrain_fin"]) if avant else None


def image_sondage(sondage, sondages, candidats):
    h = _principale(sondage)
    if not h:
        return None
    scores = sorted(((c, v) for c, v in h["scores"].items() if c in candidats and v is not None),
                    key=lambda x: -x[1])[:TOP_SONDAGE]
    prec = precedent(sondage, sondages)
    prec_scores = _principale(prec)["scores"] if prec else {}

    img = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(img)
    titre = sondage["institut"] + (f" pour {sondage['commanditaire']}" if sondage.get("commanditaire") else "")
    ech = sondage.get("echantillon")
    sous = terrain(sondage) + (f" · {int(ech):,} personnes".replace(",", "\u202f") if ech else "")
    y = entete(d, "NOUVEAU SONDAGE · PRÉSIDENTIELLE 2027 · 1ER TOUR", titre, sous) + 26

    bas = H - M - 30
    pas = min(52, (bas - y) / max(1, len(scores)))
    fn, fv, fe = police("gras", 24), police("titre", 28), police("corps", 20)
    col_nom, col_barre = M, M + 230
    larg = W - M - col_barre - 190
    tete = scores[0][1] if scores else 1
    for c, v in scores:
        d.text((col_nom, y + 4), candidats[c]["nom"], font=fn, fill=TEXTE)
        d.rounded_rectangle((col_barre, y + 10, col_barre + larg, y + 30), radius=10, fill=RAIL)
        d.rounded_rectangle((col_barre, y + 10, col_barre + max(20, larg * v / tete), y + 30), radius=10,
                            fill=candidats[c].get("couleur") or BLEU)
        d.text((col_barre + larg + 18, y), pct(v), font=fv, fill=TEXTE)
        if c in prec_scores and prec_scores[c] is not None:
            e = round(v - prec_scores[c], 1)
            lib = "=" if e == 0 else (f"+{pct(e)[:-2]}" if e > 0 else f"−{pct(-e)[:-2]}")
            d.text((W - M - d.textlength(lib, font=fe), y + 6), lib, font=fe, fill=GRIS)
        y += pas

    note = "Hypothèse principale."
    if prec:
        note += f" Écart avec le précédent sondage {sondage['institut']} ({date_fr(prec['terrain_fin'])})."
    pied(d, note)
    return png(img)


# --- Rétro-Sondax -----------------------------------------------------------

def image_retro(retro, x):
    annees = [a for a in ("2027", "2022", "2017", "2012", "2007")
              if len((((retro.get("elections", {}).get(a) or {}).get("jours") or {}).get(str(x)) or {}).get("top") or []) >= 3]
    if len(annees) < 3:
        return None
    img = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(img)
    y0 = entete(d, f"RÉTRO-SONDAX · J-{x}", f"À J-{x}, qui menait les sondages ?",
                "Moyenne des sondages de premier tour, à la même distance du scrutin.") + 22

    n = len(annees)
    gout = 24
    lc = (W - 2 * M - gout * (n - 1)) / n
    fa, fn, fv, fe = police("titre", 34), police("gras", 22), police("titre", 26), police("corps", 19)
    for i, annee in enumerate(annees):
        el = retro["elections"][annee]
        top = el["jours"][str(x)]["top"][:3]
        x0 = M + i * (lc + gout)
        fond = "#FFFFFF" if annee != "2027" else "#EAF2FE"
        d.rounded_rectangle((x0, y0, x0 + lc, H - M - 30), radius=14, fill=fond, outline=RAIL, width=2)
        cx = x0 + 18
        d.text((cx, y0 + 16), annee, font=fa, fill=BLEU if annee == "2027" else TEXTE)
        y = y0 + 64
        tete = top[0]["v"]
        for e in top:
            c = el["candidats"][e["id"]]
            nom = c["nom_court"]
            while d.textlength(nom, font=fn) > lc - 36 and len(nom) > 4:
                nom = nom[:-2] + "…"
            d.text((cx, y), nom, font=fn, fill=TEXTE)
            v = pct(e["v"])
            d.text((cx, y + 28), v, font=fv, fill=TEXTE)
            yb = y + 66
            d.rounded_rectangle((cx, yb, x0 + lc - 18, yb + 10), radius=5, fill=RAIL)
            d.rounded_rectangle((cx, yb, cx + max(10, (lc - 36) * e["v"] / tete), yb + 10), radius=5,
                                fill=c.get("couleur") or "#9AA3AE")
            y += 90
        lib = f"Élu : {ELUS[annee]}" if annee in ELUS else "Aujourd’hui"
        d.text((cx, H - M - 30 - 38), lib, font=police("gras", 19) if annee == "2027" else fe,
               fill=BLEU if annee == "2027" else GRIS)

    pied(d, "Sondages de premier tour. Sources sur sondax.fr/precedentes-elections.html")
    return png(img)


def main(argv=None):
    import argparse, urllib.request
    p = argparse.ArgumentParser()
    p.add_argument("--apercu", required=True, help="dossier où écrire les exemples")
    a = p.parse_args(argv)
    sortie = pathlib.Path(a.apercu)
    sortie.mkdir(parents=True, exist_ok=True)
    from sondages_io import charger
    sondages = charger(ROOT / "data" / "sondages.json")
    candidats = json.loads((ROOT / "data" / "candidats.json").read_text(encoding="utf-8"))
    for s in sorted(sondages, key=lambda s: s["terrain_fin"])[-2:]:
        (sortie / f"sondage-{s['id']}.png").write_bytes(image_sondage(s, sondages, candidats))
    retro = json.loads(urllib.request.urlopen("https://sondax.fr/data/derived/retro.json", timeout=30).read())
    tour1 = datetime.date.fromisoformat(json.loads((ROOT / "data" / "config.json").read_text())["election"]["premier_tour"])
    x = (tour1 - datetime.date.today()).days
    (sortie / f"retro-J{x}.png").write_bytes(image_retro(retro, x))
    print("\n".join(str(f) for f in sorted(sortie.iterdir())))


if __name__ == "__main__":
    main()
