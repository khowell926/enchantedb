"""Crypto price-timing engine for the Lentix bot.

A small, self-contained toolkit for *timing* crypto markets and pricing the
Kalshi-style hourly "will BTC be above $X" bets that Lentix members play on
Cash App / Kalshi.

The package is deliberately split into pure, dependency-light modules so the
maths can be unit-tested without a Discord connection:

* ``indicators`` — RSI, EMA, MACD, Bollinger Bands, realized volatility.
* ``signals``    — combine indicators into a BUY / SELL / HOLD score.
* ``probability``— GBM/log-normal model: probability of finishing above a
                   strike at a target time, and the *edge* vs. the market's
                   quoted odds.
* ``market_data``— async live price + candle fetching (Coinbase public API).

Nothing here is financial advice. Crypto is volatile and these are estimates
based on recent price action, not predictions of the future.
"""

from . import indicators, probability, signals  # noqa: F401

__all__ = ["indicators", "probability", "signals", "market_data"]
