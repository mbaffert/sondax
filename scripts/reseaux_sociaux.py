#!/usr/bin/env python3
"""Publication automatique sur X (@Sondax_Fr) et Bluesky.

Lancé par .github/workflows/reseaux.yml, après la mise en ligne du site :

    python scripts/reseaux_sociaux.py --nouveaux --avant <sha> [--dry-run]
        à l'arrivée d'une collecte (pages.yml) : un post par nouveau sondage,
        et un post « modèle » si un candidat gagne ou perd au moins SEUIL_MODELE
        chances sur 100 d'être au second tour en une semaine.

    python scripts/reseaux_sociaux.py --hebdo [--dry-run]
        une fois par semaine (cron) : semaines ISO paires, le modèle ; semaines
        impaires, Rétro-Sondax (« À J-x, qui menait les sondages ? »).

Trois formats donc : nouveau sondage, modèle, Rétro-Sondax. Les textes sont lus dans
les données du dépôt (data/sondages.json, data/modele_history.json) et dans les
fichiers publiés par le site (partage/modele.json, data/derived/retro.json), qui
viennent d'être déployés : les liens des posts mènent à des pages déjà en ligne.

Veille électorale (loi du 19 juillet 1977, SPEC §10) : rien n'est publié la veille
ni le jour d'un tour.

Secrets (variables d'environnement) ; une plateforme sans ses secrets est sautée :
    X_CLIENT_ID, X_REFRESH_TOKEN   OAuth 2.0 de l'appli X (client public, sans secret client),
        autorisée par @Sondax_Fr avec scripts/x_autoriser.py. X fait tourner le refresh token
        à chaque usage : le nouveau est écrit dans le fichier X_REFRESH_TOKEN_SORTIE,
        que le workflow réenregistre aussitôt comme secret.
    BLUESKY_HANDLE, BLUESKY_APP_PASSWORD             mot de passe d'application Bluesky.

--dry-run, ou aucun secret : aucun appel aux réseaux, les posts sont affichés.
Sortie 1 si une plateforme a refusé un post (les autres posts partent quand même).
"""

import argparse
import base64
import datetime
import html as html_mod
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import veille  # noqa: E402
from alertes_mail import a_alerter, charger_avant, sha_vide  # noqa: E402
from sondages_io import actifs, charger_tous  # noqa: E402
import images_reseaux  # noqa: E402

# --- Réglages ---------------------------------------------------------------
SITE_URL = "https://sondax.fr"
TOP_SONDAGE = 4                 # candidats cités dans un post « nouveau sondage »
SEUIL_MODELE = 5.0              # chances sur 100 gagnées ou perdues en une semaine
JOURS_MODELE = 7
LIMITE_X = 280                  # caractères pondérés, une URL compte pour 23
URL_X = 23
LIMITE_BLUESKY = 300            # graphèmes, URL affichée comprise
X_API = "https://api.x.com/2"
BSKY_API = "https://bsky.social/xrpc"
MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
               "sept.", "oct.", "nov.", "déc."]
UA = "SondaxBot/1.0 (+https://sondax.fr)"


# --- Mise en forme ----------------------------------------------------------

def pct(v):
    """31.0 → « 31 % », 10.5 → « 10,5 % » (espace insécable)."""
    v = round(float(v), 1)
    txt = f"{v:.0f}" if v == int(v) else f"{v:.1f}".replace(".", ",")
    return f"{txt}\u00a0%"


def periode(debut, fin):
    """« 14-16 déc. », « 28 nov.-2 déc. », « 16 déc. »."""
    d, f = datetime.date.fromisoformat(debut), datetime.date.fromisoformat(fin)
    if d == f:
        return f"{f.day} {MOIS_COURTS[f.month - 1]}"
    if d.month == f.month:
        return f"{d.day}-{f.day} {MOIS_COURTS[f.month - 1]}"
    return f"{d.day} {MOIS_COURTS[d.month - 1]}-{f.day} {MOIS_COURTS[f.month - 1]}"


def nom_court(cid, candidats):
    c = candidats.get(cid)
    return c["nom"] if c else cid.replace("-", " ").title()


def longueur_x(texte):
    """Longueur comptée par X : chaque URL vaut 23 caractères."""
    sans_url = re.sub(r"https?://\S+", "", texte)
    return len(sans_url) + URL_X * len(re.findall(r"https?://\S+", texte))


