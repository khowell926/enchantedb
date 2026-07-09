"""Self-contained tests for the crypto engine (no network, no Discord).

Run directly:   python tests/test_crypto.py
Or with pytest: pytest tests/test_crypto.py
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crypto import indicators, probability, signals  # noqa: E402


def approx(a, b, tol=1e-6):
    return abs(a - b) <= tol


def test_sma_and_ema():
    vals = [1, 2, 3, 4, 5]
    assert approx(indicators.sma(vals, 5), 3.0)
    # EMA of a strictly rising series sits between the SMA seed and the last price.
    e = indicators.ema(vals, 3)
    assert 2.0 < e < 5.0


def test_rsi_extremes():
    rising = list(range(1, 40))          # monotonic up → RSI 100
    falling = list(range(40, 1, -1))     # monotonic down → RSI 0
    assert approx(indicators.rsi(rising, 14), 100.0)
    assert approx(indicators.rsi(falling, 14), 0.0)
    # A known-ish mid case stays inside the band.
    mixed = [44, 44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42,
             45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28]
    r = indicators.rsi(mixed, 14)
    assert 60 < r < 80, r


def test_macd_shapes():
    closes = [math.sin(i / 5) * 5 + 100 + i * 0.1 for i in range(80)]
    macd_line, signal_line, hist = indicators.macd(closes)
    assert approx(hist, macd_line - signal_line)


def test_bollinger_orders():
    closes = [100 + math.sin(i) for i in range(40)]
    lower, mid, upper = indicators.bollinger(closes, 20, 2.0)
    assert lower < mid < upper


def test_realized_vol_positive():
    # A noisy series should yield a positive, finite annualized vol.
    closes = [100 * (1.0 + 0.01 * math.sin(i)) for i in range(100)]
    vol = indicators.realized_vol(closes)
    assert vol > 0 and math.isfinite(vol)


def test_prob_above_monotonic_and_bounds():
    spot, vol = 63000.0, 0.6
    # Higher strike → lower probability of finishing above it.
    p_low = probability.prob_above(spot, 60000, 60, vol)
    p_high = probability.prob_above(spot, 66000, 60, vol)
    assert p_high < p_low
    # At the money over a short horizon → roughly a coin flip.
    p_atm = probability.prob_above(spot, spot, 60, vol)
    assert 0.45 < p_atm < 0.55
    # Degenerate: no time left collapses to a hard yes/no.
    assert probability.prob_above(spot, 60000, 0, vol) == 1.0
    assert probability.prob_above(spot, 66000, 0, vol) == 0.0


def test_edge_picks_positive_ev_side():
    # Model says 60% but market prices YES at 42% → YES is the value side.
    e = probability.evaluate_edge(0.60, 0.42)
    assert e.recommend == "YES"
    assert approx(e.ev_per_dollar, 0.18)
    # Model says 30% but market prices YES at 42% → NO is the value side.
    e2 = probability.evaluate_edge(0.30, 0.42)
    assert e2.recommend == "NO"
    assert approx(e2.ev_per_dollar, 0.12)
    # Tiny difference is below threshold → PASS.
    e3 = probability.evaluate_edge(0.44, 0.42)
    assert e3.recommend == "PASS"


def test_signal_structure_and_bounds():
    closes = [100 + math.sin(i / 4) * 5 + i * 0.1 for i in range(60)]
    s = signals.build_signal(closes)
    assert -100 <= s.score <= 100
    assert s.label == signals._label(s.score)      # label always matches score
    assert s.reasons                                # always explains itself
    for key in ("price", "rsi", "ema_fast", "ema_slow", "macd_hist",
                "boll_lower", "boll_mid", "boll_upper"):
        assert key in s.snapshot
    assert s.direction in ("up", "down", "flat")


def test_signal_fades_overbought_parabola():
    # A straight-line melt-up pins RSI at 100 — this engine is mean-reversion
    # weighted at the extremes, so it leans toward a pullback rather than
    # chasing. Characterizes that intended behaviour.
    parabola = [100 + i * 0.8 for i in range(60)]
    s = signals.build_signal(parabola)
    assert s.score < 0
    assert any("overbought" in r for r in s.reasons)


def test_signal_flags_oversold_bounce():
    # Mirror image: a straight-line capitulation pins RSI at 0 and the engine
    # leans toward a bounce.
    crash = [200 - i * 0.8 for i in range(60)]
    s = signals.build_signal(crash)
    assert s.score > 0
    assert any("oversold" in r for r in s.reasons)


def run_all():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = 0
    for t in tests:
        t()
        print(f"  ✓ {t.__name__}")
        passed += 1
    print(f"\n{passed}/{len(tests)} crypto engine tests passed.")


if __name__ == "__main__":
    run_all()
