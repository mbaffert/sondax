#!/usr/bin/env python3
"""Mail d'alerte aux abonnés quand de nouveaux sondages sont mis en ligne (Brevo).

Lancé par pages.yml après le déploiement, sur les seuls push sur main (merge
d'une collecte) : jamais sur le cron quotidien ni sur workflow_dispatch.

    python scripts/alertes_mail.py --avant <sha du push précédent> [--dry-run]

Nouveaux sondages = ids actifs (hors retirés) de data/sondages.json présents
maintenant et absents à <sha>. Un sondage modifié n'est pas un nouveau sondage.
Sont ignorés ceux dont le terrain s'est terminé il y a plus de JOURS_MAX jours
(reprise d'anciens sondages). Plus de MAX_NOUVEAUX nouveaux sondages d'un coup :
aucun envoi (probable erreur d'import). Un seul mail pour tout le push.

Seule la clé API est secrète (BREVO_API_KEY). Sans clé, ou avec --dry-run :
aucun appel réseau, l'aperçu est écrit dans data/derived/alerte_apercu.html
et affiché sur la sortie standard.

Sortie 0 quand il n'y a rien à envoyer ; 1 si l'API Brevo refuse l'envoi.
"""

import argparse
import datetime
import html as html_mod
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from sondages_io import actifs, charger_tous  # noqa: E402

# --- Réglages ---------------------------------------------------------------
LISTE_ABONNES = 2                          # liste « Visiteurs Sondax »
EXPEDITEUR_NOM = "Sondax"
EXPEDITEUR_EMAIL = "alertes@sondax.fr"
JOURS_MAX = 14                             # terrain plus ancien : sondage ignoré
MAX_NOUVEAUX = 5                           # au-delà : aucun envoi
NB_CANDIDATS = 5                           # candidats listés par sondage dans le mail
SITE_URL = "https://sondax.fr"
API = "https://api.brevo.com/v3"
APERCU = ROOT / "data" / "derived" / "alerte_apercu.html"

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]
NBSP = " "


def liste_id():
    return int(os.environ.get("BREVO_LIST_ID") or LISTE_ABONNES)


def expediteur():
    """{'name', 'email'} ; BREVO_SENDER accepte « Nom <adresse> » ou une adresse seule."""
    brut = (os.environ.get("BREVO_SENDER") or "").strip()
    if not brut:
        return {"name": EXPEDITEUR_NOM, "email": EXPEDITEUR_EMAIL}
    m = re.fullmatch(r"\s*(.*?)\s*<([^<>\s]+)>\s*", brut)
    if m:
        return {"name": m.group(1) or EXPEDITEUR_NOM, "email": m.group(2)}
    return {"name": EXPEDITEUR_NOM, "email": brut}


# --- Détection des nouveaux sondages ----------------------------------------

def charger_avant(sha):
    """data/sondages.json tel qu'il était au commit `sha`, ou None s'il est illisible."""
    try:
        sortie = subprocess.run(
            ["git", "show", f"{sha}:data/sondages.json"], cwd=ROOT, check=True,
            capture_output=True, text=True, encoding="utf-8").stdout
        return json.loads(sortie)
    except (subprocess.CalledProcessError, json.JSONDecodeError, OSError):
        return None


def sha_vide(sha):
    return not sha or not sha.strip("0")


def nouveaux_sondages(avant, apres):
    """Sondages actifs de `apres` dont l'id n'est pas actif dans `avant`."""
    deja = {s["id"] for s in actifs(avant)}
    return [s for s in actifs(apres) if s["id"] not in deja]


def trop_anciens(sondages, aujourd_hui):
    """(récents, anciens) : un terrain terminé il y a plus de JOURS_MAX jours est ancien."""
    limite = aujourd_hui - datetime.timedelta(days=JOURS_MAX)
    recents = [s for s in sondages if datetime.date.fromisoformat(s["terrain_fin"]) >= limite]
    return recents, [s for s in sondages if s not in recents]


def a_alerter(avant, apres, aujourd_hui):
    """(sondages à annoncer, message d'avertissement ou None)."""
    neufs = nouveaux_sondages(avant, apres)
    if len(neufs) > MAX_NOUVEAUX:
        return [], (f"{len(neufs)} nouveaux sondages d'un coup (plus de {MAX_NOUVEAUX}) : "
                    "probable erreur d'import, aucun mail envoyé.")
    recents, _ = trop_anciens(neufs, aujourd_hui)
    return recents, None


# --- Mise en forme ----------------------------------------------------------