def texte_bluesky(texte):
    """(texte affiché, [(début, fin, url)] en octets UTF-8) : URL affichées sans https://."""
    sortie, liens, pos = "", [], 0
    for m in re.finditer(r"https?://\S+", texte):
        sortie += texte[pos:m.start()]
        affiche = re.sub(r"^https?://", "", m.group(0))
        debut = len(sortie.encode("utf-8"))
        sortie += affiche
        liens.append((debut, len(sortie.encode("utf-8")), m.group(0)))
        pos = m.end()
    return sortie + texte[pos:], liens


def tient(texte):
    return longueur_x(texte) <= LIMITE_X and len(texte_bluesky(texte)[0]) <= LIMITE_BLUESKY


# --- Format 1 : nouveau sondage ---------------------------------------------

def hypothese_principale(sondage, tour=1):
    hyps = [h for h in sondage.get("hypotheses", []) if h.get("tour") == tour]
    return next((h for h in hyps if h.get("principale")), hyps[0] if hyps else None)


def post_sondage(sondage, candidats):
    """Texte du post annonçant un sondage, ou None sans hypothèse de premier tour."""
    h = hypothese_principale(sondage)
    if not h:
        return None
    scores = sorted(((cid, v) for cid, v in h["scores"].items()
                     if cid in candidats and v is not None), key=lambda x: -x[1])
    commande = f" pour {sondage['commanditaire']}" if sondage.get("commanditaire") else ""
    tete = (f"Nouveau sondage {sondage['institut']}{commande}, présidentielle 2027 "
            f"({periode(sondage['terrain_debut'], sondage['terrain_fin'])})")
    lien = f"{SITE_URL}/sondages/{sondage['id']}.html"
    for n in range(TOP_SONDAGE, 1, -1):
        ligne = " · ".join(f"{nom_court(c, candidats)} {pct(v)}" for c, v in scores[:n])
        for t in (tete, f"Nouveau sondage {sondage['institut']} "
                        f"({periode(sondage['terrain_debut'], sondage['terrain_fin'])})"):
            texte = f"{t}\n\n1er tour : {ligne}\n\nTous les résultats : {lien}"
            if tient(texte):
                return texte
    return None


# --- Format 2 : modèle ------------------------------------------------------

def _date(entree):
    return datetime.datetime.fromisoformat(entree["date"].replace("Z", "+00:00"))


def reelles(historique):
    return [e for e in historique if not e.get("reconstitue") and e.get("qualification")]


def ecarts_semaine(historique, jours=JOURS_MODELE):
    """{candidat: écart de chances sur 100} entre la dernière entrée et celle d'il y a `jours` jours."""
    h = reelles(historique)
    if len(h) < 2:
        return {}
    dernier = h[-1]
    limite = _date(dernier) - datetime.timedelta(days=jours)
    anciens = [e for e in h if _date(e) <= limite]
    if not anciens:
        return {}
    ref = anciens[-1]["qualification"]
    return {c: v - ref[c] for c, v in dernier["qualification"].items() if c in ref}


def mouvement_modele(avant, apres, seuil=SEUIL_MODELE):
    """Candidats dont l'écart sur une semaine franchit `seuil` avec ce push
    (au-dessus maintenant, en dessous avant) : un seul post par franchissement."""
    e_avant, e_apres = ecarts_semaine(avant or []), ecarts_semaine(apres)
    return sorted((c for c, d in e_apres.items()
                   if abs(d) >= seuil and abs(e_avant.get(c, 0.0)) < seuil),
                  key=lambda c: -abs(e_apres[c]))


def post_modele(partage):
    """Texte du post modèle, d'après partage/modele.json (titre et phrase du jour)."""
    lien = f"{SITE_URL}/modele-sondax.html"
    titre = html_mod.unescape(partage.get("titre", "")).replace("&nbsp;", " ").strip()
    phrase = html_mod.unescape(partage.get("phrase", "")).replace("&nbsp;", " ").strip()
    for corps in (f"{titre}\n\n{phrase}", phrase, titre):
        if corps.strip():
            texte = f"{corps.strip()}\n\nLe modèle Sondax : {lien}"
            if tient(texte):
                return texte
    return None


# --- Format 3 : Rétro-Sondax ------------------------------------------------

def j_moins(aujourd_hui):
    el = json.loads((ROOT / "data" / "config.json").read_text())["election"]
    return (datetime.date.fromisoformat(el["premier_tour"]) - aujourd_hui).days


