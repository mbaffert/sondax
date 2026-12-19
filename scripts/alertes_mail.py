#!/usr/bin/env python3
"""Mail d'alerte aux abonnés quand de nouveaux sondages sont mis en ligne (Brevo).

Lancé par pages.yml après le déploiement, sur un push sur main ou après une fusion
automatique (collecte.yml) : jamais sur le cron quotidien.

    python scripts/alertes_mail.py --avant <sha du push précédent> [--dry-run]

Nouveaux sondages = ids actifs (hors retirés) de data/sondages.json présents
maintenant et absents à <sha>. Un sondage modifié n'est pas un nouveau sondage.
Sont ignorés ceux dont le terrain s'est terminé il y a plus de JOURS_MAX jours
(reprise d'anciens sondages). Plus de MAX_NOUVEAUX nouveaux sondages d'un coup :
aucun envoi (probable erreur d'import). Un seul mail pour tout le push.

Seule la clé API est secrète (BREVO_API_KEY). Sans clé, ou avec --dry-run :
aucun appel réseau, l'aperçu est écrit dans data/derived/alerte_apercu.html
et affiché sur la sortie standard.

Après sendNow, le statut de la campagne est relu : Brevo peut accepter l'envoi et
la laisser en brouillon (quota épuisé). Sortie 0 quand il n'y a rien à envoyer ou
que la campagne est partie ; 1 si Brevo refuse l'envoi ou si elle reste en brouillon.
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
import time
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
SITE_URL = "https://sondax.fr"
API = "https://api.brevo.com/v3"
APERCU = ROOT / "data" / "derived" / "alerte_apercu.html"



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
# Le mail ne donne aucun résultat : il annonce la publication et renvoie vers Sondax.

def objet(sondages):
    """Objet sans chiffre ni nom de candidat."""
    if len(sondages) == 1:
        return "Nouveau sondage sur Sondax"
    return f"{len(sondages)} nouveaux sondages sur Sondax"


def phrase(sondages):
    if len(sondages) == 1:
        return f"Un nouveau sondage {sondages[0]['institut']} vient d’être publié sur Sondax."
    instituts = ", ".join(s["institut"] for s in sondages)
    return f"{len(sondages)} nouveaux sondages viennent d’être publiés sur Sondax ({instituts})."


def lien(sondages):
    """Fiche du sondage s'il n'y en a qu'un, sinon l'accueil."""
    if len(sondages) == 1:
        return f"{SITE_URL}/sondages/{sondages[0]['id']}.html"
    return f"{SITE_URL}/"


def _e(x):
    return html_mod.escape(str(x), quote=True)


def corps_html(sondages, sujet):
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
        '<tr><td style="background:#ffffff;border:1px solid #E3E5E0;border-radius:8px;padding:24px 20px;">'
        f'<p style="margin:0 0 22px;font-size:17px;line-height:1.5;color:#202632;">{_e(phrase(sondages))}</p>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
        '<td align="center" style="border-radius:8px;background:#0A62DC;">'
        f'<a href="{_e(lien(sondages))}" style="display:block;padding:16px 20px;font-size:17px;'
        'font-weight:700;color:#ffffff;text-decoration:none;border-radius:8px;">Voir les résultats</a>'
        '</td></tr></table>'
        '</td></tr>'
        '<tr><td style="padding:16px 0 0;font-size:12px;line-height:1.6;color:#66707D;">'
        f'Retrouvez tous les sondages sur <a href="{SITE_URL}" style="color:#66707D;">sondax.fr</a>.<br>'
        'Vous recevez ce mail parce que vous êtes abonné aux alertes Sondax. '
        '<a href="{{ unsubscribe }}" style="color:#66707D;">Se désabonner</a>'
        '</td></tr></table></td></tr></table></body></html>')


def corps_texte(sondages):
    return (f"{phrase(sondages)}\n\nVoir les résultats : {lien(sondages)}\n\n"
            "Se désabonner : {{ unsubscribe }}\n")


# --- Envoi Brevo ------------------------------------------------------------

def appel_brevo(chemin, cle, donnees=None):
    """POST avec `donnees`, GET sans."""
    corps = None if donnees is None else json.dumps(donnees).encode("utf-8")
    req = urllib.request.Request(
        f"{API}{chemin}", data=corps, method="GET" if donnees is None else "POST",
        headers={"api-key": cle, "content-type": "application/json", "accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as rep:
        brut = rep.read().decode("utf-8")
    return json.loads(brut) if brut else {}


# Statuts Brevo d'une campagne réellement partie (ou en train de partir).
STATUTS_PARTIS = {"sent", "queued", "in_process"}
ESSAIS_STATUT = 6                          # relectures du statut après sendNow
PAUSE_STATUT = 5                           # secondes entre deux relectures


def credits_restants(compte):
    """Crédits d'envoi d'e-mails restants d'après GET /account, ou None si illisible."""
    total = None
    for offre in compte.get("plan") or []:
        if offre.get("type") == "sms":
            continue
        if isinstance(offre.get("credits"), (int, float)):
            total = (total or 0) + offre["credits"]
    return total