def hypothese_affichee(sondage):
    """Hypothèse principale du 1er tour (à défaut la première du 2nd tour), ou None."""
    hyps = sondage.get("hypotheses", [])
    t1 = [h for h in hyps if h.get("tour") == 1]
    for h in t1:
        if h.get("principale"):
            return h
    if t1:
        return t1[0]
    t2 = [h for h in hyps if h.get("tour") == 2]
    return t2[0] if t2 else None


def classement(sondage, candidats, n=None):
    """[(nom, score)] de l'hypothèse affichée, du plus haut au plus bas, sans « autre »."""
    hyp = hypothese_affichee(sondage)
    if not hyp:
        return []
    lignes = sorted(((c, v) for c, v in hyp.get("scores", {}).items()
                     if c != "autre" and v is not None), key=lambda kv: -kv[1])
    lignes = [(candidats.get(c, {}).get("nom", c), v) for c, v in lignes]
    return lignes[:n] if n else lignes


def pct(v, espace=NBSP):
    """34.0 → « 34 % » ; 34.5 → « 34,5 % »."""
    v = round(float(v), 1)
    txt = str(int(v)) if v == int(v) else f"{v:.1f}".replace(".", ",")
    return f"{txt}{espace}%"


def dates_terrain(sondage):
    d, f = (datetime.date.fromisoformat(sondage[k]) for k in ("terrain_debut", "terrain_fin"))
    if d == f:
        return f"le {f.day} {MOIS[f.month - 1]} {f.year}"
    if (d.month, d.year) == (f.month, f.year):
        return f"du {d.day} au {f.day} {MOIS[f.month - 1]} {f.year}"
    if d.year == f.year:
        return f"du {d.day} {MOIS[d.month - 1]} au {f.day} {MOIS[f.month - 1]} {f.year}"
    return f"du {d.day} {MOIS[d.month - 1]} {d.year} au {f.day} {MOIS[f.month - 1]} {f.year}"


def echantillon(sondage):
    n = sondage.get("echantillon")
    return f"{round(n):,}".replace(",", " ") + f"{NBSP}personnes interrogées" if n else ""


def objet(sondages, candidats):
    """Objet du mail : détaillé pour un seul sondage, sinon un simple décompte."""
    if len(sondages) != 1:
        return f"{len(sondages)} nouveaux sondages sur Sondax"
    s = sondages[0]
    top = ", ".join(f"{nom} {pct(v, ' ')}" for nom, v in classement(s, candidats, 3))
    return f"Nouveau sondage {s['institut']} : {top}" if top else f"Nouveau sondage {s['institut']}"


def lien_fiche(sondage):
    return f"{SITE_URL}/sondages/{sondage['id']}.html"


def _e(x):
    return html_mod.escape(str(x), quote=True)


def _carte_html(s, candidats):
    meta = [f"Réalisé {dates_terrain(s)}"]
    if echantillon(s):
        meta.append(echantillon(s))
    commandite = f"Commandé par {_e(s['commanditaire'])}. " if s.get("commanditaire") else ""
    lignes = "".join(
        '<tr><td style="padding:5px 0;font-size:16px;color:#202632;">' + _e(nom) + '</td>'
        '<td align="right" style="padding:5px 0;font-size:16px;font-weight:700;color:#0B2E6F;">'
        + pct(v) + '</td></tr>'
        for nom, v in classement(s, candidats, NB_CANDIDATS))
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="background:#ffffff;border:1px solid #E3E5E0;border-radius:8px;margin:0 0 16px;">'
        '<tr><td style="padding:18px 20px;">'
        f'<div style="font-size:18px;font-weight:700;color:#0B2E6F;">{_e(s["institut"])}</div>'
        f'<div style="font-size:13px;line-height:1.5;color:#66707D;margin:2px 0 12px;">'
        f'{commandite}{_e(" · ".join(meta))}</div>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{lignes}</table>'
        f'<div style="margin-top:14px;"><a href="{_e(lien_fiche(s))}" '
        'style="font-size:15px;font-weight:600;color:#0A62DC;text-decoration:none;">'
        'Voir la fiche →</a></div>'
        '</td></tr></table>')


def corps_html(sondages, candidats, sujet):
    cartes = "".join(_carte_html(s, candidats) for s in sondages)
    intro = ("Un nouveau sondage vient d’être publié." if len(sondages) == 1
             else f"{len(sondages)} nouveaux sondages viennent d’être publiés.")
    return (
        '<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{_e(sujet)}</title></head>'
        '<body style="margin:0;padding:0;background:#F7F8F5;'
        'font-family:Arial,Helvetica,sans-serif;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="background:#F7F8F5;"><tr><td align="center" style="padding:20px 12px;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:560px;">'
        '<tr><td style="padding:0 0 14px;font-size:22px;font-weight:700;color:#0B2E6F;">Sondax</td></tr>'
        f'<tr><td style="padding:0 0 16px;font-size:16px;line-height:1.5;color:#202632;">{intro}</td></tr>'
        f'<tr><td>{cartes}</td></tr>'
        '<tr><td style="padding:8px 0 0;font-size:12px;line-height:1.6;color:#66707D;">'
        f'Retrouvez tous les sondages sur <a href="{SITE_URL}" style="color:#66707D;">sondax.fr</a>.<br>'
        'Vous recevez ce mail parce que vous êtes abonné aux alertes Sondax. '
        '<a href="{{ unsubscribe }}" style="color:#66707D;">Se désabonner</a>'
        '</td></tr></table></td></tr></table></body></html>')


