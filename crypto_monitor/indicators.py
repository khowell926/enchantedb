"""Technical indicators built on pandas/numpy.

Each function takes an OHLCV ``DataFrame`` (see :mod:`crypto_monitor.data`) and
returns pandas ``Series`` aligned to the frame's index. ``compute`` bundles the
enabled indicators into a single ``IndicatorSet`` snapshot the alert engine and
UI consume.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


def ema(series: pd.Series, period: int) -> pd.Series:
    """Exponential moving average (pandas' adjust=False matches TA platforms)."""
    return series.ewm(span=period, adjust=False).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's RSI (0-100)."""
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    # Wilder smoothing == EMA with alpha = 1/period.
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss
    out = 100 - (100 / (1 + rs))
    # No losses → RSI 100; no gains → RSI 0.
    out = out.where(avg_loss != 0, 100.0)
    out = out.where(avg_gain != 0, 0.0)
    return out


def macd(
    series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Return ``(macd_line, signal_line, histogram)``."""
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = ema(macd_line, signal)
    return macd_line, signal_line, macd_line - signal_line


def bollinger(
    series: pd.Series, period: int = 20, num_std: float = 2.0
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Return ``(lower, middle, upper)`` bands using the population std."""
    mid = series.rolling(period).mean()
    sd = series.rolling(period).std(ddof=0)
    return mid - num_std * sd, mid, mid + num_std * sd


def bandwidth(lower: pd.Series, mid: pd.Series, upper: pd.Series) -> pd.Series:
    """Bollinger bandwidth = (upper - lower) / mid — a squeeze proxy."""
    return (upper - lower) / mid


def stochastic(
    df: pd.DataFrame, k_period: int = 14, d_period: int = 3
) -> tuple[pd.Series, pd.Series]:
    """Return the stochastic oscillator ``(%K, %D)``."""
    low_min = df["low"].rolling(k_period).min()
    high_max = df["high"].rolling(k_period).max()
    span = (high_max - low_min).replace(0, np.nan)
    k = 100 * (df["close"] - low_min) / span
    d = k.rolling(d_period).mean()
    return k, d


def volume_ratio(df: pd.DataFrame, lookback: int = 20) -> pd.Series:
    """Current volume relative to its trailing average (spike detector)."""
    avg = df["volume"].rolling(lookback).mean()
    return df["volume"] / avg.replace(0, np.nan)


@dataclass(slots=True)
class IndicatorSet:
    """Latest indicator values + the series needed for cross detection."""

    price: float
    values: dict[str, float] = field(default_factory=dict)
    series: dict[str, pd.Series] = field(default_factory=dict)

    def get(self, key: str, default: float | None = None) -> float | None:
        v = self.values.get(key, default)
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return default
        return v


def _last(series: pd.Series) -> float:
    val = series.iloc[-1]
    return float(val) if pd.notna(val) else float("nan")


def compute(df: pd.DataFrame, config) -> IndicatorSet:
    """Compute all enabled indicators for the latest bar."""
    close = df["close"]
    ind = IndicatorSet(price=float(close.iloc[-1]))
    enabled = set(config.enabled_indicators)

    if "ema" in enabled:
        fast = ema(close, config.ema_fast)
        slow = ema(close, config.ema_slow)
        ind.series["ema_fast"] = fast
        ind.series["ema_slow"] = slow
        ind.values["ema_fast"] = _last(fast)
        ind.values["ema_slow"] = _last(slow)

    if "rsi" in enabled:
        r = rsi(close, config.rsi_period)
        ind.series["rsi"] = r
        ind.values["rsi"] = _last(r)

    if "bbands" in enabled:
        lower, mid, upper = bollinger(close, config.bb_period, config.bb_std)
        bw = bandwidth(lower, mid, upper)
        ind.series.update({"bb_lower": lower, "bb_mid": mid, "bb_upper": upper,
                           "bb_bandwidth": bw})
        ind.values.update({"bb_lower": _last(lower), "bb_mid": _last(mid),
                           "bb_upper": _last(upper), "bb_bandwidth": _last(bw)})

    if "macd" in enabled:
        line, sig, hist = macd(close, config.macd_fast, config.macd_slow,
                               config.macd_signal)
        ind.series.update({"macd": line, "macd_signal": sig, "macd_hist": hist})
        ind.values.update({"macd": _last(line), "macd_signal": _last(sig),
                           "macd_hist": _last(hist)})

    if "stoch" in enabled:
        k, d = stochastic(df, config.stoch_k, config.stoch_d)
        ind.series.update({"stoch_k": k, "stoch_d": d})
        ind.values.update({"stoch_k": _last(k), "stoch_d": _last(d)})

    if "volume" in enabled:
        vr = volume_ratio(df, config.volume_lookback)
        ind.series["volume_ratio"] = vr
        ind.values["volume_ratio"] = _last(vr)
        ind.values["volume"] = float(df["volume"].iloc[-1])

    return ind