def post_retro(retro, x):
    """« À J-x, qui menait les sondages ? » pour 2027 et les quatre élections précédentes."""
    lignes = []
    for annee in ("2027", "2022", "2017", "2012", "2007"):
        el = retro.get("elections", {}).get(annee)
        jour = (el or {}).get("jours", {}).get(str(x))
        top = (jour or {}).get("top") or []
        if len(top) < 2:
            continue
        noms = [el["candidats"][e["id"]]["nom_court"] for e in top[:2]]
        lignes.append(f"{annee} : {noms[0]} {pct(top[0]['v'])} devant {noms[1]} {pct(top[1]['v'])}")
    if len(lignes) < 3:
        return None
    lien = f"{SITE_URL}/precedentes-elections.html"
    while lignes:
        texte = (f"Rétro-Sondax : à J-{x} du premier tour, qui menait les sondages ?\n\n"
                 + "\n".join(lignes) + f"\n\n{lien}")
        if tient(texte):
            return texte
        lignes.pop()
    return None


# --- Réseau -----------------------------------------------------------------

def requete(url, donnees=None, entetes=None, methode=None, brut=None):
    entetes = {"User-Agent": UA, **(entetes or {})}
    corps = brut
    if donnees is not None:
        corps = json.dumps(donnees).encode("utf-8")
        entetes.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=corps, headers=entetes,
                                 method=methode or ("POST" if corps is not None else "GET"))
    with urllib.request.urlopen(req, timeout=60) as rep:
        contenu = rep.read()
    return contenu


def json_en_ligne(chemin):
    """Fichier JSON publié sur sondax.fr (?t= contourne le cache du CDN)."""
    return json.loads(requete(f"{SITE_URL}/{chemin}?t={int(datetime.datetime.now().timestamp())}"))


def octets_en_ligne(chemin):
    return requete(f"{SITE_URL}/{chemin.lstrip('/')}")


class X:
    """Client X API v2, OAuth 2.0 utilisateur (refresh token tournant)."""

    def __init__(self, client_id, refresh_token, sortie_token):
        corps = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": refresh_token,
                                        "client_id": client_id}).encode()
        rep = json.loads(requete(f"{X_API}/oauth2/token", brut=corps, entetes={
            "Content-Type": "application/x-www-form-urlencoded"}))
        # Le refresh token reçu remplace l'ancien, aussitôt invalidé : à enregistrer avant tout.
        if sortie_token and rep.get("refresh_token"):
            pathlib.Path(sortie_token).write_text(rep["refresh_token"], encoding="utf-8")
        self.jeton = rep["access_token"]

    def _entetes(self):
        return {"Authorization": f"Bearer {self.jeton}"}

    def image(self, octets):
        rep = json.loads(requete(f"{X_API}/media/upload", entetes=self._entetes(), donnees={
            "media": base64.b64encode(octets).decode(), "media_category": "tweet_image"}))
        return rep["data"]["id"]

    def publier(self, texte, image=None, alt=None):
        donnees = {"text": texte}
        if image:
            donnees["media"] = {"media_ids": [self.image(image)]}
        rep = json.loads(requete(f"{X_API}/tweets", entetes=self._entetes(), donnees=donnees))
        return f"https://x.com/i/status/{rep['data']['id']}"


class Bluesky:
    def __init__(self, handle, mot_de_passe):
        rep = json.loads(requete(f"{BSKY_API}/com.atproto.server.createSession",
                                 donnees={"identifier": handle, "password": mot_de_passe}))
        self.did, self.jeton, self.handle = rep["did"], rep["accessJwt"], rep.get("handle", handle)

    def _entetes(self, **plus):
        return {"Authorization": f"Bearer {self.jeton}", **plus}

    def blob(self, octets, type_mime="image/png"):
        rep = json.loads(requete(f"{BSKY_API}/com.atproto.repo.uploadBlob", brut=octets,
                                 entetes=self._entetes(**{"Content-Type": type_mime})))
        return rep["blob"]

    def publier(self, texte, image=None, alt=None, carte=None):
        affiche, liens = texte_bluesky(texte)
        post = {"$type": "app.bsky.feed.post", "text": affiche, "langs": ["fr"],
                "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")}
        if liens:
            post["facets"] = [{"index": {"byteStart": d, "byteEnd": f},
                               "features": [{"$type": "app.bsky.richtext.facet#link", "uri": u}]}
                              for d, f, u in liens]
        if image:
            post["embed"] = {"$type": "app.bsky.embed.images",
                             "images": [{"alt": alt or "", "image": self.blob(image)}]}
        elif carte:
            externe = {"uri": carte["url"], "title": carte["titre"], "description": carte["description"]}
            if carte.get("image"):
                try:
                    externe["thumb"] = self.blob(carte["image"], carte.get("type_image", "image/png"))
                except (urllib.error.URLError, OSError, KeyError):
                    pass
            post["embed"] = {"$type": "app.bsky.embed.external", "external": externe}
        rep = json.loads(requete(f"{BSKY_API}/com.atproto.repo.createRecord", entetes=self._entetes(),
                                 donnees={"repo": self.did, "collection": "app.bsky.feed.post",
                                          "record": post}))
        return f"https://bsky.app/profile/{self.handle}/post/{rep['uri'].rsplit('/', 1)[-1]}"


