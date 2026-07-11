"""Technical indicators — pure functions over a list of closing prices.

Every function takes ``closes`` as a chronological list (oldest first) and
returns plain floats/lists so the module has zero third-party dependencies and
is trivially testable.
"""

from __future__ import annotations

import math
from typing import Sequence

# Number of hourly periods in a year — used to annualize hourly volatility.
HOURS_PER_YEAR = 24 * 365


def sma(values: Sequence[float], period: int) -> float:
    """Simple moving average of the last ``period`` values."""
    if period <= 0 or len(values) < period:
        raise ValueError("not enough data for SMA")
    window = values[-period:]
    return sum(window) / period


def ema_series(values: Sequence[float], period: int) -> list[float]:
    """Full exponential-moving-average series (same length as a valid window).

    Seeds the EMA with the SMA of the first ``period`` values, matching the
    convention used by most charting platforms.
    """
    if period <= 0 or len(values) < period:
        raise ValueError("not enough data for EMA")
    k = 2 / (period + 1)
    seed = sum(values[:period]) / period
    out = [seed]
    for price in values[period:]:
        out.append(price * k + out[-1] * (1 - k))
    return out


def ema(values: Sequence[float], period: int) -> float:
    """Latest EMA value."""
    return ema_series(values, period)[-1]


def rsi(values: Sequence[float], period: int = 14) -> float:
    """Wilder's Relative Strength Index (0-100).

    Returns 100 when there are no losses in the window and 0 when there are no
    gains, which keeps the value well-defined at the extremes.
    """
    if len(values) < period + 1:
        raise ValueError("not enough data for RSI")

    gains = 0.0
    losses = 0.0
    # Seed with the first ``period`` deltas.
    for i in range(1, period + 1):
        delta = values[i] - values[i - 1]
        if delta >= 0:
            gains += delta
        else:
            losses -= delta
    avg_gain = gains / period
    avg_loss = losses / period

    # Wilder smoothing over the remainder.
    for i in range(period + 1, len(values)):
        delta = values[i] - values[i - 1]
        gain = max(delta, 0.0)
        loss = max(-delta, 0.0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period

    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def macd(
    values: Sequence[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[float, float, float]:
    """Return ``(macd_line, signal_line, histogram)`` for the latest bar."""
    if len(values) < slow + signal:
        raise ValueError("not enough data for MACD")
    fast_ema = ema_series(values, fast)
    slow_ema = ema_series(values, slow)
    # Align the two EMA series on their common (most-recent) tail.
    n = min(len(fast_ema), len(slow_ema))
    macd_line = [f - s for f, s in zip(fast_ema[-n:], slow_ema[-n:])]
    signal_line = ema_series(macd_line, signal)
    macd_now = macd_line[-1]
    signal_now = signal_line[-1]
    return macd_now, signal_now, macd_now - signal_now


def bollinger(
    values: Sequence[float], period: int = 20, mult: float = 2.0
) -> tuple[float, float, float]:
    """Return ``(lower, middle, upper)`` Bollinger bands for the latest bar."""
    if len(values) < period:
        raise ValueError("not enough data for Bollinger Bands")
    window = values[-period:]
    mid = sum(window) / period
    variance = sum((v - mid) ** 2 for v in window) / period
    sd = math.sqrt(variance)
    return mid - mult * sd, mid, mid + mult * sd


def log_returns(values: Sequence[float]) -> list[float]:
    """Period-over-period log returns."""
    out = []
    for prev, cur in zip(values, values[1:]):
        if prev > 0 and cur > 0:
            out.append(math.log(cur / prev))
    return out


def realized_vol(
    values: Sequence[float], periods_per_year: float = HOURS_PER_YEAR
) -> float:
    """Annualized realized volatility from the sample of log returns.

    ``values`` are consecutive closes at a fixed interval; ``periods_per_year``
    is how many such intervals fit in a year (default assumes hourly bars).
    """
    rets = log_returns(values)
    n = len(rets)
    if n < 2:
        raise ValueError("not enough data for volatility")
    mean = sum(rets) / n
    var = sum((r - mean) ** 2 for r in rets) / (n - 1)
    return math.sqrt(var) * math.sqrt(periods_per_year)


def pct_change(values: Sequence[float], lookback: int) -> float:
    """Percent change over the last ``lookback`` bars, e.g. 24h momentum."""
    if len(values) <= lookback:
        raise ValueError("not enough data for pct_change")
    old = values[-lookback - 1]
    if old == 0:
        return 0.0
    return (values[-1] - old) / old * 100