def verifier_quota(cle):
    """Avertit (sans bloquer) quand les crédits restants ne couvrent pas la liste."""
    try:
        credits = credits_restants(appel_brevo("/account", cle))
        abonnes = appel_brevo(f"/contacts/lists/{liste_id()}", cle).get("uniqueSubscribers")
    except (urllib.error.URLError, OSError, ValueError):
        return
    print(f"Brevo : {credits} crédits d'envoi restants, {abonnes} abonnés sur la liste {liste_id()}.")
    if isinstance(credits, (int, float)) and isinstance(abonnes, int) and credits < abonnes:
        print(f"::warning::Crédits Brevo insuffisants ({credits} pour {abonnes} abonnés) : "
              "la campagne risque de rester en brouillon.")


def statut_final(cle, identifiant, attendre=time.sleep):
    """Statut de la campagne une fois sortie du brouillon, ou le dernier lu."""
    statut = None
    for essai in range(ESSAIS_STATUT):
        statut = appel_brevo(f"/emailCampaigns/{identifiant}", cle).get("status")
        if statut in STATUTS_PARTIS:
            return statut
        if essai < ESSAIS_STATUT - 1:
            attendre(PAUSE_STATUT)
    return statut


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
    aujourd_hui = datetime.datetime.now(ZoneInfo("Europe/Paris")).date()

    sondages, alerte = a_alerter(avant, apres, aujourd_hui)
    if alerte:
        print(f"::warning::{alerte}")
        return 0
    if not sondages:
        print("Aucun nouveau sondage récent : aucun mail.")
        return 0

    sujet = objet(sondages)
    html = corps_html(sondages, sujet)
    cle = os.environ.get("BREVO_API_KEY", "").strip()

    if a.dry_run or not cle:
        motif = "--dry-run" if a.dry_run else "BREVO_API_KEY absente"
        APERCU.parent.mkdir(parents=True, exist_ok=True)
        APERCU.write_text(f"<!-- Objet : {_e(sujet)} -->\n{html}", encoding="utf-8")
        print(f"[{motif}] aucun appel réseau. Aperçu écrit dans {APERCU.relative_to(ROOT)}")
        print(f"Objet : {sujet}\n\n--- HTML ---\n{html}\n\n--- Texte ---\n{corps_texte(sondages)}")
        return 0

    verifier_quota(cle)
    try:
        identifiant = envoyer(sondages, sujet, html, cle)
        # sendNow peut répondre 204 et laisser la campagne en brouillon (quota épuisé,
        # 17/12/2026) : seul le statut relu dit si elle est vraiment partie.
        statut = statut_final(cle, identifiant)
    except urllib.error.HTTPError as e:
        print(f"::error::Brevo a refusé l'envoi : HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}")
        return 1
    except (urllib.error.URLError, OSError) as e:
        print(f"::error::Brevo injoignable : {e}")
        return 1
    if statut not in STATUTS_PARTIS:
        print(f"::error::Campagne Brevo {identifiant} non partie (statut « {statut} ») : "
              "vérifier les crédits Brevo puis l'envoyer depuis app.brevo.com.")
        return 1
    print(f"Campagne Brevo {identifiant} partie (statut « {statut} ») : « {sujet} »")
    return 0


if __name__ == "__main__":
    sys.exit(main())
