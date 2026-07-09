"""Turn indicator snapshots into de-duplicated alerts.

Each indicator maps the latest bar to a small *state* string (e.g. RSI →
``"oversold" | "neutral" | "overbought"``). The :class:`AlertEngine` remembers
the previous state per symbol and only emits an :class:`Alert` when the state
**changes into** a noteworthy condition — so a 30-second loop reading the same
1-minute candle won't spam the same signal repeatedly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .indicators import IndicatorSet

BULLISH = "bullish"
BEARISH = "bearish"
NEUTRAL = "neutral"


@dataclass(slots=True)
class Alert:
    symbol: str
    code: str                 # machine key, e.g. "EMA_CROSS"
    direction: str            # bullish | bearish | neutral
    title: str                # short headline
    detail: str               # human-readable specifics
    price: float
    severity: str = "info"    # info | warning | strong
    timestamp: datetime = None  # type: ignore[assignment]

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(timezone.utc)


# Each evaluator returns (new_state, Alert | None). It only builds an Alert when
# the transition from ``prev`` is worth announcing.
def _ema(symbol, ind, cfg, prev):
    fast, slow = ind.get("ema_fast"), ind.get("ema_slow")
    if fast is None or slow is None:
        return prev, None
    state = "above" if fast > slow else "below"
    if prev is None or state == prev:
        return state, None
    if state == "above":
        return state, Alert(symbol, "EMA_CROSS", BULLISH,
                            f"EMA {cfg.ema_fast}/{cfg.ema_slow} bullish cross",
                            f"Fast EMA crossed ABOVE slow ({fast:.2f} > {slow:.2f})",
                            ind.price, "strong")
    return state, Alert(symbol, "EMA_CROSS", BEARISH,
                        f"EMA {cfg.ema_fast}/{cfg.ema_slow} bearish cross",
                        f"Fast EMA crossed BELOW slow ({fast:.2f} < {slow:.2f})",
                        ind.price, "strong")


def _rsi(symbol, ind, cfg, prev):
    r = ind.get("rsi")
    if r is None:
        return prev, None
    if r <= cfg.rsi_oversold:
        state = "oversold"
    elif r >= cfg.rsi_overbought:
        state = "overbought"
    else:
        state = "neutral"
    if state == prev or state == "neutral":
        return state, None
    if state == "oversold":
        return state, Alert(symbol, "RSI", BULLISH, f"RSI oversold ({r:.0f})",
                            f"RSI({cfg.rsi_period}) {r:.1f} ≤ {cfg.rsi_oversold:g}"
                            " — possible bounce", ind.price, "warning")
    return state, Alert(symbol, "RSI", BEARISH, f"RSI overbought ({r:.0f})",
                        f"RSI({cfg.rsi_period}) {r:.1f} ≥ {cfg.rsi_overbought:g}"
                        " — possible pullback", ind.price, "warning")


def _bbands(symbol, ind, cfg, prev):
    price = ind.price
    upper, lower = ind.get("bb_upper"), ind.get("bb_lower")
    if upper is None or lower is None:
        return prev, None
    if price >= upper:
        state = "above_upper"
    elif price <= lower:
        state = "below_lower"
    else:
        state = "inside"
    if state == prev or state == "inside":
        return state, None
    if state == "above_upper":
        return state, Alert(symbol, "BB_UPPER", BEARISH, "Tagged upper Bollinger",
                            f"Price {price:.2f} ≥ upper band {upper:.2f}"
                            " — stretched", ind.price, "warning")
    return state, Alert(symbol, "BB_LOWER", BULLISH, "Tagged lower Bollinger",
                        f"Price {price:.2f} ≤ lower band {lower:.2f}"
                        " — stretched", ind.price, "warning")


def _bb_squeeze(symbol, ind, cfg, prev):
    bw = ind.get("bb_bandwidth")
    if bw is None:
        return prev, None
    state = "squeeze" if bw < cfg.bb_squeeze_pct else "normal"
    if state == prev or state == "normal":
        return state, None
    return state, Alert(symbol, "BB_SQUEEZE", NEUTRAL, "Bollinger squeeze",
                        f"Bandwidth {bw * 100:.2f}% < {cfg.bb_squeeze_pct * 100:g}%"
                        " — breakout brewing", ind.price, "info")


def _macd(symbol, ind, cfg, prev):
    hist = ind.get("macd_hist")
    if hist is None:
        return prev, None
    state = "pos" if hist > 0 else "neg"
    if prev is None or state == prev:
        return state, None
    if state == "pos":
        return state, Alert(symbol, "MACD", BULLISH, "MACD bullish cross",
                            f"Histogram turned positive ({hist:+.2f})",
                            ind.price, "strong")
    return state, Alert(symbol, "MACD", BEARISH, "MACD bearish cross",
                        f"Histogram turned negative ({hist:+.2f})",
                        ind.price, "strong")


def _stoch(symbol, ind, cfg, prev):
    k = ind.get("stoch_k")
    if k is None:
        return prev, None
    if k <= cfg.stoch_oversold:
        state = "oversold"
    elif k >= cfg.stoch_overbought:
        state = "overbought"
    else:
        state = "neutral"
    if state == prev or state == "neutral":
        return state, None
    direction = BULLISH if state == "oversold" else BEARISH
    return state, Alert(symbol, "STOCH", direction, f"Stochastic {state} (%K {k:.0f})",
                        f"%K {k:.1f} in {state} zone", ind.price, "info")


def _volume(symbol, ind, cfg, prev):
    ratio = ind.get("volume_ratio")
    if ratio is None:
        return prev, None
    state = "spike" if ratio >= cfg.volume_spike_mult else "normal"
    if state == prev or state == "normal":
        return state, None
    return state, Alert(symbol, "VOLUME", NEUTRAL, "Volume spike",
                        f"Volume {ratio:.1f}× the {cfg.volume_lookback}-bar average",
                        ind.price, "warning")


# Maps a config indicator toggle to the evaluators it activates.
_EVALUATORS = {
    "ema": [_ema],
    "rsi": [_rsi],
    "bbands": [_bbands, _bb_squeeze],
    "macd": [_macd],
    "stoch": [_stoch],
    "volume": [_volume],
}


class AlertEngine:
    """Stateful evaluator that de-duplicates alerts across loop iterations."""

    def __init__(self, config):
        self.config = config
        self._evaluators = []
        for name in config.enabled_indicators:
            self._evaluators.extend(_EVALUATORS.get(name, []))
        # (symbol, evaluator index) -> last state string
        self._state: dict[tuple[str, int], str] = {}

    def evaluate(self, symbol: str, ind: IndicatorSet) -> list[Alert]:
        """Return newly-triggered alerts for ``symbol`` and update state."""
        alerts: list[Alert] = []
        for i, evaluator in enumerate(self._evaluators):
            key = (symbol, i)
            prev = self._state.get(key)
            new_state, alert = evaluator(symbol, ind, self.config, prev)
            self._state[key] = new_state
            if alert is not None:
                alerts.append(alert)
        return alerts