def carte_lien(url):
    """Carte de lien Bluesky (og:title, og:description, og:image) ; None si la page est illisible."""
    try:
        page = requete(url).decode("utf-8", "replace")
    except (urllib.error.URLError, OSError):
        return None

    def og(nom):
        m = re.search(rf'<meta property="og:{nom}" content="([^"]*)"', page)
        return html_mod.unescape(m.group(1)) if m else ""

    carte = {"url": url, "titre": og("title") or "Sondax", "description": og("description")}
    if og("image"):
        try:
            carte["image"] = requete(og("image"))
            carte["type_image"] = "image/jpeg" if og("image").lower().endswith((".jpg", ".jpeg")) else "image/png"
        except (urllib.error.URLError, OSError):
            pass
    return carte


# --- Programme --------------------------------------------------------------

def clients(dry_run):
    """[(nom, client ou None)] ; None : plateforme sautée (dry-run ou secrets absents)."""
    env = os.environ.get
    sortie = []
    if not dry_run and env("X_CLIENT_ID") and env("X_REFRESH_TOKEN"):
        try:
            sortie.append(("X", X(env("X_CLIENT_ID"), env("X_REFRESH_TOKEN"), env("X_REFRESH_TOKEN_SORTIE"))))
        except urllib.error.HTTPError as e:
            print(f"::error::X refuse le refresh token : HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}"
                  " — relancer scripts/x_autoriser.py")
            sortie.append(("X", "erreur"))
    if not dry_run and env("BLUESKY_HANDLE") and env("BLUESKY_APP_PASSWORD"):
        try:
            sortie.append(("Bluesky", Bluesky(env("BLUESKY_HANDLE"), env("BLUESKY_APP_PASSWORD"))))
        except urllib.error.HTTPError as e:
            print(f"::error::Bluesky refuse la connexion : HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}")
            sortie.append(("Bluesky", "erreur"))
    return sortie


def publier(posts, dry_run):
    """posts : [{texte, image?, alt?, carte_url?}]. Renvoie le nombre d'échecs."""
    if not posts:
        print("Rien à publier.")
        return 0
    cibles = clients(dry_run)
    echecs = sum(1 for _, c in cibles if c == "erreur")
    actifs = [(n, c) for n, c in cibles if c != "erreur"]
    for post in posts:
        print(f"--- Post ({longueur_x(post['texte'])} car. X{', avec image' if post.get('image') else ''}) ---"
              f"\n{post['texte']}\n")
        if not actifs:
            continue
        carte = carte_lien(post["carte_url"]) if post.get("carte_url") else None
        for nom, client in actifs:
            try:
                if nom == "Bluesky":
                    url = client.publier(post["texte"], post.get("image"), post.get("alt"), carte)
                else:
                    url = client.publier(post["texte"], post.get("image"), post.get("alt"))
                print(f"{nom} : publié {url}")
            except urllib.error.HTTPError as e:
                echecs += 1
                print(f"::error::{nom} refuse le post : HTTP {e.code} {e.read().decode('utf-8', 'replace')[:400]}")
            except (urllib.error.URLError, OSError, KeyError, ValueError) as e:
                echecs += 1
                print(f"::error::{nom} : {e}")
    if not cibles:
        print("[aperçu] --dry-run ou aucun secret : rien n'a été envoyé.")
    return echecs


def image_sure(fonction, *args):
    """Image PNG du post, ou None si le dessin échoue : le post part alors sans image."""
    try:
        return fonction(*args)
    except Exception as e:  # noqa: BLE001 — une image ratée ne doit jamais bloquer le post
        print(f"::warning::image non produite ({fonction.__name__}) : {e}")
        return None


