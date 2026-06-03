#!/usr/bin/env python3
"""Download a file from a SharePoint share URL using a cached Graph token.

Run `sp_login.py` first to populate the token cache. This script resolves the
share URL via Microsoft Graph's `/shares/{encoded}/driveItem` endpoint, then
streams the file to disk.

Usage:
    python scripts/sp_download.py --url <share-url> [--out-dir DIR] [--out-name NAME]

Env:
    SP_TOKEN_CACHE   Token cache path (default: ~/.cache/sp_token.json)
"""
from __future__ import annotations

import argparse
import base64
from pathlib import Path

import requests

from _sp_auth import get_access_token, resolve_cache_path


def encode_share_url(url: str) -> str:
    b64 = base64.urlsafe_b64encode(url.encode("utf-8")).decode("ascii").rstrip("=")
    return "u!" + b64


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", required=True, help="SharePoint share URL")
    ap.add_argument(
        "--out-dir",
        default=".",
        help="Directory to write the downloaded file into (default: cwd)",
    )
    ap.add_argument(
        "--out-name",
        help="Override the output filename (default: server-provided name)",
    )
    ap.add_argument("--cache-path", help="Token cache path")
    args = ap.parse_args()

    cache_path = resolve_cache_path(args.cache_path)
    token = get_access_token(cache_path)
    headers = {"Authorization": f"Bearer {token}"}

    encoded = encode_share_url(args.url)
    meta = requests.get(
        f"https://graph.microsoft.com/v1.0/shares/{encoded}/driveItem",
        headers=headers,
        timeout=30,
    )
    if not meta.ok:
        raise SystemExit(f"Metadata fetch failed: {meta.status_code} {meta.text}")
    item = meta.json()

    if "folder" in item:
        raise SystemExit(
            "Share points at a folder — this script handles single files only. "
            "Extend it to enumerate children via /driveItem/children if you need folders."
        )

    name = args.out_name or item.get("name", "downloaded_file")
    size = item.get("size")
    out_dir = Path(args.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / name

    download_url = item.get("@microsoft.graph.downloadUrl")
    if not download_url:
        raise SystemExit("No downloadUrl returned by Graph")

    print(f"Found: {item.get('name')} ({size} bytes)")
    print(f"Downloading -> {out_path}")
    with requests.get(download_url, stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
    print(f"Done: {out_path}")


if __name__ == "__main__":
    main()
