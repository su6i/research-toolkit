"""
Shared async HTTP client with rate limiting and retry logic.
All scrapers should use fetch_json() / fetch_text() from here.
"""
import asyncio
import time
from typing import Any, Dict, Optional

import aiohttp
from src.core.logger import get_logger
from src.core import cache as _cache

_log = get_logger("http_client")


_RATE_LIMITS: Dict[str, float] = {
    "export.arxiv.org": 3.0,   # ArXiv: min 3s between requests
    "dblp.org":         1.0,
    "api.github.com":   1.0,
}
_last_call: Dict[str, float] = {}


async def _throttle(host: str) -> None:
    gap = _RATE_LIMITS.get(host, 0.5)
    last = _last_call.get(host, 0.0)
    wait = gap - (time.monotonic() - last)
    if wait > 0:
        await asyncio.sleep(wait)
    _last_call[host] = time.monotonic()


async def fetch_json(
    url: str,
    params: Optional[Dict] = None,
    headers: Optional[Dict] = None,
    retries: int = 3,
    timeout: int = 20,
    no_cache: bool = False,
    verify_ssl: bool = True,
) -> Any:
    import ssl as _ssl
    from urllib.parse import urlparse
    host = urlparse(url).netloc
    base_headers = {"User-Agent": "research-toolkit/1.0 (academic)"}
    if headers:
        base_headers.update(headers)

    if not no_cache:
        cached = _cache.get(url, params)
        if cached is not None:
            _log.debug("cache hit: %s", url)
            return cached

    ssl_ctx = None if verify_ssl else _ssl.create_default_context()
    if not verify_ssl and ssl_ctx:
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = _ssl.CERT_NONE

    for attempt in range(retries):
        await _throttle(host)
        try:
            async with aiohttp.ClientSession(headers=base_headers) as session:
                async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=timeout), ssl=ssl_ctx) as resp:
                    if resp.status == 429:
                        wait = 10 * (attempt + 1)
                        _log.warning("429 on %s — waiting %ds", host, wait)
                        await asyncio.sleep(wait)
                        continue
                    resp.raise_for_status()
                    data = await resp.json(content_type=None)
                    if not no_cache:
                        _cache.set(url, params, data)
                    return data
        except aiohttp.ClientError as e:
            if attempt == retries - 1:
                _log.error("fetch_json failed after %d attempts: %s", retries, e)
                return None
            await asyncio.sleep(2 ** attempt)
    return None


async def fetch_text(
    url: str,
    params: Optional[Dict] = None,
    headers: Optional[Dict] = None,
    retries: int = 3,
    timeout: int = 20,
) -> Optional[str]:
    from urllib.parse import urlparse
    host = urlparse(url).netloc
    base_headers = {"User-Agent": "research-toolkit/1.0 (academic)"}
    if headers:
        base_headers.update(headers)

    for attempt in range(retries):
        await _throttle(host)
        try:
            async with aiohttp.ClientSession(headers=base_headers) as session:
                async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                    if resp.status == 429:
                        wait = 10 * (attempt + 1)
                        _log.warning("429 on %s — waiting %ds", host, wait)
                        await asyncio.sleep(wait)
                        continue
                    resp.raise_for_status()
                    return await resp.text()
        except aiohttp.ClientError as e:
            if attempt == retries - 1:
                _log.error("fetch_text failed after %d attempts: %s", retries, e)
                return None
            await asyncio.sleep(2 ** attempt)
    return None
