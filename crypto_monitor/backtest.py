"""Backtesting: replay historical candles through the live alert engine.

For every alert the engine would have fired, we measure the *forward return* a
fixed number of bars later and score it as a win/loss for the alert's direction
(bullish wants price up, bearish wants price down). This is a quick sanity check
on signal quality, not a full trading simulator — no fees, slippage, or sizing.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import pandas as pd

from . import indicators
from .alerts import AlertEngine, BEARISH, BULLISH
from .indicators import IndicatorSet


@dataclass(slots=True)
class SignalStat:
    code: str
    count: int = 0
    wins: int = 0
    edge_returns: list[float] = field(default_factory=list)  # signed, in %

    @property
    def win_rate(self) -> float:
        return (self.wins / self.count * 100) if self.count else 0.0

    @property
    def avg_edge(self) -> float:
        return (sum(self.edge_returns) / len(self.edge_returns)
                if self.edge_returns else 0.0)


@dataclass(slots=True)
class BacktestResult:
    symbol: str
    horizon: int
    total: int = 0
    by_code: dict[str, SignalStat] = field(default_factory=dict)

    def stat(self, code: str) -> SignalStat:
        return self.by_code.setdefault(code, SignalStat(code))

    @property
    def overall_win_rate(self) -> float:
        wins = sum(s.wins for s in self.by_code.values())
        return (wins / self.total * 100) if self.total else 0.0


def _indicator_at(full: IndicatorSet, close: pd.Series, i: int) -> IndicatorSet:
    """Build the bar-``i`` snapshot from precomputed full-length series."""
    snap = IndicatorSet(price=float(close.iloc[i]))
    for key, series in full.series.items():
        val = series.iloc[i]
        snap.values[key] = float(val) if pd.notna(val) else float("nan")
    return snap


def run_backtest(df: pd.DataFrame, symbol: str, config, horizon: int = 5) -> BacktestResult:
    """Replay ``df`` and score every alert by its ``horizon``-bar forward return."""
    full = indicators.compute(df, config)   # full-length series, no lookahead bias
    close = df["close"]
    n = len(df)
    engine = AlertEngine(config)
    result = BacktestResult(symbol=symbol, horizon=horizon)

    # Warm up until the slowest indicator is defined.
    warmup = max(config.ema_slow, config.bb_period,
                 config.macd_slow + config.macd_signal, config.rsi_period) + 1

    for i in range(warmup, n - horizon):
        snap = _indicator_at(full, close, i)
        alerts = engine.evaluate(symbol, snap)
        if not alerts:
            continue
        fwd = (close.iloc[i + horizon] - close.iloc[i]) / close.iloc[i] * 100
        for alert in alerts:
            stat = result.stat(alert.code)
            stat.count += 1
            result.total += 1
            if alert.direction == BULLISH:
                edge = fwd
            elif alert.direction == BEARISH:
                edge = -fwd
            else:  # neutral signal — reward any decisive move
                edge = abs(fwd)
            stat.edge_returns.append(edge)
            if edge > 0:
                stat.wins += 1
    return result


def format_result(result: BacktestResult) -> str:
    """Pretty text table summarising a backtest."""
    lines = [
        f"Backtest — {result.symbol}  (forward horizon: {result.horizon} bars)",
        "-" * 62,
        f"{'signal':<14}{'count':>7}{'win%':>8}{'avg edge %':>14}",
    ]
    for code, stat in sorted(result.by_code.items()):
        lines.append(f"{code:<14}{stat.count:>7}{stat.win_rate:>7.1f}%"
                     f"{stat.avg_edge:>13.3f}%")
    lines.append("-" * 62)
    lines.append(f"{'TOTAL':<14}{result.total:>7}{result.overall_win_rate:>7.1f}%")
    if result.total == 0:
        lines.append("(no signals fired — try a longer/ noisier data window)")
    return "\n".join(lines)
