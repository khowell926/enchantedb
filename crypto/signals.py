"""Turn raw indicators into a single directional timing signal.

The output is a small, explainable score in ``[-100, +100]``:

* positive  → conditions favour the price going **up** (a "BUY"/"YES-up" lean)
* negative  → conditions favour the price going **down** (a "SELL"/"YES-down" lean)
* near zero → no clear edge; sit out.

Each contributing indicator votes with a bounded weight and attaches a short,
human-readable reason so an alert can explain *why* it fired. This is a
momentum/mean-reversion heuristic, not a guarantee — it describes the current
state of the tape, it does not predict the future.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import indicators


@dataclass
class Signal:
    score: float                       # -100 .. +100
    label: str                         # STRONG BUY / BUY / NEUTRAL / SELL / STRONG SELL
    reasons: list[str] = field(default_factory=list)
    snapshot: dict = field(default_factory=dict)

    @property
    def direction(self) -> str:
        if self.score > 0:
            return "up"
        if self.score < 0:
            return "down"
        return "flat"


def _label(score: float) -> str:
    if score >= 55:
        return "STRONG BUY"
    if score >= 20:
        return "BUY"
    if score <= -55:
        return "STRONG SELL"
    if score <= -20:
        return "SELL"
    return "NEUTRAL"


def build_signal(closes: list[float]) -> Signal:
    """Compute a composite timing signal from a series of closing prices."""
    if len(closes) < 35:
        raise ValueError("need at least ~35 closes to build a signal")

    price = closes[-1]
    reasons: list[str] = []
    score = 0.0

    # --- RSI: mean-reversion at the extremes ------------------------------
    r = indicators.rsi(closes, 14)
    if r <= 30:
        score += 25
        reasons.append(f"RSI {r:.0f} — oversold, bounce likely")
    elif r >= 70:
        score -= 25
        reasons.append(f"RSI {r:.0f} — overbought, pullback likely")
    elif r < 45:
        score += 8
        reasons.append(f"RSI {r:.0f} — soft, mild upside lean")
    elif r > 55:
        score -= 8
        reasons.append(f"RSI {r:.0f} — firm, mild downside lean")

    # --- EMA trend: fast vs slow ------------------------------------------
    ema_fast = indicators.ema(closes, 9)
    ema_slow = indicators.ema(closes, 21)
    if ema_fast > ema_slow:
        score += 20
        reasons.append("EMA9 > EMA21 — short-term uptrend")
    else:
        score -= 20
        reasons.append("EMA9 < EMA21 — short-term downtrend")

    # --- MACD histogram momentum ------------------------------------------
    # Ignore a histogram that is flat to within floating-point noise so a
    # perfectly linear ramp doesn't cast a spurious momentum vote.
    macd_line, signal_line, hist = indicators.macd(closes)
    macd_eps = 1e-9 * max(1.0, abs(price))
    if hist > macd_eps:
        score += 15
        reasons.append("MACD above signal — momentum up")
    elif hist < -macd_eps:
        score -= 15
        reasons.append("MACD below signal — momentum down")

    # --- Bollinger position: stretched from the mean ----------------------
    lower, mid, upper = indicators.bollinger(closes, 20, 2.0)
    if price <= lower:
        score += 15
        reasons.append("Price at/below lower Bollinger — stretched down")
    elif price >= upper:
        score -= 15
        reasons.append("Price at/above upper Bollinger — stretched up")

    score = max(-100.0, min(100.0, score))

    snapshot = {
        "price": price,
        "rsi": r,
        "ema_fast": ema_fast,
        "ema_slow": ema_slow,
        "macd": macd_line,
        "macd_signal": signal_line,
        "macd_hist": hist,
        "boll_lower": lower,
        "boll_mid": mid,
        "boll_upper": upper,
    }
    return Signal(score=score, label=_label(score), reasons=reasons, snapshot=snapshot)
