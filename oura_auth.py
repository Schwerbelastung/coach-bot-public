"""One-time helper: obtain an Oura OAuth2 refresh token and save it.

Run this once, after you've created the Oura app (cloud.ouraring.com) and put
OURA_CLIENT_ID / OURA_CLIENT_SECRET in .env. It opens your browser; you click
Approve; it captures the redirect, exchanges the code, and writes the refresh
token to state/oura_token.json. The bot rotates the token itself from then on.

    python oura_auth.py

The Oura app's redirect URI must include  http://localhost:8080/callback .
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import config

REDIRECT = "http://localhost:8080/callback"
SCOPE = "personal daily heartrate workout session"
AUTHORIZE = "https://cloud.ouraring.com/oauth/authorize"
TOKEN = "https://api.ouraring.com/oauth/token"

_result: dict = {}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        _result["code"] = params.get("code", [None])[0]
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        ok = "Got it — close this tab and return to the terminal."
        self.wfile.write((ok if _result["code"] else "No code received.").encode())

    def log_message(self, *_):  # silence default request logging
        pass


def main() -> None:
    if not (config.OURA_CLIENT_ID and config.OURA_CLIENT_SECRET):
        raise SystemExit("Set OURA_CLIENT_ID and OURA_CLIENT_SECRET in .env first.")

    url = AUTHORIZE + "?" + urllib.parse.urlencode({
        "response_type": "code",
        "client_id": config.OURA_CLIENT_ID,
        "redirect_uri": REDIRECT,
        "scope": SCOPE,
        "state": "coachbot",
    })
    print("Opening your browser to authorize Oura — approve, then come back here.")
    print(url)
    webbrowser.open(url)

    HTTPServer(("localhost", 8080), _Handler).handle_request()  # serve one request
    code = _result.get("code")
    if not code:
        raise SystemExit("Did not receive an authorization code.")

    body = urllib.parse.urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
        "client_id": config.OURA_CLIENT_ID,
        "client_secret": config.OURA_CLIENT_SECRET,
    }).encode()
    with urllib.request.urlopen(urllib.request.Request(TOKEN, data=body)) as r:
        tokens = json.loads(r.read())
    rt = tokens.get("refresh_token")
    if not rt:
        raise SystemExit(f"No refresh_token in response: {tokens}")

    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.OURA_TOKEN_FILE, "w", encoding="utf-8") as f:
        json.dump({"refresh_token": rt}, f)
    print(f"\nSaved refresh token to {config.OURA_TOKEN_FILE}. Oura is connected.")
    print("(You can clear OURA_REFRESH_TOKEN from .env now — the rotating token lives in state/.)")


if __name__ == "__main__":
    main()