def corps_texte(sondages, candidats):
    blocs = []
    for s in sondages:
        lignes = [s["institut"]]
        if s.get("commanditaire"):
            lignes.append(f"Commandé par {s['commanditaire']}")
        lignes.append(f"Réalisé {dates_terrain(s)}")
        if echantillon(s):
            lignes.append(echantillon(s))
        lignes += [f"  {nom} : {pct(v)}" for nom, v in classement(s, candidats, NB_CANDIDATS)]
        lignes.append(f"Voir la fiche : {lien_fiche(s)}")
        blocs.append("\n".join(lignes))
    entete = ("Un nouveau sondage vient d’être publié." if len(sondages) == 1
              else f"{len(sondages)} nouveaux sondages viennent d’être publiés.")
    pied = f"Tous les sondages : {SITE_URL}\nSe désabonner : {{{{ unsubscribe }}}}"
    return entete + "\n\n" + "\n\n".join(blocs) + "\n\n" + pied + "\n"


# --- Envoi Brevo ------------------------------------------------------------

def appel_brevo(chemin, cle, donnees):
    req = urllib.request.Request(
        f"{API}{chemin}", data=json.dumps(donnees).encode("utf-8"), method="POST",
        headers={"api-key": cle, "content-type": "application/json", "accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as rep:
        brut = rep.read().decode("utf-8")
    return json.loads(brut) if brut else {}


def envoyer(sondages, sujet, html, cle):
    nom = "Alerte sondage " + ", ".join(s["id"] for s in sondages)
    camp = appel_brevo("/emailCampaigns", cle, {
        "name": nom, "subject": sujet, "sender": expediteur(),
        "htmlContent": html, "recipients": {"listIds": [liste_id()]}})
    appel_brevo(f"/emailCampaigns/{camp['id']}/sendNow", cle, {})
    return camp["id"]


# --- Programme --------------------------------------------------------------

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--avant", default="", help="sha du commit précédent le push")
    p.add_argument("--dry-run", action="store_true", help="aucun appel réseau")
    a = p.parse_args(argv)

    if sha_vide(a.avant):
        print("Pas de commit de référence (premier push ou sha vide) : aucun mail.")
        return 0
    avant = charger_avant(a.avant)
    if avant is None:
        print(f"::warning::data/sondages.json illisible au commit {a.avant} : aucun mail.")
        return 0
    apres = charger_tous(ROOT / "data" / "sondages.json")
    candidats = json.loads((ROOT / "data" / "candidats.json").read_text(encoding="utf-8"))
    aujourd_hui = datetime.datetime.now(ZoneInfo("Europe/Paris")).date()

    sondages, alerte = a_alerter(avant, apres, aujourd_hui)
    if alerte:
        print(f"::warning::{alerte}")
        return 0
    if not sondages:
        print("Aucun nouveau sondage récent : aucun mail.")
        return 0

    sujet = objet(sondages, candidats)
    html = corps_html(sondages, candidats, sujet)
    cle = os.environ.get("BREVO_API_KEY", "").strip()

    if a.dry_run or not cle:
        motif = "--dry-run" if a.dry_run else "BREVO_API_KEY absente"
        APERCU.parent.mkdir(parents=True, exist_ok=True)
        APERCU.write_text(f"<!-- Objet : {_e(sujet)} -->\n{html}", encoding="utf-8")
        print(f"[{motif}] aucun appel réseau. Aperçu écrit dans {APERCU.relative_to(ROOT)}")
        print(f"Objet : {sujet}\n\n--- HTML ---\n{html}\n\n--- Texte ---\n{corps_texte(sondages, candidats)}")
        return 0

    try:
        identifiant = envoyer(sondages, sujet, html, cle)
    except urllib.error.HTTPError as e:
        print(f"::error::Brevo a refusé l'envoi : HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}")
        return 1
    except (urllib.error.URLError, OSError) as e:
        print(f"::error::Brevo injoignable : {e}")
        return 1
    print(f"Campagne Brevo {identifiant} envoyée : « {sujet} »")
    return 0


if __name__ == "__main__":
    sys.exit(main())
