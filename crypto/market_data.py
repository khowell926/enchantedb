"""Live market data from the Coinbase Exchange public API (no API key needed).

Endpoints used (all unauthenticated, rate-limited but generous):

* ``GET /products/{id}/ticker``  → latest trade price
* ``GET /products/{id}/candles`` → historical OHLC candles

``trust_env=True`` lets aiohttp honour ``HTTPS_PROXY``/``HTTP_PROXY`` so the
bot works both on a normal host and behind a corporate/agent proxy.
"""

from __future__ import annotations

import aiohttp

BASE = "https://api.exchange.coinbase.com"
_HEADERS = {"User-Agent": "LentixCryptoBot/1.0"}
_TIMEOUT = aiohttp.ClientTimeout(total=15)

# Friendly symbol → Coinbase product id. Extend as needed.
PRODUCTS = {
    "BTC": "BTC-USD",
    "ETH": "ETH-USD",
    "SOL": "SOL-USD",
    "DOGE": "DOGE-USD",
    "XRP": "XRP-USD",
    "ADA": "ADA-USD",
    "LTC": "LTC-USD",
    "AVAX": "AVAX-USD",
}

# Coinbase candle granularities (seconds). 3600 == hourly.
GRANULARITY = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "6h": 21600,
    "1d": 86400,
}


def product_id(symbol: str) -> str:
    """Resolve a user-supplied symbol to a Coinbase product id."""
    s = symbol.strip().upper()
    if s in PRODUCTS:
        return PRODUCTS[s]
    if "-" in s:  # already a product id like BTC-USD
        return s
    return f"{s}-USD"  # optimistic fallback


class MarketError(RuntimeError):
    """Raised when the exchange API can't be reached or returns bad data."""


async def fetch_spot(session: aiohttp.ClientSession, symbol: str) -> float:
    """Return the latest trade price for ``symbol``."""
    pid = product_id(symbol)
    url = f"{BASE}/products/{pid}/ticker"
    async with session.get(url, headers=_HEADERS, timeout=_TIMEOUT) as resp:
        if resp.status != 200:
            raise MarketError(f"ticker {pid} returned HTTP {resp.status}")
        data = await resp.json()
    try:
        return float(data["price"])
    except (KeyError, TypeError, ValueError) as exc:
        raise MarketError(f"unexpected ticker payload for {pid}") from exc


async def fetch_closes(
    session: aiohttp.ClientSession,
    symbol: str,
    interval: str = "1h",
    limit: int = 200,
) -> list[float]:
    """Return up to ``limit`` closing prices, oldest first.

    Coinbase returns candles as ``[time, low, high, open, close, volume]``,
    newest first and capped at 300 per request.
    """
    pid = product_id(symbol)
    gran = GRANULARITY.get(interval)
    if gran is None:
        raise MarketError(f"unsupported interval {interval!r}")
    url = f"{BASE}/products/{pid}/candles"
    params = {"granularity": str(gran)}
    async with session.get(url, params=params, headers=_HEADERS, timeout=_TIMEOUT) as resp:
        if resp.status != 200:
            raise MarketError(f"candles {pid} returned HTTP {resp.status}")
        rows = await resp.json()
    if not isinstance(rows, list) or not rows:
        raise MarketError(f"no candle data for {pid}")
    rows.sort(key=lambda r: r[0])          # oldest first
    closes = [float(r[4]) for r in rows]   # index 4 == close
    return closes[-limit:]