def verifier():
    """Connexion à chaque plateforme, sans publier : compte utilisé ou erreur."""
    echecs = 0
    cibles = clients(False)
    if not cibles:
        print("Aucun secret de réseau social : rien à vérifier.")
    for nom, client in cibles:
        if client == "erreur":
            echecs += 1
        elif nom == "X":
            moi = json.loads(requete(f"{X_API}/users/me", entetes=client._entetes()))
            print(f"X : connecté en tant que @{moi['data']['username']}")
        else:
            print(f"Bluesky : connecté en tant que @{client.handle}")
    return 1 if echecs else 0


def posts_modele():
    partage = json_en_ligne("partage/modele.json")
    texte = post_modele(partage)
    if not texte:
        return []
    image = None
    chemin = partage.get("images", {}).get("og")
    if chemin:
        try:
            image = octets_en_ligne(chemin)
        except (urllib.error.URLError, OSError):
            image = None
    alt = html_mod.unescape(f"{partage.get('titre', '')} {partage.get('phrase', '')}").replace("&nbsp;", " ").strip()
    return [{"texte": texte, "image": image, "alt": alt}]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--nouveaux", action="store_true", help="nouveaux sondages et mouvement du modèle")
    g.add_argument("--hebdo", action="store_true", help="post hebdomadaire (modèle ou Rétro-Sondax)")
    g.add_argument("--verifier", action="store_true", help="vérifie les accès sans rien publier")
    p.add_argument("--avant", default="", help="sha de main avant la collecte (avec --nouveaux)")
    p.add_argument("--format", choices=["modele", "retro"], help="avec --hebdo : impose le format")
    p.add_argument("--dry-run", action="store_true", help="aucun appel aux réseaux sociaux")
    a = p.parse_args(argv)

    if a.verifier:
        return verifier()

    aujourd_hui = datetime.datetime.now(ZoneInfo("Europe/Paris")).date()
    if veille.en_veille(aujourd_hui):
        print("Veille électorale (loi du 19 juillet 1977) : aucune publication aujourd'hui.")
        return 0

    candidats = json.loads((ROOT / "data" / "candidats.json").read_text(encoding="utf-8"))
    posts = []

    if a.nouveaux:
        if sha_vide(a.avant):
            print("Pas de commit de référence : rien à publier.")
            return 0
        avant = charger_avant(a.avant)
        if avant is None:
            print(f"::warning::data/sondages.json illisible au commit {a.avant} : rien à publier.")
            return 0
        sondages, alerte = a_alerter(avant, charger_tous(ROOT / "data" / "sondages.json"), aujourd_hui)
        if alerte:
            print(f"::warning::{alerte}")
            sondages = []
        tous = actifs(charger_tous(ROOT / "data" / "sondages.json"))
        for s in sorted(sondages, key=lambda s: s["terrain_fin"]):
            texte = post_sondage(s, candidats)
            if texte:
                posts.append({"texte": texte, "carte_url": f"{SITE_URL}/sondages/{s['id']}.html",
                              "image": image_sure(images_reseaux.image_sondage, s, tous, candidats),
                              "alt": f"Intentions de vote au premier tour, sondage {s['institut']} : "
                                     + texte.split("1er tour : ", 1)[-1].split("\n")[0]})

        historique = json.loads((ROOT / "data" / "modele_history.json").read_text(encoding="utf-8"))
        try:
            hist_avant = json.loads(subprocess.run(
                ["git", "show", f"{a.avant}:data/modele_history.json"], cwd=ROOT, check=True,
                capture_output=True, text=True, encoding="utf-8").stdout)
        except (subprocess.CalledProcessError, json.JSONDecodeError, OSError):
            hist_avant = None
        bouges = mouvement_modele(hist_avant, historique) if hist_avant is not None else []
        if bouges:
            print(f"Modèle : mouvement d'au moins {SEUIL_MODELE:g} points en une semaine ({', '.join(bouges)}).")
            posts += posts_modele()

    else:
        fmt = a.format or ("modele" if aujourd_hui.isocalendar().week % 2 == 0 else "retro")
        if fmt == "modele":
            posts += posts_modele()
        else:
            retro, x = json_en_ligne("data/derived/retro.json"), j_moins(aujourd_hui)
            texte = post_retro(retro, x)
            if texte:
                posts.append({"texte": texte, "carte_url": f"{SITE_URL}/precedentes-elections.html",
                              "image": image_sure(images_reseaux.image_retro, retro, x),
                              "alt": texte.split("\n\n")[1] if "\n\n" in texte else texte})

    return 1 if publier(posts, a.dry_run) else 0


if __name__ == "__main__":
    sys.exit(main())
