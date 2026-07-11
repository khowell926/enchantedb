"""Command-line entry point: ``python -m crypto_monitor [options]``."""

from __future__ import annotations

import argparse
import logging
import sys

from .config import Config


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="crypto_monitor",
        description="Real-time crypto indicator alerts for short-term trading.",
    )
    p.add_argument("--config", help="Path to a config.json (optional).")
    p.add_argument("--symbols", nargs="+", metavar="SYM",
                   help="Symbols to watch, e.g. BTCUSDT ETHUSDT.")
    p.add_argument("--interval", help="Candle timeframe, e.g. 1m, 5m, 1h.")
    p.add_argument("--source",
                   choices=["auto", "coinbase", "binanceus", "binance", "ccxt",
                            "coingecko"],
                   help="Data source (default auto; Coinbase leads — US-friendly).")
    p.add_argument("--alert-interval", type=int, dest="alert_interval",
                   help="Seconds between refreshes (default 30).")
    p.add_argument("--indicators", nargs="+", dest="enabled_indicators",
                   metavar="IND",
                   help="Subset of: ema rsi bbands macd stoch volume.")
    p.add_argument("--rsi-oversold", type=float, dest="rsi_oversold")
    p.add_argument("--rsi-overbought", type=float, dest="rsi_overbought")
    p.add_argument("--log-file", dest="log_file", help="Alert log path.")
    p.add_argument("--no-color", action="store_true", help="Disable ANSI colors.")
    p.add_argument("--no-sound", action="store_true", help="Disable beeps.")
    p.add_argument("--no-clear", action="store_true",
                   help="Don't clear the screen each refresh (scrolling log).")
    p.add_argument("--print-config", action="store_true",
                   help="Print the resolved config as JSON and exit.")
    p.add_argument("--verbose", action="store_true", help="Debug logging.")

    # Backtest mode
    p.add_argument("--backtest", action="store_true",
                   help="Run on historical data and score signals, then exit.")
    p.add_argument("--backtest-bars", type=int, default=500,
                   help="How many candles to backtest (default 500).")
    p.add_argument("--horizon", type=int, default=5,
                   help="Forward bars used to score each signal (default 5).")
    p.add_argument("--synthetic", action="store_true",
                   help="Force synthetic data for the backtest (no network).")
    return p


def _overrides_from_args(args: argparse.Namespace) -> dict:
    """Translate parsed args into a Config-override dict (None == 'unset')."""
    ov = {
        "symbols": args.symbols,
        "interval": args.interval,
        "source": args.source,
        "alert_interval": args.alert_interval,
        "enabled_indicators": args.enabled_indicators,
        "rsi_oversold": args.rsi_oversold,
        "rsi_overbought": args.rsi_overbought,
        "log_file": args.log_file,
    }
    # store_true flags: only override to False when explicitly set.
    if args.no_color:
        ov["color"] = False
    if args.no_sound:
        ov["sound"] = False
    if args.no_clear:
        ov["clear_screen"] = False
    return ov


def _run_backtest(config: Config, args: argparse.Namespace) -> int:
    from . import backtest
    from .data import FetchError, get_fetcher
    from .sample import synthetic_ohlcv

    config.candles_limit = max(config.candles_limit, args.backtest_bars)
    for symbol in config.symbols:
        df = None
        if not args.synthetic:
            try:
                df = get_fetcher(config).fetch_ohlcv(symbol)
            except FetchError as exc:
                print(f"⚠️  live history unavailable ({exc}); using synthetic data.")
        if df is None:
            df = synthetic_ohlcv(bars=args.backtest_bars)
        result = backtest.run_backtest(df, symbol, config, horizon=args.horizon)
        print(backtest.format_result(result))
        print()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        config = Config.load(args.config, _overrides_from_args(args))
    except (ValueError, OSError) as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2

    if args.print_config:
        print(config.to_json())
        return 0

    if args.backtest:
        return _run_backtest(config, args)

    from .monitor import Monitor
    Monitor(config).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
