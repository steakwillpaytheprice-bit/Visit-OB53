"""
Token Manager — loads accounts from JSON files, authenticates with Free Fire,
caches the resulting bearer tokens, and hands them to the visit engine.

Supported account file formats:

Format A (success-MULTI style):
  { "uid": "...", "password": "...", "account_id": "...", "region": "PK", "status": "activated" }

Format B (accounts-pk-activated style):
  { "uid": 123456, "password": "...", "account_id": "...", "region": "PK", "activated_at": "..." }
"""

import json
import os
import time
import asyncio
import aiohttp
import logging

logger = logging.getLogger(__name__)

ACCOUNT_FILES = [
    "accounts.json",
    "accounts_PK.json",
    "accounts_BR.json",
    "accounts_IND.json",
    "accounts_BD.json",
    "accounts_SG.json",
]

_TOKEN_CACHE: dict[str, list[str]] = {}
_CACHE_LOADED_AT: float = 0.0
CACHE_TTL = 3600

LOGIN_URLS: dict[str, str] = {
    "PK":  "https://loginbp.ggpolarbear.com/MajorLogin",
    "IND": "https://loginbp.ggblueshark.com/MajorLogin",
    "BD":  "https://loginbp.ggblueshark.com/MajorLogin",
    "SG":  "https://loginbp.ggblueshark.com/MajorLogin",
    "BR":  "https://login.us.freefiremobile.com/MajorLogin",
    "US":  "https://login.us.freefiremobile.com/MajorLogin",
    "SAC": "https://login.us.freefiremobile.com/MajorLogin",
    "NA":  "https://login.us.freefiremobile.com/MajorLogin",
}

LOGIN_HEADERS = {
    "Content-Type": "application/x-www-form-urlencoded",
    "User-Agent": "Mozilla/5.0",
    "ReleaseVersion": "OB53",
    "X-GA": "v1 1",
}


def _load_account_files() -> list[dict]:
    accounts = []
    for fname in ACCOUNT_FILES:
        if os.path.exists(fname):
            try:
                with open(fname, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    accounts.extend(data)
                    logger.info(f"Loaded {len(data)} accounts from {fname}")
            except Exception as e:
                logger.error(f"Failed to load {fname}: {e}")
    return accounts


def _normalise_account(raw: dict) -> dict | None:
    uid = str(raw.get("uid", "")).strip()
    password = str(raw.get("password", "")).strip()
    region = str(raw.get("region", "")).strip().upper()
    status = raw.get("status", raw.get("activated_at", ""))

    if not uid or not password or not region:
        return None

    is_active = (
        status == "activated"
        or isinstance(status, str) and len(status) > 0 and status != ""
    )
    if not is_active:
        return None

    return {"uid": uid, "password": password, "region": region}


async def _login_account(session: aiohttp.ClientSession, account: dict) -> str | None:
    region = account["region"]
    url = LOGIN_URLS.get(region, LOGIN_URLS["IND"])
    payload = {
        "uid": account["uid"],
        "password": account["password"],
        "version": "OB53",
    }
    try:
        async with session.post(
            url, data=payload, headers=LOGIN_HEADERS, ssl=False, timeout=aiohttp.ClientTimeout(total=10)
        ) as resp:
            if resp.status == 200:
                body = await resp.json(content_type=None)
                token = (
                    body.get("token")
                    or body.get("access_token")
                    or body.get("data", {}).get("token")
                )
                if token:
                    return str(token)
    except Exception as e:
        logger.debug(f"Login failed for uid={account['uid']}: {e}")
    return None


async def _fetch_all_tokens(accounts: list[dict]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    connector = aiohttp.TCPConnector(limit=50)
    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = [_login_account(session, acc) for acc in accounts]
        tokens = await asyncio.gather(*tasks)

    for acc, token in zip(accounts, tokens):
        if token:
            region = acc["region"]
            result.setdefault(region, []).append(token)

    return result


def _load_static_token_files() -> dict[str, list[str]]:
    static: dict[str, list[str]] = {}
    mapping = {
        "PK":  ["token_PK.json"],
        "BR":  ["token_br.json"],
        "IND": ["token_bd.json"],
        "BD":  ["token_bd.json"],
    }
    for region, files in mapping.items():
        for fname in files:
            if os.path.exists(fname):
                try:
                    with open(fname, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, list):
                        toks = [
                            item["token"]
                            for item in data
                            if isinstance(item, dict) and item.get("token") not in ("", "N/A", None)
                        ]
                        static.setdefault(region, []).extend(toks)
                        logger.info(f"Static tokens loaded for {region}: {len(toks)} from {fname}")
                except Exception as e:
                    logger.error(f"Failed to load static token file {fname}: {e}")
    return static


def _build_token_cache() -> None:
    global _TOKEN_CACHE, _CACHE_LOADED_AT

    static_tokens = _load_static_token_files()

    raw_accounts = _load_account_files()
    accounts = [n for a in raw_accounts if (n := _normalise_account(a))]

    if accounts:
        logger.info(f"Authenticating {len(accounts)} accounts to obtain tokens...")
        try:
            dynamic_tokens = asyncio.run(_fetch_all_tokens(accounts))
        except Exception as e:
            logger.error(f"Token fetch failed: {e}")
            dynamic_tokens = {}

        for region, toks in dynamic_tokens.items():
            static_tokens.setdefault(region, []).extend(toks)
            logger.info(f"Got {len(toks)} dynamic tokens for {region}")

    _TOKEN_CACHE = static_tokens
    _CACHE_LOADED_AT = time.time()

    total = sum(len(v) for v in _TOKEN_CACHE.values())
    logger.info(f"Token cache built — {total} tokens across {len(_TOKEN_CACHE)} regions")


def get_tokens_for_region(region: str) -> list[str]:
    global _TOKEN_CACHE, _CACHE_LOADED_AT

    if not _TOKEN_CACHE or (time.time() - _CACHE_LOADED_AT) > CACHE_TTL:
        _build_token_cache()

    tokens = _TOKEN_CACHE.get(region.upper(), [])

    if not tokens:
        for r, toks in _TOKEN_CACHE.items():
            if toks:
                logger.warning(f"No tokens for {region}, falling back to {r} tokens")
                return toks

    return tokens


def reload_tokens() -> dict[str, int]:
    global _TOKEN_CACHE, _CACHE_LOADED_AT
    _TOKEN_CACHE = {}
    _CACHE_LOADED_AT = 0.0
    _build_token_cache()
    return {region: len(toks) for region, toks in _TOKEN_CACHE.items()}
