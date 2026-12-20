#!/usr/bin/env python3
"""Autoriser l'appli X de Sondax à publier pour @Sondax_Fr (OAuth 2.0, une seule fois).

À lancer sur un Mac, pas dans GitHub Actions :

    python3 scripts/x_autoriser.py

1. Le script ouvre le navigateur sur la page d'autorisation de X : être connecté avec
   @Sondax_Fr (pas le compte perso), puis cliquer sur « Autoriser l'application ».
2. X renvoie vers http://127.0.0.1:8080/callback (adresse de rappel déclarée dans
   l'appli), où le script attend le code et l'échange contre un refresh token.
   L'appli est un client public : pas de secret client, PKCE seulement.
3. Le refresh token n'est jamais affiché : il est copié dans le presse-papiers
   (pbcopy) et le script ouvre la page GitHub de création de secret. Nom du secret :
   X_REFRESH_TOKEN ; valeur : coller (Cmd+V).

À relancer si le workflow « Réseaux sociaux » signale que X refuse le refresh token.
"""

import base64
import hashlib
import http.server
import json
import secrets
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import webbrowser

CLIENT_ID = "QXdTWW51dXUwMURIQ21Yb21YNVo6MTpjaQ"   # appli X 33762434, non confidentiel
RAPPEL = "http://127.0.0.1:8080/callback"
SCOPES = "tweet.read tweet.write users.read media offline.access"
AUTORISER = "https://x.com/i/oauth2/authorize"
JETON = "https://api.x.com/2/oauth2/token"
PAGE_SECRET = "https://github.com/mbaffert/sondax/settings/secrets/actions/X_REFRESH_TOKEN"


def attendre_code(etat):
    recu = {}

    class Rappel(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            recu.update({k: v[0] for k, v in q.items()})
            ok = "code" in recu and recu.get("state") == etat
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = ("C'est bon, X a autorisé Sondax. Vous pouvez fermer cet onglet."
                   if ok else "L'autorisation n'a pas abouti.")
            self.wfile.write(f"<p style='font:20px sans-serif;margin:40px'>{msg}</p>".encode("utf-8"))

        def log_message(self, *args):
            pass

    serveur = http.server.HTTPServer(("127.0.0.1", 8080), Rappel)
    serveur.timeout = 600
    while "code" not in recu and "error" not in recu:
        serveur.handle_request()
        if not recu:
            sys.exit("Pas de réponse de X en 10 minutes : relancer le script.")
    serveur.server_close()
    if recu.get("state") != etat or "code" not in recu:
        sys.exit(f"Autorisation refusée : {recu.get('error', 'état invalide')}")
    return recu["code"]


def appel(url, corps=None, entetes=None):
    req = urllib.request.Request(url, data=corps, headers=entetes or {},
                                 method="POST" if corps is not None else "GET")
    with urllib.request.urlopen(req, timeout=30) as rep:
        return json.loads(rep.read())


def main():
    verificateur = secrets.token_urlsafe(64)
    defi = base64.urlsafe_b64encode(hashlib.sha256(verificateur.encode()).digest()).rstrip(b"=").decode()
    etat = secrets.token_urlsafe(16)
    url = AUTORISER + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": CLIENT_ID, "redirect_uri": RAPPEL, "scope": SCOPES,
        "state": etat, "code_challenge": defi, "code_challenge_method": "S256"})

    print("Connectez-vous à X avec @Sondax_Fr (pas votre compte perso), puis autorisez l'application.")
    print(f"Si le navigateur ne s'ouvre pas, ouvrez cette adresse :\n{url}\n", flush=True)
    webbrowser.open(url)
    code = attendre_code(etat)

    corps = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code, "redirect_uri": RAPPEL,
                                    "code_verifier": verificateur, "client_id": CLIENT_ID}).encode()
    jetons = appel(JETON, corps, {"Content-Type": "application/x-www-form-urlencoded"})
    refresh = jetons.get("refresh_token")
    if not refresh:
        sys.exit(f"Pas de refresh token dans la réponse de X (scopes accordés : {jetons.get('scope')}).")

    compte = appel("https://api.x.com/2/users/me",
                   entetes={"Authorization": f"Bearer {jetons['access_token']}"})["data"]["username"]
    print(f"Compte autorisé : @{compte}")
    if compte.lower() != "sondax_fr":
        sys.exit("Ce n'est pas @Sondax_Fr : rien n'a été copié. Changez de compte sur x.com et relancez.")

    if not shutil.which("pbcopy"):
        sys.exit("pbcopy introuvable : lancer ce script sur un Mac.")
    subprocess.run(["pbcopy"], input=refresh, text=True, check=True)
    print("Refresh token copié dans le presse-papiers (non affiché).")
    print("Sur la page GitHub qui s'ouvre (Update secret X_REFRESH_TOKEN) : Cmd+V dans la case, puis « Update secret ».")
    webbrowser.open(PAGE_SECRET)


if __name__ == "__main__":
    main()
