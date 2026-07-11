"""OHLCV data sources with automatic fallback and retry/backoff.

Primary source is the Binance public REST API (no key required). If Binance is
unreachable (geo-block, outage) the ``auto`` source falls back to CCXT — if the
optional ``ccxt`` package is installed — and finally to CoinGecko.

All fetchers return a normalized pandas ``DataFrame`` indexed by candle open
time (UTC) with float columns: ``open, high, low, close, volume``.
"""

from __future__ import annotations

import logging
import time
from typing import Callable

import pandas as pd
import requests

log = logging.getLogger("crypto_monitor.data")

OHLCV_COLUMNS = ["open", "high", "low", "close", "volume"]

# Common Binance/CCXT quote assets, longest first so BTCUSDT → (BTC, USDT).
_QUOTES = ["USDT", "USDC", "BUSD", "USD", "BTC", "ETH", "EUR", "GBP"]

# Minimal ticker → CoinGecko (id, vs_currency) map for the fallback source.
_COINGECKO_IDS = {
    "BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana", "DOGE": "dogecoin",
    "XRP": "ripple", "ADA": "cardano", "LTC": "litecoin", "AVAX": "avalanche-2",
    "BNB": "binancecoin", "MATIC": "matic-network", "LINK": "chainlink",
}

# Binance interval → (coingecko days window, ccxt timeframe).
_CG_DAYS = {"1m": 1, "3m": 1, "5m": 1, "15m": 1, "30m": 1,
            "1h": 7, "4h": 14, "1d": 30}

# Coinbase supports a fixed set of candle granularities (seconds).
_COINBASE_GRAN = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600,
                  "6h": 21600, "1d": 86400}


class FetchError(RuntimeError):
    """Raised when a data source cannot return usable candles."""


def split_symbol(symbol: str) -> tuple[str, str]:
    """Split e.g. ``BTCUSDT`` into ``("BTC", "USDT")``."""
    s = symbol.upper()
    for q in _QUOTES:
        if s.endswith(q) and len(s) > len(q):
            return s[: -len(q)], q
    # Fallback: assume a 3-char quote.
    return s[:-3], s[-3:]


def _retry(fn: Callable[[], object], *, retries: int, backoff: float) -> object:
    """Call ``fn`` with exponential backoff on transient failures.

    Retries on network errors and HTTP 429/5xx (honouring ``Retry-After``).
    Re-raises the last error as ``FetchError`` once retries are exhausted.
    """
    delay = backoff
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            return fn()
        except requests.HTTPError as exc:  # rate limit / server error
            status = exc.response.status_code if exc.response is not None else None
            if status not in (429, 500, 502, 503, 504) or attempt == retries:
                raise FetchError(f"HTTP {status}: {exc}") from exc
            wait = delay
            if exc.response is not None and "Retry-After" in exc.response.headers:
                try:
                    wait = float(exc.response.headers["Retry-After"])
                except ValueError:
                    pass
            log.warning("HTTP %s, retry %d/%d in %.1fs", status, attempt, retries, wait)
            last_exc = exc
        except (requests.ConnectionError, requests.Timeout) as exc:
            if attempt == retries:
                raise FetchError(f"network error after {retries} tries: {exc}") from exc
            log.warning("network error, retry %d/%d in %.1fs: %s",
                        attempt, retries, delay, exc)
            last_exc = exc
        time.sleep(delay)
        delay *= 2
    raise FetchError(str(last_exc))


def _rows_to_df(rows: list, ts_unit: str = "ms") -> pd.DataFrame:
    """Normalize ``[[time, o, h, l, c, v], ...]`` rows into a DataFrame."""
    if not rows:
        raise FetchError("empty candle set")
    df = pd.DataFrame(
        [(r[0], float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]))
         for r in rows],
        columns=["time", *OHLCV_COLUMNS],
    )
    df["time"] = pd.to_datetime(df["time"], unit=ts_unit, utc=True)
    df = df.set_index("time").sort_index()
    return df


