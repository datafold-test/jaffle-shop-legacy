"""Shared OAuth helpers for the SharePoint download scripts.

Uses Microsoft's device code flow against the Microsoft Office public client,
requesting `https://graph.microsoft.com/.default offline_access` so a refresh
token comes back. Tokens are cached on disk so `sp-download` can run without
re-authenticating until the refresh token expires.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import time
from pathlib import Path

import requests

# Microsoft Office desktop client. Public, pre-authorized for Graph in most
# tenants. If a future tenant blocks it, swap in another pre-authorized public
# client ID (e.g. Microsoft Graph PowerShell `14d82eec-204b-...`).
CLIENT_ID = "d3590ed6-52b3-4102-aeff-aad2292ab01c"

# `.default` requests whatever scopes the client is already approved for in the
# tenant — avoids AADSTS65002 when individual scopes aren't pre-authorized.
SCOPE = "https://graph.microsoft.com/.default offline_access"

AUTHORITY = "https://login.microsoftonline.com/common"

DEFAULT_CACHE_PATH = Path.home() / ".cache" / "sp_token.json"

# Refresh access tokens when they have less than this many seconds left.
REFRESH_BUFFER = 120


def _write_cache(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data))
    tmp.chmod(stat.S_IRUSR | stat.S_IWUSR)
    tmp.replace(path)


def _store_token(path: Path, body: dict) -> dict:
    data = {
        "access_token": body["access_token"],
        "refresh_token": body.get("refresh_token"),
        "expires_at": int(time.time()) + int(body.get("expires_in", 3600)),
        "client_id": CLIENT_ID,
    }
    _write_cache(path, data)
    return data


def device_login(cache_path: Path) -> dict:
    """Run device code flow interactively and persist tokens to cache_path."""
    r = requests.post(
        f"{AUTHORITY}/oauth2/v2.0/devicecode",
        data={"client_id": CLIENT_ID, "scope": SCOPE},
        timeout=30,
    )
    r.raise_for_status()
    flow = r.json()

    print("\n" + "=" * 70)
    print("Open this URL in a browser and enter the code:")
    print(f"  URL : {flow['verification_uri']}")
    print(f"  Code: {flow['user_code']}")
    print("=" * 70 + "\n", flush=True)

    interval = flow.get("interval", 5)
    deadline = time.time() + flow.get("expires_in", 900)
    while time.time() < deadline:
        time.sleep(interval)
        tr = requests.post(
            f"{AUTHORITY}/oauth2/v2.0/token",
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "client_id": CLIENT_ID,
                "device_code": flow["device_code"],
            },
            timeout=30,
        )
        body = tr.json()
        if tr.status_code == 200:
            data = _store_token(cache_path, body)
            print(f"Token cached at {cache_path}")
            return data
        err = body.get("error")
        if err == "authorization_pending":
            continue
        if err == "slow_down":
            interval += 5
            continue
        raise SystemExit(f"Auth failed: {err}: {body.get('error_description')}")
    raise SystemExit("Device code expired before sign-in completed")


def _refresh(cache_path: Path, refresh_token: str) -> dict:
    tr = requests.post(
        f"{AUTHORITY}/oauth2/v2.0/token",
        data={
            "grant_type": "refresh_token",
            "client_id": CLIENT_ID,
            "scope": SCOPE,
            "refresh_token": refresh_token,
        },
        timeout=30,
    )
    if tr.status_code != 200:
        raise SystemExit(
            f"Refresh failed: {tr.status_code} {tr.text}\n"
            f"Run `make sp-login` to re-authenticate."
        )
    return _store_token(cache_path, tr.json())


def get_access_token(cache_path: Path) -> str:
    """Return a valid access token, refreshing if needed. Caller must have
    already run `sp-login` at least once."""
    if not cache_path.exists():
        raise SystemExit(
            f"No token cache at {cache_path}. Run `make sp-login` first."
        )
    data = json.loads(cache_path.read_text())
    if data.get("expires_at", 0) - REFRESH_BUFFER > time.time():
        return data["access_token"]
    refresh_token = data.get("refresh_token")
    if not refresh_token:
        raise SystemExit(
            "Cached token has expired and no refresh token is available. "
            "Run `make sp-login`."
        )
    print("Access token expired — refreshing...", file=sys.stderr)
    return _refresh(cache_path, refresh_token)["access_token"]


def resolve_cache_path(arg: str | None) -> Path:
    if arg:
        return Path(arg).expanduser()
    env = os.environ.get("SP_TOKEN_CACHE")
    if env:
        return Path(env).expanduser()
    return DEFAULT_CACHE_PATH
