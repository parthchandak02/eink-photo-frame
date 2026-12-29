"""Import photos from Google Photos into photos/google/ using the Photos Picker API.

Since March 2025 Google only lets third-party apps read photos the user explicitly
picks, so this opens Google's picker in the browser, waits for you to select photos,
then downloads full-resolution copies.

One-time setup (Google Cloud project that owns the OAuth client):
  1. Enable "Google Photos Picker API".
  2. Use a Desktop OAuth client JSON (default: .secrets/google_client_secret.json,
     override with --client-secret).

Usage:  .venv/bin/python server/gphotos_import.py
"""

import argparse
import json
import re
import time
import webbrowser
from pathlib import Path

import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "photos" / "google"
TOKEN = ROOT / ".secrets" / "gphotos_token.json"
SCOPES = ["https://www.googleapis.com/auth/photospicker.mediaitems.readonly"]
API = "https://photospicker.googleapis.com/v1"


def credentials(client_secret):
    creds = Credentials.from_authorized_user_file(TOKEN, SCOPES) if TOKEN.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        creds = InstalledAppFlow.from_client_secrets_file(client_secret, SCOPES).run_local_server(port=0)
    TOKEN.parent.mkdir(exist_ok=True)
    TOKEN.write_text(creds.to_json())
    TOKEN.chmod(0o600)
    return creds


def duration_s(value, default):
    m = re.match(r"([\d.]+)s", value or "")
    return float(m.group(1)) if m else default


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client-secret", default=str(ROOT / ".secrets" / "google_client_secret.json"))
    args = ap.parse_args()

    creds = credentials(args.client_secret)
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {creds.token}"

    session = s.post(f"{API}/sessions", json={}).json()
    if "pickerUri" not in session:
        raise SystemExit(f"Could not create picker session: {json.dumps(session)}")
    print(f"Pick photos in your browser:\n  {session['pickerUri']}\n")
    webbrowser.open(session["pickerUri"])

    poll = session.get("pollingConfig", {})
    deadline = time.time() + duration_s(poll.get("timeoutIn"), 1800)
    while time.time() < deadline:
        time.sleep(duration_s(poll.get("pollInterval"), 5))
        session = s.get(f"{API}/sessions/{session['id']}").json()
        if session.get("mediaItemsSet"):
            break
    else:
        raise SystemExit("Timed out waiting for selection")

    DEST.mkdir(parents=True, exist_ok=True)
    count, token = 0, None
    while True:
        params = {"sessionId": session["id"], "pageSize": 100}
        if token:
            params["pageToken"] = token
        page = s.get(f"{API}/mediaItems", params=params).json()
        for item in page.get("mediaItems", []):
            if item.get("type") != "PHOTO":
                continue
            media = item["mediaFile"]
            name = Path(media.get("filename") or f"{item['id']}.jpg")
            dest = DEST / f"{item['id'][:12]}-{name.stem}{name.suffix or '.jpg'}"
            if dest.exists():
                continue
            r = s.get(f"{media['baseUrl']}=w3200-h3200")
            r.raise_for_status()
            dest.write_bytes(r.content)
            count += 1
            print(f"  saved {dest.name}")
        token = page.get("nextPageToken")
        if not token:
            break

    s.delete(f"{API}/sessions/{session['id']}")
    print(f"Imported {count} new photos into {DEST}")


if __name__ == "__main__":
    main()