class BaseFetcher:
    name = "base"

    def __init__(self, config):
        self.config = config
        self.session = requests.Session()

    def fetch_ohlcv(self, symbol: str) -> pd.DataFrame:  # pragma: no cover - abstract
        raise NotImplementedError

    def fetch_price(self, symbol: str) -> float:
        """Default: last close from the candle set."""
        return float(self.fetch_ohlcv(symbol)["close"].iloc[-1])

    def _get_json(self, url: str, params: dict | None = None):
        def call():
            resp = self.session.get(
                url, params=params, timeout=self.config.request_timeout
            )
            resp.raise_for_status()
            return resp.json()

        return _retry(call, retries=self.config.max_retries,
                      backoff=self.config.retry_backoff)


class BinanceFetcher(BaseFetcher):
    name = "binance"
    BASE = "https://api.binance.com"

    def fetch_ohlcv(self, symbol: str) -> pd.DataFrame:
        rows = self._get_json(
            f"{self.BASE}/api/v3/klines",
            {"symbol": symbol.upper(), "interval": self.config.interval,
             "limit": self.config.candles_limit},
        )
        return _rows_to_df(rows)

    def fetch_price(self, symbol: str) -> float:
        data = self._get_json(
            f"{self.BASE}/api/v3/ticker/price", {"symbol": symbol.upper()}
        )
        return float(data["price"])


def coinbase_normalize(rows: list) -> list:
    """Reorder Coinbase ``[time(s), low, high, open, close, volume]`` candles
    into the normalized ``[time, open, high, low, close, volume]`` layout."""
    return [[r[0], r[3], r[2], r[1], r[4], r[5]] for r in rows]


class BinanceUSFetcher(BinanceFetcher):
    """Binance.US — same API shape, US-reachable (the .com API 451s in the US)."""

    name = "binanceus"
    BASE = "https://api.binance.us"


class CoinbaseFetcher(BaseFetcher):
    """Coinbase Exchange public API — keyless, US-reachable, real 1m candles.

    This is the default primary source: it works in essentially every region
    (unlike Binance.com, which returns HTTP 451 in the US) and returns proper
    OHLC + volume down to 1-minute granularity.
    """

    name = "coinbase"
    BASE = "https://api.exchange.coinbase.com"
    _UA = {"User-Agent": "crypto_monitor/1.0"}

    def _product(self, symbol: str) -> str:
        base, quote = split_symbol(symbol)
        # Coinbase quotes majors in USD; map stablecoin quotes to USD.
        if quote in ("USDT", "USDC", "BUSD", "USD"):
            quote = "USD"
        return f"{base}-{quote}"

    def _get(self, url: str, params: dict | None = None):
        def call():
            resp = self.session.get(url, params=params, headers=self._UA,
                                    timeout=self.config.request_timeout)
            resp.raise_for_status()
            return resp.json()

        return _retry(call, retries=self.config.max_retries,
                      backoff=self.config.retry_backoff)

    def fetch_ohlcv(self, symbol: str) -> pd.DataFrame:
        gran = _COINBASE_GRAN.get(self.config.interval)
        if gran is None:
            raise FetchError(
                f"Coinbase supports {list(_COINBASE_GRAN)}, not "
                f"{self.config.interval!r}")
        product = self._product(symbol)
        rows = self._get(f"{self.BASE}/products/{product}/candles",
                         {"granularity": gran})
        if not isinstance(rows, list) or not rows:
            raise FetchError(f"no candle data for {product}")
        df = _rows_to_df(coinbase_normalize(rows), ts_unit="s")
        return df.tail(self.config.candles_limit)

    def fetch_price(self, symbol: str) -> float:
        product = self._product(symbol)
        data = self._get(f"{self.BASE}/products/{product}/ticker")
        return float(data["price"])


