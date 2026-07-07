import json
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import requests

from config import (
    OAUTH_SCOPES,
    STRAVA_AUTH_URL,
    STRAVA_CLIENT_ID,
    STRAVA_CLIENT_SECRET,
    STRAVA_REDIRECT_URI,
    STRAVA_TOKEN_URL,
    TOKEN_FILE,
)


class StravaAuthError(Exception):
    pass


def _require_credentials() -> None:
    if not STRAVA_CLIENT_ID or not STRAVA_CLIENT_SECRET:
        raise StravaAuthError(
            "Missing STRAVA_CLIENT_ID or STRAVA_CLIENT_SECRET. "
            "Copy .env.example to .env and fill in your Strava API credentials."
        )


def load_tokens() -> dict | None:
    if not TOKEN_FILE.exists():
        return None
    with TOKEN_FILE.open() as handle:
        return json.load(handle)


def save_tokens(tokens: dict) -> None:
    with TOKEN_FILE.open("w") as handle:
        json.dump(tokens, handle, indent=2)


def _exchange_code(code: str) -> dict:
    response = requests.post(
        STRAVA_TOKEN_URL,
        data={
            "client_id": STRAVA_CLIENT_ID,
            "client_secret": STRAVA_CLIENT_SECRET,
            "code": code,
            "grant_type": "authorization_code",
        },
        timeout=30,
    )
    if not response.ok:
        raise StravaAuthError(f"Token exchange failed: {response.text}")
    return response.json()


def _refresh_access_token(refresh_token: str) -> dict:
    response = requests.post(
        STRAVA_TOKEN_URL,
        data={
            "client_id": STRAVA_CLIENT_ID,
            "client_secret": STRAVA_CLIENT_SECRET,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        timeout=30,
    )
    if not response.ok:
        raise StravaAuthError(f"Token refresh failed: {response.text}")
    return response.json()


def _capture_authorization_code() -> str:
    parsed_redirect = urlparse(STRAVA_REDIRECT_URI)
    host = parsed_redirect.hostname or "localhost"
    port = parsed_redirect.port or 80
    expected_path = parsed_redirect.path or "/"

    auth_code: dict[str, str | None] = {"value": None}
    auth_error: dict[str, str | None] = {"value": None}

    class OAuthHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            request_path = urlparse(self.path)
            if request_path.path != expected_path:
                self.send_response(404)
                self.end_headers()
                return

            params = parse_qs(request_path.query)
            if "error" in params:
                auth_error["value"] = params["error"][0]
            else:
                auth_code["value"] = params.get("code", [None])[0]

            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"<html><body><h1>Strava authorization complete.</h1>"
                b"<p>You can close this window and return to the terminal.</p>"
                b"</body></html>"
            )

        def log_message(self, format: str, *args) -> None:
            return

    auth_params = urlencode(
        {
            "client_id": STRAVA_CLIENT_ID,
            "response_type": "code",
            "redirect_uri": STRAVA_REDIRECT_URI,
            "approval_prompt": "force",
            "scope": OAUTH_SCOPES,
        }
    )
    auth_url = f"{STRAVA_AUTH_URL}?{auth_params}"

    print("Opening browser for Strava authorization...")
    print(f"If the browser does not open, visit:\n{auth_url}\n")

    server = HTTPServer((host, port), OAuthHandler)
    webbrowser.open(auth_url)
    server.handle_request()

    if auth_error["value"]:
        raise StravaAuthError(f"Authorization denied: {auth_error['value']}")
    if not auth_code["value"]:
        raise StravaAuthError("No authorization code received from Strava.")
    return auth_code["value"]


def authenticate() -> dict:
    _require_credentials()
    code = _capture_authorization_code()
    tokens = _exchange_code(code)
    save_tokens(tokens)
    granted_scopes = tokens.get("scope", "")
    print(f"Authentication successful. Tokens saved to {TOKEN_FILE}")
    print(f"Granted scopes: {granted_scopes}")
    if "activity:read_all" not in granted_scopes.split():
        print(
            "Warning: activity:read_all was not granted. "
            "Private activities will not be included."
        )
    return tokens


def get_valid_access_token() -> str:
    _require_credentials()
    tokens = load_tokens()
    if not tokens:
        raise StravaAuthError(
            "No saved tokens found. Run `python main.py auth` first."
        )

    expires_at = tokens.get("expires_at", 0)
    if time.time() >= expires_at - 300:
        tokens = _refresh_access_token(tokens["refresh_token"])
        save_tokens(tokens)

    return tokens["access_token"]