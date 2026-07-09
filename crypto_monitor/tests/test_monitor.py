"""Offline tests for crypto_monitor — no network, no Discord, no Streamlit.

Run directly:   python crypto_monitor/tests/test_monitor.py
Or with pytest: pytest crypto_monitor/tests/
"""

import math
import os
import sys
import tempfile

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from crypto_monitor import backtest, indicators  # noqa: E402
from crypto_monitor.alerts import AlertEngine, BEARISH, BULLISH  # noqa: E402
from crypto_monitor.config import Config  # noqa: E402
from crypto_monitor.data import (  # noqa: E402
    CoinbaseFetcher, _rows_to_df, coinbase_normalize, split_symbol,
)
from crypto_monitor.indicators import IndicatorSet  # noqa: E402
from crypto_monitor.notify import FileNotifier  # noqa: E402
from crypto_monitor.sample import synthetic_ohlcv  # noqa: E402


def approx(a, b, tol=1e-6):
    return abs(a - b) <= tol


def test_config_precedence_and_validate():
    cfg = Config.load(overrides={"symbols": ["btcusdt", "ethusdt"], "alert_interval": 15})
    assert cfg.symbols == ["BTCUSDT", "ETHUSDT"]     # upper-cased
    assert cfg.alert_interval == 15
    # candles_limit is bumped to cover the slowest indicator.
    assert cfg.candles_limit >= cfg.macd_slow + cfg.macd_signal
    # Invalid EMA ordering is rejected.
    try:
        Config.load(overrides={"ema_fast": 30, "ema_slow": 10})
        assert False, "should have raised"
    except ValueError:
        pass


def test_split_symbol():
    assert split_symbol("BTCUSDT") == ("BTC", "USDT")
    assert split_symbol("ETHUSDC") == ("ETH", "USDC")
    assert split_symbol("SOLBTC") == ("SOL", "BTC")


def test_rows_to_df_parses_binance_klines():
    # A representative Binance /klines payload (time, o, h, l, c, v, ...).
    rows = [
        [1499040000000, "0.100", "0.120", "0.090", "0.110", "1000", 1499040059999],
        [1499040060000, "0.110", "0.130", "0.105", "0.125", "1500", 1499040119999],
    ]
    df = _rows_to_df(rows)
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert approx(df["close"].iloc[-1], 0.125)
    assert str(df.index.tz) == "UTC"


def test_coinbase_normalize_and_product_mapping():
    # Coinbase candle: [time(s), low, high, open, close, volume].
    cb_rows = [
        [1700000000, 42000.0, 42500.0, 42100.0, 42400.0, 12.5],
        [1700000060, 42400.0, 42800.0, 42400.0, 42750.0, 9.1],
    ]
    df = _rows_to_df(coinbase_normalize(cb_rows), ts_unit="s")
    last = df.iloc[-1]
    assert approx(last["open"], 42400.0) and approx(last["close"], 42750.0)
    assert approx(last["high"], 42800.0) and approx(last["low"], 42400.0)
    assert approx(last["volume"], 9.1)
    assert str(df.index.tz) == "UTC"

    # BTCUSDT / BTCUSDC / BTCUSD all resolve to the liquid BTC-USD product.
    cfg = Config.load(overrides={"symbols": ["BTCUSDT"]})
    fetcher = CoinbaseFetcher(cfg)
    assert fetcher._product("BTCUSDT") == "BTC-USD"
    assert fetcher._product("ETHUSDC") == "ETH-USD"
    assert fetcher._product("SOLUSD") == "SOL-USD"


def test_ema_rsi_match_reference():
    s = pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], dtype=float)
    # EMA(3), alpha=0.5, adjust=False, seeded on the first value:
    # e_i = 0.5*x_i + 0.5*e_{i-1}  →  last term = 9.001953125
    assert approx(indicators.ema(s, 3).iloc[-1], 9.001953125, tol=1e-9)
    # Monotonic rise → RSI pinned at 100.
    rising = pd.Series(np.arange(1, 40), dtype=float)
    assert approx(indicators.rsi(rising, 14).iloc[-1], 100.0)
    falling = pd.Series(np.arange(40, 1, -1), dtype=float)
    assert approx(indicators.rsi(falling, 14).iloc[-1], 0.0)


