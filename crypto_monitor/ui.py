"""Colored terminal rendering and audible alerts.

Uses raw ANSI escape codes (no hard dependency); if ``colorama`` is installed it
is initialized so colors work on Windows terminals too.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime

from .alerts import BEARISH, BULLISH, NEUTRAL, Alert
from .indicators import IndicatorSet

try:  # optional, improves Windows support
    import colorama
    colorama.init()
except Exception:  # pragma: no cover - colorama is optional
    pass


class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    CYAN = "\033[36m"
    GREY = "\033[90m"


_DIRECTION_COLOR = {BULLISH: C.GREEN, BEARISH: C.RED, NEUTRAL: C.YELLOW}


def color(text: str, code: str, enabled: bool = True) -> str:
    return f"{code}{text}{C.RESET}" if enabled else text


def _arrow(a: float | None, b: float | None) -> str:
    if a is None or b is None:
        return "·"
    return "▲" if a > b else "▼" if a < b else "·"


def clear_screen(enabled: bool = True) -> None:
    if enabled and sys.stdout.isatty():
        os.system("cls" if os.name == "nt" else "clear")


def beep(enabled: bool = True) -> None:
    """Best-effort audible alert: a real tone if pygame/simpleaudio is present,
    otherwise the terminal bell."""
    if not enabled:
        return
    try:  # pragma: no cover - optional sound backends
        import simpleaudio  # noqa: F401
        import numpy as np

        fs = 44100
        t = np.linspace(0, 0.15, int(fs * 0.15), False)
        tone = (np.sin(880 * t * 2 * np.pi) * 32767 * 0.3).astype("int16")
        simpleaudio.play_buffer(tone, 1, 2, fs)
        return
    except Exception:
        pass
    sys.stdout.write("\a")
    sys.stdout.flush()


def format_alert(alert: Alert, enabled: bool = True) -> str:
    """One-line colored alert string for the console and log."""
    icon = {BULLISH: "🟢", BEARISH: "🔴", NEUTRAL: "🟡"}[alert.direction]
    code = _DIRECTION_COLOR[alert.direction]
    ts = alert.timestamp.strftime("%H:%M:%S")
    head = color(f"{icon} {alert.symbol} {alert.title}", code + C.BOLD, enabled)
    return f"{color(ts, C.GREY, enabled)}  {head}  —  {alert.detail} @ ${alert.price:,.2f}"


def _rsi_color(rsi: float | None, cfg, enabled: bool) -> str:
    if rsi is None:
        return "  n/a"
    if rsi <= cfg.rsi_oversold:
        return color(f"{rsi:5.1f}", C.GREEN, enabled)
    if rsi >= cfg.rsi_overbought:
        return color(f"{rsi:5.1f}", C.RED, enabled)
    return f"{rsi:5.1f}"


def render_dashboard(snapshots: list[tuple[str, IndicatorSet]], cfg, next_in: int) -> None:
    """Render the live panel for all symbols."""
    clear_screen(cfg.clear_screen)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    title = color("  crypto_monitor  ", C.CYAN + C.BOLD, cfg.color)
    print(f"{title} {color(now, C.GREY, cfg.color)}   source={cfg.source} "
          f"interval={cfg.interval}   next refresh in {next_in}s")
    print(color("─" * 78, C.GREY, cfg.color))
    header = f"{'SYMBOL':<10}{'PRICE':>14}  {'EMA':>4}  {'RSI':>6}  {'BB':>6}  {'MACD':>9}  {'VOL':>6}"
    print(color(header, C.BOLD, cfg.color))
    for symbol, ind in snapshots:
        ema_ar = _arrow(ind.get("ema_fast"), ind.get("ema_slow"))
        ema_col = C.GREEN if ema_ar == "▲" else C.RED if ema_ar == "▼" else C.GREY
        ema_cell = color(f"{ema_ar:>4}", ema_col, cfg.color)

        rsi_cell = _rsi_color(ind.get("rsi"), cfg, cfg.color)

        price = ind.price
        upper, lower = ind.get("bb_upper"), ind.get("bb_lower")
        bb = "  mid"
        if upper is not None and price >= upper:
            bb = color("upper", C.RED, cfg.color)
        elif lower is not None and price <= lower:
            bb = color("lower", C.GREEN, cfg.color)

        hist = ind.get("macd_hist")
        if hist is None:
            macd_cell = "      n/a"
        else:
            mc = C.GREEN if hist > 0 else C.RED
            macd_cell = color(f"{hist:>+9.2f}", mc, cfg.color)

        vr = ind.get("volume_ratio")
        vol_cell = "   n/a" if vr is None else (
            color(f"{vr:>5.1f}x", C.YELLOW if vr >= cfg.volume_spike_mult else C.GREY,
                  cfg.color)
        )

        print(f"{symbol:<10}{price:>14,.2f}  {ema_cell}  {rsi_cell}  {bb:>6}  "
              f"{macd_cell}  {vol_cell}")
    print(color("─" * 78, C.GREY, cfg.color))
    print(color("Ctrl+C to quit • alerts appended to " + cfg.log_file, C.GREY, cfg.color))
