#!/usr/bin/env python3
"""Autoriser l'appli X de Sondax à publier pour @Sondax_Fr (OAuth 2.0, une seule fois).

À lancer sur son ordinateur, pas dans GitHub Actions :

    python3 scripts/x_autoriser.py

1. Le script demande l'ID client et le secret client de l'appli (console.x.com,
   Applications > Keys & Tokens), sans les afficher.
2. Il ouvre le navigateur sur la page d'autorisation de X : être connecté avec
   @Sondax_Fr (pas le compte perso), puis cliquer sur « Autoriser l'application ».
3. X renvoie vers http://127.0.0.1:8080/callback (adresse de rappel déclarée dans
   l'appli), où le script attend le code et l'échange contre un refresh token.
4. Si la commande `gh` est installée et connectée, il enregistre X_CLIENT_ID,
   X_CLIENT_SECRET et X_REFRESH_TOKEN comme secrets du dépôt mbaffert/sondax.
   Sinon il affiche le refresh token, à coller dans Settings > Secrets and
   variables > Actions.

À relancer si le workflow « Réseaux sociaux » signale que X refuse le refresh token
(token révoqué, ou plus de six mois sans publication).
"""

import base64
import getpass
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

DEPOT = "mbaffert/sondax"
RAPPEL = "http://127.0.0.1:8080/callback"
SCOPES = "tweet.read tweet.write users.read media offline.access"
AUTORISER = "https://x.com/i/oauth2/authorize"
JETON = "https://api.x.com/2/oauth2/token"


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
            msg = ("Autorisation reçue. Vous pouvez fermer cet onglet et revenir au terminal."
                   if ok else "Autorisation refusée ou invalide. Revenez au terminal.")
            self.wfile.write(f"<p style='font:18px sans-serif'>{msg}</p>".encode("utf-8"))

        def log_message(self, *args):
            pass

    serveur = http.server.HTTPServer(("127.0.0.1", 8080), Rappel)
    while "code" not in recu and "error" not in recu:
        serveur.handle_request()
    serveur.server_close()
    if recu.get("state") != etat or "code" not in recu:
        sys.exit(f"Autorisation refusée : {recu.get('error', 'état invalide')}")
    return recu["code"]


def main():
    client_id = getpass.getpass("ID client OAuth 2.0 (Client ID) : ").strip()
    client_secret = getpass.getpass("Secret client OAuth 2.0 (Client Secret) : ").strip()
    if not client_id or not client_secret:
        sys.exit("ID et secret client requis.")

    verificateur = secrets.token_urlsafe(64)
    defi = base64.urlsafe_b64encode(hashlib.sha256(verificateur.encode()).digest()).rstrip(b"=").decode()
    etat = secrets.token_urlsafe(16)
    url = AUTORISER + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": RAPPEL, "scope": SCOPES,
        "state": etat, "code_challenge": defi, "code_challenge_method": "S256"})

    print("\nConnectez-vous à X avec @Sondax_Fr (pas votre compte perso), puis autorisez l'application.")
    print(f"Si le navigateur ne s'ouvre pas, ouvrez cette adresse :\n{url}\n")
    webbrowser.open(url)
    code = attendre_code(etat)

    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    corps = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code, "redirect_uri": RAPPEL,
                                    "code_verifier": verificateur, "client_id": client_id}).encode()
    req = urllib.request.Request(JETON, data=corps, method="POST", headers={
        "Authorization": f"Basic {basic}", "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as rep:
        jetons = json.loads(rep.read())
    refresh = jetons.get("refresh_token")
    if not refresh:
        sys.exit(f"Pas de refresh token dans la réponse de X (scopes accordés : {jetons.get('scope')}).")

    moi = urllib.request.Request("https://api.x.com/2/users/me",
                                 headers={"Authorization": f"Bearer {jetons['access_token']}"})
    with urllib.request.urlopen(moi, timeout=30) as rep:
        compte = json.loads(rep.read())["data"]["username"]
    print(f"Compte autorisé : @{compte}")
    if compte.lower() != "sondax_fr" and input("Ce n'est pas @Sondax_Fr. Continuer quand même ? (o/N) ").lower() != "o":
        sys.exit("Abandon : relancez en étant connecté avec @Sondax_Fr.")

    if shutil.which("gh"):
        for nom, valeur in (("X_CLIENT_ID", client_id), ("X_CLIENT_SECRET", client_secret),
                            ("X_REFRESH_TOKEN", refresh)):
            subprocess.run(["gh", "secret", "set", nom, "--repo", DEPOT], input=valeur, text=True, check=True)
        print(f"Secrets X_CLIENT_ID, X_CLIENT_SECRET et X_REFRESH_TOKEN enregistrés dans {DEPOT}.")
    else:
        print("\n`gh` introuvable. Dans GitHub, Settings > Secrets and variables > Actions du dépôt, créez :")
        print("  X_CLIENT_ID et X_CLIENT_SECRET (ceux que vous venez de saisir)")
        print(f"  X_REFRESH_TOKEN = {refresh}")


if __name__ == "__main__":
    main()