class CCXTFetcher(BaseFetcher):
    """Optional source backed by the ``ccxt`` library (many exchanges)."""

    name = "ccxt"

    def __init__(self, config, exchange_id: str = "binance"):
        super().__init__(config)
        import ccxt  # imported lazily so ccxt stays optional

        self.exchange = getattr(ccxt, exchange_id)({"enableRateLimit": True})

    def _ccxt_symbol(self, symbol: str) -> str:
        base, quote = split_symbol(symbol)
        return f"{base}/{quote}"

    def fetch_ohlcv(self, symbol: str) -> pd.DataFrame:
        rows = self.exchange.fetch_ohlcv(
            self._ccxt_symbol(symbol), timeframe=self.config.interval,
            limit=self.config.candles_limit,
        )
        return _rows_to_df(rows)

    def fetch_price(self, symbol: str) -> float:
        ticker = self.exchange.fetch_ticker(self._ccxt_symbol(symbol))
        return float(ticker["last"])


class CoinGeckoFetcher(BaseFetcher):
    """Keyless fallback. OHLC only (volume approximated), coarser granularity."""

    name = "coingecko"
    BASE = "https://api.coingecko.com/api/v3"

    def _ids(self, symbol: str) -> tuple[str, str]:
        base, quote = split_symbol(symbol)
        coin = _COINGECKO_IDS.get(base)
        if coin is None:
            raise FetchError(f"CoinGecko fallback has no id for {base}")
        vs = "usd" if quote in ("USDT", "USDC", "BUSD", "USD") else quote.lower()
        return coin, vs

    def fetch_ohlcv(self, symbol: str) -> pd.DataFrame:
        coin, vs = self._ids(symbol)
        days = _CG_DAYS.get(self.config.interval, 1)
        rows = self._get_json(
            f"{self.BASE}/coins/{coin}/ohlc", {"vs_currency": vs, "days": days}
        )
        # CoinGecko OHLC has no volume column — pad with 0.0.
        padded = [[r[0], r[1], r[2], r[3], r[4], 0.0] for r in rows]
        df = _rows_to_df(padded).tail(self.config.candles_limit)
        return df

    def fetch_price(self, symbol: str) -> float:
        coin, vs = self._ids(symbol)
        data = self._get_json(
            f"{self.BASE}/simple/price", {"ids": coin, "vs_currencies": vs}
        )
        return float(data[coin][vs])


class AutoFetcher(BaseFetcher):
    """Try sources in order and stick with the first that works per run."""

    name = "auto"

    def __init__(self, config):
        super().__init__(config)
        # Order matters: Coinbase works in the US and returns real 1m candles,
        # so it leads. Binance.US next, then Binance.com (451s in the US),
        # then CoinGecko as a last-resort keyless fallback.
        self._chain: list[BaseFetcher] = [
            CoinbaseFetcher(config),
            BinanceUSFetcher(config),
            BinanceFetcher(config),
        ]
        try:
            import ccxt  # noqa: F401
            self._chain.append(CCXTFetcher(config))
        except Exception:  # ccxt not installed — skip silently
            pass
        self._chain.append(CoinGeckoFetcher(config))
        self._active: BaseFetcher | None = None

    def _run(self, method: str, symbol: str):
        # Prefer the last known-good source, then fall through the chain.
        order = ([self._active] if self._active else []) + [
            f for f in self._chain if f is not self._active
        ]
        errors = []
        for fetcher in order:
            try:
                result = getattr(fetcher, method)(symbol)
                if fetcher is not self._active:
                    log.info("using %s data source", fetcher.name)
                self._active = fetcher
                return result
            except Exception as exc:  # try the next source
                errors.append(f"{fetcher.name}: {exc}")
                self._active = None
        raise FetchError("all sources failed — " + " | ".join(errors))

    def fetch_ohlcv(self, symbol: str) -> pd.DataFrame:
        return self._run("fetch_ohlcv", symbol)

    def fetch_price(self, symbol: str) -> float:
        return self._run("fetch_price", symbol)


_FETCHERS: dict[str, type[BaseFetcher]] = {
    "coinbase": CoinbaseFetcher,
    "binanceus": BinanceUSFetcher,
    "binance": BinanceFetcher,
    "ccxt": CCXTFetcher,
    "coingecko": CoinGeckoFetcher,
    "auto": AutoFetcher,
}


def get_fetcher(config) -> BaseFetcher:
    """Instantiate the fetcher named by ``config.source``."""
    try:
        return _FETCHERS[config.source](config)
    except KeyError:
        raise FetchError(f"unknown data source {config.source!r}")
