#!/usr/bin/env python3
"""Authenticate against Microsoft Graph via device code flow and cache tokens.

Run this once (or whenever the refresh token has expired). After that,
`sp_download.py` can pull files without further interaction until the cached
refresh token is rejected.

Usage:
    python scripts/sp_login.py [--cache-path PATH]

Env:
    SP_TOKEN_CACHE   Token cache file path (default: ~/.cache/sp_token.json)
"""
from __future__ import annotations

import argparse

from _sp_auth import device_login, resolve_cache_path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--cache-path",
        help="Where to store the token cache (default: $SP_TOKEN_CACHE or ~/.cache/sp_token.json)",
    )
    args = ap.parse_args()

    cache_path = resolve_cache_path(args.cache_path)
    device_login(cache_path)


if __name__ == "__main__":
    main()