def test_bollinger_and_macd_shapes():
    s = pd.Series([100 + math.sin(i / 3) * 4 for i in range(60)], dtype=float)
    lower, mid, upper = indicators.bollinger(s, 20, 2.0)
    assert lower.iloc[-1] < mid.iloc[-1] < upper.iloc[-1]
    line, sig, hist = indicators.macd(s)
    assert approx(hist.iloc[-1], line.iloc[-1] - sig.iloc[-1])


def _snapshot(price, **values):
    ind = IndicatorSet(price=price)
    ind.values.update(values)
    return ind


def test_alert_engine_dedupes():
    cfg = Config.load(overrides={"enabled_indicators": ["rsi"]})
    engine = AlertEngine(cfg)
    # First reading in oversold territory fires once.
    a1 = engine.evaluate("BTCUSDT", _snapshot(100, rsi=25))
    assert len(a1) == 1 and a1[0].direction == BULLISH
    # Still oversold on the next poll → no repeat alert.
    a2 = engine.evaluate("BTCUSDT", _snapshot(101, rsi=28))
    assert a2 == []
    # Back to neutral then overbought → a new bearish alert.
    engine.evaluate("BTCUSDT", _snapshot(102, rsi=50))
    a3 = engine.evaluate("BTCUSDT", _snapshot(103, rsi=75))
    assert len(a3) == 1 and a3[0].direction == BEARISH


def test_ema_cross_direction():
    cfg = Config.load(overrides={"enabled_indicators": ["ema"]})
    engine = AlertEngine(cfg)
    engine.evaluate("BTCUSDT", _snapshot(100, ema_fast=99, ema_slow=100))   # below, seed
    up = engine.evaluate("BTCUSDT", _snapshot(101, ema_fast=101, ema_slow=100))
    assert len(up) == 1 and up[0].direction == BULLISH
    down = engine.evaluate("BTCUSDT", _snapshot(99, ema_fast=98, ema_slow=100))
    assert len(down) == 1 and down[0].direction == BEARISH


def test_file_notifier_writes(tmp_path=None):
    with tempfile.TemporaryDirectory() as d:
        cfg = Config.load(overrides={"log_file": os.path.join(d, "alerts.log")})
        engine = AlertEngine(Config.load(overrides={"enabled_indicators": ["rsi"]}))
        alert = engine.evaluate("BTCUSDT", _snapshot(100, rsi=20))[0]
        FileNotifier(cfg).send(alert)
        with open(cfg.log_file) as fh:
            content = fh.read()
        assert "BTCUSDT" in content and "RSI" in content


def test_backtest_runs_on_synthetic():
    cfg = Config.load(overrides={"symbols": ["BTCUSDT"]})
    df = synthetic_ohlcv(bars=400, seed=7)
    result = backtest.run_backtest(df, "BTCUSDT", cfg, horizon=5)
    assert result.total > 0                       # signals fired
    assert 0 <= result.overall_win_rate <= 100
    text = backtest.format_result(result)
    assert "Backtest" in text and "TOTAL" in text


def test_indicator_compute_snapshot():
    cfg = Config.load(overrides={"symbols": ["BTCUSDT"]})
    df = synthetic_ohlcv(bars=200, seed=1)
    ind = indicators.compute(df, cfg)
    for key in ("ema_fast", "ema_slow", "rsi", "bb_upper", "bb_lower",
                "macd_hist", "volume_ratio"):
        assert key in ind.values
    assert ind.price == df["close"].iloc[-1]


def run_all():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print(f"  ✓ {t.__name__}")
    print(f"\n{len(tests)}/{len(tests)} crypto_monitor tests passed.")


if __name__ == "__main__":
    run_all()
