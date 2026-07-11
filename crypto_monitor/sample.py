"""Synthetic OHLCV generation — for offline demos, tests, and ``--backtest``
runs when no live data source is reachable.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def synthetic_ohlcv(
    bars: int = 500,
    start_price: float = 60_000.0,
    interval_minutes: int = 1,
    seed: int | None = 42,
    vol: float = 0.0015,
) -> pd.DataFrame:
    """A seeded geometric-random-walk OHLCV frame with realistic wicks/volume."""
    rng = np.random.default_rng(seed)
    # Add a couple of gentle regime shifts so trend indicators have something
    # to bite on instead of pure noise.
    drift = np.concatenate([
        np.full(bars // 3, 0.0003),
        np.full(bars // 3, -0.0004),
        np.full(bars - 2 * (bars // 3), 0.0002),
    ])
    rets = rng.normal(drift, vol)
    close = start_price * np.exp(np.cumsum(rets))
    open_ = np.concatenate([[start_price], close[:-1]])
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, vol / 2, bars)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, vol / 2, bars)))
    volume = rng.lognormal(mean=3.0, sigma=0.5, size=bars)
    # Inject occasional volume spikes.
    spikes = rng.random(bars) < 0.03
    volume[spikes] *= rng.uniform(3, 6, spikes.sum())

    index = pd.date_range(
        end=pd.Timestamp.now(tz="UTC").floor("min"),
        periods=bars, freq=f"{interval_minutes}min",
    )
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=index,
    )
